"""Choose an option of a ``<select>``, or of a dropdown that a page made itself."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from .actions import NOTCH
from .devices import is_locator
from .fields import fill_text
from .hands import Hands
from .performing import POLL
from .scripts import script

# Seconds.
_OPENS_WITHIN = 5.0  # A list, after the click.
_NAMED_LIST_FIRST = 1.0  # How long to wait for the list a dropdown says is its own.
_CHOSEN_WITHIN = 1.0  # An option, after pressing Enter.
_LIST_SETTLES = 0.2
_LOOK = (0.3, 0.8)  # Finding the option in a list.
_CONFIRM = (0.15, 0.4)

# Some dropdowns are menus.
_ENTRIES = """:is([role=option], [role=menuitem], [role=menuitemradio])\
:not(nav *, header *, [role=navigation] *, [role=menubar] *, select *)"""
_NAMED = 20  # Options that a message tells.

_READ_SELECT = script("read_select")
_SELECT_INSIDE = script("select_inside")
_OPTION_AT = script("option_at")
_WATCH_SELECT = script("watch_select")
_CHOSEN_INDEX = script("chosen_index")
_IS_CONNECTED = script("is_connected")
_IS_OPEN = script("is_open")
_LIST_ID = script("list_id")
_IS_TINY = script("is_tiny")
_IS_IN_SELECT = script("is_in_select")
_IS_DISABLED = script("is_disabled")
_READ_ENTRIES = script("read_entries")
_TAKES_TEXT = script("takes_text")
_LIST_AROUND = script("list_around")
_SHOWN = script("shown")


async def select(hands: Hands, target: Any, option: str) -> None:
    """Choose an option of a ``<select>``, or of a dropdown that a page made itself."""
    hands.performer.page_for("select")
    call = hands.performer.call
    if is_locator(target):  # A locator could match others later.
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
        element = await call(target.evaluate_handle, _OPTION_AT, index)
        await _click_option(hands, element.as_element())
    elif index != state["current"]:
        await _select_native(hands, target, state, index)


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
    for _ in range(round(_CHOSEN_WITHIN / POLL)):
        try:
            chosen = await call(seen.evaluate, _CHOSEN_INDEX)
        except Exception:
            if await _is_gone(hands, target):
                return  # Choosing led to another page.
            raise
        if chosen is not None:
            break
        await hands.performer.wait(POLL)
    if chosen != index:
        await hands.press("Escape")
        await call(lambda: target.select_option(index=index))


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


async def _is_gone(hands: Hands, element: Any) -> bool:
    with suppress(Exception):
        return not await hands.performer.call(element.evaluate, _IS_CONNECTED)
    return True


async def _select_custom(hands: Hands, target: Any, option: str) -> None:
    call = hands.performer.call
    if not await call(target.evaluate, _IS_OPEN):
        await hands.click(target)
    await _click_option(hands, await _find_custom(hands, target, option))


async def _find_custom(hands: Hands, target: Any, option: str) -> Any:
    """Wait for an option, and after a while also search for it as people would."""
    frame = await hands.performer.call(target.owner_frame)
    searched = False
    for attempt in range(round(_OPENS_WITHIN / POLL)):
        waited = attempt * POLL >= _NAMED_LIST_FIRST
        lists = await _lists(hands, target, frame, waited=waited)
        for place in lists:
            if found := await _shown(hands, place.find(option)):
                await hands.pause(*_LOOK)
                return found
        if waited and not searched:
            searched = True
            if found := await _search(hands, target, lists, option):
                return found
        await hands.performer.wait(POLL)
    found, names = await _closest(hands, lists, option)
    if found:  # The search brought it.
        return found
    others = f" It showed {names[:_NAMED]}." if names else ""
    raise ValueError(f"Clicking {target!r} showed no option {option!r}.{others}")


async def _lists(hands: Hands, target: Any, frame: Any, *, waited: bool) -> list[_List]:
    """Where the options of a dropdown can be, with the best place first."""
    call = hands.performer.call
    anywhere = _List(frame, _by_role)
    name = await call(target.evaluate, _LIST_ID)
    if not name:
        return [anywhere]
    own = frame.locator(f'[id="{name}"]')
    if await call(own.count) and await call(own.first.evaluate, _IS_TINY):
        return [_List(own.first.locator("xpath=.."), _by_text)]
    named = _List(own, _by_role)
    return [named, anywhere] if waited else [named]


async def _search(hands: Hands, target: Any, lists: list[_List], option: str) -> Any:
    """Look for an option under a similar name, by typing it, or further down."""
    found, _ = await _closest(hands, lists, option)
    if found:
        return found
    if await hands.performer.call(target.evaluate, _TAKES_TEXT):
        await fill_text(hands, target, option)  # What that brings is seen later.
        return None
    return await _scroll_to_option(hands, lists, option)


async def _shown(hands: Hands, options: Any) -> Any:
    """The one that people can see or scroll to. Others are for screen readers."""
    for i in reversed(range(min(await hands.performer.call(options.count), _NAMED))):
        option = options.nth(i)
        look = await hands.look(option)
        if look.state == "unseen" or (look.state == "clipped" and not look.place):
            continue
        # Those of a <select> have the same role, and the page made its own list for it.
        if not await hands.performer.call(option.evaluate, _IS_IN_SELECT):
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


def _by_role(place: Any, option: str) -> Any:
    return place.get_by_role("option", name=option, exact=True)


def _by_text(place: Any, option: str) -> Any:
    return place.get_by_text(option, exact=True)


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
    if await hands.performer.call(option.evaluate, _IS_DISABLED):
        raise ValueError(f"{option!r} is disabled.")
    await hands.click(option)
