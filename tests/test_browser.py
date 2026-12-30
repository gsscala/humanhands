"""Runs in a real browser. Skipped where Playwright has none installed."""

import asyncio
import random

import pytest
from conftest import PAGE, launch, person

from humanhands import AsyncHuman, Human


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


def test_scrolls_in_a_window_whose_size_playwright_did_not_choose(page):
    context = page.context.browser.new_context(no_viewport=True)
    page = context.new_page()
    page.set_content(PAGE)
    assert page.viewport_size is None
    me = Human(page, person(), rng=random.Random(3), speed=3)
    me.click(page.locator("#far"))
    assert ["click", "far", True] in page.evaluate("log")
    with pytest.raises(ValueError, match="out of sight"):
        me.drag((50, 50), page.locator("#name"), 20)


@pytest.mark.parametrize("act", [lambda me: me.scroll(2), lambda me: me.click()])
def test_the_pointer_is_somewhere_from_the_start(page, act):
    page.evaluate("""() => {
        window.places = [];
        for (const type of ["wheel", "mousedown"])
            addEventListener(type, (e) => places.push([e.clientX, e.clientY]));
    }""")
    act(Human(page, person(), rng=random.Random(3), speed=4))
    assert page.evaluate(
        "places.length > 0 && places.every(([x, y]) => x > 0 && y > 0)"
    )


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
    pytest.importorskip("playwright")
    from playwright.async_api import async_playwright

    async def main():
        async with async_playwright() as p:
            browser = await launch(p.chromium.launch)
            page = await browser.new_page()
            await page.set_content(PAGE)
            me = AsyncHuman(page, person(), rng=random.Random(3))
            await me.click(page.locator("#name"))
            await me.type("Ada")
            assert await page.locator("#name").input_value() == "Ada"
            await browser.close()

    asyncio.run(main())


LISTS = """
<body style="height: 4000px; margin: 0">
<div id="outer" style="margin: 1500px 0 0 60px; width: 420px; height: 300px;
  overflow: auto; border: 9px solid">
  <div style="height: 900px"></div>
  <div id="inner" style="width: 300px; height: 110px; overflow: auto">
    <div style="width: 900px; height: 700px; position: relative">
      <button id="deep" style="position: absolute; left: 700px; top: 500px">Deep</button>
      <button id="near" style="position: absolute; left: 10px; top: 20px">Near</button>
      <button id="fixed" style="position: fixed; left: 600px; top: 20px">Fixed</button>
    </div>
  </div>
  <div style="height: 900px"></div>
</div>
<iframe width="300" height="150" srcdoc="<div style='height: 900px'></div>
  <button id='framed' onclick='parent.hits.push(this.id)'>Framed</button>"></iframe>
<script>
  window.hits = [];
  for (const b of document.querySelectorAll("button"))
    b.onclick = () => hits.push(b.id);
</script>"""


def test_scrolls_what_is_inside_of_the_page(page):
    page.set_content(LISTS)
    me = Human(page, person(), rng=random.Random(1), speed=20)
    wanted = []
    for name in ["deep", "framed", "near", "fixed"] * 4:
        frame = page.frames[1] if name == "framed" else page
        me.click(frame.locator(f"#{name}"))
        wanted.append(name)
        assert page.evaluate("hits") == wanted


def test_drags_out_of_a_list(page):
    page.set_content(LISTS)
    page.evaluate("""() => {
        window.ends = [];
        for (const type of ["mousedown", "mouseup"])
          addEventListener(type, (e) => ends.push(e.target.id));
    }""")
    me = Human(page, person(), rng=random.Random(1), speed=20)
    me.drag(page.locator("#near"), page.locator("#fixed"))
    assert page.evaluate("ends") == ["near", "fixed"]


def test_uses_what_is_in_a_tall_panel(page):
    page.set_content("""<body style="margin: 0"><div style="height: 5000px; width: 400px;
        overflow: auto"><div style="height: 4000px"></div><button>Low</button>
        <div style="height: 6000px"></div><button>End</button></div>""")
    me = Human(page, person(), rng=random.Random(1), speed=20)
    for name in ("Low", "End", "Low"):
        button = page.get_by_role("button", name=name)
        button.evaluate("e => { e.onclick = () => { document.title = e.textContent } }")
        me.click(button)
        assert page.title() == name
