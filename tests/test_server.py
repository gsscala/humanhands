"""The MCP server, used like an agent does. Skipped where there is no browser."""

import asyncio
import socket
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

pytest.importorskip("mcp")
pytest.importorskip("playwright")
from mcp.client.client import Client
from playwright.async_api import Error, async_playwright

from humanhands import server
from humanhands.server import Browser, build

PAGE = """
<title>Form</title><body style="height: 3000px">
<label>Name <input id="name" value="old"></label>
<select id="size"><option>Small</option><option>Large</option></select>
<button id="ask" onclick="answer.textContent = confirm('Sure?')">Ask</button>
<p id="answer">none</p>
<button>Save</button> <button onclick="this.textContent = 'Second'">Save</button>
<input id="file" type="file" hidden> <button onclick="file.click()">Attach</button>
<a href="/next">Next</a> <a href="/next?tab" target="_blank">Tab</a>
<iframe srcdoc='<button onclick="this.textContent = 1">Inner</button>'>
</iframe>
<div id="far" style="position: absolute; top: 2500px" onclick="title = 'hit'">Far</div>
"""


async def start(p, folder, port):
    for options in ({}, {"channel": "chrome"}):
        try:
            return await p.chromium.launch_persistent_context(
                folder, args=[f"--remote-debugging-port={port}"], **options
            )
        except Error as error:
            reason = error
    pytest.skip(f"no browser: {reason}")


class Agent:
    def __init__(self, client, page, url):
        self.client, self.page, self.url = client, page, url

    async def __call__(self, tool, **arguments):
        result = await self.client.call_tool(tool, arguments)
        text = result.content[0].text
        return f"ERROR {text}" if result.is_error else text


def with_agent(tmp_path, test, **options):
    """Run ``test`` with an agent. Its ``page`` is what its other browser tool has."""

    async def serve(reader, writer):
        path = (await reader.readuntil(b"\r\n\r\n")).split()[1].decode()
        if path == "/never":
            await reader.read()  # Until the browser gives up.
            writer.close()
            return
        if path == "/slow":
            await asyncio.sleep(1)
        body = (PAGE if path == "/" else "<p>Next page").encode()
        head = "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
        writer.write(f"{head}Content-Length: {len(body)}\r\n\r\n".encode() + body)
        await writer.drain()
        writer.close()

    async def main():
        web = await asyncio.start_server(serve, "127.0.0.1", 0)
        url = f"http://127.0.0.1:{web.sockets[0].getsockname()[1]}/"
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        async with async_playwright() as p:
            context = await start(p, tmp_path / "profile", port)
            page = context.pages[0]
            await page.goto(url)

            @asynccontextmanager
            async def open_browser():
                browser = Browser(
                    p,
                    f"http://127.0.0.1:{port}",
                    **{"wpm": 90, "seed": 1, "speed": 5, **options},
                )
                yield browser
                await browser.close()

            async with Client(build(open_browser)) as client:
                await test(Agent(client, page, url))
            await context.close()
        web.close()

    asyncio.run(main())


def test_uses_a_page_that_another_tool_opened(tmp_path):
    file = tmp_path / "cv.pdf"
    file.write_text("x")

    async def test(agent):
        page = agent.page
        name = 'role=textbox[name="Name"]'
        assert await agent("fill", target=name, text="new", typos=1) == "Filled in."
        assert await page.locator("#name").input_value() == "new"
        await agent("type", text="er")
        assert await page.locator("#name").input_value() == "newer"
        await agent("press", keys="Backspace")
        assert await page.locator("#name").input_value() == "newe"
        await agent("select", target="#size", option="Large")
        assert await page.locator("#size").input_value() == "Large"
        await agent("click", target='role=button[name="Inner"]')
        assert await page.frames[1].locator("button").inner_text() == "1"
        await agent("upload", target="text=Attach", files=[str(file)])
        assert await page.locator("#file").evaluate("e => e.files.length") == 1
        await agent("click", target="#far")
        assert await page.locator("#far").get_attribute("title") == "hit"

    with_agent(tmp_path, test)


