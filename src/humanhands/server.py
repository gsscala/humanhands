"""An MCP server, so that AI agents can use a browser with human hands.

It only acts. Agents look at the page and change its address with another tool, connected
to the same browser.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any, Literal

from .browser import Browser, Order

# Playwright waits for a page that is about to change, without end if nothing comes of it,
# and sometimes takes a new iframe for that. So we wait ourselves.
_NO_WAITING = "PLAYWRIGHT_SKIP_NAVIGATION_CHECK"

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

    async def act(
        action: str,
        *targets: str,
        given: tuple = (),
        tab: str | None = None,
        **options: Any,
    ) -> str:
        return await tell(browser.act(Order(action, targets, given, options, tab)))

    @server.tool()
    async def move(target: str, tab: str | None = None) -> str:
        """Move the pointer to an element, such as to open a menu that reacts to it."""
        return await act("move", target, tab=tab)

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
        return await act("click", target, tab=tab, **options)

    @server.tool()
    async def drag(source: str, target: str, tab: str | None = None) -> str:
        """Drag one element to another."""
        return await act("drag", source, target, tab=tab)

    @server.tool()
    async def scroll(notches: int, tab: str | None = None) -> str:
        """Turn the wheel down, or up if negative. A notch is about 100 pixels.

        Not needed before clicking something, which scrolls there by itself.
        """
        return await act("scroll", given=(notches,), tab=tab)

    @server.tool()
    async def browse(notches: int, tab: str | None = None) -> str:
        """Scroll down slowly like somebody who is reading, with pauses."""
        return await act("browse", given=(notches,), tab=tab)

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
        return await act("type", given=(text,), tab=tab, **_typing(typos, wpm))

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
        return await act("fill", target, given=(text,), tab=tab, **options)

    @server.tool()
    async def select(target: str, option: str, tab: str | None = None) -> str:
        """Choose an option of a dropdown by its label, without opening it first."""
        return await act("select", target, given=(option,), tab=tab)

    @server.tool()
    async def upload(target: str, files: list[str], tab: str | None = None) -> str:
        """Click the button that opens a file chooser, and choose files by their path."""
        return await act("upload", target, given=tuple(files), tab=tab)

    @server.tool()
    async def press(keys: str, tab: str | None = None) -> str:
        """Press a key or shortcut, such as Enter or ControlOrMeta+a."""
        return await act("press", given=(keys,), tab=tab)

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

    os.environ.setdefault(_NO_WAITING, "1")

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
