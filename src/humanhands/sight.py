"""See where to aim for something, and what is in the way.

Everything about an element is read at once, in its own document. If that is an iframe,
the documents around it are asked as well, and all positions are converted to the page's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

from .actions import Point, Size
from .devices import is_element, is_locator
from .performing import Performer
from .scripts import script

Box = tuple[float, float, float, float]  # Left, top, right, and bottom.

STILL = 1.0  # Pixels that something may move and still count as resting.
_EDGE = 1.0  # Pixels. Browsers round positions, so the last one is uncertain.
_MARGIN = 6.0  # Pixels to the edge of what moves, as it may go on while we click.
_NOWHERE: Box = (0.0, 0.0, -1.0, -1.0)

_LOOK = script("look")
_FRAME = script("frame")


@dataclass
class Look:
    """What was seen of an element. Positions are those of the page.

    Its ``state`` is one of these:

    - ``clear``: ``place`` can be hit
    - ``scroll``: it is ``beyond`` what a list, panel, or iframe shows at ``place``
    - ``page``: it is outside of the window
    - ``covered`` or ``clipped``: it is hidden ``by`` something. If that has a ``place``,
      the wheel may still scroll it, because some pages do that themselves
    - ``unseen``: it is not drawn at all
    """

    state: str
    center: Point = (0.0, 0.0)
    place: tuple[Point, Size] | None = None
    beyond: Point = (0.0, 0.0)
    by: str = ""
    wide: bool = False  # Most of the window is covered.
    inner: bool = False  # ``center`` is that of the list it is in, which comes first.
    cover: Box | None = None  # Where what covers it is.
    hovered: bool = False  # The pointer is on that, which can be what keeps it open.
    aside: bool = False  # Turning the wheel at ``place`` could uncover it.
    disabled: bool = False
    ignores: bool = False  # The mouse goes through it.
    top: bool = False  # What has to be scrolled is in the page itself, not an iframe.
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


class _Level(NamedTuple):
    """A document on the way to an element, and what can be seen of it."""

    window: _Window
    limits: Box


class _Need(NamedTuple):
    """What has to be scrolled, how far, and in which document that is."""

    over: Any
    beyond: Any
    window: _Window

    @classmethod
    def read(cls, reply: dict[str, Any] | None, window: _Window) -> _Need | None:
        if not reply or "over" not in reply:
            return None
        return cls(reply["over"], reply["beyond"], window)

    def note(self, look: Look) -> None:
        look.place = _place(self.window.box_out(self.over))
        look.beyond = self.window.stretch(self.beyond)


class Sight:
    def __init__(self, performer: Performer) -> None:
        self._performer = performer

    async def look(self, element: Any, pointer: Point | None = None) -> Look:
        if not is_element(element):
            return await self._look_at_box(element)
        handle = element
        if is_locator(element):  # It can have been replaced.
            handle = await self._performer.call(element.element_handle)
        frames = await self._frames(handle)
        way_in = await self._go_in(frames, pointer)
        if way_in is None:
            return Look("unseen", handle=handle)
        levels, over = way_in
        framed = bool(frames)
        seen = await self._ask(handle, levels[-1], framed=framed, pointer=pointer)
        found = await self._come_out(frames, levels, seen)
        found.handle = handle
        if found.state == "in":
            found.over = over and seen.get("over", False)
            _describe(found, seen, levels[-1].window)
        return found

    async def _go_in(
        self, frames: list[Any], pointer: Point | None
    ) -> tuple[list[_Level], bool] | None:
        """From the page to the element: what of each document can be seen.

        Also tells whether the pointer is over all iframes. None if one is not drawn.
        """
        size = await self._performer.viewport()
        levels = [_Level(_Window(), (0.0, 0.0, *size))]
        over = True
        for i, frame in enumerate(frames):
            window = levels[-1].window
            seen = await self._ask(
                frame, levels[-1], framed=i > 0, pointer=pointer, anywhere=True
            )
            if seen["state"] == "unseen":
                return None
            over = over and seen.get("over", False)
            limits = window.box_out(seen["place"]) if seen.get("place") else _NOWHERE
            inner = window.inner(await self._performer.call(frame.evaluate, _FRAME))
            levels.append(_Level(inner, limits))
        return levels, over

    async def _come_out(
        self, frames: list[Any], levels: list[_Level], seen: dict[str, Any]
    ) -> Look:
        """And back: what has to be scrolled first. The state is "in" if nothing."""
        reply, window = seen, levels[-1].window
        need = None
        for i in reversed(range(len(frames))):
            if reply["state"] != "in":
                break
            need = need or _Need.read(reply["pending"], window)
            outer = levels[i]
            point = outer.window.into(window.out(reply["center"]))
            reply = await self._ask(frames[i], outer, framed=i > 0, point=point)
            window = outer.window
        state = reply["state"]
        if state in ("in", "page"):
            need = need or _Need.read(reply["pending"], window)
        found = Look(state, by=reply.get("by", ""))
        if "center" in reply:
            found.center = window.out(reply["center"])
            found.inner = state == "page" and need is not None
        if state in ("scroll", "clipped"):
            need = _Need.read(reply, window)
        if need and state != "page":
            need.note(found)
            if state != "clipped":
                found.state = "scroll"
                found.top = need.window is levels[0].window
        return found

    async def outermost(self, handle: Any) -> Any:
        """The element itself, or the iframe of the page that it is in."""
        return [*await self._frames(handle), handle][0]

    async def _ask(
        self,
        handle: Any,
        level: _Level,
        *,
        framed: bool,
        point: Point | None = None,
        pointer: Point | None = None,
        anywhere: bool = False,
    ) -> dict[str, Any]:
        question = {
            "limits": level.window.box_into(level.limits),
            "point": point,
            "pointer": pointer and level.window.into(pointer),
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


def _describe(found: Look, seen: dict[str, Any], window: _Window) -> None:
    """Note what the document of an element tells of it, as nothing has to be scrolled."""
    found.state = "clear" if seen["place"] else "covered"
    found.by, found.wide = seen.get("by", ""), seen.get("wide", False)
    found.disabled = seen["disabled"]
    found.ignores = seen.get("ignores", False)
    if box := seen["place"] or seen["around"]:
        found.place = _place(window.box_out(box))
    if seen.get("cover"):
        found.cover = window.box_out(seen["cover"])
        found.hovered = seen["hovered"]
    if aside := _Need.read(seen.get("aside"), window):
        found.aside = True
        aside.note(found)
    if seen.get("via"):
        found.via = window.out(seen["via"])


def aim(look: Look) -> tuple[Point, Size]:
    """Leave out the outermost pixels, which can belong to what is next to it."""
    center, (width, height) = look.place
    return center, (
        max(width / 2, width - 2 * _EDGE),
        max(height / 2, height - 2 * _EDGE),
    )


def is_well_inside(look: Look, point: Point) -> bool:
    if not look.place:
        return False
    return all(
        abs(at - center) <= length / 2 - min(_MARGIN, length / 4)
        for at, center, length in zip(point, *look.place, strict=True)
    )
