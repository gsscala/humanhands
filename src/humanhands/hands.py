"""What a person does with a device, step by step.

Everything is written once, as coroutines. The performer decides whether they block.
"""

from __future__ import annotations

import math
import random
from contextlib import suppress
from typing import Any

from .actions import NOTCH, Button, Plan, Point, Size
from .people import Person
from .performing import Performer
from .planning import Planner
from .sight import Look, Sight

_SCROLLS = 14  # The most to get something into view.
_STUCK = 3  # How many of them may move nothing.
_TRIES = 5  # To reach something that moves.
_SETTLE = 0.2  # Seconds for a page to finish scrolling smoothly.
_SETTLES_WITHIN = 3.0
_STOPS_WITHIN = 1.0  # What moves by itself.
_STILL = 1.0  # Pixels that something may move meanwhile.
_POLL = 0.05
_PATIENCE = 2.0  # Seconds for something to appear, be uncovered, or be enabled.
_EDGE = 1.0  # Pixels. Browsers round positions, so the last one is uncertain.
_CAREFUL = 12  # Of how many movements the straightest is used within menus.
_CORNER = (24.0, 8.0)  # How large the place is where the way to a menu entry turns.
_BEFORE_TYPING = (0.1, 0.35)  # Seconds from having selected the old text.
_FOCUS_WITHIN = 1.0
_BESIDE_SIZE = (12.0, 12.0)  # How exactly to go beside a number field.

# The field that a label or a wrapper stands for.
_FIELD = """e => {
  const fields = "input:not([type=hidden]), textarea, select, [contenteditable]" +
    ":not([contenteditable=false])";
  if (e.matches(fields) || e.isContentEditable) return null;
  if (e.control) return e.control;
  const inside = e.querySelectorAll(fields);
  return inside.length === 1 ? inside[0] : null;
}"""

# What has the focus after a field was clicked, which can have been replaced since.
_FOCUS = """e => {
  let field = e.ownerDocument.activeElement;
  while (field?.shadowRoot?.activeElement) field = field.shadowRoot.activeElement;
  const state = name => ({state: name, empty: false, line: false});
  if (!field || field === e.ownerDocument.documentElement) return state("none");
  if (field.isContentEditable || e.ownerDocument.designMode === "on")
    return {...state("ready"), empty: field === e && field.textContent === ""};
  if (field === e.ownerDocument.body) return state("none");
  if (["A", "BUTTON", "SELECT", "SUMMARY"].includes(field.tagName)) return state("none");
  if (!["INPUT", "TEXTAREA"].includes(field.tagName)) return state("ready");
  const others = ["button", "checkbox", "color", "file", "image", "radio", "range",
    "reset", "submit"];
  if (others.includes(field.type)) return state("none");
  if (field.readOnly || field.disabled) return state("read-only");
  return {state: "ready", line: field.tagName === "INPUT",
    empty: field === e && field.value === "" && !field.validity?.badInput};
}"""

# Whether any key arrives. Events in an iframe that is the field itself cannot be seen.
_WATCH_KEYS = """e => {
  const win = e.ownerDocument.defaultView ?? window;
  let any = win.document.activeElement?.tagName === "IFRAME";
  const note = () => { any = true; };
  const types = ["keydown", "beforeinput", "input"];
  for (const type of types) win.addEventListener(type, note, true);
  return {stop() {
    for (const type of types) win.removeEventListener(type, note, true);
    return any;
  }};
}"""

# The number field with the focus. Turning the wheel over it changes the number.
_NUMBER = """() => {
  let field = document.activeElement;
  while (field?.shadowRoot?.activeElement) field = field.shadowRoot.activeElement;
  return field?.tagName === "INPUT" && field.type === "number" ? field : null;
}"""

