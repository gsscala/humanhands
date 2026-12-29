"""Dropdowns and file choosers, whose windows a page cannot see into."""

from __future__ import annotations

import os
from contextlib import suppress
from typing import Any

from .devices import PlaywrightDevice
from .hands import Hands, visible_part, without_edge

# Seconds.
_OPENS_WITHIN = 5.0  # A list or a file chooser, after the click.
_NAMED_LIST_FIRST = 1.0  # How long to wait for the list a dropdown says is its own.
_CHOSEN_WITHIN = 1.0  # An option, after pressing Enter.
_POLL = 0.05
_LOOK = (0.3, 0.8)  # Finding the option in a list.
_CONFIRM = (0.15, 0.4)
_FIND_FILE = (1.0, 2.5)

_ATTEMPTS = 12  # To scroll a list to an option.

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
_SCROLLER = """e => {
  for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
    if (p.scrollHeight > p.clientHeight + 1 &&
        /auto|scroll/.test(getComputedStyle(p).overflowY)) return p;
  return null;
}"""


_BORDERS = "e => [e.clientTop, e.offsetHeight - e.clientHeight - e.clientTop]"


async def select(hands: Hands, target: Any, option: str) -> None:
    """Choose an option of a ``<select>``, or of a dropdown that a page made itself."""
    _page(hands, "select")
    call = hands.performer.call
    if hasattr(target, "element_handle"):  # A locator could match others later.
        target = await call(target.element_handle)
    state = await call(target.evaluate, _READ_SELECT)
    if state is None:
        await _select_custom(hands, target, option)
        return
    index = _find(state, option)
    if state["disabled"] or not state["enabled"][index]:
        raise ValueError(f"{option!r} is disabled.")
    if state["open"]:
        element = await call(target.evaluate_handle, "(e, i) => e.options[i]", index)
        await _click_in_list(hands, element.as_element())
    elif index != state["current"]:
        await _select_native(hands, target, state, index)


async def upload(hands: Hands, target: Any, files: tuple[Any, ...]) -> None:
    """Click what opens a file chooser, and choose files in it."""
    page = _page(hands, "upload")
    if not files:
        raise TypeError("Which files? None were given.")
    for file in files:
        if not os.path.isfile(file):
            raise FileNotFoundError(f"There is no file {os.fspath(file)!r}.")
    choosers: list[Any] = []

    def note(chooser: Any) -> None:
        choosers.append(chooser)

    page.on("filechooser", note)  # While somebody listens, no window opens.
    try:
        await hands.click(target)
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
    if not await call(target.evaluate, _IS_OPEN):
        await hands.click(target)
    frame = await call(target.owner_frame)
    for attempt in range(round(_OPENS_WITHIN / _POLL)):
        places = [frame]
        if name := await call(target.evaluate, _LIST_ID):
            own = frame.locator(f'[id="{name}"]')
            places = [own] if attempt * _POLL < _NAMED_LIST_FIRST else [own, frame]
        for place in places:
            options = place.get_by_role("option", name=option, exact=True)
            if await call(options.count):
                await hands.pause(*_LOOK)
                element = await call(options.first.element_handle)
                await _click_in_list(hands, element)
                return
        await hands.performer.wait(_POLL)
    raise ValueError(f"Clicking {target!r} showed no option {option!r}.")


async def _click_in_list(hands: Hands, option: Any) -> None:
    """Click an option, after turning the wheel over its list if it is further down."""
    call = hands.performer.call
    if await call(option.evaluate, "e => !!e.closest('[aria-disabled=true]')"):
        raise ValueError(f"{option!r} is disabled.")
    scroller = (await call(option.evaluate_handle, _SCROLLER)).as_element()
    if scroller:
        for _ in range(_ATTEMPTS):
            (_, y), _ = await hands.measure(option)
            (_, middle), (_, height) = await hands.measure(scroller)
            if abs(y - middle) < height / 2:
                break
            await hands.scroll_over(scroller, y - middle)
        else:
            raise ValueError(f"The list could not be scrolled to {option!r}.")
        # The list can hide a part of the option, where a click would miss it.
        await hands.bring_into_view(option)
        (_, middle), (_, height) = await hands.measure(scroller)
        above, below = await call(scroller.evaluate, _BORDERS)
        top, bottom = middle - height / 2 + above, middle + height / 2 - below
        place = await hands.measure(option)
        center, size = visible_part(*place, top, bottom)
        await hands.click(center, without_edge(size))
    else:
        await hands.click(option)
