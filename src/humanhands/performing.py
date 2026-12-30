"""Carry out plans on a device, on time and without leaving anything held down."""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from . import cursor
from .actions import Action, Device, Plan
from .devices import PlaywrightDevice

POLL = 0.05  # Seconds between two looks at something that may change.
_LATE = 0.008  # Seconds behind schedule at which pointer positions are left out.
_UNDO = {"button_down": "button_up", "key_down": "key_up"}


class Performer:
    """Uses a device whose methods return awaitables."""

    def __init__(
        self, device: Device, speed: float = 1.0, *, show_cursor: bool = False
    ) -> None:
        self.device = device
        self.speed = speed
        self._cursor_is_due = show_cursor

    @property
    def page(self) -> Any:
        """The Playwright page that is used, or ``None`` for another device."""
        return self.device.page if isinstance(self.device, PlaywrightDevice) else None

    def page_for(self, action: str) -> Any:
        if self.page is None:
            raise TypeError(f"{action} needs a Playwright page.")
        return self.page

    async def wait(self, seconds: float) -> None:
        """Wait in real time, whatever the speed."""
        await asyncio.sleep(seconds)

    async def call(self, method: Callable, *arguments: Any) -> Any:
        return await method(*arguments)

    async def locate(self, element: Any) -> Any:
        return await self.call(self.device.locate, element)

    async def viewport(self) -> tuple[float, float] | None:
        size = self.device.viewport()
        return await size if inspect.isawaitable(size) else size

    async def perform(self, plan: Plan, *, brisk: bool = False) -> None:
        """Keep a plan on schedule. If it is interrupted, let go of everything.

        ``brisk`` plans, which mean something else when slow, are never slowed down.
        """
        if self._cursor_is_due:
            await cursor.show(self, self.page)
            self._cursor_is_due = False
        uses_pointer = plan and plan[0].name in ("scroll", "button_down")
        if uses_pointer and not getattr(self.device, "is_there", True):
            await self.call(self.device.move, *self.device.position())
        speed = max(1.0, self.speed) if brisk else self.speed
        held: list[Action] = []
        start = time.perf_counter()
        try:
            for action, following in zip(plan, [*plan[1:], None]):
                delay = action.time / speed - (time.perf_counter() - start)
                passing = following and action.name == following.name == "move"
                if passing and delay < -_LATE:
                    continue  # Catch up instead of stretching the movement.
                await self.wait(max(0.0, delay))
                if action.name in _UNDO:
                    held.append(action)
                await self._do(action)
                # Only now is it released, so that a failed release is tried again.
                held = [other for other in held if not _releases(action, other)]
        finally:
            for action in reversed(held):
                with suppress(Exception):  # One failure must not strand the others.
                    await self._do(action._replace(name=_UNDO[action.name]))

    async def _do(self, action: Action) -> None:
        await self.call(getattr(self.device, action.name), *action.arguments)


class BlockingPerformer(Performer):
    """Uses a device whose methods return when they are done.

    Its coroutines never suspend, so ``finish`` can run them without an event loop.
    """

    async def wait(self, seconds: float) -> None:
        time.sleep(seconds)  # noqa: ASYNC251 (it is meant to block)

    async def call(self, method: Callable, *arguments: Any) -> Any:
        return method(*arguments)


def finish(coroutine: Any) -> None:
    """Run a coroutine that uses a ``BlockingPerformer`` to its end."""
    try:
        coroutine.send(None)
    except StopIteration:
        return
    coroutine.close()
    raise RuntimeError("A blocking operation was suspended.")


def _releases(action: Action, held: Action) -> bool:
    return (action.name, action.arguments) == (_UNDO[held.name], held.arguments)
