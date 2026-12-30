"""One person who uses the tabs of a browser, and tells an agent what came of it."""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from typing import Any

from . import watching
from .errors import Problem, is_about_leaving
from .finding import Found, find
from .human import AsyncHuman
from .people import Person
from .tabs import Tab, Tabs
from .transcript import Transcript
from .watching import Watch, read_back

_REPLY_WITHIN = 40.0  # Seconds. Many clients give up on a tool after a minute.
_REACT = 0.3  # For the page to start doing something about a click.

_UNSURE = """\
Nothing was typed, because the last action failed and the text could end up in the wrong
place. Use fill, or click where it belongs first. If the focus is right, repeat this."""

_NOTHING_ARRIVED = """\
Nothing was done, because the page did not notice the mouse or keyboard. Chrome itself
probably asks something, such as whether to open another app after a click on a phone
number or a link to an app. Ask the user to answer that, or open the address in a new tab
with your other browser tool. Reloading the page does not help."""

_NOTHING_SCROLLED = """\
The wheel turned, but nothing scrolled. Either this is the end, or the pointer is over
something that does not scroll: move to what should."""

_SAYINGS = {  # What to call each action while it goes on, and once it is done.
    "move": ("Moving", "Moved there."),
    "click": ("Clicking", "Clicked."),
    "drag": ("Dragging", "Dragged."),
    "scroll": ("Scrolling", "Scrolled."),
    "browse": ("Reading", "Read on."),
    "type": ("Typing", "Typed."),
    "fill": ("Typing", "Filled in."),
    "select": ("Choosing", "Chosen."),
    "upload": ("Uploading", "Chosen."),
    "press": ("Pressing", "Pressed."),
}
_BLIND = ("type", "press")  # Actions that end up wherever the focus is.
_WHEEL = ("scroll", "browse")
_NOTICEABLE = ("move", "click", "drag", "fill", "type", "press")


@dataclass(frozen=True)
class Order:
    """What an agent wants: a method of ``AsyncHuman``, and what to pass to it."""

    action: str
    targets: tuple[str, ...] = ()  # Selectors, which come before other arguments.
    arguments: tuple = ()
    options: dict[str, Any] = field(default_factory=dict)
    tab: str | None = None

    @property
    def doing(self) -> str:
        return _SAYINGS[self.action][0]

    @property
    def done(self) -> str:
        return _SAYINGS[self.action][1]

    @property
    def turns_wheel(self) -> bool:
        return self.action in _WHEEL and any(self.arguments)

    @property
    def is_noticeable(self) -> bool:
        """Whether a page has to notice the mouse or keyboard."""
        return self.action in _NOTICEABLE and self.arguments != ("",)


