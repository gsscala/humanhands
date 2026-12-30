"""Draw the pointer in a page, because a browser under automation does not show one."""

from __future__ import annotations

from contextlib import suppress
from typing import TYPE_CHECKING, Any

from .scripts import script

if TYPE_CHECKING:
    from .performing import Performer

_SCRIPT = script("cursor")


async def show(performer: Performer, page: Any) -> None:
    """Draw the pointer from now on, in this page and those it goes to."""
    await performer.call(page.add_init_script, _SCRIPT)
    await performer.call(page.evaluate, _SCRIPT)
    for frame in page.frames:
        # Those without an address are not loaded yet, and would not reply until then.
        if frame is not page.main_frame and frame.url:
            with suppress(Exception):  # It may be gone by now, as advertisements are.
                await performer.call(frame.evaluate, _SCRIPT)
