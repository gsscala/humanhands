"""An MCP server, so that AI agents can use a browser with human hands.

It only acts. Agents look at the page and change its address with another tool, connected
to the same browser.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import re
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any, Literal
from urllib.parse import urlsplit

from .human import AsyncHuman
from .people import Person
from .transcript import Transcript

_REPLY_WITHIN = 40.0  # Seconds. Many clients give up on a tool after a minute.
_FIND_WITHIN = 5.0  # For elements to appear.
_POLL = 0.1
_REACT = 0.3  # For the page to start doing something about a click.
_CAUSED = 3.0  # A page change this long after an action is put down to it.

_INSTRUCTIONS = """\
Uses the mouse and keyboard in a Chrome tab like a person would. It cannot read pages: look
at them, open them, and answer their dialogs with your other browser tool, which is
connected to the same Chrome.

Targets are Playwright selectors. What a snapshot shows as `button "Save"` is
`role=button[name="Save"]`. `text="Exact text"` and CSS such as `#id` work too. If several match, append ` >> nth=0` for the first,
` >> nth=1` for the second, and so on. Elements in iframes are found without mentioning the
iframe. What is out of sight is scrolled to. A date field is one target, such as
`input[type=date]`, although a snapshot shows its parts.

If several tabs are open, say which one with `tab`, a part of its address or title."""

_NO_CHROME = """\
There is no Chrome to control at {url}. Somebody has to start it with a profile of its own:
google-chrome --remote-debugging-port={port} --user-data-dir=$HOME/.humanhands-chrome
(on a Mac, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" instead of
google-chrome)."""

_UNSURE = """\
Nothing was typed, because the last action failed and the text could end up in the wrong
place. Use fill, or click where it belongs first. If the focus is right, repeat this."""

_NOTHING_SCROLLED = """\
The wheel turned, but nothing scrolled. Either this is the end, or the pointer is over
something that does not scroll: move to what should."""

# Whether the page or anything in it scrolls from now on.
_WATCH_SCROLLING = """() => {
  let any = false;
  const note = () => { any = true; };
  addEventListener("scroll", note, true);
  return {stop() { removeEventListener("scroll", note, true); return any; }};
}"""

_PART_OF_DATE = """. \
The parts of a date field are no elements. Fill the whole field, such as input[type=date]
with 1991-03-09."""


class Problem(Exception):
    """Something to tell the agent."""


class Browser:
    """One person, using the tabs of a browser one action at a time."""

    def __init__(
        self,
        playwright: Any,
        url: str,
        *,
        wpm: float | None = None,
        seed: int | None = None,
        speed: float = 1.0,
        show_cursor: bool = False,
    ) -> None:
        seed = random.randrange(10**6) if seed is None else seed
        self._playwright = playwright
        self._url = url
        self._person = Person.sample(wpm=wpm, rng=random.Random(seed))
        self._options: dict[str, Any] = {}
        if speed != 1:
            self._options["speed"] = speed
        if show_cursor:
            self._options["show_cursor"] = True
        options = "".join(f", {name}={value}" for name, value in self._options.items())
        self.transcript = Transcript(url, wpm, seed, options)
        self._browser: Any = None
        self._humans: dict[Any, AsyncHuman] = {}
        self._openers: dict[Any, int] = {}  # The actions that opened tabs.
        self._last: int | None = None  # The number of the last action, if it worked.
        self._untold: list[Any] = []  # Those that the agent does not know of yet.
        self._moved: dict[
            Any, str
        ] = {}  # Where others took a tab since our last action.
        self._dialogs: dict[Any, str] = {}
        self._dialog_came = asyncio.Event()
        self._turn = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._doing = ""
        self._aiming = False
        self._unsure = False  # Something failed, so the focus may be elsewhere.
        self._acting = False
        self._finished = -_CAUSED

    async def act(
        self,
        doing: str,
        done: str,
        action: str,
        targets: tuple[str, ...] = (),
        tab: str | None = None,
        *arguments: Any,
        **options: Any,
    ) -> str:
        """Call a method of ``AsyncHuman``, and tell what came of it."""
        async with self._turn:
            if self._task:
                news = await self._resume()
                if self._task:
                    self._unsure = True
                    raise Problem(f"{news} Nothing else was done.")
            unsure = self._unsure and action in ("type", "press")
            if unsure or targets:
                self._unsure = False
            if unsure:
                raise Problem(_UNSURE)
            self._doing = doing
            self._aiming = bool(targets)
            self._task = asyncio.ensure_future(
                self._perform(done, action, targets, tab, arguments, options)
            )
            return await self._outcome()

    async def wait(self) -> str:
        async with self._turn:
            return await self._resume() if self._task else "Nothing is going on."

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.wait([self._task])

    async def _resume(self) -> str:
        """The outcome of an action that was still going on when we last replied."""
        for page in list(self._dialogs):
            await self._check_dialog(page, forget=False)
        return await self._outcome()

    async def _outcome(self) -> str:
        """Wait for the current action, but not for so long that the agent gives up."""
        task = self._task
        self._dialog_came.clear()
        dialog = asyncio.ensure_future(self._dialog_came.wait())
        try:
            await asyncio.wait(
                [task, dialog],
                timeout=_REPLY_WITHIN,
                return_when=asyncio.FIRST_COMPLETED,
            )
        except asyncio.CancelledError:
            task.cancel()  # Which releases whatever is held down.
            await asyncio.wait([task])
            self._task = None
            raise
        finally:
            dialog.cancel()
        if task.done():
            self._task = None
            try:
                return task.result()
            except Exception:
                self._unsure = self._unsure or self._aiming
                raise
        if self._dialog_came.is_set():
            return (
                f"{self._doing} opened a dialog: {' '.join(self._dialogs.values())} "
                "Answer it with your other browser tool, then go on."
            )
        return f"{self._doing} is still going on. Call wait to hear when it is done."

    async def _perform(
        self,
        done: str,
        action: str,
        targets: tuple[str, ...],
        tab: str | None,
        arguments: tuple,
        options: dict[str, Any],
    ) -> str:
        page = await self._find_tab(tab)
        await self._check_dialog(page)
        if len(self._pages()) > 1:
            # Behind another tab, some input is lost. Asking the page whether it is hidden
            # is no use, because Playwright makes every tab say that it is not.
            await page.bring_to_front()
        found = [await self._find(page, target) for target in targets]

        moved = self._moved.pop(page, None)
        new = self.transcript.open(page, page.url, self._openers.get(page))
        if moved and not new:
            self.transcript.go(page, page.url)
        written = [
            *(
                self.transcript.element(page, frame, target)
                for frame, target, _ in found
            ),
            *map(repr, arguments),
            *(f"{name}={value!r}" for name, value in options.items()),
        ]
        before = page.url
        elements = [frame.locator(target) for frame, target, _ in found]
        method = getattr(self._humans[page], action)
        known = set(self._pages())
        wheel = action in ("scroll", "browse") and any(arguments)
        watched = await _watch_scrolling(page) if wheel else []
        self._last = None
        self._acting = True
        try:
            await method(*elements, *arguments, **options)
            if page in self._dialogs:
                self.transcript.expect_dialog(page)
                del self._dialogs[page]
            self._last = self.transcript.add(page, action, written)
            for new in set(self._pages()) - known:
                self._openers[new] = self._last
            await asyncio.sleep(_REACT)
            if watched and not await _has_scrolled(watched):
                done = _NOTHING_SCROLLED
        finally:
            self._acting = False
            self._finished = time.monotonic()
        news = [done, *(note for *_, note in found if note)]
        if page.is_closed():
            news.append("The tab closed.")
        elif page.url != before:
            news.append(f"The page is now {page.url}")
        # One that comes too late for this reply is in the next one.
        news += [f"A new tab opened: {new.url}" for new in self._untold]
        self._untold.clear()
        return " ".join(news)

    async def _find_tab(self, part: str | None) -> Any:
        await self._connect()
        pages = [
            page
            for page in self._pages()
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
        page = fitting[0]
        self._watch(page)
        return page

    async def _connect(self) -> None:
        if self._browser and self._browser.is_connected():
            return
        try:
            self._browser = await self._playwright.chromium.connect_over_cdp(self._url)
        except Exception as error:
            port = urlsplit(self._url).port or 9222
            raise Problem(_NO_CHROME.format(url=self._url, port=port)) from error
        self._humans.clear()
        self._dialogs.clear()
        for context in self._browser.contexts:
            context.on("page", self._note_tab)
        for page in self._pages():
            self._watch(page)

    def _pages(self) -> list[Any]:
        return [page for context in self._browser.contexts for page in context.pages]

    def _is_ours(self) -> bool:
        """Whether what happens now is put down to an action of ours."""
        return self._acting or time.monotonic() - self._finished < _CAUSED

    def _note_tab(self, page: Any) -> None:
        self._watch(page)
        if self._is_ours():
            if self._last is not None:
                self._openers[page] = self._last
            self._untold.append(page)

    def _watch(self, page: Any) -> None:
        if page in self._humans:
            return
        page.set_default_timeout(1000 * _FIND_WITHIN)
        self._humans[page] = AsyncHuman(page, self._person, **self._options)

        def note_dialog(dialog: Any) -> None:
            # Listening keeps Playwright from dismissing it before anybody has read it.
            self._dialogs[page] = f"{dialog.type} {dialog.message!r}."
            self._dialog_came.set()

        def note_navigation(frame: Any) -> None:
            if frame is page.main_frame and not self._is_ours():
                self._moved[page] = frame.url

        page.on("dialog", note_dialog)
        page.on("framenavigated", note_navigation)

    async def _check_dialog(self, page: Any, *, forget: bool = True) -> None:
        """Nobody tells when a dialog was answered, but until then pages don't respond."""
        from playwright.async_api import Error

        if page not in self._dialogs:
            return
        try:
            await asyncio.wait_for(page.evaluate("0"), 1)
        except asyncio.TimeoutError:
            raise Problem(
                f"A dialog is open: {self._dialogs[page]} "
                "Answer it with your other browser tool first."
            ) from None
        except Error:
            pass  # It is changing or gone, so nothing is open.
        if forget:
            del self._dialogs[page]

    async def _find(self, page: Any, selector: str) -> tuple[Any, str, str]:
        """The frame and selector of an element, and what the agent should know about it."""
        end = time.monotonic() + _FIND_WITHIN
        while True:
            counts = {}
            for frame in page.frames:
                try:
                    counts[frame] = await frame.locator(selector).count()
                except Exception as error:
                    if _is_about_selector(error):
                        raise
                    # Otherwise the frame is changing, so look again.
            having = [frame for frame, count in counts.items() if count]
            if having:
                break
            if time.monotonic() > end:
                hint = _hint(selector)
                raise Problem(f"Nothing on {page.url} matches {selector}{hint}")
            await asyncio.sleep(_POLL)
        frame = having[0]  # The page itself comes first.
        if counts[frame] > 1:
            # Pages often have a second one for phones, which is hidden.
            visible = f"{selector} >> visible=true"
            if await frame.locator(visible).count() == 1:
                return frame, visible, ""
        if counts[frame] > 1:
            raise Problem(
                f"{counts[frame]} elements match {selector}. Append ' >> nth=0' for the "
                "first, ' >> nth=1' for the second, and so on."
            )
        note = "An iframe has a match as well, which was not used."
        return frame, selector, note if len(having) > 1 else ""


