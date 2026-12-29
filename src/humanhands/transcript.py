"""Write down what was done in a browser as a script that does it again."""

from __future__ import annotations

from typing import Any

_START = """\
import random

from humanhands import Human, Person
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp({url!r})
    context = browser.contexts[0]
    person = Person.sample(wpm={wpm!r}, rng=random.Random({seed!r}))
"""


class Transcript:
    def __init__(self, url: str, wpm: float | None, seed: int, options: str) -> None:
        self._start = _START.format(url=url, wpm=wpm, seed=seed)
        self._options = options
        self._lines: list[str] = []
        self._acted = False
        self._numbers: dict[Any, str] = {}  # What to append to the names of a tab.

    def __bool__(self) -> bool:
        return self._acted

    def open(self, page: Any, url: str, *, by_itself: bool) -> bool:
        """Start using a tab, unless it already is in use. An action may have opened it."""
        if page in self._numbers:
            return False
        number = str(len(self._numbers) + 1) if self._numbers else ""
        if by_itself:
            self._lines += [
                "context.pages[0].wait_for_timeout(1000)  # For the new tab to open",
                f"page{number} = context.pages[-1]",
            ]
        else:
            self._lines += [f"page{number} = context.new_page()"]
            self._lines += [f"page{number}.goto({url!r})"]
        self._lines += [f"me{number} = Human(page{number}, person{self._options})"]
        self._numbers[page] = number
        return True

    def go(self, page: Any, url: str) -> None:
        self._lines.append(f"page{self._numbers[page]}.goto({url!r})")

    def add(self, page: Any, action: str, arguments: list[str]) -> None:
        self._acted = True
        number = self._numbers[page]
        self._lines.append(f"me{number}.{action}({', '.join(arguments)})")

    def expect_dialog(self, page: Any) -> None:
        """Answer the dialog that the next action opens. Nobody told us how it was."""
        self._lines.append(
            f'page{self._numbers[page]}.once("dialog", lambda dialog: dialog.accept())'
            "  # Or dismiss()"
        )

    def element(self, page: Any, frame: Any, selector: str) -> str:
        place = f"page{self._numbers[page]}"
        if frame is not page.main_frame:
            if frame.name:
                place += f".frame(name={frame.name!r})"
            elif frame.url.startswith("http"):
                place += f".frame(url={frame.url!r})"
            else:
                place += f".frames[{page.frames.index(frame)}]"
        return f"{place}.locator({selector!r})"

    def script(self) -> str:
        return self._start + "".join(f"\n    {line}" for line in self._lines) + "\n"
