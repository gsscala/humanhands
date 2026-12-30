"""See what an action did to a page, without looking at the page itself."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any

from .finding import FRAME_REPLIES
from .scripts import script

SCROLLING = script("server/watch_scrolling")
INPUT = script("server/watch_input")
_STOP = script("stop_watching")
_READ_BACK = script("server/read_back")


class Watch:
    """Notes in every frame whether something happens there from now on."""

    def __init__(self, watched: list[Any]) -> None:
        self._watched = watched

    @classmethod
    async def start(cls, page: Any, script: str) -> Watch:
        async def watch(frame: Any) -> Any:
            with suppress(Exception):  # Frames can go away at any time.
                started = frame.evaluate_handle(script)
                return await asyncio.wait_for(started, FRAME_REPLIES)

        found = await asyncio.gather(*map(watch, page.frames))
        return cls([each for each in found if each])

    async def saw_nothing(self) -> bool:
        """Stop watching. If nobody can tell, such as after a page change, be content."""
        if not self._watched:
            return False
        with suppress(Exception):
            replies = (each.evaluate(_STOP) for each in self._watched)
            return not any(
                await asyncio.wait_for(asyncio.gather(*replies), FRAME_REPLIES)
            )
        return False


async def read_back(element: Any, text: str) -> str:
    """What a field contains, if that is not what was typed. Pages change or cut it."""
    with suppress(Exception):  # It can be gone, such as if it was sent.
        reading = element.evaluate(_READ_BACK, timeout=1000 * FRAME_REPLIES)
        field = await asyncio.wait_for(reading, 2 * FRAME_REPLIES)
        if field and _essence(field["value"]) != _essence(text):
            value = field["value"]
            secret = f"{len(value)} characters, not {len(text)}"
            return f" The field now contains {secret if field.get('secret') else repr(value)}."
    return ""


def _essence(text: str) -> str:
    """Without what fields add or leave out to format a text."""
    return "".join(filter(str.isalnum, text)).lower() or text.strip()