async def _watch_scrolling(page: Any) -> list[Any]:
    watched = []
    for frame in page.frames:
        with suppress(Exception):  # Frames can go away at any time.
            watched.append(await frame.evaluate_handle(_WATCH_SCROLLING))
    return watched


async def _has_scrolled(watched: list[Any]) -> bool:
    with suppress(Exception):
        return any([await each.evaluate("each => each.stop()") for each in watched])
    return True  # The page changed, so nobody can tell.


def _hint(selector: str) -> str:
    """What is probably wrong with a selector that matches nothing."""
    if "spinbutton" in selector:
        return _PART_OF_DATE
    if found := re.search(r"#(\d[\w-]*)", selector):
        return f'. An id that starts with a digit is written [id="{found[1]}"].'
    if re.search(r"""^role=.*name=(["']).*\1\]""", selector):
        return (
            ". Upper and lower case have to match, and pages can show a name in capitals "
            'that is not written so. Ignore case with [name="..." i].'
        )
    return ""


async def _title(page: Any) -> str:
    with suppress(Exception):  # Such as while a dialog is open, when pages don't reply.
        return await asyncio.wait_for(page.title(), 1)
    return ""


def _is_about_selector(error: Exception) -> bool:
    message = str(error)
    return any(word in message for word in ("parsing", "Unknown"))


