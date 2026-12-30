"""A page in a real browser. Tests are skipped where Playwright has none installed."""

import random
import socket
from contextlib import contextmanager

import pytest

import typescript  # noqa: F401 (it replaces what the tests use, if asked to)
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


CHOICES = ({}, {"channel": "chrome"})  # Playwright's own browser, or the installed one.


async def launch(start, **options):
    """Start a browser with a function of Playwright's async API."""
    from playwright.async_api import Error

    for choice in CHOICES:
        try:
            return await start(**choice, **options)
        except Error as error:
            reason = error
    pytest.skip(f"no browser: {reason}")


@contextmanager
def open_browser():
    """A browser of Playwright's sync API."""
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        for choice in CHOICES:
            try:
                browser = p.chromium.launch(**choice)
                break
            except playwright.Error as error:
                reason = error
        else:
            pytest.skip(f"no browser: {reason}")
        yield browser
        browser.close()


@pytest.fixture
def page():
    with open_browser() as browser:
        page = browser.new_page()
        page.set_content(PAGE)
        yield page


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def person(wpm=90):
    return Person.sample(wpm=wpm, rng=random.Random(2))
