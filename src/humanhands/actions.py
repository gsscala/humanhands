"""What hands do to a device, as data, so that planning needs neither device nor clock."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal, NamedTuple, Protocol

NOTCH = 100  # Pixels that a page scrolls per notch of the wheel.

Point = tuple[float, float]
Size = float | tuple[float, float]  # A diameter, or a width and a height.
Button = Literal["left", "right", "middle"]


def is_point(target: Any) -> bool:
    return isinstance(target, tuple)


class Action(NamedTuple):
    """A call to the ``Device`` method ``name``, due ``time`` seconds after the start."""

    time: float
    name: str
    arguments: tuple = ()


Plan = list[Action]


class Device(Protocol):
    """A mouse and a keyboard.

    The methods of a device for ``AsyncHuman`` return awaitables, except ``position``.
    ``viewport`` may do either.
    """

    def position(self) -> Point: ...

    def viewport(self) -> Any:
        """Width and height of what is visible, or None if nothing is ever out of sight."""

    def locate(self, element: Any) -> Any:
        """Where an element is: a mapping with x, y, width, and height, or None."""

    def move(self, x: float, y: float) -> Any: ...
    def button_down(self, button: Button, count: int) -> Any: ...
    def button_up(self, button: Button, count: int) -> Any: ...
    def scroll(self, right: int, down: int) -> Any: ...
    def key_down(self, key: str) -> Any: ...
    def key_up(self, key: str) -> Any: ...
    def insert(self, text: str) -> Any: ...


def shifted(plan: Iterable[Action], seconds: float) -> Plan:
    return [action._replace(time=action.time + seconds) for action in plan]


def duration(plan: Plan) -> float:
    return plan[-1].time if plan else 0.0


def then(first: Plan, second: Plan, wait: float = 0.0) -> Plan:
    """Do one thing after another."""
    return [*first, *shifted(second, duration(first) + wait)]
