"""Hands that carry out plans on a device."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Generator, Iterator
from contextlib import suppress
from math import ceil
from typing import Any

from .actions import Action, Button, Device, Plan, Point
from .devices import wrap
from .people import Person
from .planning import Planner

_NOTCH = 100  # Pixels that a page scrolls per notch of the wheel.
_ATTEMPTS = 8  # To scroll an element into view.
_SETTLE = 0.2  # Seconds for a page to finish scrolling smoothly.
_LATE = 0.008  # Seconds behind schedule at which pointer positions are left out.

_UNDO = {"button_down": "button_up", "key_down": "key_up"}

# Steps of an operation: it yields plans to carry out, seconds to wait, and elements to
# locate, and gets the place of the element back. This way ``Human`` and ``AsyncHuman`` share all their logic.
Steps = Generator[Any, Any, None]


class _Hands:
    def __init__(
        self,
        device: Device,
        person: Person | None = None,
        *,
        rng: random.Random | None = None,
    ) -> None:
        self.person = person or Person.sample(rng=rng)
        self._device = wrap(device)
        self._rng = rng or random.Random()
        self._plan = Planner(self.person, self._rng)

    def _moving(self, target: Any, size: float | tuple[float, float] | None) -> Steps:
        if isinstance(target, tuple):
            if size is None:
                raise TypeError("A point needs a size: how large is what you aim for?")
        elif size is not None:
            raise TypeError("The size of an element is measured, so leave it out.")
        else:
            target, size = yield from self._sighting(target)
        yield self._plan.move(self._device.position(), target, size)

    def _sighting(self, element: Any) -> Generator[Any, Any, tuple[Point, tuple]]:
        """Scroll until an element is visible, and return its center and size."""
        for _ in range(_ATTEMPTS):
            box = yield element
            center, size = _center_and_size(element, box)
            view = self._device.viewport()
            if view is None or 0 <= center[1] <= view[1]:
                return center, size
            # Stop with the element somewhere in the middle half of the page.
            beyond = center[1] - view[1] * self._rng.uniform(0.25, 0.75)
            notches = ceil(abs(beyond) / _NOTCH)
            plan = self._plan.scroll(notches if beyond > 0 else -notches)
            yield plan
            yield _SETTLE
        raise ValueError(f"{element!r} could not be scrolled into view.")

    def _clicking(self, target: Any, size: Any, button: Button, count: int) -> Steps:
        if target is not None:
            yield from self._moving(target, size)
        yield self._plan.click(button, count)

    def _dragging(self, source: Any, target: Any, size: Any) -> Steps:
        yield from self._moving(source, size)
        if not isinstance(target, tuple):
            target, size = _center_and_size(target, (yield target))
        yield self._plan.drag(self._device.position(), target, size)

    def _writing(self, text: str, wpm: float | None, typos: float) -> Steps:
        yield self._plan.type(text, wpm=wpm, typos=typos)


def _center_and_size(element: Any, box: Any) -> tuple[Point, tuple[float, float]]:
    if box is None:
        raise ValueError(f"{element!r} is not visible.")
    center = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    return center, (max(1.0, box["width"]), max(1.0, box["height"]))


class _Performance:
    """Keeps a plan on schedule, and remembers what is held down."""

    def __init__(self, plan: Plan) -> None:
        self._plan = plan
        self._held: list[Action] = []

    def __iter__(self) -> Iterator[tuple[float, Action]]:
        """Yield how long to wait before each action."""
        start = time.perf_counter()
        for action, following in zip(self._plan, [*self._plan[1:], None]):
            delay = action.time - (time.perf_counter() - start)
            passing = following is not None and action.name == following.name == "move"
            if passing and delay < -_LATE:
                continue  # Catch up instead of stretching the movement.
            if action.name in _UNDO:
                self._held.append(action)
            yield max(0.0, delay), action
            # Only now has it been carried out, so a failed release is tried again.
            self._held = [
                held
                for held in self._held
                if (_UNDO[held.name], held.arguments) != (action.name, action.arguments)
            ]

    def releases(self) -> list[Action]:
        """What to let go of if the plan was interrupted."""
        return [a._replace(name=_UNDO[a.name]) for a in reversed(self._held)]


class Human(_Hands):
    """A person using a mouse and a keyboard.

    Args:
        device: A Playwright ``Page``, ``humanhands.Desktop()``, or any ``Device``.
        person: Whose hands these are. By default somebody is picked at random.
        rng: Source of randomness. Pass a seeded one for repeatable results.
    """

    def move(self, target: Any, size: float | tuple[float, float] | None = None):
        """Move to an element, or to a point given how large the thing there is."""
        self._run(self._moving(target, size))

    def click(
        self,
        target: Any = None,
        size: float | tuple[float, float] | None = None,
        *,
        button: Button = "left",
        count: int = 1,
    ) -> None:
        """Click something, or whatever is under the pointer. ``count=2`` double-clicks."""
        self._run(self._clicking(target, size, button, count))

    def drag(
        self,
        source: Any,
        target: Any,
        size: float | tuple[float, float] | None = None,
    ) -> None:
        """Drag from one element or point to another."""
        self._run(self._dragging(source, target, size))

    def scroll(self, notches: int, *, sideways: bool = False) -> None:
        """Turn the wheel down, or up if negative. A notch is about 100 pixels."""
        self._run(iter([self._plan.scroll(notches, sideways=sideways)]))

    def browse(self, notches: int) -> None:
        """Read on for this many notches, with pauses and sometimes going back."""
        self._run(iter([self._plan.browse(notches)]))

    def type(self, text: str, *, wpm: float | None = None, typos: float = 0.0) -> None:
        """Type with this person's rhythm. ``typos=1`` errs as often as they do."""
        self._run(self._writing(text, wpm, typos))

    def press(self, shortcut: str) -> None:
        """Press a key or a shortcut such as ``"ctrl+c"``."""
        self._run(iter([self._plan.press(shortcut)]))

    def _run(self, steps) -> None:
        reply = None
        while True:
            try:
                step = steps.send(reply) if reply is not None else next(steps)
            except StopIteration:
                return
            reply = None
            if isinstance(step, list):
                self._perform(step)
            elif isinstance(step, float):
                time.sleep(step)
            else:
                reply = self._device.locate(step)

    def _perform(self, plan: Plan) -> None:
        performance = _Performance(plan)
        try:
            for delay, action in performance:
                time.sleep(delay)
                getattr(self._device, action.name)(*action.arguments)
        finally:
            for action in performance.releases():
                with suppress(Exception):  # One failure must not strand the others.
                    getattr(self._device, action.name)(*action.arguments)


