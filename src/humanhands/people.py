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
import humanpath.scrolling

_PATH = Path(__file__).with_name("data") / "clicks.bin"
_shared_rng = random.Random()


class Click(NamedTuple):
    wait: float  # Seconds from the pointer coming to rest until the press.
    hold: float


@dataclass(frozen=True)
class Person:
    """One simulated person. Keep the same one for a whole session.

    ``mouse_tempo`` is in standard deviations between people: zero is average and
    positive is slower. Typing, scrolling, and clicks are each taken from one real person.
    """

    mouse_tempo: float
    typist: humankeys.Person
    scroller: humanpath.scrolling.Person
    clicks: list[Click]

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
            scroller=humanpath.scrolling.choose_person(rng),
            clicks=rng.choice(load_clicks()),
        )


@cache
def load_clicks() -> list[list[Click]]:
    """The clicks of every person who was recorded."""
    return [
        [Click(wait / 1000, hold / 1000) for wait, hold in clicks]
        for clicks in json.loads(zlib.decompress(_PATH.read_bytes()))
    ]
