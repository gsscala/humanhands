"""What a person does with a device, step by step.

Everything is written once, as coroutines. The performer decides whether they block.
"""

from __future__ import annotations

import math
import random
import re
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
_ROOM = 60.0  # Pixels of the window that are enough to click something in.
_FAR = 8000.0  # Pixels at which people stop turning the wheel.
_CAREFUL = 12  # Of how many movements the straightest is used within menus.
_CORNER = (24.0, 8.0)  # How large the place is where the way to a menu entry turns.
_BEFORE_TYPING = (0.1, 0.35)  # Seconds from having selected the old text.
_FOCUS_WITHIN = 1.0
_BESIDE_SIZE = (12.0, 12.0)  # How exactly to go beside something.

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


# Where to turn the wheel so that it scrolls what an element is in, rather than another
# list, an iframe, or a map that the pointer is over. Null if the pointer can stay.
#   avoid  whether to leave what is under the pointer in any case, as nothing scrolled
_GROUND = """(e, {pointer, area: [left, top, right, bottom], sideways, avoid}) => {
  const up = n => n.assignedSlot ?? n.parentElement ?? n.getRootNode().host;
  const holds = (a, n) => { for (; n; n = up(n)) if (n === a) return true; return false; };
  const at = ([x, y]) => {
    let found = document.elementFromPoint(x, y);
    for (let inner; (inner = found?.shadowRoot?.elementFromPoint(x, y)) && inner !== found;)
      found = inner;
    return found;
  };
  const takes = n => {
    for (; n && n !== document.body && n !== document.documentElement; n = up(n)) {
      if (n.tagName === "IFRAME") return true;
      if (holds(n, e)) return false;
      const style = getComputedStyle(n);
      if (sideways ? n.scrollWidth > n.clientWidth + 1 && /auto|scroll/.test(style.overflowX)
          : n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(style.overflowY))
        return true;
    }
    return false;
  };
  const under = at(pointer);
  if (!under || (!avoid && !takes(under))) return null;
  let whole = under;
  while (up(whole) && !holds(up(whole), e)) whole = up(whole);
  const line = (from, to) => [6, ...[.1, .2, .3, .4, .5, .6, .7, .8, .9].map(
    share => share * (to - from)), to - from - 6].map(length => from + length);
  const far = ([x, y]) => Math.hypot(x - pointer[0], y - pointer[1]);
  const places = line(left, right).flatMap(x => line(top, bottom).map(y => [x, y]))
    .sort((a, b) => far(a) - far(b));
  // Better where nothing that takes the wheel is about to slide under the pointer.
  const lane = ([x, y]) => sideways ? line(left, right).map(x => [x, y])
    : line(top, bottom).map(y => [x, y]);
  for (const leave of [whole, under]) {
    const lets = found => !holds(leave, found) && !takes(found) &&
      !(found.tagName === "INPUT" && found.type === "number");
    // With some room, as nobody hits a point exactly.
    const free = ([x, y]) => at([x, y]) && [[0, 0], [-8, 0], [8, 0], [0, -8], [0, 8]]
      .map(([across, down]) => at([x + across, y + down])).every(n => !n || lets(n));
    const fine = places.filter(free);
    if (fine.length) return fine.find(place => lane(place).every(free)) ?? fine[0];
  }
  return null;
}"""

# The key that brings a position closer, if keys scroll the page and do nothing else.
_SCROLL_KEY = """([y, stuck]) => {
  const focus = document.activeElement;
  if (focus && !["BODY", "HTML", "A", "BUTTON"].includes(focus.tagName)) return null;
  if (stuck) return y > 0 ? "PageDown" : "PageUp";
  const root = document.scrollingElement ?? document.documentElement;
  const rest = y > 0 ? root.scrollHeight - root.scrollTop - y : root.scrollTop + y;
  if (rest > Math.abs(y) / 4) return null;
  return y > 0 ? "End" : "Home";
}"""

_IS_LOCKED = """() => Math.max(document.documentElement.scrollHeight,
  document.body.scrollHeight) > innerHeight + 1 &&
  [document.documentElement, document.body].some(e => {
    const {overflowY, position} = getComputedStyle(e);
    return ["hidden", "clip"].includes(overflowY) || position === "fixed";
  })"""