def test_explains_what_it_cannot_do(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_FIND_WITHIN", 0.3)

    async def test(agent):
        save = 'role=button[name="Save"]'
        for tool, arguments, message in (
            ("press", {"keys": "hyper+x"}, "Unknown key"),
            ("click", {"target": save}, "2 elements match"),
            ("click", {"target": "#nothing"}, "Nothing on http"),
            ("click", {"target": "##"}, "parsing"),
            ("click", {"target": "role=button[nam='x']"}, "Unknown attribute"),
            ("click", {"target": "#file"}, "not visible"),
            ("click", {"target": "#far", "tab": "elsewhere"}, "No tab"),
            ("select", {"target": "#size", "option": "Huge"}, "no option"),
            ("upload", {"target": "text=Attach", "files": ["/no"]}, "no file"),
        ):
            reply = await agent(tool, **arguments)
            assert reply.startswith("ERROR") and message in reply, reply
        assert await agent("script") == "Nothing was done yet."
        assert await agent("wait") == "Nothing is going on."
        await agent("click", target=f"{save} >> nth=1")
        assert await agent.page.locator("text=Second").count() == 1

    with_agent(tmp_path, test)


def test_leaves_dialogs_to_the_other_tool(tmp_path):
    async def test(agent):
        dialogs = []
        agent.page.on("dialog", dialogs.append)
        reply = await agent("click", target="#ask")
        assert "opened a dialog: confirm 'Sure?'" in reply
        reply = await agent("press", keys="Tab")
        assert reply.startswith("ERROR") and "A dialog is open" in reply
        await dialogs[0].accept()
        assert await agent("wait") == "Clicked."
        assert await agent.page.locator("#answer").inner_text() == "true"
        assert await agent("press", keys="Tab") == "Pressed."
        lines = (await agent("script")).splitlines()
        click = next(i for i, line in enumerate(lines) if ".click(" in line)
        assert '.once("dialog", ' in lines[click - 1]

    with_agent(tmp_path, test)


def test_replies_before_a_long_text_is_typed(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_REPLY_WITHIN", 0.5)

    async def test(agent):
        reply = await agent("fill", target="#name", text="A long text to type.")
        assert "still going on" in reply
        reply = await agent("press", keys="Enter")
        assert reply.startswith("ERROR") and "Typing is still going on" in reply
        while "still going on" in (reply := await agent("wait")):
            pass
        assert reply == "Filled in."
        value = await agent.page.locator("#name").input_value()
        assert value == "A long text to type."

    with_agent(tmp_path, test, speed=2)


def test_tells_about_new_pages_and_tabs(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_REACT", 1)  # Even if the computer is busy.

    async def test(agent):
        reply = await agent("click", target="text=Tab")
        assert f"A new tab opened: {agent.url}next?tab" in reply
        reply = await agent("scroll", notches=1)
        assert "Which tab?" in reply and "next?tab" in reply
        reply = await agent("click", target="text=Next", tab=agent.url)
        assert reply == f"Clicked. The page is now {agent.url}next"
        assert "Moved" in await agent("move", target="p", tab="?tab")

    with_agent(tmp_path, test)


def test_tells_about_late_tabs_in_the_next_reply(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_REACT", 0)

    async def test(agent):
        await agent.page.evaluate("""() => {
            document.querySelector("#far").onclick = () =>
                setTimeout(() => open("/next?late"), 500);
        }""")
        assert await agent("click", target="#far") == "Clicked."
        await asyncio.sleep(1.5)
        reply = await agent("move", target="p", tab="late")
        assert reply == f"Moved there. A new tab opened: {agent.url}next?late"
        script = await agent("script")
        assert "expect_page() as opened:\n        me.click(" in script
        assert "    page2 = opened.value\n" in script
        assert await agent("move", target="p", tab="late") == "Moved there."

    with_agent(tmp_path, test)


def test_reports_that_there_is_no_browser():
    @asynccontextmanager
    async def open_browser():
        async with async_playwright() as p:
            yield Browser(p, "http://127.0.0.1:9")

    async def main():
        async with Client(build(open_browser)) as client:
            result = await client.call_tool("press", {"keys": "Enter"})
            assert result.is_error
            text = result.content[0].text
            assert "no Chrome to control" in text
            assert "--remote-debugging-port=9 " in text

    asyncio.run(main())


def test_the_script_does_the_same_again(tmp_path, monkeypatch):
    async def test(agent):
        page = agent.page
        await agent("fill", target="#name", text='Ada "Countess"')
        await agent("click", target='role=button[name="Inner"]')
        await asyncio.sleep(0.3)
        await page.goto(f"{agent.url}next?other")
        await asyncio.sleep(0.3)
        await page.goto(agent.url)
        await agent("select", target="#size", option="Large")
        await agent("click", target="text=Tab")
        await agent("press", keys="End", tab="next?tab")
        script = await agent("script")
        assert "show_cursor=True" in script and "seed" not in script

        # Everything but the last tab is still there to be looked at.
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-c", script, stderr=asyncio.subprocess.PIPE
        )
        _, errors = await asyncio.wait_for(process.communicate(), 60)
        assert process.returncode == 0, errors.decode() + script
        for _ in range(50):  # This connection can hear of them later.
            if len(page.context.pages) == 4:
                break
            await asyncio.sleep(0.1)
        urls = [page.url for page in page.context.pages]
        assert urls == [agent.url, f"{agent.url}next?tab"] * 2, script
        assert await page.context.pages[2].locator("#size").input_value() == "Large"
        assert script.count("goto(") == 2, script

    monkeypatch.setattr(server, "_CAUSED", 0.2)
    with_agent(tmp_path, test, show_cursor=True)


def test_notices_a_page_change_just_before_an_action(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_CAUSED", 0.2)
    find_tab = Browser._find_tab

    async def test(agent):
        async def change_page_then_find_tab(browser, part):
            await agent.page.goto(f"{agent.url}next?late")
            return await find_tab(browser, part)

        await agent("press", keys="Tab")
        await asyncio.sleep(0.3)
        monkeypatch.setattr(Browser, "_find_tab", change_page_then_find_tab)
        await agent("click", target="p")
        lines = (await agent("script")).splitlines()
        assert lines[-2].strip() == f"page.goto('{agent.url}next?late')"

    with_agent(tmp_path, test)


def test_a_seed_gives_the_same_person():
    first, second = (Browser(None, "", seed=4)._person for _ in range(2))
    assert first == second != Browser(None, "", seed=5)._person


def test_does_not_type_into_the_wrong_place_after_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_FIND_WITHIN", 0.3)

    async def test(agent):
        name = agent.page.locator("#name")
        await agent("click", target="#name")
        assert "input[type=date]" in await agent("click", target="role=spinbutton")
        assert "Nothing was typed" in await agent("type", text="1")
        assert await name.input_value() == "old"
        assert await agent("type", text="2") == "Typed."  # It insists.
        await agent("click", target="#missing")
        await agent("click", target="#name")
        assert await agent("press", keys="End") == "Pressed."

    with_agent(tmp_path, test)


def test_tells_tabs_apart_by_the_end_of_their_address(tmp_path):
    async def test(agent):
        other = await agent.page.context.new_page()
        await other.goto(agent.url + "next")
        port = agent.url.split(":")[-1]
        assert await agent("click", target="#name", tab=port) == "Clicked."
        assert "Which tab?" in await agent("click", target="#name", tab=port[:-1])
        assert await agent("click", target="#name", tab="Form") == "Clicked."

    with_agent(tmp_path, test)


def test_says_when_nothing_scrolled(tmp_path):
    async def test(agent):
        assert await agent("scroll", notches=3) == "Scrolled."
        assert await agent("scroll", notches=-3) == "Scrolled."
        assert "nothing scrolled" in await agent("scroll", notches=-3)
        # People turn back a little now and then while they read, which does scroll.
        replies = [await agent("browse", notches=-3) for _ in range(6)]
        assert any("nothing scrolled" in reply for reply in replies)
        assert await agent("browse", notches=3) == "Read on."

    with_agent(tmp_path, test)


def test_ignores_an_empty_new_tab(monkeypatch):
    # Playwright's own browser has no such pages, so these are stand-ins.
    form = SimpleNamespace(url="https://example.com/form")
    empty = SimpleNamespace(url="chrome://new-tab-page/")

    async def connect():
        pass

    async def find(*pages):
        browser = Browser(None, "http://127.0.0.1:9")
        monkeypatch.setattr(browser, "_connect", connect)
        monkeypatch.setattr(browser, "_pages", lambda: list(pages))
        monkeypatch.setattr(browser, "_watch", lambda page: None)
        return await browser._find_tab(None)

    assert asyncio.run(find(form, empty)) is form
    assert asyncio.run(find(empty)) is empty


def test_explains_selectors_that_look_right(tmp_path, monkeypatch):
    monkeypatch.setattr("humanhands.server._FIND_WITHIN", 0.2)

    async def test(agent):
        reply = await agent("click", target="#7a-b")
        assert '[id="7a-b"]' in reply
        reply = await agent("click", target='role=button[name="NOBODY"] >> nth=0')
        assert '[name="..." i]' in reply

    with_agent(tmp_path, test)


def test_uses_the_visible_one_of_several(tmp_path):
    async def test(agent):
        await agent.page.evaluate("""() => {
            const twin = document.getElementById("ask").cloneNode(true);
            twin.id = "";
            twin.style.display = "none";
            document.body.prepend(twin);
        }""")
        await agent.page.evaluate("ask.onclick = () => { title = 'hit' }")
        assert await agent("click", target="text=Ask") == "Clicked."

    with_agent(tmp_path, test)


def test_acts_in_the_tab_in_front(tmp_path):
    async def test(agent):
        for _ in range(3):
            other = await agent.page.context.new_page()  # Which is in front now.
            await agent("scroll", notches=1, tab="Form")
            assert await agent.page.evaluate("scrollY") > 0
            await agent.page.evaluate("scrollTo(0, 0)")
            await other.close()

    with_agent(tmp_path, test)


def test_explains_what_is_no_selector(tmp_path):
    async def test(agent):
        for target, hint in {
            "uid=1_23": "uids of a snapshot",
            "getByRole('button')": "instead of a call",
            "": "is not a selector",
        }.items():
            assert hint in await agent("click", target=target)

    with_agent(tmp_path, test)


def test_tells_what_a_field_made_of_the_text(tmp_path):
    async def test(agent):
        assert await agent("fill", target="#name", text="Ada") == "Filled in."
        await agent.page.evaluate("document.querySelector('#name').maxLength = 5")
        said = await agent("fill", target="#name", text="Ada Lovelace")
        assert "now contains 'Ada L'" in said
        await agent.page.evaluate("document.querySelector('#name').type = 'password'")
        said = await agent("fill", target="#name", text="secret")
        assert "5 characters, not 6" in said
        assert "secre" not in said

    with_agent(tmp_path, test)


def test_says_when_the_page_changed_meanwhile(tmp_path):
    async def test(agent):
        await agent.page.evaluate("setTimeout(() => location.reload(), 900)")
        said = await agent("fill", target="#name", text="A long text " * 9)
        assert "The page changed before this was done" in said

    with_agent(tmp_path, test, speed=2)


def test_tells_that_a_link_never_answers(tmp_path, monkeypatch):
    monkeypatch.setenv(server._NO_WAITING, "1")
    monkeypatch.setattr(server, "_FIND_WITHIN", 1)

    async def test(agent):
        link = "document.querySelector('a').href = '/never'"
        await agent.page.evaluate(link)
        assert await agent("click", target="text=Next") == "Clicked."
        assert "not answered" in await agent("fill", target="#name", text="Ada")
        await agent.page.goto(agent.url)
        assert await agent("fill", target="#name", text="Ada") == "Filled in."

    with_agent(tmp_path, test)


def test_waits_for_the_page_that_a_click_asked_for(tmp_path, monkeypatch):
    monkeypatch.setenv(server._NO_WAITING, "1")

    async def test(agent):
        await agent.page.evaluate("document.querySelector('a').href = '/slow'")
        await agent("click", target="text=Next")
        assert await agent("click", target="p") == "Clicked."
        assert await agent.page.locator("p").inner_text() == "Next page"

    with_agent(tmp_path, test)


def test_says_when_chrome_keeps_the_input(tmp_path):
    asked = []

    async def test(agent):
        await agent.page.evaluate("document.querySelector('a').href = 'tel:123'")
        assert await agent("click", target="text=Next") == "Clicked."
        await asyncio.sleep(0.5)
        if await agent("click", target="#name") == "Clicked.":
            return
        asked.append(True)
        for tool, arguments in (
            ("fill", {"target": "#name", "text": "Ada"}),
            ("move", {"target": "#name"}),
        ):
            assert "did not notice" in await agent(tool, **arguments)
        await agent.page.goto("about:blank")  # A reload would not close the question.
        await agent.page.goto(agent.url)
        assert await agent("fill", target="#name", text="Ada") == "Filled in."

    with_agent(tmp_path, test)
    if not asked:  # A skip in the test itself would count as a failure.
        pytest.skip("this browser does not ask")
