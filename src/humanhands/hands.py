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
_EDGE = 1.0  # Pixels. Browsers round positions, so the last one is uncertain.
_BEFORE_TYPING = (0.1, 0.35)  # Seconds from having selected the old text.

# Whether the field that was clicked is empty. If in doubt, it is not.
_IS_EMPTY = """e => {
  const field = e.getRootNode().activeElement;
  if (!field) return false;
  if (field.isContentEditable) return field.textContent === "";
  return field.value === "" && !field.validity?.badInput;
}"""


class Hands:
    def __init__(
        self, performer: Performer, person: Person, rng: random.Random
    ) -> None:
        self.performer = performer
        self._device = performer.device
        self.planner = Planner(person, rng)
        self.rng = rng

    async def move(self, target: Any, size: Size | None = None) -> None:
        _check_size([target], size)
        if not isinstance(target, tuple):
            ((target, size),) = await self.bring_into_view(target)
        await self._reach(target, size)

    async def click(
        self,
        target: Any,
        size: Size | None = None,
        button: Button = "left",
        count: int = 1,
    ) -> None:
        if target is not None:
            await self.move(target, size)
        await self.performer.perform(self.planner.click(button, count), brisk=count > 1)

    async def drag(self, source: Any, target: Any, size: Size | None) -> None:
        _check_size([source, target], size)
        start, start_size = source, size
        elements = [end for end in (source, target) if not isinstance(end, tuple)]
        if elements and isinstance(source, tuple):
            center, _ = await self.measure(target)
            if not await self._in_view(center):
                raise ValueError(
                    f"{target!r} is out of sight, and scrolling to it would move what "
                    "is at the starting point. Scroll first, or drag from an element."
                )
        elif elements:
            (start, start_size), *_ = await self.bring_into_view(*elements)
        await self._reach(start, start_size)
        if not isinstance(target, tuple):
            target, size = await self._visible(*await self.measure(target))
        plan = self.planner.drag(self._device.position(), target, size)
        await self.performer.perform(plan)

    async def scroll(self, notches: int, sideways: bool = False) -> None:
        plan = self.planner.scroll(notches, sideways=sideways)
        await self.performer.perform(plan)

    async def browse(self, notches: int) -> None:
        await self.performer.perform(self.planner.browse(notches))

    async def type(self, text: str, wpm: float | None, typos: float) -> None:
        plan = self.planner.type(text, wpm=wpm, typos=typos)
        await self.performer.perform(plan)

    async def fill(
        self,
        target: Any,
        text: str,
        size: Size | None,
        wpm: float | None,
        typos: float,
    ) -> None:
        await self.click(target, size)
        evaluate = getattr(target, "evaluate", None)  # Only elements of a page have it.
        if evaluate is None or not await self.performer.call(evaluate, _IS_EMPTY):
            await self.press("ControlOrMeta+a")
            await self.pause(*_BEFORE_TYPING)
            if not text:
                await self.press("Backspace")
        if text:
            await self.type(text, wpm, typos)

    async def press(self, shortcut: str) -> None:
        await self.performer.perform(self.planner.press(shortcut))

    async def pause(self, shortest: float, longest: float) -> None:
        """Take a moment, as people do before what comes next."""
        await self.performer.wait(
            self.rng.uniform(shortest, longest) / self.performer.speed
        )

    async def find_in_list(self, typed: str, steps: int) -> None:
        """Go to an option of an open list by typing, then with the arrow keys."""
        await self.performer.perform(self.planner.find(typed, steps), brisk=True)

    async def scroll_over(self, element: Any, distance: float) -> None:
        """Turn the wheel for this many pixels with the pointer over an element."""
        (x, y), (width, height) = await self.measure(element)
        at_x, at_y = self._device.position()
        if abs(at_x - x) >= width / 2 or abs(at_y - y) >= height / 2:
            await self.move(element)
        await self.scroll(_notches(distance))
        await self.performer.wait(_SETTLE)

    async def _reach(self, target: Point, size: Size) -> None:
        plan = self.planner.move(self._device.position(), target, size)
        await self.performer.perform(plan)

    async def bring_into_view(self, *elements: Any) -> list[tuple[Point, Size]]:
        """Scroll until all are visible at once. Return where their visible parts are."""
        for _ in range(_ATTEMPTS):
            places = [await self.measure(element) for element in elements]
            if await self._in_view(*(center for center, _ in places)):
                return [await self._visible(*place) for place in places]
            _, height = await self.performer.viewport()
            heights = [center[1] for center, _ in places]
            top, bottom = min(heights), max(heights)
            if bottom - top > height:
                break
            # Stop with them somewhere in the middle half of the page, or closer to its
            # middle if they need the room. The wheel can be off by half a notch.
            edge = max(height / 4, (bottom - top + NOTCH) / 2)
            edge = min(edge, height / 2)
            beyond = (top + bottom) / 2 - self.rng.uniform(edge, height - edge)
            await self.scroll(_notches(beyond))
            await self.performer.wait(_SETTLE)
        names = " and ".join(map(repr, elements))
        together = " together" if len(elements) > 1 else ""
        raise ValueError(f"{names} could not be scrolled into view{together}.")

    async def _in_view(self, *centers: Point) -> bool:
        view = await self.performer.viewport()
        return view is None or all(0 <= y <= view[1] for _, y in centers)

    async def _visible(self, center: Point, size: Size) -> tuple[Point, Size]:
        """Where to aim for something in the page."""
        view = await self.performer.viewport()
        if view is not None:
            center, size = visible_part(center, size, 0, view[1])
        return center, without_edge(size)

    async def measure(self, element: Any) -> tuple[Point, Size]:
        """The center and size of an element."""
        box = await self.performer.locate(element)
        if box is None:
            raise ValueError(f"{element!r} is not visible.")
        center = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        return center, (max(1.0, box["width"]), max(1.0, box["height"]))


def visible_part(
    center: Point, size: tuple[float, float], top: float, bottom: float
) -> tuple[Point, tuple[float, float]]:
    """What is left of something between two heights. Its center has to be there."""
    (x, y), (width, height) = center, size
    above, below = max(top, y - height / 2), min(bottom, y + height / 2)
    if above == y - height / 2 and below == y + height / 2:
        return center, size
    return (x, (above + below) / 2), (width, max(1.0, below - above))


def without_edge(size: tuple[float, float]) -> Size:
    """Leave out the outermost pixels, which can belong to what is next to it."""
    width, height = size
    return max(width / 2, width - 2 * _EDGE), max(height / 2, height - 2 * _EDGE)


def _notches(pixels: float) -> int:
    """At least one, in the right direction."""
    return round(pixels / NOTCH) or (1 if pixels > 0 else -1)


def _check_size(targets: list[Any], size: Size | None) -> None:
    """Points need a size, which elements have themselves."""
    has_point = any(isinstance(target, tuple) for target in targets)
    if has_point and size is None:
        raise TypeError("A point needs a size: how large is what you aim for?")
    if not has_point and size is not None:
        raise TypeError("The size of an element is measured, so leave it out.")