class AsyncHuman(_Hands):
    """``Human`` for asyncio, such as for a page of Playwright's async API."""

    async def move(
        self, target: Any, size: float | tuple[float, float] | None = None
    ) -> None:
        """Move to an element, or to a point given how large the thing there is."""
        await self._run(self._moving(target, size))

    async def click(
        self,
        target: Any = None,
        size: float | tuple[float, float] | None = None,
        *,
        button: Button = "left",
        count: int = 1,
    ) -> None:
        """Click something, or whatever is under the pointer. ``count=2`` double-clicks."""
        await self._run(self._clicking(target, size, button, count))

    async def drag(
        self,
        source: Any,
        target: Any,
        size: float | tuple[float, float] | None = None,
    ) -> None:
        """Drag from one element or point to another."""
        await self._run(self._dragging(source, target, size))

    async def scroll(self, notches: int, *, sideways: bool = False) -> None:
        """Turn the wheel down, or up if negative. A notch is about 100 pixels."""
        await self._run(iter([self._plan.scroll(notches, sideways=sideways)]))

    async def browse(self, notches: int) -> None:
        """Read on for this many notches, with pauses and sometimes going back."""
        await self._run(iter([self._plan.browse(notches)]))

    async def type(
        self, text: str, *, wpm: float | None = None, typos: float = 0.0
    ) -> None:
        """Type with this person's rhythm. ``typos=1`` errs as often as they do."""
        await self._run(self._writing(text, wpm, typos))

    async def press(self, shortcut: str) -> None:
        """Press a key or a shortcut such as ``"ctrl+c"``."""
        await self._run(iter([self._plan.press(shortcut)]))

    async def _run(self, steps) -> None:
        reply = None
        while True:
            try:
                step = steps.send(reply) if reply is not None else next(steps)
            except StopIteration:
                return
            reply = None
            if isinstance(step, list):
                await self._perform(step)
            elif isinstance(step, float):
                await asyncio.sleep(step)
            else:
                reply = await self._device.locate(step)

    async def _perform(self, plan: Plan) -> None:
        performance = _Performance(plan)
        try:
            for delay, action in performance:
                await asyncio.sleep(delay)
                await getattr(self._device, action.name)(*action.arguments)
        finally:
            for action in performance.releases():
                with suppress(Exception):  # One failure must not strand the others.
                    await getattr(self._device, action.name)(*action.arguments)