# Where to go so that the field stays away from the pointer while the wheel turns, but
# the same thing is scrolled. Positions are measured from the corner of the field.
_BESIDE = """(field, [x, y, down]) => {
  const box = field.getBoundingClientRect();
  const at = (x, y) => {
    let found = document.elementFromPoint(x, y);
    while (found?.shadowRoot?.elementFromPoint(x, y) &&
           found.shadowRoot.elementFromPoint(x, y) !== found)
      found = found.shadowRoot.elementFromPoint(x, y);
    return found;
  };
  const scroller = element => {
    for (let e = element; e; e = e.assignedSlot ?? e.parentElement ??
         e.getRootNode().host)
      if (e !== document.body && e !== document.documentElement &&
          e.scrollHeight > e.clientHeight + 1 &&
          /auto|scroll/.test(getComputedStyle(e).overflowY)) return e;
    return null;
  };
  x += box.left; y += box.top;
  const own = scroller(field), under = at(x, y);
  const over = x > box.left - 2 && x < box.right + 2 &&
    y > box.top - 2 && y < box.bottom + 2;
  if (!over) {
    const passes = x > box.left - 2 && x < box.right + 2 &&
      (down ? y < box.top : y > box.bottom);
    if (!passes || !under || scroller(under) !== own) return null;
  }
  const gaps = [14, 40, 90, 160];
  const places = [
    ...gaps.flatMap(gap => [[box.right + gap, y], [box.left - gap, y]]),
    ...(over ? gaps.map(gap => [x, down ? box.bottom + gap : box.top - gap]) : []),
    ...(over ? gaps.map(gap => [x, down ? box.top - gap : box.bottom + gap]) : []),
  ];
  for (const [left, top] of places) {
    const found = at(left, top);
    if (found && !["INPUT", "IFRAME"].includes(found.tagName) &&
        scroller(found) === own)
      return [left - box.left, top - box.top];
  }
  return over ? "nowhere" : null;
}"""


