"""The tabs of a Chrome that others use as well, and what happens in them meanwhile."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from typing import Any
from urllib.parse import urlsplit

from .errors import Problem
from .human import AsyncHuman

_LEAVES_WITHIN = 5.0  # Seconds for a page to change after it asked for another one.
_REPLIES_WITHIN = 5.0  # For Playwright to wait for an element.
_POLL = 0.1
_CAUSED = 3.0  # A page change this long after an action is put down to it.

_NO_CHROME = """\
There is no Chrome to control at {url}. Somebody has to start it with a profile of its own:
google-chrome --remote-debugging-port={port} --user-data-dir=$HOME/.humanhands-chrome
(on a Mac, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" instead of
google-chrome)."""


class Cause:
    """Whether what happens now is put down to an action of ours."""

    def __init__(self) -> None:
        self.action: int | None = None  # The number of the last one, if it worked.
        self._acting = False
        self._finished = -_CAUSED

    def is_ours(self) -> bool:
        return self._acting or time.monotonic() - self._finished < _CAUSED

    @contextmanager
    def acting(self) -> Iterator[None]:
        self.action = None
        self._acting = True
        try:
            yield
        finally:
            self._acting = False
            self._finished = time.monotonic()


class Tab:
    """One tab, with somebody to use it."""

    def __init__(
        self, page: Any, human: AsyncHuman, cause: Cause, dialog_came: asyncio.Event
    ) -> None:
        self.page = page
        self.human = human
        self.opener: int | None = None  # The number of the action that opened it.
        self.dialog: str | None = None  # What it asks, if one is open.
        self.was_moved = False  # Whether others changed its address since we used it.
        self._leaving = False  # Whether it asked for another page.
        self._cause = cause
        self._dialog_came = dialog_came
        page.set_default_timeout(1000 * _REPLIES_WITHIN)
        page.on("dialog", self._note_dialog)
        page.on("framenavigated", self._note_navigation)
        page.on("request", self._note_request)
        page.on("requestfailed", self._note_failure)

    def _note_dialog(self, dialog: Any) -> None:
        # Listening keeps Playwright from dismissing it before anybody has read it.
        self.dialog = f"{dialog.type} {dialog.message!r}."
        self._dialog_came.set()

    def _note_request(self, request: Any) -> None:
        with suppress(Exception):  # Some requests belong to no frame.
            is_own = request.frame is self.page.main_frame
            if request.is_navigation_request() and is_own:
                self._leaving = True

    def _note_failure(self, request: Any) -> None:
        if request.is_navigation_request():
            self._leaving = False

    def _note_navigation(self, frame: Any) -> None:
        if frame is self.page.main_frame:
            self._leaving = False
            self.was_moved = self.was_moved or not self._cause.is_ours()

    async def wait_for_change(self) -> None:
        """If the page asked for another one, act in that one, unless it never comes."""
        from playwright.async_api import Error

        end = time.monotonic() + _LEAVES_WITHIN
        while self._leaving and time.monotonic() < end:
            await asyncio.sleep(_POLL)
        if not self._leaving:
            return
        try:  # Until there is an answer, Chrome runs nothing in the old page.
            with suppress(Error):  # It is changing just now.
                await asyncio.wait_for(self.page.evaluate("0"), 1)
        except asyncio.TimeoutError:
            raise Problem(
                "The page asked for another one, which has not answered yet, and until "
                "then nothing can be done in it. Try again later, or open an address "
                "with your other browser tool to give up on it."
            ) from None
        self._leaving = False

    async def check_dialog(self, *, forget: bool = True) -> None:
        """Nobody tells when a dialog was answered, but until then pages don't respond."""
        from playwright.async_api import Error

        if self.dialog is None:
            return
        try:
            await asyncio.wait_for(self.page.evaluate("0"), 1)
        except asyncio.TimeoutError:
            raise Problem(
                f"A dialog is open: {self.dialog} "
                "Answer it with your other browser tool first."
            ) from None
        except Error:
            pass  # It is changing or gone, so nothing is open.
        if forget:
            self.dialog = None


class Tabs:
    def __init__(
        self, playwright: Any, url: str, somebody: Callable[[Any], AsyncHuman]
    ) -> None:
        """``somebody`` gets a page and returns who is to use it."""
        self._playwright = playwright
        self._url = url
        self._somebody = somebody
        self._browser: Any = None
        self._tabs: dict[Any, Tab] = {}
        self._untold: list[Any] = []  # New ones that the agent does not know of yet.
        self.cause = Cause()
        self.dialog_came = asyncio.Event()

    async def find(self, part: str | None) -> Tab:
        """The tab with this in its address or title, or the only one."""
        await self._connect()
        pages = [
            page
            for page in self.pages()
            if not page.url.startswith(("devtools:", "chrome-extension:"))
        ]
        fitting = [page for page in pages if part is None or part in page.url]
        if part is None:  # Chrome's own pages, such as an empty new tab, don't count.
            fitting = [p for p in pages if not p.url.startswith("chrome:")] or fitting
        if len(fitting) > 1 and part is not None:
            fitting = [page for page in pages if page.url.endswith(part)] or fitting
        if not fitting:
            titles = [await _title(page) for page in pages]
            fitting = [
                p for p, title in zip(pages, titles, strict=True) if part in title
            ]
        if len(fitting) != 1:
            urls = "\n".join(page.url for page in pages) or "(none)"
            problem = (
                "No tab has that address or title." if not fitting else "Which tab?"
            )
            raise Problem(
                f"{problem} Pass a part of its address or title as tab:\n{urls}"
            )
        return self.of(fitting[0])

    async def _connect(self) -> None:
        if self._browser and self._browser.is_connected():
            return
        try:
            self._browser = await self._playwright.chromium.connect_over_cdp(self._url)
        except Exception as error:
            port = urlsplit(self._url).port or 9222
            raise Problem(_NO_CHROME.format(url=self._url, port=port)) from error
        self._tabs.clear()
        for context in self._browser.contexts:
            context.on("page", self._note_new)
        for page in self.pages():
            self.of(page)

    def pages(self) -> list[Any]:
        return [page for context in self._browser.contexts for page in context.pages]

    def of(self, page: Any) -> Tab:
        """What we know of a page. From the first time on, we listen to it."""
        if page not in self._tabs:
            human = self._somebody(page)
            self._tabs[page] = Tab(page, human, self.cause, self.dialog_came)
        return self._tabs[page]

    def with_dialogs(self) -> list[Tab]:
        return [tab for tab in self._tabs.values() if tab.dialog is not None]

    def tell_new(self) -> list[str]:
        """The addresses of tabs that opened because of us, each only once."""
        told, self._untold = self._untold, []
        return [page.url for page in told]

    def _note_new(self, page: Any) -> None:
        tab = self.of(page)
        if self.cause.is_ours():
            if self.cause.action is not None:
                tab.opener = self.cause.action
            self._untold.append(page)


async def _title(page: Any) -> str:
    with suppress(Exception):  # Such as while a dialog is open, when pages don't reply.
        return await asyncio.wait_for(page.title(), 1)
    return ""