class Browser:
    """Does one thing after another, and replies in time even if it takes longer."""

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
        self._person = Person.sample(wpm=wpm, rng=random.Random(seed))
        self._options: dict[str, Any] = {}
        if speed != 1:
            self._options["speed"] = speed
        if show_cursor:
            self._options["show_cursor"] = True
        options = "".join(f", {name}={value}" for name, value in self._options.items())
        self.transcript = Transcript(url, wpm, seed, options)
        self._tabs = Tabs(playwright, url, self._somebody)
        self._turn = asyncio.Lock()
        self._order = Order("move")  # The last one, which the task carries out.
        self._task: asyncio.Task | None = None
        self._unsure = False  # Something failed, so the focus may be elsewhere.

    def _somebody(self, page: Any) -> AsyncHuman:
        return AsyncHuman(page, self._person, **self._options)

    async def act(self, order: Order) -> str:
        """Carry out an order, and tell what came of it."""
        async with self._turn:
            if self._task:
                news = await self._resume()
                if self._task:
                    self._unsure = True
                    raise Problem(f"{news} Nothing else was done.")
            if self._unsure and order.action in _BLIND:
                self._unsure = False  # It may insist.
                raise Problem(_UNSURE)
            if order.targets:
                self._unsure = False
            self._order = order
            self._task = asyncio.ensure_future(self._perform(order))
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
        for tab in self._tabs.with_dialogs():
            await tab.check_dialog(forget=False)
        return await self._outcome()

    async def _outcome(self) -> str:
        """Wait for the current action, but not for so long that the agent gives up."""
        task = self._task
        self._tabs.dialog_came.clear()
        dialog = asyncio.ensure_future(self._tabs.dialog_came.wait())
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
                self._unsure = self._unsure or bool(self._order.targets)
                raise
        if self._tabs.dialog_came.is_set():
            asked = " ".join(str(tab.dialog) for tab in self._tabs.with_dialogs())
            return (
                f"{self._order.doing} opened a dialog: {asked} "
                "Answer it with your other browser tool, then go on."
            )
        return (
            f"{self._order.doing} is still going on. Call wait to hear when it is done."
        )

    async def _perform(self, order: Order) -> str:
        tab = await self._tabs.find(order.tab)
        page = tab.page
        await tab.check_dialog()
        await tab.wait_for_change()
        if len(self._tabs.pages()) > 1:
            # Behind another tab, some input is lost. Asking the page whether it is hidden
            # is no use, because Playwright makes every tab say that it is not.
            await page.bring_to_front()
        found = [await find(page, target) for target in order.targets]
        written = self._write(tab, order, found)
        address = page.url
        known = set(self._tabs.pages())
        wheel = (
            await Watch.start(page, watching.SCROLLING) if order.turns_wheel else None
        )
        noticed = (
            await Watch.start(page, watching.INPUT) if order.is_noticeable else None
        )
        cause = self._tabs.cause
        with cause.acting():
            await self._do(tab, order, found, noticed)
            if tab.dialog is not None:
                self.transcript.expect_dialog(page)
                tab.dialog = None
            cause.action = self.transcript.add(page, order.action, written)
            for new in set(self._tabs.pages()) - known:
                self._tabs.of(new).opener = cause.action
            await asyncio.sleep(_REACT)
            done = order.done
            if order.action == "fill":
                done += await read_back(found[0].element, order.arguments[0])
            if wheel and await wheel.saw_nothing():
                done = _NOTHING_SCROLLED
        news = [done, *(each.note for each in found if each.note)]
        if page.is_closed():
            news.append("The tab closed.")
        elif page.url != address:
            news.append(f"The page is now {page.url}")
        # One that comes too late for this reply is in the next one.
        news += [f"A new tab opened: {url}" for url in self._tabs.tell_new()]
        return " ".join(news)

    def _write(self, tab: Tab, order: Order, found: list[Found]) -> list[str]:
        """Bring the transcript to this tab, and return the arguments as written there."""
        page = tab.page
        is_new = self.transcript.open(page, page.url, tab.opener)
        if tab.was_moved and not is_new:
            self.transcript.go(page, page.url)
        tab.was_moved = False
        return [
            *(
                self.transcript.element(page, each.frame, each.selector)
                for each in found
            ),
            *map(repr, order.arguments),
            *(f"{name}={value!r}" for name, value in order.options.items()),
        ]

    async def _do(
        self, tab: Tab, order: Order, found: list[Found], noticed: Watch | None
    ) -> None:
        """Let the person act, and make sure that the page noticed."""
        method = getattr(tab.human, order.action)
        elements = [each.element for each in found]
        try:
            await method(*elements, *order.arguments, **order.options)
        except Exception as error:
            lost = "did not lead to a field" in str(error)
            if lost and noticed and await noticed.saw_nothing():
                raise Problem(_NOTHING_ARRIVED) from error
            if not is_about_leaving(error):
                raise
            raise Problem(
                f"The page changed before this was done, and is now {tab.page.url}. "
                "Look at it before you go on."
            ) from error
        if noticed and tab.dialog is None and await noticed.saw_nothing():
            raise Problem(_NOTHING_ARRIVED)
