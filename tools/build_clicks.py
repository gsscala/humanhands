# /// script
# requires-python = ">=3.10"
# ///
"""Rebuild the recorded clicks that come with humanhands.

    python tools/build_clicks.py mouse-movement-data.zip

The recordings are from Latifzadeh, Gwizdka, and Leiva, "A Versatile Dataset of Mouse and
Eye Movements on Search Engine Results Pages", https://zenodo.org/records/15236546
(CC BY 4.0).
"""

from __future__ import annotations

import csv
import io
import json
import sys
import zipfile
import zlib
from pathlib import Path

OUTPUT = Path(__file__).parents[1] / "src/humanhands/data/clicks.bin"

# Milliseconds. Longer holds select text, and longer waits are spent reading.
HOLDS = range(20, 501)
WAITS = range(1, 1501)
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


def main() -> None:
    people: dict[str, list[tuple[int, int]]] = {}
    with zipfile.ZipFile(sys.argv[1]) as archive:
        for name in sorted(n for n in archive.namelist() if n.endswith(".csv")):
            with archive.open(name) as source:
                rows = list(csv.DictReader(io.TextIOWrapper(source, "utf-8")))
            user = name.rsplit("/", 1)[-1].split("-")[0]
            people.setdefault(user, []).extend(clicks(rows))
    kept = [found for found in people.values() if len(found) >= FEWEST_CLICKS]
    content = json.dumps(kept, separators=(",", ":")).encode()
    OUTPUT.write_bytes(zlib.compress(content, 9))
    print(f"{len(kept)} people, {sum(map(len, kept))} clicks")


if __name__ == "__main__":
    main()
