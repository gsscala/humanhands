"""Mice and keyboards: the ones of this computer, and those of a Playwright page."""

from __future__ import annotations

import random
from typing import Any

from .actions import NOTCH, Button, Point


def is_element(target: Any) -> bool:
    """Whether it is a Playwright locator or element handle."""
    return hasattr(target, "evaluate")


def is_locator(target: Any) -> bool:
    """Whether it can lead to another element each time."""
    return hasattr(target, "element_handle")


def wrap(target: Any, rng: random.Random) -> Any:
    """Turn a Playwright page into a device, and leave devices alone."""
    return target if hasattr(target, "button_down") else PlaywrightDevice(target, rng)


class PlaywrightDevice:
    """Works for both the sync and the async API, whose methods have the same names.

    Playwright does not know where the pointer is, so it starts at a random place and
    should not be moved by other means.
    """

    def __init__(self, page: Any, rng: random.Random) -> None:
        self.page = page
        size = page.viewport_size or {"width": 1280, "height": 720}
        width, height = size["width"], size["height"]
        self._position = rng.uniform(0, width), rng.uniform(0, height)
        self.is_there = False  # Whether the browser knows of this place.

    def position(self) -> Point:
        return self._position

    def viewport(self) -> Any:
        if size := self.page.viewport_size:
            return size["width"], size["height"]
        # Playwright did not choose the size, such as in a browser that was already open.
        return self.page.evaluate("[innerWidth, innerHeight]")

    def locate(self, element: Any) -> Any:
        return element.bounding_box()

    def move(self, x: float, y: float) -> Any:
        self._position = x, y
        self.is_there = True
        return self.page.mouse.move(x, y)

    def button_down(self, button: Button, count: int) -> Any:
        return self.page.mouse.down(button=button, click_count=count)

    def button_up(self, button: Button, count: int) -> Any:
        return self.page.mouse.up(button=button, click_count=count)

    def scroll(self, right: int, down: int) -> Any:
        return self.page.mouse.wheel(NOTCH * right, NOTCH * down)

    def key_down(self, key: str) -> Any:
        return self.page.keyboard.down(key)

    def key_up(self, key: str) -> Any:
        return self.page.keyboard.up(key)

    def insert(self, text: str) -> Any:
        return self.page.keyboard.insert_text(text)


class Desktop:
    """This computer's own mouse and keyboard. Needs ``humanhands[desktop]``."""

    def __init__(self) -> None:
        try:
            from pynput import keyboard, mouse
        except ModuleNotFoundError as error:
            if error.name != "pynput":
                raise
            raise ModuleNotFoundError(
                "Desktop needs pynput: pip install 'humanhands[desktop]'", name="pynput"
            ) from None
        self._mouse = mouse.Controller()
        self._keyboard = keyboard.Controller()
        self._buttons = mouse.Button
        self._keys = {
            "Alt": keyboard.Key.alt,
            "ArrowDown": keyboard.Key.down,
            "ArrowLeft": keyboard.Key.left,
            "ArrowRight": keyboard.Key.right,
            "ArrowUp": keyboard.Key.up,
            "Backspace": keyboard.Key.backspace,
            "Control": keyboard.Key.ctrl,
            "Delete": keyboard.Key.delete,
            "End": keyboard.Key.end,
            "Enter": keyboard.Key.enter,
            "Escape": keyboard.Key.esc,
            "Home": keyboard.Key.home,
            "Meta": keyboard.Key.cmd,
            "PageDown": keyboard.Key.page_down,
            "PageUp": keyboard.Key.page_up,
            "Shift": keyboard.Key.shift,
            "Tab": keyboard.Key.tab,
            " ": keyboard.Key.space,
        } | {f"F{n}": getattr(keyboard.Key, f"f{n}") for n in range(1, 13)}
        if insert := getattr(keyboard.Key, "insert", None):  # Macs have none.
            self._keys["Insert"] = insert
        if menu := getattr(keyboard.Key, "menu", None):  # Nor this one.
            self._keys["ContextMenu"] = menu
        if keyboard.Controller.__module__.endswith("_xorg"):
            self._keys |= _x11_keys(keyboard.KeyCode)

    def position(self) -> Point:
        return self._mouse.position

    def viewport(self) -> None:
        return None

    def locate(self, element: Any) -> Any:
        """Accept anything that describes itself as a mapping of x, y, width, height."""
        return element

    def move(self, x: float, y: float) -> None:
        self._mouse.position = round(x), round(y)

    def button_down(self, button: Button, count: int) -> None:
        self._mouse.press(self._buttons[button])

    def button_up(self, button: Button, count: int) -> None:
        self._mouse.release(self._buttons[button])

    def scroll(self, right: int, down: int) -> None:
        self._mouse.scroll(right, -down)

    def key_down(self, key: str) -> None:
        self._keyboard.press(self._keys.get(key, key))

    def key_up(self, key: str) -> None:
        self._keyboard.release(self._keys.get(key, key))

    def insert(self, text: str) -> None:
        self._keyboard.type(text)


def _x11_keys(key_code: Any) -> dict[str, Any]:
    """Characters as the keys they are on.

    Given a character, pynput sends a message to the focused window, which many
    applications ignore. Given a key, it goes through the X server like real input.
    """
    from Xlib.display import Display

    display = Display()
    try:
        characters = map(chr, range(ord("!"), ord("~") + 1))  # Same codes as keysyms.
        return {
            character: key_code.from_vk(ord(character))
            for character in characters
            if display.keysym_to_keycode(ord(character))
        }
    finally:
        display.close()
