"""What the TypeScript version is compared with has to be what this version does."""

import json
import sys
from importlib.resources import files
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
TYPESCRIPT = ROOT / "typescript"
pytestmark = pytest.mark.skipif(
    not TYPESCRIPT.exists(), reason="only in the repository"
)


def test_recorded_plans_are_up_to_date():
    sys.path.insert(0, str(ROOT / "tools"))
    from plan_like_typescript import OUTPUT, cases

    recorded = json.loads(OUTPUT.read_text(encoding="utf-8"))
    (numbers, others), (known_numbers, known_others) = map(split, (cases(), recorded))
    assert others == known_others
    assert numbers == pytest.approx(known_numbers, abs=1e-6)


def split(value):
    """All numbers in order, and everything else."""
    numbers, others = [], []

    def visit(item):
        if isinstance(item, dict):
            others.append(list(item))
            item = list(item.values())
        if isinstance(item, list):
            for part in item:
                visit(part)
        elif isinstance(item, (int, float)):
            numbers.append(item)
        else:
            others.append(item)

    visit(value)
    return numbers, others


@pytest.mark.parametrize(
    ("package", "name"),
    [("humanpath", "movements"), ("humanpath", "scrolling"), ("humankeys", "typing")],
)
def test_recordings_are_the_same(package, name):
    original = files(package) / "data" / f"{name}.bin"
    copy = TYPESCRIPT / "data" / f"{name}.bin"
    assert copy.read_bytes() == original.read_bytes()


def test_versions_are_the_same():
    package = json.loads((TYPESCRIPT / "package.json").read_text(encoding="utf-8"))
    assert f'\nversion = "{package["version"]}"\n' in (
        ROOT / "pyproject.toml"
    ).read_text(encoding="utf-8")