def build(open_browser: Callable[[], Any], version: str = "") -> Any:
    """The server, given what opens a ``Browser`` as an asynchronous context manager."""
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    browser: Any = None

    @asynccontextmanager
    async def lifespan(_: Any) -> AsyncIterator[None]:
        nonlocal browser
        async with open_browser() as browser:
            yield

    server = MCPServer(
        "humanhands",
        instructions=_INSTRUCTIONS,
        version=version,
        lifespan=lifespan,
        log_level="WARNING",
    )

    async def tell(outcome: Awaitable[str]) -> str:
        try:
            return await outcome
        except Exception as error:
            raise ToolError(str(error) or type(error).__name__) from error

    @server.tool()
    async def move(target: str, tab: str | None = None) -> str:
        """Move the pointer to an element, such as to open a menu that reacts to it."""
        return await tell(browser.act("Moving", "Moved there.", "move", (target,), tab))

    @server.tool()
    async def click(
        target: str,
        button: Literal["left", "right", "middle"] = "left",
        count: int = 1,
        tab: str | None = None,
    ) -> str:
        """Click an element. A count of 2 double-clicks."""
        options: dict[str, Any] = {}
        if button != "left":
            options["button"] = button
        if count != 1:
            options["count"] = count
        return await tell(
            browser.act("Clicking", "Clicked.", "click", (target,), tab, **options)
        )

    @server.tool()
    async def drag(source: str, target: str, tab: str | None = None) -> str:
        """Drag one element to another."""
        return await tell(
            browser.act("Dragging", "Dragged.", "drag", (source, target), tab)
        )

    @server.tool()
    async def scroll(notches: int, tab: str | None = None) -> str:
        """Turn the wheel down, or up if negative. A notch is about 100 pixels.

        Not needed before clicking something, which scrolls there by itself.
        """
        return await tell(
            browser.act("Scrolling", "Scrolled.", "scroll", (), tab, notches)
        )

    @server.tool()
    async def browse(notches: int, tab: str | None = None) -> str:
        """Scroll down slowly like somebody who is reading, with pauses."""
        return await tell(
            browser.act("Reading", "Read on.", "browse", (), tab, notches)
        )

    @server.tool()
    async def type(
        text: str,
        typos: float = 0,
        wpm: float | None = None,
        tab: str | None = None,
    ) -> str:
        """Type a text where the focus is. Use fill for a field.

        With typos=1, mistakes are made and corrected as often as people do.
        """
        return await tell(
            browser.act(
                "Typing", "Typed.", "type", (), tab, text, **_typing(typos, wpm)
            )
        )

    @server.tool()
    async def fill(
        target: str,
        text: str,
        typos: float = 0,
        wpm: float | None = None,
        tab: str | None = None,
    ) -> str:
        """Click a field and type a text in place of what it contains.

        Write dates like 1991-03-09 and times like 18:30, however the page shows them.
        """
        options = _typing(typos, wpm)
        return await tell(
            browser.act("Typing", "Filled in.", "fill", (target,), tab, text, **options)
        )

    @server.tool()
    async def select(target: str, option: str, tab: str | None = None) -> str:
        """Choose an option of a dropdown by its label, without opening it first."""
        return await tell(
            browser.act("Choosing", "Chosen.", "select", (target,), tab, option)
        )

    @server.tool()
    async def upload(target: str, files: list[str], tab: str | None = None) -> str:
        """Click the button that opens a file chooser, and choose files by their path."""
        return await tell(
            browser.act("Uploading", "Chosen.", "upload", (target,), tab, *files)
        )

    @server.tool()
    async def press(keys: str, tab: str | None = None) -> str:
        """Press a key or shortcut, such as Enter or ControlOrMeta+a."""
        return await tell(browser.act("Pressing", "Pressed.", "press", (), tab, keys))

    @server.tool()
    async def wait() -> str:
        """Wait for an action that is still going on."""
        return await tell(browser.wait())

    @server.tool()
    async def script() -> str:
        """Everything done so far as a Python script, to repeat or record it."""
        if not browser.transcript:
            return "Nothing was done yet."
        return browser.transcript.script()

    return server


