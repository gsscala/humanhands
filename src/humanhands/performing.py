"""Carry out plans on a device, on time and without leaving anything held down."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from .actions import Action, Device, Plan

_LATE = 0.008  # Seconds behind schedule at which pointer positions are left out.
_UNDO = {"button_down": "button_up", "key_down": "key_up"}


class Performer:
    """Uses a device whose methods return awaitables."""

    def __init__(self, device: Device) -> None:
        self.device = device

    async def wait(self, seconds: float) -> None:
        await asyncio.sleep(seconds)

    async def _call(self, method: Callable, *arguments: Any) -> Any:
        return await method(*arguments)

    async def locate(self, element: Any) -> Any:
        return await self._call(self.device.locate, element)

    async def perform(self, plan: Plan) -> None:
        """Keep a plan on schedule. If it is interrupted, let go of everything."""
        held: list[Action] = []
        start = time.perf_counter()
        try:
            for action, following in zip(plan, [*plan[1:], None]):
                delay = action.time - (time.perf_counter() - start)
                passing = following and action.name == following.name == "move"
                if passing and delay < -_LATE:
                    continue  # Catch up instead of stretching the movement.
                if action.name in _UNDO:
                    held.append(action)
                await self.wait(max(0.0, delay))
                await self._do(action)
                # Only now is it released, so that a failed release is tried again.
                held = [other for other in held if not _releases(action, other)]
        finally:
            for action in reversed(held):
                with suppress(Exception):  # One failure must not strand the others.
                    await self._do(action._replace(name=_UNDO[action.name]))

    async def _do(self, action: Action) -> None:
        await self._call(getattr(self.device, action.name), *action.arguments)


class BlockingPerformer(Performer):
    """Uses a device whose methods return when they are done.

    Its coroutines never suspend, so ``finish`` can run them without an event loop.
    """

    async def wait(self, seconds: float) -> None:
        time.sleep(seconds)  # noqa: ASYNC251 (it is meant to block)

    async def _call(self, method: Callable, *arguments: Any) -> Any:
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
