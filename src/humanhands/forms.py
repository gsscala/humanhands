"""Fields that take more than typing: dates, dropdowns, and file choosers."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from .actions import NOTCH, Size
from .devices import PlaywrightDevice
from .hands import Hands

# Seconds.
_OPENS_WITHIN = 5.0  # A list or a file chooser, after the click.
_NAMED_LIST_FIRST = 1.0  # How long to wait for the list a dropdown says is its own.
_CHOSEN_WITHIN = 1.0  # An option, after pressing Enter.
_POLL = 0.05
_LIST_SETTLES = 0.2
_LOOK = (0.3, 0.8)  # Finding the option in a list.
_CONFIRM = (0.15, 0.4)
_FIND_FILE = (1.0, 2.5)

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

_READ_SELECT = """e => {
  if (e.tagName !== "SELECT") return null;
  const options = [...e.options];
  return {
    labels: options.map(o => o.label.trim().replace(/\\s+/g, " ")),
    values: options.map(o => o.value),
    enabled: options.map(o => !o.matches(":disabled")),
    shown: options.map(o => getComputedStyle(o).display !== "none"),
    current: e.selectedIndex,
    disabled: e.matches(":disabled"),
    open: e.multiple || e.size > 1,
    mac: navigator.platform.startsWith("Mac"),
  };
}"""
_SELECT_INSIDE = """e => {  // Of a label or a wrapper.
  if (e.tagName === "SELECT") return null;
  const inside = e.control ? [e.control] : e.querySelectorAll("select");
  return inside.length === 1 && inside[0].tagName === "SELECT" &&
    inside[0].getClientRects().length ? inside[0] : null;
}"""
_WATCH_SELECT = """e => {
  const seen = {index: null};
  e.addEventListener("input", () => { seen.index = e.selectedIndex; },
    {once: true, capture: true});
  return seen;
}"""
_IS_OPEN = """e => {
  const box = e.closest("[aria-expanded]") ?? e.querySelector("[aria-expanded]");
  return box?.getAttribute("aria-expanded") === "true";
}"""
_LIST_ID = """e => {
  const names = ["aria-controls", "aria-owns"];
  const query = names.map(name => `[${name}]`).join();
  const box = e.closest(query) ?? e.querySelector(query);
  return box && (box.getAttribute(names[0]) || box.getAttribute(names[1]));
}"""
# Some dropdowns are menus.
_ENTRIES = """:is([role=option], [role=menuitem], [role=menuitemradio])\
:not(nav *, header *, [role=navigation] *, [role=menubar] *, select *)"""
_READ_ENTRIES = """entries => entries.map(entry => {
  if (!entry.getClientRects().length) return null;
  const parts = [];
  const read = node => {  // Web components show what is elsewhere in the document.
    if (node.nodeType === Node.TEXT_NODE) parts.push(node.data);
    if (node.nodeType !== Node.ELEMENT_NODE || node.matches("style, script")) return;
    const slotted = node.tagName === "SLOT" ? node.assignedNodes() : [];
    (slotted.length ? slotted : (node.shadowRoot ?? node).childNodes).forEach(read);
  };
  read(entry);
  return parts.filter(part => part.trim());
})"""
_NAMED = 20  # Options that a message tells.
_TAKES_TEXT = """e => e.tagName === "INPUT" && !e.readOnly &&
  !(e.ariaReadOnly === "true" || e.inputMode === "none")"""
_LIST_AROUND = """e => {
  for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
    if (p.scrollHeight > p.clientHeight + 1 &&
        /auto|scroll/.test(getComputedStyle(p).overflowY)) return p;
  return null;
}"""
_SHOWN = """e => ({height: e.clientHeight, top: Math.round(e.scrollTop),
  text: e.innerText})"""
_IS_TINY = "e => Math.min(e.clientWidth, e.clientHeight) < 2 && e.childElementCount > 0"

_FILE_FIELD_OVER = """e => {  // Often invisible, over what people see and aim at.
  const {left, right, top, bottom} = e.getBoundingClientRect();
  const [x, y] = [(left + right) / 2, (top + bottom) / 2];
  const up = n => n.assignedSlot ?? n.parentElement ?? n.getRootNode().host;
  const invisible = n => {
    for (; n; n = up(n)) if (getComputedStyle(n).opacity === "0") return true;
    return false;
  };
  const roots = new Set();
  for (let n = e; n; n = up(n)) roots.add(n.getRootNode());
  for (const root of roots)
    for (const field of root.querySelectorAll("input[type=file]:enabled")) {
      const box = field.getBoundingClientRect();
      if (field !== e && x > box.left && x < box.right && y > box.top && y < box.bottom &&
          getComputedStyle(field).pointerEvents !== "none" && invisible(field))
        return field;
    }
  return null;
}"""

# The kind of a field that is filled in part by part, and the order of its parts.
_READ_PARTS = """e => {
  if (e.tagName !== "INPUT") return null;
  const {type} = e;
  if (!["date", "time", "month", "week", "datetime-local", "color", "range"]
      .includes(type)) return null;
  const how = type === "date"
    ? {year: "numeric", month: "2-digit", day: "2-digit"}
    : {hour: "2-digit", minute: "2-digit"};
  const parts = new Intl.DateTimeFormat(navigator.language, how).formatToParts();
  return {type, order: parts.map(part => part.type),
    min: Number(e.min || 0), max: Number(e.max || 100)};
}"""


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
    if hasattr(target, "evaluate") and size is None:
        field = await call(target.evaluate, _READ_PARTS)
        if field and (text or field["type"] not in ("color", "range")):
            pattern, example = _WRITTEN[field["type"]]
            if text and not re.fullmatch(pattern, text):
                raise ValueError(f"{text!r} has to be written like {example}.")
            await _fill_parts(hands, target, text, field, wpm)
            return
    await hands.fill(target, text, size, wpm, typos)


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
        await hands.type(keys, wpm, 0)
    await _set(hands, target, text)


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


async def select(hands: Hands, target: Any, option: str) -> None:
    """Choose an option of a ``<select>``, or of a dropdown that a page made itself."""
    _page(hands, "select")
    call = hands.performer.call
    if hasattr(target, "element_handle"):  # A locator could match others later.
        target = await call(target.element_handle)
    inside = await call(target.evaluate_handle, _SELECT_INSIDE)
    target = inside.as_element() or target
    state = await call(target.evaluate, _READ_SELECT)
    if state is None:
        await _select_custom(hands, target, option)
        return
    index = _find(state, option)
    if state["disabled"] or not state["enabled"][index]:
        raise ValueError(f"{option!r} is disabled.")
    if (await hands.look(target)).state == "unseen":
        raise ValueError(
            f"The page hides the <select> with {option!r} and shows something else in "
            "its place. Use select or click on what people see."
        )
    if state["open"]:
        element = await call(target.evaluate_handle, "(e, i) => e.options[i]", index)
        await _click_option(hands, element.as_element())
    elif index != state["current"]:
        await _select_native(hands, target, state, index)


async def upload(hands: Hands, target: Any, files: tuple[Any, ...]) -> None:
    """Click what opens a file chooser, and choose files in it."""
    page = _page(hands, "upload")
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
        for _ in range(round(_OPENS_WITHIN / _POLL)):
            if choosers:
                break
            await hands.performer.call(page.wait_for_timeout, 1000 * _POLL)
        else:
            raise ValueError(f"Clicking {target!r} did not open a file chooser.")
        await hands.pause(*_FIND_FILE)
        await hands.performer.call(choosers[0].set_files, list(files))
    finally:
        page.remove_listener("filechooser", note)


async def _click_file_field(hands: Hands, target: Any) -> None:
    """Click what opens a file chooser, or the invisible field on top of it."""
    call = hands.performer.call
    there = not hasattr(target, "count") or await call(target.count) == 1
    if there and hasattr(target, "evaluate_handle"):
        over = (await call(target.evaluate_handle, _FILE_FIELD_OVER)).as_element()
        if over:
            with suppress(ValueError):  # It can also be below.
                await hands.click(over)
                return
    await hands.click(target)


async def _is_hidden_file_field(hands: Hands, target: Any) -> bool:
    if (await hands.look(target)).state != "unseen":
        return False
    return await hands.performer.call(target.evaluate, "e => e.type === 'file'")


def route(
    labels: list[str], usable: list[bool], current: int, target: int
) -> tuple[str, int]:
    """The fewest keys to an option: what to type, and how often to press down (or up).

    Typing goes to the next option that starts with what was typed so far.
    """
    choices = [("", _steps(usable, current, target))]
    lowercase = [label.lower() for label in labels]
    at = current
    for length in range(1, len(lowercase[target]) + 1):
        typed = lowercase[target][:length]
        # Two equal letters look for the first one again. Others have no key.
        if not typed.isascii() or (length == 2 and typed[0] == typed[1]):
            break
        first = at + 1 if length == 1 else at
        order = [(first + i) % len(labels) for i in range(len(labels))]
        at = next(i for i in order if lowercase[i].startswith(typed))
        if not usable[at]:
            break
        choices.append((typed, _steps(usable, at, target)))
    return min(choices, key=lambda choice: len(choice[0]) + abs(choice[1]))


def _steps(usable: list[bool], start: int, end: int) -> int:
    if end >= start:
        return sum(usable[start + 1 : end + 1])
    return -sum(usable[end:start])


def _page(hands: Hands, action: str) -> Any:
    device = hands.performer.device
    if not isinstance(device, PlaywrightDevice):
        raise TypeError(f"{action} needs a Playwright page.")
    return device.page


def _find(state: dict[str, Any], option: str) -> int:
    wanted = " ".join(option.split())
    for names in (state["labels"], state["values"]):
        matches = [
            i for i, name in enumerate(names) if name == wanted and state["shown"][i]
        ]
        if matches:
            return next((i for i in matches if state["enabled"][i]), matches[0])
    lowercase = [label.lower() for label in state["labels"]]
    if lowercase.count(wanted.lower()) == 1:
        return lowercase.index(wanted.lower())
    raise ValueError(f"There is no option {option!r}, only {state['labels']}.")


async def _select_native(
    hands: Hands, target: Any, state: dict[str, Any], index: int
) -> None:
    call = hands.performer.call
    if state["mac"]:
        # The list is a menu of the system there, which a browser's keys don't reach.
        await hands.move(target)
        await call(lambda: target.select_option(index=index))
        return
    usable = [a and b for a, b in zip(state["enabled"], state["shown"], strict=True)]
    typed, steps = route(state["labels"], usable, state["current"], index)
    seen = await call(target.evaluate_handle, _WATCH_SELECT)
    await hands.click(target)
    await hands.pause(*_LOOK)
    await hands.find_in_list(typed, steps)
    await hands.pause(*_CONFIRM)
    await hands.press("Enter")
    for _ in range(round(_CHOSEN_WITHIN / _POLL)):
        try:
            chosen = await call(seen.evaluate, "seen => seen.index")
        except Exception:
            if await _is_gone(hands, target):
                return  # Choosing led to another page.
            raise
        if chosen is not None:
            break
        await hands.performer.wait(_POLL)
    if chosen != index:
        await hands.press("Escape")
        await call(lambda: target.select_option(index=index))


async def _is_gone(hands: Hands, element: Any) -> bool:
    with suppress(Exception):
        return not await hands.performer.call(element.evaluate, "e => e.isConnected")
    return True


async def _select_custom(hands: Hands, target: Any, option: str) -> None:
    call = hands.performer.call
    searched = False
    if not await call(target.evaluate, _IS_OPEN):
        await hands.click(target)
    frame = await call(target.owner_frame)
    for attempt in range(round(_OPENS_WITHIN / _POLL)):
        lists = [_List(frame, _by_role)]
        if name := await call(target.evaluate, _LIST_ID):
            own = frame.locator(f'[id="{name}"]')
            if await call(own.count) and await call(own.first.evaluate, _IS_TINY):
                lists = [_List(own.first.locator("xpath=.."), _by_text)]
            elif attempt * _POLL < _NAMED_LIST_FIRST:
                lists = [_List(own, _by_role)]
            else:
                lists.insert(0, _List(own, _by_role))
        for place in lists:
            if found := await _shown(hands, place.find(option)):
                await hands.pause(*_LOOK)
                await _click_option(hands, found)
                return
        if attempt * _POLL >= _NAMED_LIST_FIRST and not searched:
            searched = True
            found, _ = await _closest(hands, lists, option)
            if found:
                await _click_option(hands, found)
                return
            if await call(target.evaluate, _TAKES_TEXT):
                await hands.fill(target, option, None, None, 0)  # It is a search.
            elif found := await _scroll_to_option(hands, lists, option):
                await _click_option(hands, found)
                return
        await hands.performer.wait(_POLL)
    found, names = await _closest(hands, lists, option)
    if found:  # The search brought it.
        await _click_option(hands, found)
        return
    others = f" It showed {names[:_NAMED]}." if names else ""
    raise ValueError(f"Clicking {target!r} showed no option {option!r}.{others}")


async def _shown(hands: Hands, options: Any) -> Any:
    """The one that people can see or scroll to. Others are for screen readers."""
    for i in reversed(range(min(await hands.performer.call(options.count), _NAMED))):
        option = options.nth(i)
        look = await hands.look(option)
        if look.state == "unseen" or (look.state == "clipped" and not look.place):
            continue
        # Those of a <select> have the same role, and the page made its own list for it.
        if not await hands.performer.call(
            option.evaluate, "e => !!e.closest('select')"
        ):
            return option
    return None


async def _closest(
    hands: Hands, lists: list[_List], option: str
) -> tuple[Any, list[str]]:
    """An option that is called so apart from case or a description, and all names."""
    wanted = " ".join(option.split()).lower()
    for place in lists:
        entries = place.place.locator(f"{_ENTRIES} >> visible=true")
        texts = await hands.performer.call(entries.evaluate_all, _READ_ENTRIES)
        lines = [[" ".join(line.split()) for line in text or []] for text in texts]
        for name in ("".join, " ".join, lambda text: text[0] if text else ""):
            fitting = [
                i for i, text in enumerate(lines) if name(text).lower() == wanted
            ]
            if len(fitting) == 1:
                return entries.nth(fitting[0]), []
        if names := [" ".join(text) for text in lines if text]:
            return None, names
    return None, []


def _by_role(place: Any, option: str) -> Any:
    return place.get_by_role("option", name=option, exact=True)


def _by_text(place: Any, option: str) -> Any:
    return place.get_by_text(option, exact=True)


@dataclass
class _List:
    """Where options are, and how to find one.

    Some dropdowns, such as those of Ant Design, have an invisible list for screen readers.
    What people see is next to it and has no role, so it is found by its text.
    """

    place: Any
    how: Callable[[Any, str], Any]

    def find(self, option: str) -> Any:
        return self.how(self.place, option)


async def _scroll_to_option(hands: Hands, lists: list[_List], option: str) -> Any:
    """Look for an option in a long list that only contains what it shows."""
    call = hands.performer.call
    for place in lists:
        area = place.place
        if place.how is _by_role:
            first = area.get_by_role("option").first
            if not await call(first.count):
                continue
            area = (await call(first.evaluate_handle, _LIST_AROUND)).as_element()
            if area is None:
                continue
        await hands.move(area)
        wanted = place.find(option).first
        for direction in (1, -1):
            before = None
            while (now := await call(area.evaluate, _SHOWN)) != before:
                before = now
                # Less than a page, so that nothing is skipped.
                notches = max(1, int(0.6 * now["height"] / NOTCH))
                await hands.scroll(direction * notches)
                await hands.performer.wait(_LIST_SETTLES)
                is_there = await call(wanted.count)
                if is_there and (await hands.look(wanted)).state != "clipped":
                    return wanted
    return None


async def _click_option(hands: Hands, option: Any) -> None:
    disabled = "e => !!e.closest('[aria-disabled=true]')"
    if await hands.performer.call(option.evaluate, disabled):
        raise ValueError(f"{option!r} is disabled.")
    await hands.click(option)
