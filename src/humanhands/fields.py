"""Fill in fields, whether they take a text or have parts of their own as dates do."""

from __future__ import annotations

import re
from contextlib import suppress
from typing import Any

from .actions import Size
from .devices import is_element
from .hands import Hands
from .performing import POLL
from .scripts import script

_BEFORE_TYPING = (0.1, 0.35)  # Seconds from having selected the old text.
_FOCUS_WITHIN = 1.0

_PARTS = 3  # The most that a date or time has.
_WRITTEN = {  # How browsers want the values of these fields.
    "date": (r"\d{4}-\d\d-\d\d", "1991-03-09"),
    "time": (r"\d\d:\d\d", "18:30"),
    "month": (r"\d{4}-\d\d", "1991-03"),
    "week": (r"\d{4}-W\d\d", "1991-W10"),
    "color": (r"#[0-9a-fA-F]{6}", "#ff8800"),
    "range": (r"-?\d+(\.\d+)?", "80"),
    "datetime-local": (r"\d{4}-\d\d-\d\dT\d\d:\d\d", "1991-03-09T18:30"),
}

_NUMBER_TEXT = re.compile(r"[-+]?[\d.,\s]*\d[.,]?([eE][-+]?\d+)?")

_FIELD = script("field")
_FOCUS = script("focus")
_KIND = script("kind")
_READ_PARTS = script("read_parts")
_WATCH_KEYS = script("watch_keys")
_STOP_WATCHING = script("stop_watching")


async def fill(
    hands: Hands,
    target: Any,
    text: str,
    size: Size | None,
    wpm: float | None,
    typos: float,
) -> None:
    """Click a field and type a text in place of what it contains."""
    call = hands.performer.call
    if is_element(target) and size is None:
        field = await call(target.evaluate, _READ_PARTS)
        if field and (text or field["type"] not in ("color", "range")):
            pattern, example = _WRITTEN[field["type"]]
            if text and not re.fullmatch(pattern, text):
                raise ValueError(f"{text!r} has to be written like {example}.")
            await _fill_parts(hands, target, text, field, wpm)
            return
    await fill_text(hands, target, text, size, wpm, typos)


async def fill_text(
    hands: Hands,
    target: Any,
    text: str,
    size: Size | None = None,
    wpm: float | None = None,
    typos: float = 0.0,
) -> None:
    """Click a field and replace its text, without sending it halfway."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not is_element(target):
        await hands.click(target, size)
        await _replace_text(hands, text, wpm, typos)
        return
    call = hands.performer.call
    field = await call(target.evaluate_handle, _FIELD)
    target = field.as_element() or target
    kind = await call(target.evaluate, _KIND)
    if kind in ("select", "click"):  # A click could already change it.
        raise ValueError(f"{target!r} takes no text. Use {kind} for it.")
    if kind == "number" and text and not _NUMBER_TEXT.fullmatch(text.strip()):
        raise ValueError(f"{target!r} only takes a number, not {text!r}.")
    for _ in range(2):
        handle = await hands.click_field(target)
        focus = await _wait_for_focus(hands, target, handle)
        if focus["line"]:
            # Enter would send the form, and Tab would leave the field.
            text = text.replace("\n", " ").replace("\t", " ")
        arrived = await call(handle.evaluate_handle, _WATCH_KEYS)
        await _replace_text(hands, text, wpm, typos, empty=focus["empty"])
        if await call(arrived.evaluate, _STOP_WATCHING):
            return
        if focus["empty"] and not text:
            return
    raise ValueError(f"The page got nothing of what was typed into {target!r}.")


async def _replace_text(
    hands: Hands, text: str, wpm: float | None, typos: float, *, empty: bool = False
) -> None:
    if not empty:
        await hands.press("ControlOrMeta+a")
        await hands.pause(*_BEFORE_TYPING)
        if not text:
            await hands.press("Backspace")
    if text:
        await hands.type(text, wpm, typos, sending=False)


async def _wait_for_focus(hands: Hands, target: Any, handle: Any) -> dict[str, Any]:
    for _ in range(round(_FOCUS_WITHIN / POLL)):
        focus = await hands.performer.call(handle.evaluate, _FOCUS)
        if focus["state"] == "ready":
            return focus
        await hands.performer.wait(POLL)
    if focus["state"] == "read-only":
        raise ValueError(f"{target!r} is read-only.")
    raise ValueError(f"Clicking {target!r} did not lead to a field to type in.")


async def _fill_parts(
    hands: Hands, target: Any, text: str, field: dict[str, Any], wpm: float | None
) -> None:
    """Fill in a date or time, whose parts are in the order that the user is used to."""
    look = (await hands.bring_into_view(target, enabled=True))[0]
    (x, y), (width, height) = look.place
    if field["type"] == "color":
        await hands.move(target)  # A click would open a window of the system.
        await _set(hands, target, text)
        return
    if field["type"] == "range":
        share = (float(text) - field["min"]) / ((field["max"] - field["min"]) or 1)
        thumb = min(height, width / 2)
        x += (min(max(share, 0), 1) - 0.5) * (width - thumb)
        await hands.click((x, y), (4, height / 2))
        await _set(hands, target, text)  # Pixels are not that exact.
        return
    # The first part is on the left. On the right is what opens a calendar.
    await hands.click((x - width / 4, y), (width / 2, height))
    keys = _keys(text, field)
    if keys:
        for _ in range(_PARTS - 1):
            await hands.press("ArrowLeft")
        await hands.type(keys, wpm)
    await _set(hands, target, text)


async def _set(hands: Hands, target: Any, text: str) -> None:
    """Give a field its exact value, and notice if it does not take it."""
    call = hands.performer.call
    if await call(target.input_value) != text:
        await call(target.fill, text)
        now = await call(target.input_value)
        same = now.lower() == text.lower()  # Colors are made lowercase.
        with suppress(ValueError):
            same = same or float(now) == float(text)
        if not same:
            raise ValueError(f"{target!r} does not take {text!r}. It has {now!r} now.")


def _keys(text: str, field: dict[str, Any]) -> str:
    """What to type for a date such as 1991-03-09 or a time such as 18:30."""
    if not text or field["type"] not in ("date", "time"):
        return ""
    if field["type"] == "date":
        year, month, day = text.split("-")
        parts = {"year": year, "month": month, "day": day}
    else:
        hour, minute = text.split(":")
        parts = {"hour": hour, "minute": minute}
        if "dayPeriod" in field["order"]:
            parts["hour"] = f"{int(hour) % 12 or 12:02}"
            parts["dayPeriod"] = "p" if int(hour) >= 12 else "a"
    return "".join(parts.get(part, "") for part in field["order"])
