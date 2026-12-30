"""Scroll until something is in sight and can be used, the way a person would."""

from __future__ import annotations

import math
from contextlib import suppress
from typing import Any

from .actions import NOTCH, Point
from .devices import is_element
from .motions import Motions
from .performing import POLL
from .scripts import script
from .sight import STILL, Look, Sight, aim

_SCROLLS = 14  # The most to get something into view.
_STUCK = 3  # How many of them may move nothing.
_SETTLE = 0.2  # Seconds for a page to finish scrolling smoothly.
_SETTLES_WITHIN = 3.0
_PATIENCE = 2.0  # Seconds for something to appear, be uncovered, or be enabled.
_ROOM = 60.0  # Pixels of the window that are enough to click something in.
_FAR = 8000.0  # Pixels at which people stop turning the wheel.

_GROUND = script("ground")
_SCROLL_KEY = script("scroll_key")
_IS_LOCKED = script("is_locked")


class IntoView:
    """One attempt to have all elements in sight at once.

    Only the first has to be uncovered (and ``enabled``). Others are where something is
    dropped, which pages often cover.
    """

    def __init__(
        self,
        motions: Motions,
        sight: Sight,
        elements: tuple[Any, ...],
        *,
        enabled: bool = False,
    ) -> None:
        self._motions = motions
        self._performer = motions.performer
        self._sight = sight
        self._elements = elements
        self._enabled = enabled
        self._waited = 0.0  # Seconds.
        self._scrolls = 0
        self._stuck = 0  # How many scrolls in a row moved nothing.
        self._turns_down = False  # To go sideways.
        self._left = False  # Whether we got out of a menu that was in the way.
        self._fixed = False  # Whether scrolling cannot show more of what is clipped.

    async def bring(self) -> list[Look]:
        """Scroll and wait until nothing hinders. Return where everything is."""
        while True:
            looks = [
                await self._sight.look(element, self._motions.position)
                for element in self._elements
            ]
            hindered = self._hindered(looks)
            if hindered is None:
                return looks
            element, look = self._elements[hindered], looks[hindered]
            await self._leave_menu(look)
            if look.state == "clipped" and look.place and not self._fixed:
                await self._unclip(element, look)
            elif self._should_scroll(look):
                if not await self._scroll(element, look, looks):
                    raise await self._failure()
            elif look.state in ("scroll", "page"):
                raise await self._failure()
            elif self._waited >= _PATIENCE:
                raise ValueError(f"{element!r} {_problem(look)}")
            else:
                await self._performer.wait(2 * POLL)
                self._waited += 2 * POLL

    def _hindered(self, looks: list[Look]) -> int | None:
        """Which element cannot be used yet."""
        for i, look in enumerate(looks):
            is_covered_goal = i > 0 and look.place and look.state == "covered"
            if look.state != "clear" and not is_covered_goal:
                return i
        return 0 if self._enabled and looks[0].disabled else None

    def _should_scroll(self, look: Look) -> bool:
        if self._stuck >= _STUCK or self._scrolls >= _SCROLLS:
            return False
        if look.state == "covered":  # First see if that goes away by itself.
            soon = self._waited <= _PATIENCE / 5 or self._scrolls >= _SCROLLS / 2
            return not look.wide and not soon
        return look.state in ("scroll", "page")

    async def _leave_menu(self, look: Look) -> None:
        """Menus close behind us."""
        if look.hovered and not self._left and self._waited > 0:
            self._left = True
            window = (0, 0, *await self._performer.viewport())
            await self._find_ground(look, window, sideways=False, stuck=1)

    async def _unclip(self, element: Any, look: Look) -> None:
        """Scroll what hides a part of something, if that is what it takes."""
        await self._scroll_inside(look, 0)
        await self._settle(element)
        self._scrolls += 1
        now = (await self._sight.look(element)).beyond
        moved = math.dist(look.beyond, now) > STILL
        self._fixed = not moved or self._scrolls >= _SCROLLS

    async def _scroll(self, element: Any, look: Look, looks: list[Look]) -> bool:
        """Scroll whatever brings an element closer. Return whether there is a way."""
        if look.state == "scroll" or look.aside:
            await self._scroll_inside(look, self._stuck)
        elif look.state == "covered" and await self._scroll_clear(look):
            pass
        elif not await self._scroll_page([look] if look.inner else looks):
            return False
        after = await self._settle(element)
        self._scrolls += 1
        self._stuck = 0 if math.dist(look.center, after) > STILL else self._stuck + 1
        return True

    async def _failure(self) -> ValueError:
        names = " and ".join(map(repr, self._elements))
        together = " together" if len(self._elements) > 1 else ""
        page = self._performer.page
        reason = ""
        with suppress(Exception):
            if page and await self._performer.call(page.evaluate, _IS_LOCKED):
                reason = (
                    " The page is kept from scrolling, as it is while a dialog, menu, or "
                    "cookie banner is open. Answer that first."
                )
        return ValueError(f"{names} could not be scrolled into view{together}.{reason}")

    async def _settle(self, element: Any) -> Point:
        """Wait until scrolling is over. Return where the element is then."""
        await self._performer.wait(_SETTLE)
        last = (await self._sight.look(element)).center
        if not is_element(element):
            return last
        for _ in range(round(_SETTLES_WITHIN / POLL)):
            await self._performer.wait(POLL)
            now = (await self._sight.look(element)).center
            if math.dist(last, now) < STILL:
                break
            last = now
        return now

    async def _find_ground(
        self, look: Look, area: Any, *, sideways: bool, stuck: int
    ) -> None:
        """Go where the wheel scrolls what this is in, if it does not do so here."""
        call = self._performer.call
        place = None
        with suppress(Exception):  # Without it, the wheel is turned where we are.
            outer = await self._sight.outermost(look.handle)
            place = await call(
                outer.evaluate,
                _GROUND,
                {
                    "pointer": self._motions.position,
                    "area": area,
                    "sideways": sideways,
                    "avoid": stuck > 0,
                },
            )
        if place:
            await self._motions.reach_beside(tuple(place))

    async def _scroll_inside(self, look: Look, stuck: int) -> None:
        """Turn the wheel over the list, panel, or iframe that something is in."""
        effort = 1 + stuck
        (x, y), (width, height) = look.place
        at_x, at_y = self._motions.position
        if abs(at_x - x) >= width / 2 or abs(at_y - y) >= height / 2:
            await self._motions.reach(*aim(look))
        across, down = look.beyond
        if look.top:
            area = x - width / 2, y - height / 2, x + width / 2, y + height / 2
            await self._find_ground(look, area, sideways=not down, stuck=stuck)
        if down:
            await self._motions.scroll(_notches(effort * down))
        if across:
            await self._motions.scroll(_notches(effort * across), sideways=True)

    async def _scroll_clear(self, look: Look) -> bool:
        """Scroll something to the larger part of the window that a banner leaves."""
        if not look.cover:
            return False
        _, height = await self._performer.viewport()
        _, top, _, bottom = look.cover
        middle = top / 2 if top > height - bottom else (bottom + height) / 2
        if max(top, height - bottom) < _ROOM:
            return False
        effort = 1 + self._stuck
        await self._motions.scroll(_notches(effort * (look.center[1] - middle)))
        return True

    async def _scroll_page(self, looks: list[Look]) -> bool:
        """Scroll towards showing all of these, unless they are too far apart."""
        effort, stuck = 1, self._stuck
        if stuck:  # Some pages go sideways when the wheel turns down.
            self._turns_down = not self._turns_down
            effort = stuck
        width, height = await self._performer.viewport()
        across = [look.center[0] for look in looks]
        down = [look.center[1] for look in looks]
        if max(down) - min(down) > height or max(across) - min(across) > width:
            return False
        sideways = min(across) < 0 or max(across) > width
        await self._find_ground(
            looks[0], (0, 0, width, height), sideways=sideways, stuck=stuck
        )
        page = self._performer.page
        # The keyboard is quicker for a long way, and works if something that fills the
        # window takes the wheel.
        far = min(down) < -_FAR or max(down) > height + _FAR
        if page and not sideways and (stuck > 1 or (far and not stuck)):
            place = down[0], stuck > 1
            if key := await self._performer.call(page.evaluate, _SCROLL_KEY, place):
                await self._motions.press(key)
                return True
        if not sideways or min(down) < 0 or max(down) > height:
            await self._motions.scroll(_notches(effort * self._beyond(down, height)))
        if sideways:
            beyond = self._beyond(across, width)
            await self._motions.scroll(
                _notches(effort * beyond), sideways=not self._turns_down
            )
        return True

    def _beyond(self, positions: list[float], length: float) -> float:
        """How far to scroll to have all positions in a window of this length."""
        first, last = min(positions), max(positions)
        # Stop with them somewhere in the middle half of the page, or closer to its
        # middle if they need the room. The wheel can be off by half a notch.
        edge = max(length / 4, (last - first + NOTCH) / 2)
        edge = min(edge, length / 2)
        return (first + last) / 2 - self._motions.rng.uniform(edge, length - edge)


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


def _notches(pixels: float) -> int:
    """At least one, in the right direction."""
    return round(pixels / NOTCH) or (1 if pixels > 0 else -1)
