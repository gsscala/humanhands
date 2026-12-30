"""Choose files in the chooser that a page opens."""

from __future__ import annotations

import os
from contextlib import suppress
from typing import Any

from .devices import is_element, is_locator
from .hands import Hands
from .performing import POLL
from .scripts import script

_OPENS_WITHIN = 5.0  # Seconds from the click.
_FIND_FILE = (1.0, 2.5)

_FILE_FIELD_OVER = script("file_field_over")
_IS_FILE_FIELD = script("is_file_field")


async def upload(hands: Hands, target: Any, files: tuple[Any, ...]) -> None:
    """Click what opens a file chooser, and choose files in it."""
    page = hands.performer.page_for("upload")
    if not files:
        raise TypeError("Which files? None were given.")
    files = tuple(os.path.expanduser(file) for file in files)
    for file in files:
        if not os.path.isfile(file):
            raise FileNotFoundError(f"There is no file {os.fspath(file)!r}.")
    choosers: list[Any] = []

    def note(chooser: Any) -> None:
        choosers.append(chooser)

    page.on("filechooser", note)  # While somebody listens, no window opens.
    try:
        try:
            await _click_file_field(hands, target)
        except ValueError as error:
            if not await _is_hidden_file_field(hands, target):
                raise
            raise ValueError(
                f"{target!r} is a file field that the page hides. Use the button or "
                "area that people click to choose a file."
            ) from error
        for _ in range(round(_OPENS_WITHIN / POLL)):
            if choosers:
                break
            await hands.performer.call(page.wait_for_timeout, 1000 * POLL)
        else:
            raise ValueError(f"Clicking {target!r} did not open a file chooser.")
        await hands.pause(*_FIND_FILE)
        await hands.performer.call(choosers[0].set_files, list(files))
    finally:
        page.remove_listener("filechooser", note)


async def _click_file_field(hands: Hands, target: Any) -> None:
    """Click what opens a file chooser, or the invisible field on top of it."""
    call = hands.performer.call
    there = not is_locator(target) or await call(target.count) == 1
    if there and is_element(target):
        over = (await call(target.evaluate_handle, _FILE_FIELD_OVER)).as_element()
        if over:
            with suppress(ValueError):  # It can also be below.
                await hands.click(over)
                return
    await hands.click(target)


async def _is_hidden_file_field(hands: Hands, target: Any) -> bool:
    if (await hands.look(target)).state != "unseen":
        return False
    return await hands.performer.call(target.evaluate, _IS_FILE_FIELD)
