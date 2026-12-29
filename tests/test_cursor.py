"""The drawn pointer, in a real browser."""

import random

import pytest
from conftest import person

from humanhands import Human

STATE = """() => {
  const cursor = document.querySelector("humanhands-cursor");
  if (!cursor || getComputedStyle(cursor).visibility === "hidden") return null;
  const tip = cursor.getBoundingClientRect();
  return [tip.x, tip.y, cursor.matches(":popover-open")];
}"""


@pytest.fixture
def me(page):
    return Human(page, person(), rng=random.Random(3), speed=4, show_cursor=True)


def test_is_drawn_only_on_request(page):
    Human(page, person(), speed=4).move((300, 200), 20)
    assert page.evaluate(STATE) is None


def test_is_where_the_pointer_is(page, me):
    me.click(page.locator("#name"))
    x, y, on_top = page.evaluate(STATE)
    box = page.locator("#name").bounding_box()
    assert box["x"] <= x <= box["x"] + box["width"]
    assert box["y"] <= y <= box["y"] + box["height"]
    assert on_top
    assert ["click", "name", True] in page.evaluate("log")  # It is not in the way.


def test_waits_on_the_next_page(page, me):
    page.route(
        "http://test/*",
        lambda route: route.fulfill(content_type="text/html", body="<p>Hi"),
    )
    page.goto("http://test/1")
    me.move((300, 200), 20)
    before = page.evaluate(STATE)
    assert before
    page.goto("http://test/2")
    assert page.evaluate(STATE) == before


def test_is_drawn_once_when_it_changes_frames(page):
    page.evaluate("""() => document.body.insertAdjacentHTML("beforeend",
        `<iframe srcdoc="<body>x" style="position: absolute; left: 400px; top: 300px;
        width: 300px; height: 200px; border: 0"></iframe>`)""")
    page.frame_locator("iframe").locator("body").wait_for()
    me = Human(page, person(), rng=random.Random(3), speed=4, show_cursor=True)
    outside, inside = page.frames
    me.move((200, 150), 20)
    assert outside.evaluate(STATE) and not inside.evaluate(STATE)
    me.move((550, 400), 20)
    assert inside.evaluate(STATE) and not outside.evaluate(STATE)
    me.move((200, 150), 20)
    assert outside.evaluate(STATE) and not inside.evaluate(STATE)
    page.mouse.move(500, 299.7)  # Just on the edge.
    page.mouse.move(500, 350)
    assert inside.evaluate(STATE) and not outside.evaluate(STATE)


def test_stays_above_dialogs(page, me):
    me.move((640, 100), 20)
    page.evaluate("""() => {
        document.body.insertAdjacentHTML("beforeend", `<dialog style="position: fixed;
            inset: 0; margin: 0; width: 100%; height: 100%; background: #fff">`);
        document.querySelector("dialog").showModal();
    }""")
    me.move((640, 400), 20)
    x, y, _ = page.evaluate(STATE)
    clip = {"x": x - 5, "y": y - 5, "width": 30, "height": 30}
    drawn = page.screenshot(clip=clip)
    page.evaluate("document.querySelector('humanhands-cursor').remove()")
    assert drawn != page.screenshot(clip=clip)
