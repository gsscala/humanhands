"""What a person does with a device, step by step.

Everything is written once, as coroutines. The performer decides whether they block.
"""

from __future__ import annotations

import random
from math import ceil
from typing import Any

from .actions import NOTCH, Button, Point, Size
from .people import Person
from .performing import Performer
from .planning import Planner

_ATTEMPTS = 8  # To scroll an element into view.
_SETTLE = 0.2  # Seconds for a page to finish scrolling smoothly.


class Hands:
    def __init__(
        self, performer: Performer, person: Person, rng: random.Random
    ) -> None:
        self._performer = performer
        self._device = performer.device
        self._planner = Planner(person, rng)
        self._rng = rng

    async def move(self, target: Any, size: Size | None) -> None:
        if isinstance(target, tuple):
            if size is None:
                raise TypeError("A point needs a size: how large is what you aim for?")
        elif size is not None:
            raise TypeError("The size of an element is measured, so leave it out.")
        else:
            target, size = await self._bring_into_view(target)
        plan = self._planner.move(self._device.position(), target, size)
        await self._performer.perform(plan)

    async def click(
        self, target: Any, size: Size | None, button: Button, count: int
    ) -> None:
        if target is not None:
            await self.move(target, size)
        await self._performer.perform(self._planner.click(button, count))

    async def drag(self, source: Any, target: Any, size: Size | None) -> None:
        await self.move(source, size)
        if not isinstance(target, tuple):
            target, size = await self._measure(target)
        plan = self._planner.drag(self._device.position(), target, size)
        await self._performer.perform(plan)

    async def scroll(self, notches: int, sideways: bool = False) -> None:
        plan = self._planner.scroll(notches, sideways=sideways)
        await self._performer.perform(plan)

    async def browse(self, notches: int) -> None:
        await self._performer.perform(self._planner.browse(notches))

    async def type(self, text: str, wpm: float | None, typos: float) -> None:
        plan = self._planner.type(text, wpm=wpm, typos=typos)
        await self._performer.perform(plan)

    async def press(self, shortcut: str) -> None:
        await self._performer.perform(self._planner.press(shortcut))

    async def _bring_into_view(self, element: Any) -> tuple[Point, Size]:
        """Scroll until an element is visible, and return its center and size."""
        for _ in range(_ATTEMPTS):
            center, size = await self._measure(element)
            view = self._device.viewport()
            if view is None or 0 <= center[1] <= view[1]:
                return center, size
            # Stop with the element somewhere in the middle half of the page.
            beyond = center[1] - view[1] * self._rng.uniform(0.25, 0.75)
            notches = ceil(abs(beyond) / NOTCH)
            await self.scroll(notches if beyond > 0 else -notches)
            await self._performer.wait(_SETTLE)
        raise ValueError(f"{element!r} could not be scrolled into view.")

    async def _measure(self, element: Any) -> tuple[Point, Size]:
        """The center and size of an element."""
        box = await self._performer.locate(element)
        if box is None:
            raise ValueError(f"{element!r} is not visible.")
        center = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        return center, (max(1.0, box["width"]), max(1.0, box["height"]))