# What a field takes other than text.
_KIND = """e => e.tagName === "SELECT" ? "select" : e.tagName !== "INPUT" ? "" :
  ["checkbox", "radio"].includes(e.type) ? "click" : e.type"""
_NUMBER_TEXT = re.compile(r"[-+]?[\d.,\s]*\d[.,]?([eE][-+]?\d+)?")


class Hands:
    def __init__(
        self, performer: Performer, person: Person, rng: random.Random
    ) -> None:
        self.performer = performer
        self._device = performer.device
        self.planner = Planner(person, rng)
        self.rng = rng
        self._sight = Sight(performer)
        self._turns_down = False  # To go sideways.
        self._hovered: list[Any] = []  # What we moved to since the last click.

    async def move(self, target: Any, size: Size | None = None) -> None:
        _check_size([target], size)
        if isinstance(target, tuple):
            await self._reach(target, size)
        else:
            await self._approach(target)
            self._hovered.append(target)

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
        frame = getattr(page, "main_frame", None)
        while frame:  # Only where the focus is. Others may never load, and never reply.
            place = inside = None
            with suppress(Exception):  # Frames can go away at any time.
                field = (await call(frame.evaluate_handle, _NUMBER)).as_element()
                box = await call(field.bounding_box) if field else None
                if box:
                    x, y = self._device.position()
                    pointer = [x - box["x"], y - box["y"], notches > 0]
                    place = await call(field.evaluate, _BESIDE, pointer)
                focus = await call(frame.evaluate_handle, "document.activeElement")
                if focused := focus.as_element():
                    inside = await call(focused.content_frame)
            if place == "nowhere":
                raise ValueError(
                    "Scrolling here would change the number in the field that has the "
                    "focus. Click something else first."
                )
            if place:
                await self._reach(
                    (box["x"] + place[0], box["y"] + place[1]), _BESIDE_SIZE
                )
            frame = inside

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
        kind = await call(target.evaluate, _KIND)
        if kind in ("select", "click"):  # A click could already change it.
            raise ValueError(f"{target!r} takes no text. Use {kind} for it.")
        if kind == "number" and text and not _NUMBER_TEXT.fullmatch(text.strip()):
            raise ValueError(f"{target!r} only takes a number, not {text!r}.")
        for _ in range(2):
            handle = await self.click_field(target)
            focus = await self._wait_for_focus(target, handle)
            if focus["line"]:
                # Enter would send the form, and Tab would leave the field.
                text = text.replace("\n", " ").replace("\t", " ")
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
        self._hovered.clear()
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
            if self._hovered:  # It can also have closed since then.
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
        """A menu closes if the pointer leaves it, so go back to what opened it.

        That can be in a menu itself, which closed as well.
        """
        if await self._is_there(entry):
            return
        openers, self._hovered = self._hovered, []
        for first in reversed(range(len(openers))):
            if first == 0 or await self._is_there(openers[first]):
                break
        for opener in openers[first:]:
            await self.move(opener)

    async def _is_there(self, element: Any) -> bool:
        if hasattr(element, "count") and not await self.performer.call(element.count):
            return False
        return (await self._sight.look(element)).state != "unseen"

    async def bring_into_view(
        self, *elements: Any, enabled: bool = False
    ) -> list[Look]:
        """Scroll until all are visible at once, and wait until they can be used.

        Only the first has to be uncovered (and ``enabled``). Others are where something
        is dropped, which pages often cover.
        """
        waited, stuck, scrolls = 0.0, 0, 0
        self._turns_down = left = fixed = False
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
            if look.hovered and not left and waited > 0:  # Menus close behind us.
                left = True
                window = (0, 0, *await self.performer.viewport())
                await self._find_ground(look, window, sideways=False, stuck=1)
            if look.state == "clipped" and look.place and not fixed:
                await self._scroll_inside(look, 0)
                await self._settle(element)
                scrolls += 1
                now = (await self._sight.look(element)).beyond
                moved = math.dist(look.beyond, now) > _STILL
                fixed = not moved or scrolls >= _SCROLLS
                continue
            aside = look.state == "covered" and not look.wide and waited > _PATIENCE / 5
            if look.state in ("scroll", "page") or (aside and scrolls < _SCROLLS / 2):
                if stuck >= _STUCK or scrolls >= _SCROLLS:
                    if look.state != "covered":
                        break
                else:
                    before = look.center
                    if look.state == "scroll" or look.aside:
                        await self._scroll_inside(look, stuck)
                    elif aside and await self._scroll_clear(look, stuck):
                        pass
                    elif not await self._scroll_page(
                        [look] if look.inner else looks, stuck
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
        page = getattr(self._device, "page", None)
        reason = ""
        with suppress(Exception):
            if await self.performer.call(page.evaluate, _IS_LOCKED):
                reason = (
                    " The page is kept from scrolling, as it is while a dialog, menu, or "
                    "cookie banner is open. Answer that first."
                )
        raise ValueError(f"{names} could not be scrolled into view{together}.{reason}")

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

    async def _find_ground(
        self, look: Look, area: Any, *, sideways: bool, stuck: int
    ) -> None:
        """Go where the wheel scrolls what this is in, if it does not do so here."""
        call = self.performer.call
        place = None
        with suppress(Exception):  # Without it, the wheel is turned where we are.
            outer = await self._sight.outermost(look.handle)
            place = await call(
                outer.evaluate,
                _GROUND,
                {
                    "pointer": self._device.position(),
                    "area": area,
                    "sideways": sideways,
                    "avoid": stuck > 0,
                },
            )
        if place:
            await self._reach(tuple(place), _BESIDE_SIZE)

    async def _scroll_inside(self, look: Look, stuck: int) -> None:
        """Turn the wheel over the list, panel, or iframe that something is in."""
        effort = 1 + stuck
        (x, y), (width, height) = look.place
        at_x, at_y = self._device.position()
        if abs(at_x - x) >= width / 2 or abs(at_y - y) >= height / 2:
            await self._reach(*_aim(look))
        across, down = look.beyond
        if look.top:
            area = x - width / 2, y - height / 2, x + width / 2, y + height / 2
            await self._find_ground(look, area, sideways=not down, stuck=stuck)
        if down:
            await self.scroll(_notches(effort * down))
        if across:
            await self.scroll(_notches(effort * across), sideways=True)

    async def _scroll_clear(self, look: Look, stuck: int) -> bool:
        """Scroll something to the larger part of the window that a banner leaves."""
        if not look.cover:
            return False
        _, height = await self.performer.viewport()
        _, top, _, bottom = look.cover
        middle = top / 2 if top > height - bottom else (bottom + height) / 2
        if max(top, height - bottom) < _ROOM:
            return False
        effort = 1 + stuck
        await self.scroll(_notches(effort * (look.center[1] - middle)))
        return True

    async def _scroll_page(self, looks: list[Look], stuck: int) -> bool:
        """Scroll towards showing all of these, unless they are too far apart."""
        effort = 1 + stuck
        if stuck:  # Some pages go sideways when the wheel turns down.
            self._turns_down = not self._turns_down
            effort = stuck
        width, height = await self.performer.viewport()
        across = [look.center[0] for look in looks]
        down = [look.center[1] for look in looks]
        if max(down) - min(down) > height or max(across) - min(across) > width:
            return False
        sideways = min(across) < 0 or max(across) > width
        await self._find_ground(
            looks[0], (0, 0, width, height), sideways=sideways, stuck=stuck
        )
        page = getattr(self._device, "page", None)
        # The keyboard is quicker for a long way, and works if something that fills the
        # window takes the wheel.
        far = min(down) < -_FAR or max(down) > height + _FAR
        keys = hasattr(page, "evaluate") and not sideways
        if keys and (stuck > 1 or (far and not stuck)):
            place = down[0], stuck > 1
            if key := await self.performer.call(page.evaluate, _SCROLL_KEY, place):
                await self.press(key)
                return True
        if not sideways or min(down) < 0 or max(down) > height:
            await self.scroll(_notches(effort * self._beyond(down, height)))
        if sideways:
            beyond = self._beyond(across, width)
            await self.scroll(_notches(effort * beyond), sideways=not self._turns_down)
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
    if look.ignores:
        if look.disabled:
            return "is disabled."
        return "takes no clicks now. The page made it inert, such as while it is busy."
    if look.state == "covered":
        return f"is covered by {look.by}."
    if look.state == "clipped":
        return f"is in a part of {look.by} that is not shown."
    if look.state == "unseen":
        return f"is in {look.by}." if look.by else "is not visible."
    return "is disabled."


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