class Hands:
    def __init__(
        self, performer: Performer, person: Person, rng: random.Random
    ) -> None:
        self.performer = performer
        self._device = performer.device
        self.planner = Planner(person, rng)
        self.rng = rng
        self._sight = Sight(performer)
        self._hovered: Any = None  # What we last moved to without clicking.

    async def move(self, target: Any, size: Size | None = None) -> None:
        _check_size([target], size)
        if isinstance(target, tuple):
            await self._reach(target, size)
        else:
            await self._approach(target)
            self._hovered = target

    async def click(
        self,
        target: Any,
        size: Size | None = None,
        button: Button = "left",
        count: int = 1,
    ) -> None:
        if target is not None:
            _check_size([target], size)
        if isinstance(target, tuple):
            await self._reach(target, size)
            target = None
        await self._press_on(target, button, count)

    async def drag(self, source: Any, target: Any, size: Size | None) -> None:
        _check_size([source, target], size)
        if isinstance(source, tuple):
            if not isinstance(target, tuple):
                look = await self._sight.look(target)
                if look.state not in ("clear", "covered") or not look.place:
                    raise ValueError(
                        f"{target!r} is out of sight, and scrolling to it would move "
                        "what is at the starting point. Scroll first, or drag from an "
                        "element."
                    )
            await self._reach(source, size)
        elif isinstance(target, tuple):
            await self._approach(source)
        else:
            await self._approach(source, target)
        if not isinstance(target, tuple):
            look = await self._sight.look(target)
            if not look.place:
                raise ValueError(f"{target!r} moved out of sight.")
            target, size = _aim(look)
        plan = self.planner.drag(self._device.position(), target, size)
        await self.performer.perform(plan)

    async def scroll(self, notches: int, sideways: bool = False) -> None:
        await self._leave_number(notches)
        plan = self.planner.scroll(notches, sideways=sideways)
        await self.performer.perform(plan)

    async def browse(self, notches: int) -> None:
        await self._leave_number(notches)
        await self.performer.perform(self.planner.browse(notches))

    async def _leave_number(self, notches: int) -> None:
        """Move off a number field that the wheel would change instead of scrolling."""
        call = self.performer.call
        page = getattr(self._device, "page", None)  # The desktop has none.
        for frame in getattr(page, "frames", ()):
            place = None
            with suppress(Exception):  # Frames can go away at any time.
                field = (await call(frame.evaluate_handle, _NUMBER)).as_element()
                box = await call(field.bounding_box) if field else None
                if box:
                    x, y = self._device.position()
                    pointer = [x - box["x"], y - box["y"], notches > 0]
                    place = await call(field.evaluate, _BESIDE, pointer)
            if place == "nowhere":
                raise ValueError(
                    "Scrolling here would change the number in the field that has the "
                    "focus. Click something else first."
                )
            if place:
                await self._reach(
                    (box["x"] + place[0], box["y"] + place[1]), _BESIDE_SIZE
                )

    async def type(self, text: str, wpm: float | None, typos: float) -> None:
        plan = self.planner.type(text, wpm=wpm, typos=typos)
        await self.performer.perform(plan)

    async def fill(
        self,
        target: Any,
        text: str,
        size: Size | None,
        wpm: float | None,
        typos: float,
    ) -> None:
        """Click a field and replace its text, without sending it halfway."""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if not hasattr(target, "evaluate"):
            await self.click(target, size)
            await self._replace_text(text, wpm, typos)
            return
        call = self.performer.call
        field = await call(target.evaluate_handle, _FIELD)
        target = field.as_element() or target
        for _ in range(2):
            handle = await self.click_field(target)
            focus = await self._wait_for_focus(target, handle)
            if focus["line"]:
                text = text.replace("\n", " ")  # Enter would send the form.
            arrived = await call(handle.evaluate_handle, _WATCH_KEYS)
            await self._replace_text(text, wpm, typos, empty=focus["empty"])
            if await call(arrived.evaluate, "arrived => arrived.stop()"):
                return
            if focus["empty"] and not text:
                return
        raise ValueError(f"The page got nothing of what was typed into {target!r}.")

    async def _replace_text(
        self, text: str, wpm: float | None, typos: float, *, empty: bool = False
    ) -> None:
        if not empty:
            await self.press("ControlOrMeta+a")
            await self.pause(*_BEFORE_TYPING)
            if not text:
                await self.press("Backspace")
        if text:
            plan = self.planner.type(text, wpm=wpm, typos=typos, sending=False)
            await self.performer.perform(plan)

    async def click_field(self, target: Any) -> Any:
        """Click an element, and return which one it was at that time."""
        return await self._press_on(target)

    async def _press_on(
        self, target: Any, button: Button = "left", count: int = 1
    ) -> Any:
        """Click where the pointer is, or on an element after moving there."""
        plan = self.planner.click(button, count)
        handle = None
        if target is not None:
            # Rest before the last look at it, so that it cannot move in between.
            rest = plan[0].time
            handle = await self._approach(target, enabled=True, rest=rest)
            plan = [action._replace(time=action.time - rest) for action in plan]
        await self.performer.perform(plan, brisk=count > 1)
        self._hovered = None
        return handle

    async def _wait_for_focus(self, target: Any, handle: Any) -> dict[str, Any]:
        for _ in range(round(_FOCUS_WITHIN / _POLL)):
            focus = await self.performer.call(handle.evaluate, _FOCUS)
            if focus["state"] == "ready":
                return focus
            await self.performer.wait(_POLL)
        if focus["state"] == "read-only":
            raise ValueError(f"{target!r} is read-only.")
        raise ValueError(f"Clicking {target!r} did not lead to a field to type in.")

    async def press(self, shortcut: str) -> None:
        await self.performer.perform(self.planner.press(shortcut))

    async def pause(self, shortest: float, longest: float) -> None:
        """Take a moment, as people do before what comes next."""
        await self.performer.wait(
            self.rng.uniform(shortest, longest) / self.performer.speed
        )

    async def find_in_list(self, typed: str, steps: int) -> None:
        """Go to an option of an open list by typing, then with the arrow keys."""
        await self.performer.perform(self.planner.find(typed, steps), brisk=True)

    async def _reach(
        self, target: Point, size: Size, *, carefully: bool = False
    ) -> None:
        """Move somewhere, ``carefully`` if leaving the straight way closes a menu."""
        start = self._device.position()
        plans = [
            self.planner.move(start, target, size)
            for _ in range(_CAREFUL if carefully else 1)
        ]
        plan = (
            min(plans, key=lambda plan: _detour(start, plan)) if carefully else plans[0]
        )
        await self.performer.perform(plan)

    async def _approach(
        self, *elements: Any, enabled: bool = False, rest: float = 0.0
    ) -> Any:
        """Move to the first of these, once all are in sight. Return its handle.

        It can move or be covered while the pointer is on its way.
        """
        restless = False
        for attempt in range(_TRIES):
            if attempt and self._hovered is not None:
                await self._open_again(elements[0])
            look = (await self.bring_into_view(*elements, enabled=enabled))[0]
            if look.via:
                await self._reach(look.via, _CORNER, carefully=True)
            await self._reach(*_aim(look), carefully=look.via is not None)
            await self.performer.wait(rest / self.performer.speed)
            if look.handle is None:
                return None
            # Its text can change when the pointer is over it, so don't search again.
            after = await self._sight.look(look.handle, self._device.position())
            if not restless:
                after, restless = await self._wait_until_still(look, after)
            if after.over:
                return look.handle
        raise ValueError(f"{elements[0]!r} keeps moving away.")

    async def _wait_until_still(self, before: Look, now: Look) -> tuple[Look, bool]:
        """Between pressing and releasing the button, what slides in would slip away.

        Return the last look, and whether it never stops. If so, it has to be caught.
        """
        for _ in range(round(_STOPS_WITHIN / _POLL)):
            if now.state != "clear" or math.dist(before.center, now.center) < _STILL:
                return now, False
            await self.performer.wait(_POLL)
            before = now
            now = await self._sight.look(now.handle, self._device.position())
        return now, True

    async def _open_again(self, entry: Any) -> None:
        """A menu closes if the pointer leaves it, so go back to what opened it."""
        gone = hasattr(entry, "count") and not await self.performer.call(entry.count)
        if gone or (await self._sight.look(entry)).state == "unseen":
            opener, self._hovered = self._hovered, None
            await self.move(opener)

    async def bring_into_view(
        self, *elements: Any, enabled: bool = False
    ) -> list[Look]:
        """Scroll until all are visible at once, and wait until they can be used.

        Only the first has to be uncovered (and ``enabled``). Others are where something
        is dropped, which pages often cover.
        """
        waited, stuck, scrolls = 0.0, 0, 0
        while True:
            looks = [
                await self._sight.look(element, self._device.position())
                for element in elements
            ]
            hidden = [
                (element, look)
                for element, look in zip(elements, looks, strict=True)
                if look.state != "clear"
                and not (
                    look is not looks[0] and look.place and look.state == "covered"
                )
            ]
            if not hidden:
                if not (enabled and looks[0].disabled):
                    return looks
                hidden = [(elements[0], looks[0])]
            element, look = hidden[0]
            aside = look.state == "covered" and not look.wide and waited > _PATIENCE / 5
            if look.state in ("scroll", "page") or (aside and scrolls < _SCROLLS / 2):
                if stuck >= _STUCK or scrolls >= _SCROLLS:
                    if look.state != "covered":
                        break
                else:
                    before = look.center
                    if look.state == "scroll" or look.aside:
                        await self._scroll_inside(look, 1 + stuck)
                    elif not await self._scroll_page(
                        [look] if look.inner else looks, 1 + stuck
                    ):
                        break
                    after = await self._settle(element)
                    scrolls += 1
                    stuck = 0 if math.dist(before, after) > _STILL else stuck + 1
                    continue
            if waited >= _PATIENCE:
                raise ValueError(f"{element!r} {_problem(look)}")
            await self.performer.wait(2 * _POLL)
            waited += 2 * _POLL
        names = " and ".join(map(repr, elements))
        together = " together" if len(elements) > 1 else ""
        raise ValueError(f"{names} could not be scrolled into view{together}.")

    async def look(self, element: Any) -> Look:
        return await self._sight.look(element)

    async def _settle(self, element: Any) -> Point:
        """Wait until scrolling is over. Return where the element is then."""
        await self.performer.wait(_SETTLE)
        last = (await self._sight.look(element)).center
        if not hasattr(element, "evaluate"):
            return last
        for _ in range(round(_SETTLES_WITHIN / _POLL)):
            await self.performer.wait(_POLL)
            now = (await self._sight.look(element)).center
            if math.dist(last, now) < _STILL:
                break
            last = now
        return now

    async def _scroll_inside(self, look: Look, effort: int) -> None:
        """Turn the wheel over the list, panel, or iframe that something is in."""
        (x, y), (width, height) = look.place
        at_x, at_y = self._device.position()
        if abs(at_x - x) >= width / 2 or abs(at_y - y) >= height / 2:
            await self._reach(*_aim(look))
        across, down = look.beyond
        if down:
            await self.scroll(_notches(effort * down))
        if across:
            await self.scroll(_notches(effort * across), sideways=True)

    async def _scroll_page(self, looks: list[Look], effort: int) -> bool:
        """Scroll towards showing all of these, unless they are too far apart."""
        width, height = await self.performer.viewport()
        across = [look.center[0] for look in looks]
        down = [look.center[1] for look in looks]
        if max(down) - min(down) > height or max(across) - min(across) > width:
            return False
        sideways = min(across) < 0 or max(across) > width
        if not sideways or min(down) < 0 or max(down) > height:
            await self.scroll(_notches(effort * self._beyond(down, height)))
        if sideways:
            beyond = self._beyond(across, width)
            await self.scroll(_notches(effort * beyond), sideways=True)
        return True

    def _beyond(self, positions: list[float], length: float) -> float:
        """How far to scroll to have all positions in a window of this length."""
        first, last = min(positions), max(positions)
        # Stop with them somewhere in the middle half of the page, or closer to its
        # middle if they need the room. The wheel can be off by half a notch.
        edge = max(length / 4, (last - first + NOTCH) / 2)
        edge = min(edge, length / 2)
        return (first + last) / 2 - self.rng.uniform(edge, length - edge)


