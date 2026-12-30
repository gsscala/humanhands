"""Hands that see what they aim at.

Everything is written once, as coroutines. The performer decides whether they block.
"""

from __future__ import annotations

import math
import random
from typing import Any

from .actions import Button, Size, is_point
from .devices import is_locator
from .motions import Motions
from .people import Person
from .performing import POLL, Performer
from .scrolling import IntoView
from .sight import STILL, Look, Sight, aim, is_well_inside

_TRIES = 5  # To reach something that moves.
_STOPS_WITHIN = 1.0  # Seconds. What moves by itself.
_CORNER = (24.0, 8.0)  # How large the place is where the way to a menu entry turns.


class Hands(Motions):
    """Adds elements to the motions, wherever they are and whatever they do."""

    def __init__(
        self, performer: Performer, person: Person, rng: random.Random
    ) -> None:
        super().__init__(performer, person, rng)
        self._sight = Sight(performer)
        self._hovered: list[Any] = []  # What we moved to since the last click.

    async def look(self, element: Any) -> Look:
        return await self._sight.look(element)

    async def bring_into_view(
        self, *elements: Any, enabled: bool = False
    ) -> list[Look]:
        """Scroll until all are visible at once, and wait until they can be used."""
        return await IntoView(self, self._sight, elements, enabled=enabled).bring()

    async def move(self, target: Any, size: Size | None = None) -> None:
        _check_size([target], size)
        if is_point(target):
            await self.reach(target, size)
        else:
            await self._approach(target)
            self._hovered.append(target)

    async def click(
        self,
        target: Any,
        size: Size | None = None,
        button: Button = "left",
        count: int = 1,
    ) -> None:
        if target is not None:
            _check_size([target], size)
        if is_point(target):
            await self.reach(target, size)
            target = None
        await self._press_on(target, button, count)

    async def click_field(self, target: Any) -> Any:
        """Click an element, and return which one it was at that time."""
        return await self._press_on(target)

    async def drag(self, source: Any, target: Any, size: Size | None) -> None:
        _check_size([source, target], size)
        if is_point(source):
            if not is_point(target):
                look = await self._sight.look(target)
                if look.state not in ("clear", "covered") or not look.place:
                    raise ValueError(
                        f"{target!r} is out of sight, and scrolling to it would move "
                        "what is at the starting point. Scroll first, or drag from an "
                        "element."
                    )
            await self.reach(source, size)
        elif is_point(target):
            await self._approach(source)
        else:
            await self._approach(source, target)
        if not is_point(target):
            look = await self._sight.look(target)
            if not look.place:
                raise ValueError(f"{target!r} moved out of sight.")
            target, size = aim(look)
        plan = self.planner.drag(self.position, target, size)
        await self.performer.perform(plan)

    async def _press_on(
        self, target: Any, button: Button = "left", count: int = 1
    ) -> Any:
        """Click where the pointer is, or on an element after moving there."""
        plan = self.planner.click(button, count)
        handle = None
        if target is not None:
            # Rest before the last look at it, so that it cannot move in between.
            rest = plan[0].time
            handle = await self._approach(target, enabled=True, rest=rest)
            plan = [action._replace(time=action.time - rest) for action in plan]
        await self.performer.perform(plan, brisk=count > 1)
        self._hovered.clear()
        return handle

    async def _approach(
        self, *elements: Any, enabled: bool = False, rest: float = 0.0
    ) -> Any:
        """Move to the first of these, once all are in sight. Return its handle.

        It can move or be covered while the pointer is on its way.
        """
        wanted = elements[0]
        restless = moves = False
        for attempt in range(_TRIES):
            if self._hovered:  # It can also have closed since then.
                await self._open_again(elements[0])
            look = (await self.bring_into_view(*elements, enabled=enabled))[0]
            if look.via:
                await self.reach(look.via, _CORNER, carefully=True)
            await self.reach(*aim(look), carefully=look.via is not None)
            await self.performer.wait(rest / self.performer.speed)
            if look.handle is None:
                return None
            # Its text can change when the pointer is over it, so don't search again.
            after = await self._sight.look(look.handle, self.position)
            moves = moves or math.dist(look.center, after.center) >= STILL
            if not restless:
                after, restless = await self._wait_until_still(look, after)
            last = attempt == _TRIES - 1
            if after.over and (
                not moves or last or is_well_inside(after, self.position)
            ):
                return look.handle
            if after.over and await self._is_there(look.handle):
                # Its new text may no longer match, but that of another one can.
                elements = (look.handle, *elements[1:])
        raise ValueError(f"{wanted!r} keeps moving away.")

    async def _wait_until_still(self, before: Look, now: Look) -> tuple[Look, bool]:
        """Between pressing and releasing the button, what slides in would slip away.

        Return the last look, and whether it never stops. If so, it has to be caught.
        """
        for _ in range(round(_STOPS_WITHIN / POLL)):
            if now.state != "clear" or math.dist(before.center, now.center) < STILL:
                return now, False
            await self.performer.wait(POLL)
            before = now
            now = await self._sight.look(now.handle, self.position)
        return now, True

    async def _open_again(self, entry: Any) -> None:
        """A menu closes if the pointer leaves it, so go back to what opened it.

        That can be in a menu itself, which closed as well.
        """
        if await self._is_there(entry):
            return
        openers, self._hovered = self._hovered, []
        for first in reversed(range(len(openers))):
            if first == 0 or await self._is_there(openers[first]):
                break
        for opener in openers[first:]:
            await self.move(opener)

    async def _is_there(self, element: Any) -> bool:
        if is_locator(element) and not await self.performer.call(element.count):
            return False
        return (await self._sight.look(element)).state != "unseen"


def _check_size(targets: list[Any], size: Size | None) -> None:
    """Points need a size, which elements have themselves."""
    has_point = any(map(is_point, targets))
    if has_point and size is None:
        raise TypeError("A point needs a size: how large is what you aim for?")
    if not has_point and size is not None:
        raise TypeError("The size of an element is measured, so leave it out.")
