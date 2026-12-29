"""What a person does with a device, step by step.

Everything is written once, as coroutines. The performer decides whether they block.
"""

from __future__ import annotations

import random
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
        _check_size([target], size)
        if not isinstance(target, tuple):
            ((target, size),) = await self._bring_into_view(target)
        await self._reach(target, size)

    async def click(
        self, target: Any, size: Size | None, button: Button, count: int
    ) -> None:
        if target is not None:
            await self.move(target, size)
        await self._performer.perform(self._planner.click(button, count))

    async def drag(self, source: Any, target: Any, size: Size | None) -> None:
        _check_size([source, target], size)
        start, start_size = source, size
        elements = [end for end in (source, target) if not isinstance(end, tuple)]
        if elements and isinstance(source, tuple):
            center, _ = await self._measure(target)
            if not self._in_view(center):
                raise ValueError(
                    f"{target!r} is out of sight, and scrolling to it would move what "
                    "is at the starting point. Scroll first, or drag from an element."
                )
        elif elements:
            (start, start_size), *_ = await self._bring_into_view(*elements)
        await self._reach(start, start_size)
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

    async def _reach(self, target: Point, size: Size) -> None:
        plan = self._planner.move(self._device.position(), target, size)
        await self._performer.perform(plan)

    async def _bring_into_view(self, *elements: Any) -> list[tuple[Point, Size]]:
        """Scroll until all are visible at once, and return their centers and sizes."""
        for _ in range(_ATTEMPTS):
            places = [await self._measure(element) for element in elements]
            if self._in_view(*(center for center, _ in places)):
                return places
            _, height = self._device.viewport()
            heights = [center[1] for center, _ in places]
            top, bottom = min(heights), max(heights)
            if bottom - top > height:
                break
            # Stop with them somewhere in the middle half of the page, or closer to its
            # middle if they need the room. The wheel can be off by half a notch.
            edge = max(height / 4, (bottom - top + NOTCH) / 2)
            edge = min(edge, height / 2)
            beyond = (top + bottom) / 2 - self._rng.uniform(edge, height - edge)
            await self.scroll(round(beyond / NOTCH) or (1 if beyond > 0 else -1))
            await self._performer.wait(_SETTLE)
        names = " and ".join(map(repr, elements))
        together = " together" if len(elements) > 1 else ""
        raise ValueError(f"{names} could not be scrolled into view{together}.")

    def _in_view(self, *centers: Point) -> bool:
        view = self._device.viewport()
        return view is None or all(0 <= y <= view[1] for _, y in centers)

    async def _measure(self, element: Any) -> tuple[Point, Size]:
        """The center and size of an element."""
        box = await self._performer.locate(element)
        if box is None:
            raise ValueError(f"{element!r} is not visible.")
        center = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        return center, (max(1.0, box["width"]), max(1.0, box["height"]))


def _check_size(targets: list[Any], size: Size | None) -> None:
    """Points need a size, which elements have themselves."""
    has_point = any(isinstance(target, tuple) for target in targets)
    if has_point and size is None:
        raise TypeError("A point needs a size: how large is what you aim for?")
    if not has_point and size is not None:
        raise TypeError("The size of an element is measured, so leave it out.")
