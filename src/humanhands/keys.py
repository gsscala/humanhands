"""Names of keys. They are Playwright's, which are those of the web."""

from __future__ import annotations

import re
import sys

_ALIASES = {
    "alt": "Alt",
    "backspace": "Backspace",
    "cmd": "Meta",
    "command": "Meta",
    "contextmenu": "ContextMenu",
    "control": "Control",
    "controlormeta": "Meta" if sys.platform == "darwin" else "Control",
    "ctrl": "Control",
    "del": "Delete",
    "delete": "Delete",
    "down": "ArrowDown",
    "end": "End",
    "enter": "Enter",
    "esc": "Escape",
    "escape": "Escape",
    "home": "Home",
    "insert": "Insert",
    "left": "ArrowLeft",
    "meta": "Meta",
    "option": "Alt",
    "pagedown": "PageDown",
    "pageup": "PageUp",
    "return": "Enter",
    "right": "ArrowRight",
    "shift": "Shift",
    "space": " ",
    "tab": "Tab",
    "up": "ArrowUp",
    "win": "Meta",
}
NAMED = {name for name in _ALIASES.values() if len(name) > 1} | {
    f"F{number}" for number in range(1, 13)
}
_BY_LOWERCASE = {name.lower(): name for name in NAMED} | _ALIASES


def parse_shortcut(shortcut: str) -> list[str]:
    """Split a shortcut such as ``"ctrl+shift+t"`` into keys, in the order given."""
    if len(shortcut) > 1:  # Also written like "Ctrl + A".
        shortcut = re.sub(r"\s*\+\s*", "+", shortcut.strip())
    names = shortcut.split("+")
    if shortcut == "+" or shortcut.endswith("++"):  # The plus key itself.
        names = [*names[:-2], "+"]
    keys = []
    for name in names:
        key = name if len(name) == 1 else _BY_LOWERCASE.get(name.strip().lower())
        if key is None:
            raise ValueError(f"Unknown key {name!r} in {shortcut!r}.")
        keys.append(key)
    if len(set(keys)) < len(keys):
        raise ValueError(f"A key appears twice in {shortcut!r}.")
    return keys
