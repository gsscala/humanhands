"""Plan movements, clicks, scrolling, and typing for one person."""

from __future__ import annotations

import random
from collections.abc import Sequence

import humankeys
import humanpath

from .actions import Action, Button, Plan, Point, duration, then
from .keys import parse_shortcut
from .people import Person

# Seconds from a release to the next press of a double click. An estimate, because the
# recordings have too few of them.
_DOUBLE_CLICK_GAP = (0.06, 0.14)
_SHORT_HOLD = 0.15  # Longest hold within a double click, which has to be quick.

_CHORD_GAP = (0.005, 0.6)  # Shortest and longest time between two keys of a shortcut.


class Planner:
    def __init__(self, person: Person, rng: random.Random) -> None:
        self.person = person
        self._rng = rng

    def move(
        self,
        start: Point,
        target: Point | Sequence[Point],
        size: float | tuple[float, float],
    ) -> Plan:
        path = humanpath.generate(
            start, target, size, tempo=self.person.mouse_tempo, rng=self._rng
        )
        return [Action(time, "move", (x, y)) for x, y, time in path.points()]

    def click(self, button: Button = "left", count: int = 1) -> Plan:
        """Rest, press, and release, ``count`` times in quick succession."""
        clicks = [self._rng.choice(self.person.habits.clicks) for _ in range(count)]
        plan: Plan = []
        now = clicks[0].wait
        for number, click in enumerate(clicks, 1):
            hold = click.hold if count == 1 else min(click.hold, _SHORT_HOLD)
            plan.append(Action(now, "button_down", (button, number)))
            plan.append(Action(now + hold, "button_up", (button, number)))
            now += hold + self._rng.uniform(*_DOUBLE_CLICK_GAP)
        return plan

    def drag(
        self, start: Point, target: Point, size: float | tuple[float, float]
    ) -> Plan:
        """Move with the left button down."""
        press, release = self._rng.sample(self.person.habits.clicks, 2)
        plan = [Action(press.wait, "button_down", ("left", 1))]
        plan = then(plan, self.move(start, target, size), press.hold)
        return then(plan, [Action(release.hold, "button_up", ("left", 1))])

    def scroll(self, notches: int, *, sideways: bool = False) -> Plan:
        """Turn the wheel down, or up if negative, in bursts like those recorded."""
        habits = self.person.habits
        # Going somewhere takes longer bursts than reading along, which most of the
        # recorded ones are from, so prefer them in proportion to their length.
        lengths = [len(burst) + 1 for burst in habits.bursts]
        step = 1 if notches > 0 else -1
        plan: Plan = []
        now = 0.0
        left = abs(notches)
        while left:
            if plan:
                now += self._rng.choice(habits.pauses)
            burst = self._rng.choices(habits.bursts, lengths)[0]
            for gap in [0.0, *burst][:left]:
                now += gap
                turn = (step, 0) if sideways else (0, step)
                plan.append(Action(now, "scroll", turn))
                left -= 1
        return plan

    def type(self, text: str, *, wpm: float | None, typos: float) -> Plan:
        typing = humankeys.generate(
            text.replace("\r\n", "\n").replace("\r", "\n"),
            wpm=wpm,
            person=self.person.typist,
            typos=typos,
            rng=self._rng,
        )
        plan = []
        for time, direction, key in typing.events():
            if key.isascii():
                plan.append(Action(time, f"key_{direction}", (key,)))
            elif direction == "down":  # Not on every keyboard, so it is inserted.
                plan.append(Action(time, "insert", (key,)))
        return plan

    def press(self, shortcut: str) -> Plan:
        """Press keys one after the other and release them in reverse.

        Modifiers are timed like Shift when this person types a capital letter.
        """
        typist = self.person.typist
        keys = parse_shortcut(shortcut)
        plan = [Action(0.0, "key_down", (keys[0],))]
        for key in keys[1:]:
            lead, _ = self._rng.choice(typist.shifts)
            plan = then(plan, [Action(_chord_gap(lead), "key_down", (key,))])
        hold = self._rng.choice(typist.holds)
        plan.append(Action(duration(plan) + hold, "key_up", (keys[-1],)))
        for key in reversed(keys[:-1]):
            _, rest = self._rng.choice(typist.shifts)
            plan = then(plan, [Action(_chord_gap(rest - hold), "key_up", (key,))])
        return plan


def _chord_gap(seconds: float) -> float:
    shortest, longest = _CHORD_GAP
    return max(shortest, min(longest, seconds))
