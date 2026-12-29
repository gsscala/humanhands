"""The person whose hands are used."""

from __future__ import annotations

import json
import random
import zlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import NamedTuple

import humankeys

_PATH = Path(__file__).with_name("data") / "habits.bin"
_shared_rng = random.Random()


class Click(NamedTuple):
    wait: float  # Seconds from the pointer coming to rest until the press.
    hold: float


@dataclass(frozen=True, eq=False)
class MouseHabits:
    """Clicks and scrolling recorded from one person. Times are in seconds."""

    clicks: list[Click]
    bursts: list[list[float]]  # Gaps between the wheel notches of each burst.
    pauses: list[float]  # Between bursts.


@dataclass(frozen=True)
class Person:
    """One simulated person. Keep the same one for a whole session.

    ``mouse_tempo`` is in standard deviations between people: zero is average and
    positive is slower. Typing, clicks, and scrolling are each taken from one real person.
    """

    mouse_tempo: float
    typist: humankeys.Person
    habits: MouseHabits

    @classmethod
    def sample(
        cls, *, wpm: float | None = None, rng: random.Random | None = None
    ) -> Person:
        """Draw somebody at random, or somebody who types at about ``wpm``.

        Pass a seeded ``rng`` to get the same person again.
        """
        rng = rng or _shared_rng
        return cls(
            mouse_tempo=max(-2.0, min(2.0, rng.gauss(0.0, 1.0))),
            typist=humankeys.choose_person(wpm, rng=rng),
            habits=rng.choice(load_habits()),
        )


@cache
def load_habits() -> list[MouseHabits]:
    def seconds(values) -> list[float]:
        return [value / 1000 for value in values]

    return [
        MouseHabits(
            clicks=[Click(*seconds(click)) for click in person["clicks"]],
            bursts=[seconds(burst) for burst in person["bursts"]],
            pauses=seconds(person["pauses"]),
        )
        for person in json.loads(zlib.decompress(_PATH.read_bytes()))
    ]
