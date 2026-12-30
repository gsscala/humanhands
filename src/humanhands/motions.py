"""What hands do without looking for anything: move, turn the wheel, and press keys."""

from __future__ import annotations

import math
import random
from contextlib import suppress

from .actions import Plan, Point, Size
from .people import Person
from .performing import Performer
from .planning import Planner
from .scripts import script

_CAREFUL = 12  # Of how many movements the straightest is used within menus.
_BESIDE_SIZE = (12.0, 12.0)  # How exactly to go beside something.

_NUMBER = script("number_field")
_BESIDE = script("beside")


class Motions:
    def __init__(
        self, performer: Performer, person: Person, rng: random.Random
    ) -> None:
        self.performer = performer
        self.planner = Planner(person, rng)
        self.rng = rng

    @property
    def position(self) -> Point:
        return self.performer.device.position()

    async def reach(
        self, target: Point, size: Size, *, carefully: bool = False
    ) -> None:
        """Move somewhere, ``carefully`` if leaving the straight way closes a menu."""
        start = self.position
        plans = [
            self.planner.move(start, target, size)
            for _ in range(_CAREFUL if carefully else 1)
        ]
        plan = (
            min(plans, key=lambda plan: _detour(start, plan)) if carefully else plans[0]
        )
        await self.performer.perform(plan)

    async def reach_beside(self, place: Point) -> None:
        """Move to a place that only matters for what the wheel does there."""
        await self.reach(place, _BESIDE_SIZE)

    async def scroll(self, notches: int, sideways: bool = False) -> None:
        await self._leave_number(notches)
        plan = self.planner.scroll(notches, sideways=sideways)
        await self.performer.perform(plan)

    async def browse(self, notches: int) -> None:
        await self._leave_number(notches)
        await self.performer.perform(self.planner.browse(notches))

    async def _leave_number(self, notches: int) -> None:
        """Move off a number field that the wheel would change instead of scrolling."""
        call = self.performer.call
        page = self.performer.page
        frame = page and page.main_frame
        while frame:  # Only where the focus is. Others may never load, and never reply.
            place = inside = None
            with suppress(Exception):  # Frames can go away at any time.
                field = (await call(frame.evaluate_handle, _NUMBER)).as_element()
                box = await call(field.bounding_box) if field else None
                if box:
                    x, y = self.position
                    pointer = [x - box["x"], y - box["y"], notches > 0]
                    place = await call(field.evaluate, _BESIDE, pointer)
                focus = await call(frame.evaluate_handle, "document.activeElement")
                if focused := focus.as_element():
                    inside = await call(focused.content_frame)
            if place == "nowhere":
                raise ValueError(
                    "Scrolling here would change the number in the field that has the "
                    "focus. Click something else first."
                )
            if place:
                await self.reach_beside((box["x"] + place[0], box["y"] + place[1]))
            frame = inside

    async def type(
        self,
        text: str,
        wpm: float | None = None,
        typos: float = 0.0,
        *,
        sending: bool = True,
    ) -> None:
        """Type a text. Unless ``sending``, it stays in the field."""
        plan = self.planner.type(text, wpm=wpm, typos=typos, sending=sending)
        await self.performer.perform(plan)

    async def press(self, shortcut: str) -> None:
        await self.performer.perform(self.planner.press(shortcut))

    async def find_in_list(self, typed: str, steps: int) -> None:
        """Go to an option of an open list by typing, then with the arrow keys."""
        await self.performer.perform(self.planner.find(typed, steps), brisk=True)

    async def pause(self, shortest: float, longest: float) -> None:
        """Take a moment, as people do before what comes next."""
        await self.performer.wait(
            self.rng.uniform(shortest, longest) / self.performer.speed
        )


def _detour(start: Point, plan: Plan) -> float:
    """How far a movement gets from the straight line to its end."""
    points = [action.arguments for action in plan]
    if not points:
        return 0.0
    (x, y), (end_x, end_y) = start, points[-1]
    length = math.dist(start, points[-1]) or 1.0
    return max(
        abs((end_x - x) * (b - y) - (end_y - y) * (a - x)) / length for a, b in points
    )