def _typing(typos: float, wpm: float | None) -> dict[str, float]:
    options = {}
    if typos:
        options["typos"] = typos
    if wpm:
        options["wpm"] = wpm
    return options


def main() -> None:
    from . import __version__

    parser = argparse.ArgumentParser(prog="humanhands-mcp", description=__doc__)
    parser.add_argument(
        "--cdp-url",
        default="http://127.0.0.1:9222",
        help="the Chrome to use, which has to be running (default: %(default)s)",
    )
    parser.add_argument("--wpm", type=float, help="how fast the person types")
    parser.add_argument("--seed", type=int, help="use the same person every time")
    parser.add_argument("--speed", type=float, default=1.0, help="2 is twice as fast")
    parser.add_argument("--show-cursor", action="store_true", help="for recordings")
    parser.add_argument("--version", action="version", version=__version__)
    options = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error(
            "the MCP server needs Python 3.11 or later, and this is "
            f"{sys.version_info[0]}.{sys.version_info[1]}. With uv: "
            "uvx --python 3.13 --from 'humanhands[mcp]' humanhands-mcp"
        )
    if options.speed <= 0:
        parser.error("--speed has to be positive")
    try:
        import mcp  # noqa: F401
        from playwright.async_api import async_playwright
    except ModuleNotFoundError as error:
        parser.error(
            f"{error.name} is missing. Install 'humanhands[mcp]', or with uv: "
            "uvx --from 'humanhands[mcp]' humanhands-mcp"
        )

    @asynccontextmanager
    async def open_browser() -> AsyncIterator[Browser]:
        async with async_playwright() as playwright:
            browser = Browser(
                playwright,
                options.cdp_url,
                wpm=options.wpm,
                seed=options.seed,
                speed=options.speed,
                show_cursor=options.show_cursor,
            )
            try:
                yield browser
            finally:
                with suppress(Exception):
                    await browser.close()

    build(open_browser, __version__).run()
