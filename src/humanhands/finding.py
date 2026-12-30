"""Find what an agent means by a selector, or tell what is wrong with it."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, NamedTuple

from .errors import Problem

FRAME_REPLIES = 1.0  # Seconds for an iframe to say anything.
_FIND_WITHIN = 5.0  # For elements to appear.
_POLL = 0.1

_PART_OF_DATE = """. \
The parts of a date field are no elements. Fill the whole field, such as input[type=date]
with 1991-03-09."""


class Found(NamedTuple):
    frame: Any
    selector: str
    note: str = ""  # What the agent should know about it.

    @property
    def element(self) -> Any:
        return self.frame.locator(self.selector)


async def find(page: Any, selector: str) -> Found:
    """Look for an element in the page and its iframes until there is exactly one."""
    end = time.monotonic() + _FIND_WITHIN
    while True:
        replies = await asyncio.gather(
            *(_count(page, frame, selector) for frame in page.frames)
        )
        counts = {frame: count for frame, count in replies if count}
        having = list(counts)
        if having:
            break
        if time.monotonic() > end:
            hint = _hint(selector)
            raise Problem(f"Nothing on {page.url} matches {selector}{hint}")
        await asyncio.sleep(_POLL)
    frame = having[0]  # The page itself comes first.
    if counts[frame] > 1:
        # Pages often have a second one for phones, which is hidden.
        visible = f"{selector} >> visible=true"
        if await frame.locator(visible).count() == 1:
            return Found(frame, visible)
        raise Problem(
            f"{counts[frame]} elements match {selector}. Append ' >> nth=0' for the "
            "first, ' >> nth=1' for the second, and so on."
        )
    note = "An iframe has a match as well, which was not used."
    return Found(frame, selector, note if len(having) > 1 else "")


async def _count(page: Any, frame: Any, selector: str) -> tuple[Any, int]:
    """How often a selector matches in a frame. Those that never load never reply."""
    patience = None if frame is page.main_frame else FRAME_REPLIES
    try:
        count = frame.locator(selector).count()
        return frame, await asyncio.wait_for(count, patience)
    except Exception as error:
        if _is_about_selector(error):
            reason = str(error).splitlines()[0].removeprefix("Locator.count: ")
            raise Problem(
                f"{selector!r} is not a selector. {reason}.{_syntax_hint(selector)}"
            ) from error
        return frame, 0  # The frame is changing, so look again.


def _syntax_hint(selector: str) -> str:
    if selector.startswith("uid=") or re.fullmatch(r"\d+_\d+", selector):
        return (
            " The uids of a snapshot only work in the tool that made it. Write what it "
            'shows as button "Save" like role=button[name="Save"].'
        )
    if "getBy" in selector or "get_by" in selector:
        return ' Write role=button[name="Save"] or text="Save" instead of a call.'
    if ":contains(" in selector:
        return " Write :has-text( instead of :contains(."
    return ' Write role=button[name="Save"], text="Save", or CSS such as #id.'


def _hint(selector: str) -> str:
    """What is probably wrong with a selector that matches nothing."""
    if "spinbutton" in selector:
        return _PART_OF_DATE
    if ":contains(" in selector:
        return f".{_syntax_hint(selector)}"
    if found := re.search(r"#(\d[\w-]*)", selector):
        return f'. An id that starts with a digit is written [id="{found[1]}"].'
    if re.search(r"""^role=.*name=(["']).*\1\]""", selector):
        return (
            ". Upper and lower case have to match, and pages can show a name in capitals "
            'that is not written so. Ignore case with [name="..." i].'
        )
    return ""


def _is_about_selector(error: Exception) -> bool:
    message = str(error)
    return any(word in message for word in ("parsing", "Unknown"))
