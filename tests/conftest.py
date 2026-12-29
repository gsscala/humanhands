"""A page in a real browser. Tests are skipped where Playwright has none installed."""

import random

import pytest

from humanhands import Person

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
    from playwright.async_api import Error

    for options in ({}, {"channel": "chrome"}):
        try:
            return await browser_type.launch(**options)
        except Error as error:
            reason = error
    pytest.skip(f"no browser: {reason}")


@pytest.fixture
def page():
    playwright = pytest.importorskip("playwright.sync_api")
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
