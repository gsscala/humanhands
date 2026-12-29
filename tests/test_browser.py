"""Runs in a real browser. Skipped where Playwright has none installed."""

import asyncio
import random

import pytest

playwright = pytest.importorskip("playwright.sync_api")
from playwright.async_api import async_playwright

from humanhands import AsyncHuman, Human, Person

PAGE = """
<body style="height: 5000px">
<input id="name" style="margin: 40px">
<button id="far" style="position: absolute; top: 3300px; left: 300px">Far</button>
<p id="word" style="position: absolute; top: 200px; left: 300px">word</p>
<script>
  window.log = [];
  for (const type of ["click", "dblclick", "keydown", "wheel"])
    addEventListener(type, (e) => log.push([type, e.target.id, e.isTrusted]), true);
</script>
"""


async def launch(browser_type):
    for options in ({}, {"channel": "chrome"}):
        try:
            return await browser_type.launch(**options)
        except playwright.Error as error:
            reason = error
    pytest.skip(f"no browser: {reason}")


@pytest.fixture
def page():
    with playwright.sync_playwright() as p:
        for options in ({}, {"channel": "chrome"}):
            try:
                browser = p.chromium.launch(**options)
                break
            except playwright.Error as error:
                reason = error
        else:
            pytest.skip(f"no browser: {reason}")
        page = browser.new_page()
        page.set_content(PAGE)
        yield page
        browser.close()


def person(wpm=90):
    return Person.sample(wpm=wpm, rng=random.Random(2))


def test_fills_in_a_field(page):
    me = Human(page, person(), rng=random.Random(3))
    me.click(page.locator("#name"))
    me.type("Zoë O'Neil", typos=3)
    assert page.locator("#name").input_value() == "Zoë O'Neil"
    me.press("ControlOrMeta+a")
    me.press("Backspace")
    assert page.locator("#name").input_value() == ""


def test_scrolls_to_what_is_out_of_sight(page):
    me = Human(page, person(), rng=random.Random(3))
    me.click(page.locator("#far"))
    log = page.evaluate("log")
    assert ["click", "far", True] in log
    assert sum(entry[0] == "wheel" for entry in log) > 20


def test_drags_to_what_is_out_of_sight(page):
    page.evaluate("""() => {
        for (const [id, top] of [["from", 600], ["to", 1000]])
            document.body.insertAdjacentHTML("beforeend", `<div id="${id}" style="
                position: absolute; left: 90px; top: ${top}px; width: 60px;
                height: 60px; user-select: none">${id}</div>`);
        for (const type of ["mousedown", "mouseup"])
            addEventListener(type, (e) => log.push([type, e.target.id]));
    }""")
    me = Human(page, person(), rng=random.Random(3))
    me.drag(page.locator("#from"), page.locator("#to"))
    log = page.evaluate("log")
    assert ["mousedown", "from"] in log and ["mouseup", "to"] in log


def test_a_seed_repeats_everything(page):
    page.evaluate("""() => {
        window.path = [];
        addEventListener("mousemove", (e) => path.push([e.clientX, e.clientY]));
    }""")
    paths = []
    for _ in range(2):
        page.evaluate("path.length = 0")
        Human(page, rng=random.Random(5)).move((400, 300), 20)
        paths.append(page.evaluate("path")[:3])
    assert paths[0] == paths[1]


def test_double_click_selects_a_word(page):
    me = Human(page, person(), rng=random.Random(3))
    me.click(page.locator("#word"), count=2)
    assert page.evaluate("getSelection().toString().trim()") == "word"
    assert ["dblclick", "word", True] in page.evaluate("log")


def test_hidden_elements_are_reported(page):
    page.evaluate("document.querySelector('#name').hidden = true")
    with pytest.raises(ValueError, match="not visible"):
        Human(page).click(page.locator("#name"))


def test_async_api():
    async def main():
        async with async_playwright() as p:
            browser = await launch(p.chromium)
            page = await browser.new_page()
            await page.set_content(PAGE)
            me = AsyncHuman(page, person(), rng=random.Random(3))
            await me.click(page.locator("#name"))
            await me.type("Ada")
            assert await page.locator("#name").input_value() == "Ada"
            await browser.close()

    asyncio.run(main())
