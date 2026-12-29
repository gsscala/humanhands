"""Draw the pictures in the links to humanpath and humankeys, using both libraries.

    uv run python site/dev/make_doors.py

Puts them between the comments in site/index.html.
"""

import random
from pathlib import Path

import humankeys
import humanpath

PAGE = Path(__file__).parents[1] / "index.html"
TARGETS = [(60, 250), (250, 60), (420, 215), (578, 85)]
SIZES = [26, 84, 44, 110]


def movement():
    rng = random.Random(12)
    circles = [
        f'<circle class="target" cx="{x}" cy="{y}" r="{size / 2:g}"/>'
        for (x, y), size in zip(TARGETS, SIZES, strict=True)
    ]
    points = []
    start = TARGETS[0]
    for target, size in zip(TARGETS[1:], SIZES[1:], strict=True):
        xs, ys, _ = humanpath.generate(start, target, size, rng=rng)
        points += zip(xs, ys, strict=True)
        start = points[-1]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    dots = "".join(f"M{x:.1f} {y:.1f}h0" for x, y in points)
    return (
        f'{"".join(circles)}<polyline points="{line}"/><path class="dots" d="{dots}"/>'
    )


def typing():
    strokes = humankeys.generate("by hand", wpm=80, rng=random.Random(4))
    first = strokes[0].down
    scale = 610 / (max(s.up for s in strokes) - first)
    bars = []
    for stroke in strokes:
        x = (stroke.down - first) * scale + 15
        width = (stroke.up - stroke.down) * scale
        y = 24 + 64 * ROWS[stroke.key]
        middle = f'x="{x + width / 2:.1f}" y="{y + 36}"'
        bars.append(
            f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="52" rx="8"/>'
            f"<text {middle}>{stroke.key.strip()}</text>"
        )
    return "".join(bars)


ROWS = {"a": 0, "d": 1, "b": 1, " ": 2, "h": 3, "n": 3, "y": 3}

if __name__ == "__main__":
    html = PAGE.read_text()
    for name, drawing in (("movement", movement()), ("typing", typing())):
        start = html.index(f"<!-- {name} -->") + len(f"<!-- {name} -->")
        html = html[:start] + drawing + html[html.index(f"<!-- /{name} -->") :]
    PAGE.write_text(html)
