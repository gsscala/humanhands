"""Run the tests with the TypeScript version instead of this one.

    cd typescript && npm ci && npm test && cd ..
    HUMANHANDS_LANGUAGE=typescript uv run pytest tests

Whatever a test does to a page with ``Human`` is then done by typescript/tests/bridge.mts,
which uses the same browser. The tests of the asyncio version stay the same.
"""

from __future__ import annotations

import atexit
import itertools
import json
import os
import queue
import subprocess
import threading
from pathlib import Path
from typing import Any

import humanhands

BRIDGE = Path(__file__).parents[1] / "typescript/.tests/bridge.mjs"
MARK = "data-humanhands-test"
_PythonHuman = humanhands.Human
_numbers = itertools.count(1)


class Bridge:
    """A Node process that does one thing after another."""

    def __init__(self) -> None:
        self._process = subprocess.Popen(
            ["node", str(BRIDGE)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        )
        atexit.register(self._process.kill)
        self._replies: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        for line in self._process.stdout:
            self._replies.put(line)
        self._replies.put("")

    def ask(self, page: Any, **request: Any) -> None:
        self._process.stdin.write(json.dumps(request) + "\n")
        self._process.stdin.flush()
        while True:
            try:
                reply = self._replies.get_nowait()
                break
            except queue.Empty:
                page.wait_for_timeout(10)  # Meanwhile this Playwright has to react too.
        assert reply, "The Node process ended."
        problem = json.loads(reply)
        if not problem:
            return
        name, message = problem["name"], problem["message"]
        kind = {"ActionError": ValueError, "RangeError": ValueError}.get(name)
        if message.startswith("There is no file"):
            kind = FileNotFoundError
        elif name == "TypeError":
            kind = TypeError
        raise (kind or RuntimeError)(message)


class TypeScriptHuman:
    """The methods of ``Human``, as far as the tests use them on pages."""

    _bridge: Bridge | None = None

    def __new__(cls, device: Any, *arguments: Any, **options: Any) -> Any:
        from playwright.sync_api import Page

        if not isinstance(device, Page):
            return _PythonHuman(device, *arguments, **options)
        return super().__new__(cls)

    def __init__(
        self,
        page: Any,
        person: Any = None,
        *,
        rng: Any = None,
        speed: float = 1,
        show_cursor: bool = False,
    ) -> None:
        options = {"speed": speed, "showCursor": show_cursor}
        if rng:
            options["seed"] = rng.getrandbits(32)
        session = page.context.new_cdp_session(page)
        target = session.send("Target.getTargetInfo")["targetInfo"]["targetId"]
        session.detach()
        self._page = page
        self._number = next(_numbers)
        self._ask(
            create={
                "url": page.context.browser.humanhands_url,
                "target": target,
                "person": person is not None,
                "options": options,
            }
        )

    def _ask(self, **request: Any) -> None:
        cls = TypeScriptHuman
        cls._bridge = cls._bridge or Bridge()
        cls._bridge.ask(self._page, human=self._number, **request)

    def _act(self, action: str, *targets: Any, given: tuple = ()) -> None:
        encoded = [self._encode(target) for target in targets]
        self._ask(action=action, targets=encoded, given=given)

    def _encode(self, target: Any) -> dict[str, Any] | None:
        if target is None:
            return None
        if isinstance(target, tuple):
            return {"point": target}
        if hasattr(target, "element_handle"):
            frame, selector = target._impl_obj._frame, target._impl_obj._selector
        else:  # The other Playwright has to find the element in some way.
            mark = next(_numbers)
            target.evaluate(f"(e, mark) => e.setAttribute('{MARK}', mark)", mark)
            frame = target.owner_frame()._impl_obj
            selector = f"[{MARK}='{mark}']"
        path: list[int] = []
        while frame.parent_frame:
            path.insert(0, frame.parent_frame.child_frames.index(frame))
            frame = frame.parent_frame
        return {"frames": path, "selector": selector}

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "speed":
            self._ask(speed=value)
        else:
            super().__setattr__(name, value)

    def move(self, target: Any, size: Any = None) -> None:
        self._act("move", target, given=_options(size=size))

    def click(
        self, target: Any = None, size: Any = None, *, button: str = "left", count=1
    ) -> None:
        self._act(
            "click", target, given=_options(size=size, button=button, count=count)
        )

    def drag(self, source: Any, target: Any, size: Any = None) -> None:
        self._act("drag", source, target, given=_options(size=size))

    def scroll(self, notches: int, *, sideways: bool = False) -> None:
        self._act("scroll", given=(notches, {"sideways": sideways}))

    def browse(self, notches: int) -> None:
        self._act("browse", given=(notches,))

    def type(self, text: str, **options: Any) -> None:
        self._act("type", given=(text, *_options(**options)))

    def fill(self, target: Any, text: str, **options: Any) -> None:
        self._act("fill", target, given=(text, *_options(**options)))

    def select(self, target: Any, option: str) -> None:
        self._act("select", target, given=(option,))

    def upload(self, target: Any, *files: Any) -> None:
        self._act("upload", target, given=tuple(map(str, files)))

    def press(self, shortcut: str) -> None:
        self._act("press", given=(shortcut,))


def _options(**options: Any) -> tuple[dict[str, Any]]:
    return ({name: value for name, value in options.items() if value is not None},)


def install() -> None:
    """Replace ``Human``, and let browsers accept a second connection."""
    from playwright.sync_api import BrowserType

    launch = BrowserType.launch

    def launch_shared(self: Any, **options: Any) -> Any:
        from conftest import free_port  # Which imports this module.

        port = free_port()
        browser = launch(self, **options, args=[f"--remote-debugging-port={port}"])
        browser.humanhands_url = f"http://127.0.0.1:{port}"
        return browser

    BrowserType.launch = launch_shared
    humanhands.Human = TypeScriptHuman


in_use = os.environ.get("HUMANHANDS_LANGUAGE") == "typescript"
if in_use:
    install()
