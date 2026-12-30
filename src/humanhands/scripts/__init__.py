"""What runs inside of web pages.

The TypeScript version uses the same files, except for those in ``server``. Each file is
one JavaScript expression, mostly a function, without a semicolon. Playwright sends it to
the page as it is.
"""

from pathlib import Path


def script(name: str) -> str:
    path = Path(__file__).parent / f"{name}.js"
    return path.read_text(encoding="utf-8")
