"""The people that programs talk to, one blocking and one for asyncio."""

from __future__ import annotations

import math
import random
from os import PathLike
from typing import Any

from .actions import Button, Device, Size
from .devices import PlaywrightDevice, wrap
from .dropdowns import select
from .fields import fill
from .hands import Hands
from .people import Person
from .performing import BlockingPerformer, Performer, finish
from .uploads import upload


class _Base:
    _performer: type[Performer]

    def __init__(
        self,
        device: Device,
        person: Person | None = None,
        *,
        rng: random.Random | None = None,
        speed: float = 1.0,
        show_cursor: bool = False,
    ) -> None:
        rng = rng or random.Random()
        device = wrap(device, rng)
        if show_cursor and not isinstance(device, PlaywrightDevice):
            raise TypeError("The cursor can only be drawn in a Playwright page.")
        self.person = person or Person.sample(rng=rng)
        performer = self._performer(device, show_cursor=show_cursor)
        self._hands = Hands(performer, self.person, rng)
        self.speed = speed

    @property
    def speed(self) -> float:
        """How many times faster than the person everything happens. Can be changed."""
        return self._hands.performer.speed

    @speed.setter
    def speed(self, speed: float) -> None:
        if not 0 < speed < math.inf:
            raise ValueError(f"The speed has to be positive, not {speed!r}.")
        self._hands.performer.speed = speed


class Human(_Base):
    """A person using a mouse and a keyboard.

    Args:
        device: A Playwright ``Page``, ``humanhands.Desktop()``, or any ``Device``.
        person: Whose hands these are. By default somebody is picked at random.
        rng: Source of randomness. Pass a seeded one for repeatable results.
        speed: How many times faster to do everything. Above 1, it is no longer how
            people move and type, so use it for demos.
        show_cursor: Draw the pointer in the page, for recordings and for watching.
    """

    _performer = BlockingPerformer

    def move(self, target: Any, size: Size | None = None) -> None:
        """Move to an element, or to a point given how large the thing there is."""
        finish(self._hands.move(target, size))

    def click(
        self,
        target: Any = None,
        size: Size | None = None,
        *,
        button: Button = "left",
        count: int = 1,
    ) -> None:
        """Click something, or whatever is under the pointer. ``count=2`` double-clicks."""
        finish(self._hands.click(target, size, button, count))

    def drag(self, source: Any, target: Any, size: Size | None = None) -> None:
        """Drag from one element or point to another. ``size`` is that of the points."""
        finish(self._hands.drag(source, target, size))

    def scroll(self, notches: int, *, sideways: bool = False) -> None:
        """Turn the wheel down, or up if negative. A notch is about 100 pixels."""
        finish(self._hands.scroll(notches, sideways))

    def browse(self, notches: int) -> None:
        """Read on for this many notches, with pauses and sometimes going back."""
        finish(self._hands.browse(notches))

    def type(self, text: str, *, wpm: float | None = None, typos: float = 0.0) -> None:
        """Type with this person's rhythm. ``typos=1`` errs as often as they do."""
        finish(self._hands.type(text, wpm, typos))

    def fill(
        self,
        target: Any,
        text: str,
        *,
        size: Size | None = None,
        wpm: float | None = None,
        typos: float = 0.0,
    ) -> None:
        """Click a field and type a text in place of what it contains.

        Dates and times are written like 1991-03-09 and 18:30.
        """
        finish(fill(self._hands, target, text, size, wpm, typos))

    def select(self, target: Any, option: str) -> None:
        """Choose an option of a dropdown by its label. Needs a Playwright page."""
        finish(select(self._hands, target, option))

    def upload(self, target: Any, *files: str | PathLike[str]) -> None:
        """Click what opens a file chooser, and choose these files. Needs a page."""
        finish(upload(self._hands, target, files))

    def press(self, shortcut: str) -> None:
        """Press a key or a shortcut such as ``"ctrl+c"``."""
        finish(self._hands.press(shortcut))


class AsyncHuman(_Base):
    """``Human`` for asyncio, such as for a page of Playwright's async API."""

    _performer = Performer

    async def move(self, target: Any, size: Size | None = None) -> None:
        """Move to an element, or to a point given how large the thing there is."""
        await self._hands.move(target, size)

    async def click(
        self,
        target: Any = None,
        size: Size | None = None,
        *,
        button: Button = "left",
        count: int = 1,
    ) -> None:
        """Click something, or whatever is under the pointer. ``count=2`` double-clicks."""
        await self._hands.click(target, size, button, count)

    async def drag(self, source: Any, target: Any, size: Size | None = None) -> None:
        """Drag from one element or point to another. ``size`` is that of the points."""
        await self._hands.drag(source, target, size)

    async def scroll(self, notches: int, *, sideways: bool = False) -> None:
        """Turn the wheel down, or up if negative. A notch is about 100 pixels."""
        await self._hands.scroll(notches, sideways)

    async def browse(self, notches: int) -> None:
        """Read on for this many notches, with pauses and sometimes going back."""
        await self._hands.browse(notches)

    async def type(
        self, text: str, *, wpm: float | None = None, typos: float = 0.0
    ) -> None:
        """Type with this person's rhythm. ``typos=1`` errs as often as they do."""
        await self._hands.type(text, wpm, typos)

    async def fill(
        self,
        target: Any,
        text: str,
        *,
        size: Size | None = None,
        wpm: float | None = None,
        typos: float = 0.0,
    ) -> None:
        """Click a field and type a text in place of what it contains.

        Dates and times are written like 1991-03-09 and 18:30.
        """
        await fill(self._hands, target, text, size, wpm, typos)

    async def select(self, target: Any, option: str) -> None:
        """Choose an option of a dropdown by its label. Needs a Playwright page."""
        await select(self._hands, target, option)

    async def upload(self, target: Any, *files: str | PathLike[str]) -> None:
        """Click what opens a file chooser, and choose these files. Needs a page."""
        await upload(self._hands, target, files)

    async def press(self, shortcut: str) -> None:
        """Press a key or a shortcut such as ``"ctrl+c"``."""
        await self._hands.press(shortcut)
