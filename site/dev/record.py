"""Record humanhands sending a postcard, for the demo on the site.

    uv run python site/dev/record.py

Several people do it, each in a wide and a narrow window. What reaches the browser is
written to site/assets/demo-*.json, with times in milliseconds.
"""

import json
import random
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

from humanhands import Human, Person
from humanhands.devices import PlaywrightDevice

SITE = Path(__file__).parents[1]
WINDOWS = {"wide": (760, 450), "narrow": (340, 520)}
PEOPLE = {21: 85, 5: 65, 8: 95, 11: 55, 3: 75}  # Seeds and typing speeds.
TO = "Grandma Ruth"
MESSAGE = "The sea is freezing, but we swam anyway. Back on Sunday!"


class Recorder(PlaywrightDevice):
    """Notes when each method is called, and with what."""

    def __init__(self, page, rng):
        super().__init__(page, rng)
        self.start = time.perf_counter()
        self.events = [[0, "move", *self.whole(self.position())]]

    def __getattribute__(self, name):
        method = super().__getattribute__(name)
        if name not in REPLAYED:
            return method

        def noted(*arguments):
            self.events.append([self.now(), name, *self.whole(arguments)])
            return method(*arguments)

        return noted

    def now(self):
        return round(1000 * (time.perf_counter() - self.start))

    @staticmethod
    def whole(arguments):
        return [round(a, 1) if isinstance(a, float) else a for a in arguments]


REPLAYED = {"move", "button_down", "button_up", "key_down", "key_up", "scroll"}


def record(window, seed):
    rng = random.Random(seed)
    width, height = WINDOWS[window]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto((SITE / "postcard.html").as_uri())
        page.wait_for_timeout(500)
        device = Recorder(page, rng)
        person = Person.sample(wpm=PEOPLE[seed], rng=rng)
        me = Human(device, person, rng=rng)

        to = page.get_by_role("textbox", name="To")
        message = page.get_by_role("textbox", name="Message")
        stamp = page.locator("#lighthouse")
        corner = page.locator(".slot")
        friday = page.locator("label", has_text="Fri")
        send = page.get_by_role("button", name="Send")

        steps = []
        for act in (
            lambda: me.click(to),
            lambda: me.type(TO),
            lambda: me.press("Tab"),
            lambda: me.type(MESSAGE, typos=1),
            lambda: me.drag(stamp, corner),
            lambda: me.click(friday),
            lambda: me.click(send),
            lambda: me.scroll(-4),
        ):
            steps.append(device.now())
            act()

        assert to.inner_text() == TO
        assert message.inner_text() == MESSAGE
        assert page.locator(".slot .stamp").count() == 1
        assert page.get_by_role("status").inner_text() == "Sent. It leaves on Friday."
        browser.close()
    mistakes = sum(event[1:] == ["key_down", "Backspace"] for event in device.events)
    print(window, seed, f"{device.now() / 1000:.1f} s, {mistakes} times Backspace")
    return {"wpm": person.typist.wpm, "steps": steps, "events": device.events}


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:  # Few enough to keep up with the plans.
        runs = {w: [pool.submit(record, w, s) for s in PEOPLE] for w in WINDOWS}
        for window, people in runs.items():
            data = [person.result() for person in people]
            text = json.dumps(data, separators=(",", ":"))
            (SITE / "assets" / f"demo-{window}.json").write_text(text)
