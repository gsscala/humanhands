"""See where to aim for something, and what is in the way.

Everything about an element is read at once, in its own document. If that is an iframe,
the documents around it are asked as well, and all positions are converted to the page's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .actions import Point, Size
from .performing import Performer

Box = tuple[float, float, float, float]  # Left, top, right, and bottom.

_NOWHERE: Box = (0.0, 0.0, -1.0, -1.0)

# Looks at an element from inside its document. All positions are relative to its window.
#   limits   what of the window can be seen
#   point    what to bring into sight, if not the element's own center
#   pointer  where the mouse is
#   framed   whether the document is that of an iframe
#   anywhere  whether any visible part will do, even if the center is out of sight
_LOOK = """(e, {limits, point, pointer, framed, anywhere}) => {
  const doc = e.ownerDocument, win = doc.defaultView;
  if (!e.isConnected || !win) return {state: "unseen"};
  const up = n => n.assignedSlot ?? n.parentElement ?? n.getRootNode?.().host;
  const holds = (a, n) => { for (; n; n = up(n)) if (n === a) return true; return false; };
  const cut = (a, b) => [Math.max(a[0], b[0]), Math.max(a[1], b[1]),
    Math.min(a[2], b[2]), Math.min(a[3], b[3])];
  const room = b => Math.min(b[2] - b[0], b[3] - b[1]);
  const area = b => room(b) <= 0 ? 0 : (b[2] - b[0]) * (b[3] - b[1]);
  const middle = b => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
  const within = ([x, y], b) => b[0] <= x && x <= b[2] && b[1] <= y && y <= b[3];
  const edges = r => [r.left, r.top, r.right, r.bottom];
  const under = ([x, y]) => {
    let t = doc.elementFromPoint(x, y);
    while (t?.shadowRoot) {
      const inner = t.shadowRoot.elementFromPoint(x, y);
      if (!inner || inner === t) break;
      t = inner;
    }
    return t;
  };

  const CONTROL = "a[href], button, input, select, textarea, summary, [role=button], " +
    "[role=link], [role=checkbox], [role=switch], [contenteditable='']," +
    "[contenteditable=true]";
  // Links that wrap have several boxes. Others have none, but their children do.
  const boxes = n => {
    if (win.getComputedStyle(n).visibility !== "visible") return [];
    const own = [...n.getClientRects()].map(edges).filter(b => area(b) > 0);
    return own.length ? own : [...n.children].flatMap(boxes);
  };
  const largest = list => list.reduce((a, b) => area(b) > area(a) ? b : a);
  const labels = e.tagName === "INPUT" ? [...e.labels ?? []] : [];
  // Checkboxes are often hidden, with a label in their place.
  let start = e, places = boxes(e);
  const map = e.tagName === "AREA" && e.closest("map");
  if (map) places = [...doc.images].filter(i => i.useMap === "#" + map.name).flatMap(boxes);
  const drawn = places.length && room(largest(places)) > 2;
  if (!drawn && labels.some(l => boxes(l).length)) {
    start = labels.find(l => boxes(l).length);
    places = boxes(start);
  }
  if (!drawn && start === e && ["INPUT", "TEXTAREA"].includes(e.tagName)) {
    // Dropdowns often hide the field in a box that takes the clicks.
    for (let n = up(e); n && n !== doc.body; n = up(n)) {
      if ([...n.querySelectorAll(CONTROL)].some(other => other !== e)) break;
      const box = boxes(n).length ? largest(boxes(n)) : [0, 0, 0, 0];
      if (room(box) <= 10) continue;
      if (box[3] - box[1] <= 120) [start, places] = [n, [box]];
      break;
    }
  }
  if (!places.length) {
    const r = e.getBoundingClientRect();
    if (!e.getClientRects().length || win.getComputedStyle(e).visibility !== "visible")
      return {state: "unseen"};
    places = [[r.left, r.top, Math.max(r.right, r.left + 1), Math.max(r.bottom, r.top + 1)]];
  }
  const center = point ?? middle(largest(places));

  const describe = n => {
    const names = [n.id && `id="${n.id}"`,
      typeof n.className === "string" && n.className && `class="${n.className.trim()}"`];
    const text = (n.innerText ?? "").trim().replace(/\\s+/g, " ");
    return ("<" + [n.localName, ...names.filter(Boolean)].join(" ")).slice(0, 80) + ">" +
      (text && ` (${text.slice(0, 50)}${text.length > 50 ? "..." : ""})`);
  };

  // What hides parts of it, from the inside out. Absolute and fixed elements stay where
  // they are when something scrolls that does not position them.
  const around = [];
  let {position} = win.getComputedStyle(start);
  for (let p = up(start); p && p !== doc.body && p !== doc.documentElement; p = up(p)) {
    const style = win.getComputedStyle(p);
    const moved = style.transform !== "none";
    if (position === "absolute" && style.position === "static" && !moved) continue;
    if (position === "fixed" && !moved) continue;
    position = style.position;
    if (style.overflowX === "visible" && style.overflowY === "visible") continue;
    if (["inline", "contents"].includes(style.display)) continue;
    const r = p.getBoundingClientRect();
    let inside = edges(r);
    if (p.offsetWidth) {
      const [x, y] = [r.width / p.offsetWidth, r.height / p.offsetHeight];
      const [left, top] = [r.left + p.clientLeft * x, r.top + p.clientTop * y];
      inside = [left, top, left + p.clientWidth * x, top + p.clientHeight * y];
    }
    const turns = overflow => /auto|scroll/.test(overflow);
    around.push({p, inside,
      across: turns(style.overflowX) && p.scrollWidth > p.clientWidth + 1,
      down: turns(style.overflowY) && p.scrollHeight > p.clientHeight + 1});
  }

  const beyond = ([x, y], b) => [
    x < b[0] || x > b[2] ? x - (b[0] + b[2]) / 2 : 0,
    y < b[1] || y > b[3] ? y - (b[1] + b[3]) / 2 : 0];
  const view = [0, 0, win.innerWidth, win.innerHeight];
  let wanted = center, pending = null;
  for (const [i, {p, inside, across, down}] of anywhere ? [] : around.entries()) {
    if (within(wanted, inside)) continue;
    const by = beyond(wanted, inside);
    if ((by[0] && !across) || (by[1] && !down))
      return {state: "clipped", center, by: describe(p)};
    const seen = around.slice(i + 1).reduce((b, o) => cut(b, o.inside), cut(inside, limits));
    if (room(seen) >= Math.min(20, room(inside)))
      return {state: "scroll", center, over: seen, beyond: by};
    // Bring the list itself into sight first.
    pending ??= {over: seen, beyond: by};
    wanted = middle(inside);
  }
  if (!anywhere && !within(wanted, view)) {
    if (!framed) return {state: "page", center: wanted, pending};
    const root = doc.scrollingElement ?? doc.documentElement;
    if (root.scrollHeight > view[3] + 1 || root.scrollWidth > view[2] + 1) {
      const by = beyond(wanted, view);
      if (room(limits) >= 20) return {state: "scroll", center, over: limits, beyond: by};
      pending ??= {over: limits, beyond: by};
      wanted = middle(view);
    }
  }

  // Whether something is part of the element, and of which control in it. The middle of
  // a card tells whether to avoid the buttons in it or to use the link that fills it.
  const controlIn = (a, n) => {
    for (; n && n !== a; n = up(n)) if (n.matches(CONTROL)) return n;
    return null;
  };
  const button = e.parentElement?.closest("a[href], button, [role=button], [role=link]");
  const together = t => {
    // Such as the placeholder on top of a field: next to it, and nothing else there.
    let both = up(e);
    while (both && !holds(both, t)) both = up(both);
    if (!both || both === t || both === doc.body || both === doc.documentElement) return false;
    for (let n = t; n && n !== both; n = up(n))
      if (win.getComputedStyle(n).position === "fixed") return false;
    if (both.getBoundingClientRect().height >
        Math.max(120, 2 * e.getBoundingClientRect().height)) return false;
    return [...both.querySelectorAll(CONTROL)].every(n => holds(e, n) || holds(n, e));
  };
  const part = t => {
    if (!t) return null;
    if (holds(e, t)) {
      const control = controlIn(e, t);
      if (e.tagName === "LABEL") return !control || control === e.control ? e : null;
      return control ?? e;
    }
    for (const label of labels)
      if (holds(label, t)) return controlIn(label, t) ? null : e;
    if (start !== e && holds(start, t) && !controlIn(start, t)) return e;
    if (button && holds(button, t) && !controlIn(button, t)) return e;
    return together(t) ? e : null;
  };

  const seen = around.reduce((b, o) => cut(b, o.inside), cut(view, limits));
  const first = cut(largest(places), seen);
  let use = area(first) ? part(under(middle(first))) : null;
  const clear = list => {
    let best = null;
    for (const whole of list) {
      const b = cut(whole, seen);
      if (!area(b)) continue;
      const [width, height] = [b[2] - b[0], b[3] - b[1]];
      const count = length => Math.max(1, Math.min(13, Math.ceil(length / 2)));
      const [columns, rows] = [count(width), count(height)];
      const [w, h] = [width / columns, height / rows];
      const hits = Array.from({length: rows}, (_, i) => Array.from({length: columns},
        (_, j) => part(under([b[0] + (j + .5) * w, b[1] + (i + .5) * h]))));
      if (!use) {
        const all = hits.flat().filter(Boolean);
        use = all.includes(e) ? e : all[0] ?? null;
      }
      if (!use) continue;
      // The largest rectangle in which it is hit everywhere.
      const free = Array(columns).fill(0);
      for (let i = 0; i < rows; i++) {
        for (let j = 0; j < columns; j++) free[j] = hits[i][j] === use ? free[j] + 1 : 0;
        for (let j = 0; j < columns; j++) {
          let low = Infinity;
          for (let k = j; k < columns && free[k]; k++) {
            low = Math.min(low, free[k]);
            const size = low * h * (k - j + 1) * w;
            if (best && size <= best.size + .01) continue;
            const full = low === rows && k - j + 1 === columns;
            best = {size, box: full ? b : [b[0] + j * w, b[1] + (i + 1 - low) * h,
              b[0] + (k + 1) * w, b[1] + (i + 1) * h]};
          }
        }
      }
    }
    return best?.box ?? null;
  };
  const place = clear(places) ??
    (start === e ? clear(labels.flatMap(boxes)) : null);
  const out = {state: "in", center: wanted, pending, place,
    around: area(first) ? first : null,
    disabled: !!(e.matches(":disabled") || e.control?.matches(":disabled") ||
      e.closest("[aria-disabled=true]"))};
  if (!place) {
    let t = area(first) ? under(middle(first)) : null;
    // A header that sticks to the top of a list, rather than of the page.
    const list = around.find(o => o.down && t && holds(o.p, t));
    if (list) out.aside = {over: cut(list.inside, limits),
      beyond: [0, center[1] - middle(list.inside)[1]]};
    let menu_ = t;  // Name an open menu itself, because Escape closes it.
    while (menu_ && !menu_.matches("[role=listbox], [role=menu]")) menu_ = up(menu_);
    if (menu_ && holds(menu_, e)) menu_ = null;
    if (t && !holds(t, e)) while (up(t) && !holds(up(t), e)) t = up(t);
    out.by = menu_ ? `an open menu, ${describe(menu_)}. Escape usually closes it`
      : t ? describe(t) : "something";
    const b = t && cut(edges(t.getBoundingClientRect()), view);
    out.wide = !!b && area(b) > .7 * area(view);
  }
  if (pointer) {
    const now = part(under(pointer));
    out.over = !!now && (!use || now === use);
    // Menus close if the pointer leaves them on its way to an entry.
    let menu = up(e);
    while (menu && !menu.matches(":hover")) menu = up(menu);
    if (place && menu && !out.over) {
      const [from, to] = [pointer, middle(place)];
      const stays = (a, b) => Array.from({length: 24}, (_, i) => (i + 1) / 24).every(
        s => holds(menu, under([a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s])));
      if (!stays(from, to))
        out.via = [[to[0], middle(edges(menu.getBoundingClientRect()))[1]],
          [to[0], from[1]], [from[0], to[1]]].find(
          corner => stays(from, corner) && stays(corner, to));
    }
  }
  return out;
}"""


# Where the inside of an iframe is.
_FRAME = """e => {
  const r = e.getBoundingClientRect(), style = getComputedStyle(e);
  const scale = [r.width / e.offsetWidth || 1, r.height / e.offsetHeight || 1];
  return {scale, origin: [
    r.left + (e.clientLeft + parseFloat(style.paddingLeft)) * scale[0],
    r.top + (e.clientTop + parseFloat(style.paddingTop)) * scale[1]]};
}"""


@dataclass
class Look:
    """What was seen of an element. Positions are those of the page.

    Its ``state`` is one of these:

    - ``clear``: ``place`` can be hit
    - ``scroll``: it is ``beyond`` what a list, panel, or iframe shows at ``place``
    - ``page``: it is outside of the window
    - ``covered`` or ``clipped``: it is hidden ``by`` something
    - ``unseen``: it is not drawn at all
    """

    state: str
    center: Point = (0.0, 0.0)
    place: tuple[Point, Size] | None = None
    beyond: Point = (0.0, 0.0)
    by: str = ""
    wide: bool = False  # Most of the window is covered.
    inner: bool = False  # ``center`` is that of the list it is in, which comes first.
    aside: bool = False  # Turning the wheel at ``place`` could uncover it.
    disabled: bool = False
    over: bool = False  # Whether the pointer is over it.
    via: Point | None = None  # Where to go first to stay in a menu.
    handle: Any = None  # The element that was looked at.


class _Window:
    """Where the inside of an iframe, or the page itself, is in the page."""

    def __init__(self, origin: Point = (0.0, 0.0), scale: Point = (1.0, 1.0)) -> None:
        self._origin, self._scale = origin, scale

    def inner(self, frame: dict[str, Any]) -> _Window:
        x, y = self._scale
        return _Window(
            self.out(frame["origin"]), (x * frame["scale"][0], y * frame["scale"][1])
        )

    def out(self, point: Any) -> Point:
        (x, y), (left, top), (across, down) = point, self._origin, self._scale
        return left + x * across, top + y * down

    def into(self, point: Any) -> Point:
        (x, y), (left, top), (across, down) = point, self._origin, self._scale
        return (x - left) / across, (y - top) / down

    def box_out(self, box: Any) -> Box:
        return *self.out(box[:2]), *self.out(box[2:])

    def box_into(self, box: Any) -> Box:
        return *self.into(box[:2]), *self.into(box[2:])

    def stretch(self, distance: Any) -> Point:
        return distance[0] * self._scale[0], distance[1] * self._scale[1]


class Sight:
    def __init__(self, performer: Performer) -> None:
        self._performer = performer

    async def look(self, element: Any, pointer: Point | None = None) -> Look:
        if not hasattr(element, "evaluate"):
            return await self._look_at_box(element)
        call = self._performer.call
        handle = element
        if hasattr(element, "element_handle"):  # It can have been replaced.
            handle = await call(element.element_handle)
        frames = await self._frames(handle)

        # From the page to the element: what of each document can be seen.
        window, over = _Window(), True
        limits: Box = (0.0, 0.0, *(await self._performer.viewport()))
        windows = [(window, limits)]
        for frame in frames:
            seen = await self._ask(
                frame, window, limits, None, pointer, len(windows) > 1, anywhere=True
            )
            if seen["state"] == "unseen":
                return Look("unseen", handle=handle)
            over = over and seen.get("over", False)
            limits = window.box_out(seen["place"]) if seen.get("place") else _NOWHERE
            window = window.inner(await call(frame.evaluate, _FRAME))
            windows.append((window, limits))
        seen = await self._ask(handle, window, limits, None, pointer, bool(frames))

        # And back: what has to be scrolled first.
        pending = None
        reply, inside = seen, window
        for i in reversed(range(len(frames))):
            if reply["state"] != "in":
                break
            if not pending and reply["pending"]:
                pending = reply["pending"], inside
            outer, visible = windows[i]
            wanted = outer.into(inside.out(reply["center"]))
            reply = await self._ask(frames[i], outer, visible, wanted, None, i > 0)
            inside = outer
        if reply["state"] in ("in", "page") and not pending and reply["pending"]:
            pending = reply["pending"], inside
        found = Look(reply["state"], handle=handle, by=reply.get("by", ""))
        if "center" in reply:
            found.center = inside.out(reply["center"])
            found.inner = reply["state"] == "page" and pending is not None
        if reply["state"] == "scroll" or (reply["state"] == "in" and pending):
            need, where = (reply, inside) if reply["state"] == "scroll" else pending
            found.state = "scroll"
            found.place = _place(where.box_out(need["over"]))
            found.beyond = where.stretch(need["beyond"])
        elif reply["state"] == "in":
            found.state = "clear" if seen["place"] else "covered"
            found.by, found.wide = seen.get("by", ""), seen.get("wide", False)
            found.disabled = seen["disabled"]
            found.over = over and seen.get("over", False)
            if box := seen["place"] or seen["around"]:
                found.place = _place(window.box_out(box))
            if seen.get("aside"):
                found.aside = True
                found.place = _place(window.box_out(seen["aside"]["over"]))
                found.beyond = window.stretch(seen["aside"]["beyond"])
            if seen.get("via"):
                found.via = window.out(seen["via"])
        return found

    async def _ask(
        self,
        handle: Any,
        window: _Window,
        limits: Box,
        point: Point | None,
        pointer: Point | None,
        framed: bool,
        anywhere: bool = False,
    ) -> dict[str, Any]:
        question = {
            "limits": window.box_into(limits),
            "point": point,
            "pointer": pointer and window.into(pointer),
            "framed": framed,
            "anywhere": anywhere,
        }
        return await self._performer.call(handle.evaluate, _LOOK, question)

    async def _frames(self, handle: Any) -> list[Any]:
        """The iframes around an element, outermost first."""
        frames: list[Any] = []
        frame = await self._performer.call(handle.owner_frame)
        while frame is not None and frame.parent_frame is not None:
            frames.insert(0, await self._performer.call(frame.frame_element))
            frame = frame.parent_frame
        return frames

    async def _look_at_box(self, element: Any) -> Look:
        """For devices that only tell where something is."""
        box = await self._performer.locate(element)
        if box is None:
            return Look("unseen")
        left, top = box["x"], box["y"]
        width, height = max(1.0, box["width"]), max(1.0, box["height"])
        center = left + width / 2, top + height / 2
        view = await self._performer.viewport()
        if view is not None:
            if not 0 <= center[1] <= view[1]:
                return Look("page", center)
            top, bottom = max(0.0, top), min(view[1], top + height)
        else:
            bottom = top + height
        place = _place((left, top, left + width, bottom))
        return Look("clear", center, place, over=True)


def _place(box: Box) -> tuple[Point, Size]:
    left, top, right, bottom = box
    size = max(1.0, right - left), max(1.0, bottom - top)
    return ((left + right) / 2, (top + bottom) / 2), size