def _detour(start: Point, plan: Plan) -> float:
    """How far a movement gets from the straight line to its end."""
    points = [action.arguments for action in plan]
    if not points:
        return 0.0
    (x, y), (end_x, end_y) = start, points[-1]
    length = math.dist(start, points[-1]) or 1.0
    return max(
        abs((end_x - x) * (b - y) - (end_y - y) * (a - x)) / length for a, b in points
    )


def _aim(look: Look) -> tuple[Point, Size]:
    center, size = look.place
    return center, _without_edge(size)


def _problem(look: Look) -> str:
    if look.state == "covered":
        return f"is covered by {look.by}."
    if look.state == "clipped":
        return f"is in a part of {look.by} that is not shown."
    return "is not visible." if look.state == "unseen" else "is disabled."


def _without_edge(size: tuple[float, float]) -> Size:
    """Leave out the outermost pixels, which can belong to what is next to it."""
    width, height = size
    return max(width / 2, width - 2 * _EDGE), max(height / 2, height - 2 * _EDGE)


def _notches(pixels: float) -> int:
    """At least one, in the right direction."""
    return round(pixels / NOTCH) or (1 if pixels > 0 else -1)


def _check_size(targets: list[Any], size: Size | None) -> None:
    """Points need a size, which elements have themselves."""
    has_point = any(isinstance(target, tuple) for target in targets)
    if has_point and size is None:
        raise TypeError("A point needs a size: how large is what you aim for?")
    if not has_point and size is not None:
        raise TypeError("The size of an element is measured, so leave it out.")
