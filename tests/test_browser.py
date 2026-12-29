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
            browser = await launch(p.chromium)
            page = await browser.new_page()
            await page.set_content(PAGE)
            me = AsyncHuman(page, person(), rng=random.Random(3))
            await me.click(page.locator("#name"))
            await me.type("Ada")
            assert await page.locator("#name").input_value() == "Ada"
            await browser.close()

    asyncio.run(main())
