"""Record what is planned for some seeds, for the TypeScript version to do the same.

    uv run tools/plan_like_typescript.py

Writes typescript/tests/plans.json. Run it after deliberately changing how plans are made.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from humanhands import Person
from humanhands.planning import Planner

OUTPUT = Path(__file__).parents[1] / "typescript/tests/plans.json"
TEXTS = [
    "",
    "a",
    "Sounds good. See you at the station around seven?",
    "HELLO World, this IS a Test of SHIFT!",
    'Call me at 7:30 (or 8), "maybe" #1 @home; 50% off & more...',
    "aaa  bbb\tccc\nNew line, then\n\nanother one.\r\nAnd one more",
    "Caf\u00e9 \u00c9t\u00e9, na\u00efve \u00fcber 10\u00b2 \u2192 ok \U0001f600!",
    "xqzj vkwp ~`{}|\\<>?/ =+-_ ^*[]",
]
SEEDS = [*range(30), 2**32 - 1, 2**32, 2**48 + 12345]


def plans(seed: int, number: int) -> dict:
    """Plan one of everything with the same random numbers."""
    rng = random.Random(seed)
    wpm = [None, 40, 75.5, 120][number % 4]
    person = Person.sample(wpm=wpm, rng=rng)
    planner = Planner(person, rng)
    text = TEXTS[number % len(TEXTS)]
    options = {"wpm": [None, 90][number % 2], "typos": [0, 1, 8][number % 3]}
    notches = [1, -3, 12, 60, -150][number % 5]
    steps = [2, -3, 0][number % 3]
    size = [40, (120, 30), 3.5][number % 3]
    end = (900.5 - 17 * number, 20 + 21 * number)
    return {
        "seed": seed,
        "wpm": wpm,
        "text": text,
        "options": {name: value for name, value in options.items() if value},
        "notches": notches,
        "steps": steps,
        "size": size,
        "end": end,
        "person": {
            "mouseTempo": person.mouse_tempo,
            "wpm": person.typist.wpm,
            "clicks": len(person.clicks),
        },
        "plans": {
            "move": planner.move((100, 200), end, size),
            "still": planner.move((100, 200), (100, 200), size),
            "click": planner.click("right", 1 + number % 3),
            "drag": planner.drag((3, 4), end, size),
            "scroll": planner.scroll(notches),
            "sideways": planner.scroll(-notches, sideways=True),
            "browse": planner.browse(notches),
            "type": planner.type(text, **options),
            "fill": planner.type(text, **options, sending=False),
            "find": planner.find("new z", steps),
            "press": planner.press("ctrl+shift+t"),
        },
        "next": rng.random(),  # So that as many numbers were used.
    }


def summary(plan: list) -> dict:
    """Every seventh action and the last one, which is enough to catch any deviation."""
    kept = sorted({*range(0, len(plan), 7), len(plan) - 1}) if plan else []
    return {
        "count": len(plan),
        "actions": [
            [i, round(plan[i].time, 9), plan[i].name, *map(rounded, plan[i].arguments)]
            for i in kept
        ],
    }


def rounded(value):
    return round(value, 7) if isinstance(value, float) else value


def cases() -> list[dict]:
    found = []
    for number, seed in enumerate(SEEDS):
        case = plans(seed, number)
        case["plans"] = {name: summary(plan) for name, plan in case["plans"].items()}
        found.append(json.loads(json.dumps(case)))
    return found


if __name__ == "__main__":
    lines = ",\n".join(json.dumps(case, separators=(",", ":")) for case in cases())
    OUTPUT.write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    print(f"{len(SEEDS)} seeds")
