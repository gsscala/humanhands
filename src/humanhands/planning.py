"""Plan movements, clicks, scrolling, and typing for one person."""

from __future__ import annotations

import random
from collections.abc import Sequence

import humankeys
import humanpath
import humanpath.scrolling

from .actions import Action, Button, Plan, Point, Size, duration, then
from .keys import parse_shortcut
from .people import Person

# Seconds from a release to the next press of a double click. An estimate, because the
# recordings have too few of them.
_DOUBLE_CLICK_GAP = (0.06, 0.14)
_SHORT_HOLD = 0.15  # Longest hold within a double click, which has to be quick.

_BEFORE_ARROWS = (0.15, 0.4)  # Seconds from typing to pressing an arrow key.
_FORGETS = (
    0.7  # Longest pause while typing in a list, which starts over after a second.
)

_CHORD_GAP = (0.005, 0.6)  # Shortest and longest time between two keys of a shortcut.


class Planner:
    def __init__(self, person: Person, rng: random.Random) -> None:
        self.person = person
        self._rng = rng

    def move(
        self,
        start: Point,
        target: Point | Sequence[Point],
        size: Size,
    ) -> Plan:
        path = humanpath.generate(
            start, target, size, tempo=self.person.mouse_tempo, rng=self._rng
        )
        return [Action(time, "move", (x, y)) for x, y, time in path.points()]

    def click(self, button: Button = "left", count: int = 1) -> Plan:
        """Rest, press, and release, ``count`` times in quick succession."""
        if count < 1:
            raise ValueError("The count of clicks has to be at least 1.")
        clicks = [self._rng.choice(self.person.clicks) for _ in range(count)]
        plan: Plan = []
        now = clicks[0].wait
        for number, click in enumerate(clicks, 1):
            hold = click.hold if count == 1 else min(click.hold, _SHORT_HOLD)
            plan.append(Action(now, "button_down", (button, number)))
            plan.append(Action(now + hold, "button_up", (button, number)))
            now += hold + self._rng.uniform(*_DOUBLE_CLICK_GAP)
        return plan

    def drag(self, start: Point, target: Point, size: Size) -> Plan:
        """Move with the left button down."""
        press, release = self._rng.sample(self.person.clicks, 2)
        plan = [Action(press.wait, "button_down", ("left", 1))]
        plan = then(plan, self.move(start, target, size), press.hold)
        return then(plan, [Action(release.hold, "button_up", ("left", 1))])

    def scroll(self, notches: int, *, sideways: bool = False) -> Plan:
        """Turn the wheel down, or up if negative, to get somewhere."""
        turns = humanpath.scroll(notches, self.person.scroller, rng=self._rng)
        return _wheel(turns, sideways)

    def browse(self, notches: int) -> Plan:
        """Turn the wheel like somebody who reads on the way."""
        return _wheel(humanpath.browse(notches, self.person.scroller, rng=self._rng))

    def type(
        self, text: str, *, wpm: float | None, typos: float, sending: bool = True
    ) -> Plan:
        """Type a text. Unless ``sending``, it stays in the field.

        Then new lines are made with Shift and Enter, and tabs are inserted.
        """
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
        return plan if sending else self._staying(plan)

    def _staying(self, plan: Plan) -> Plan:
        """Hold Shift while pressing Enter, because many pages send a text without it.

        The Tab key would go to the next field, and the rest of the text with it.
        """
        shifted: Plan = []
        for action in plan:
            if action.arguments == ("Tab",):
                if action.name == "key_down":
                    shifted.append(Action(action.time, "insert", ("\t",)))
                continue
            if action.arguments != ("Enter",):
                shifted.append(action)
                continue
            earlier = shifted[-1].time if shifted else 0.0
            if action.name == "key_down":
                lead = _chord_gap(self._rng.choice(self.person.typist.shifts)[0])
                time = max(earlier, action.time - lead)
                shifted += [Action(time, "key_down", ("Shift",)), action]
            else:
                shifted += [action, action._replace(arguments=("Shift",))]
        return shifted

    def find(self, typed: str, steps: int) -> Plan:
        """Type the start of an option's name, then press down, or up if negative."""
        plan = self.type(typed, wpm=None, typos=0.0) if typed else []
        if steps:
            # Timed like a letter that is typed as often.
            arrow = "ArrowDown" if steps > 0 else "ArrowUp"
            presses = [
                action._replace(arguments=(arrow,))
                for action in self.type("j" * abs(steps), wpm=None, typos=0.0)
            ]
            plan = then(plan, presses, self._rng.uniform(*_BEFORE_ARROWS))
        return _without_pauses(plan, _FORGETS)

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


def _wheel(turns: humanpath.scrolling.Notches, sideways: bool = False) -> Plan:
    return [
        Action(time, "scroll", (step, 0) if sideways else (0, step))
        for time, step in turns
    ]


def _without_pauses(plan: Plan, longest: float) -> Plan:
    shortened: Plan = []
    now = before = 0.0
    for action in plan:
        now += min(longest, action.time - before)
        before = action.time
        shortened.append(action._replace(time=now))
    return shortened


def _chord_gap(seconds: float) -> float:
    shortest, longest = _CHORD_GAP
    return max(shortest, min(longest, seconds))
