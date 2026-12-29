# /// script
# requires-python = ">=3.10"
# ///
"""Rebuild the recorded clicks and scrolling that come with humanhands.

    python tools/build_habits.py mouse-movement-data.zip

The recordings are from Latifzadeh, Gwizdka, and Leiva, "A Versatile Dataset of Mouse and
Eye Movements on Search Engine Results Pages", https://zenodo.org/records/15236546
(CC BY 4.0). One wheel event there scrolls by one notch, about 100 pixels.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import zipfile
import zlib
from itertools import pairwise
from pathlib import Path

OUTPUT = Path(__file__).parents[1] / "src/humanhands/data/habits.bin"

# Milliseconds. Longer holds select text, and longer waits are spent reading.
HOLDS = range(20, 501)
WAITS = range(1, 1501)
BURST = 400  # Between notches of one movement of the finger.
PAUSES = range(BURST, 1001)  # After longer ones, people have probably been reading.
FEWEST_CLICKS = 20


def clicks(rows: list[dict]):
    """Yield how long the pointer rested before each press, and how long it was held."""
    moved = pressed = None
    for row in rows:
        time = int(row["timestamp"])
        if row["event"] == "mousemove":
            moved = time
        elif row["event"] == "mousedown":
            pressed = time
        elif row["event"] == "mouseup" and pressed is not None:
            if moved is not None and moved <= pressed:  # Otherwise it was a drag.
                wait, hold = max(1, pressed - moved), time - pressed
                if wait in WAITS and hold in HOLDS:
                    yield wait, hold
            pressed = None


def scrolling(rows: list[dict]) -> tuple[list[list[int]], list[int]]:
    """Split wheel events into bursts, given by their gaps, and pauses in between."""
    times = [int(row["timestamp"]) for row in rows if row["event"] == "wheel"]
    bursts: list[list[int]] = [[]] if times else []
    pauses = []
    for before, after in pairwise(times):
        gap = after - before
        if gap < BURST:
            bursts[-1].append(max(1, gap))
        else:
            bursts.append([])
            if gap in PAUSES:
                pauses.append(gap)
    return bursts, pauses


def main() -> None:
    people: dict[str, dict[str, list]] = {}
    with zipfile.ZipFile(sys.argv[1]) as archive:
        for name in sorted(n for n in archive.namelist() if n.endswith(".csv")):
            with archive.open(name) as source:
                rows = list(csv.DictReader(io.TextIOWrapper(source, "utf-8")))
            user = name.rsplit("/", 1)[-1].split("-")[0]
            person = people.setdefault(user, {"clicks": [], "bursts": [], "pauses": []})
            person["clicks"] += clicks(rows)
            bursts, pauses = scrolling(rows)
            person["bursts"] += bursts
            person["pauses"] += pauses
    kept = [
        person
        for person in people.values()
        if len(person["clicks"]) >= FEWEST_CLICKS and person["pauses"]
    ]
    content = json.dumps(kept, separators=(",", ":")).encode()
    OUTPUT.write_bytes(zlib.compress(content, 9))
    print(
        f"{len(kept)} people, {sum(len(p['clicks']) for p in kept)} clicks, "
        f"{sum(len(b) + 1 for p in kept for b in p['bursts'])} notches, "
        f"{OUTPUT.stat().st_size} bytes"
    )


if __name__ == "__main__":
    main()
