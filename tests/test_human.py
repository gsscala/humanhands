import asyncio
import random
import time
from itertools import pairwise
from statistics import median
from types import SimpleNamespace

import pytest

from humanhands import AsyncHuman, Human, Person
from humanhands.keys import parse_shortcut
from humanhands.performing import BlockingPerformer, finish
from humanhands.planning import Planner


class Recorder:
    """A device that notes what happens to it, on a clock that skips all waiting."""

    def __init__(self):
        self.now = 0.0
        self.log = []
        self.fail_at = None

    def position(self):
        moves = [entry[2] for entry in self.log if entry[1] == "move"]
        return moves[-1] if moves else (10.0, 10.0)

    def viewport(self):
        return None

    def locate(self, element):
        return element

    def __getattr__(self, name):
        def act(*arguments):
            if len(self.log) == self.fail_at:
                self.fail_at = None
                raise KeyboardInterrupt
            self.log.append((self.now, name, arguments))

        return act

    def names(self):
        return [name for _, name, _ in self.log if name != "move"]

    def still_down(self):
        down = set()
        for _, name, arguments in self.log:
            if name.endswith("_down"):
                down.add(arguments)
            elif name.endswith("_up"):
                down.discard(arguments)
        return down


@pytest.fixture
def device(monkeypatch):
    device = Recorder()

    def sleep(seconds):
        device.now += seconds

    async def sleep_async(seconds):
        sleep(seconds)

    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(time, "perf_counter", lambda: device.now)
    monkeypatch.setattr(asyncio, "sleep", sleep_async)
    return device


def human(device, seed=1, **options):
    rng = random.Random(seed)
    return Human(device, Person.sample(rng=rng, **options), rng=rng)


def test_clicks_inside_the_target(device):
    for seed in range(30):
        human(device, seed).click((800, 400), (60, 30))
        x, y = device.position()
        assert abs(x - 800) <= 30
        assert abs(y - 400) <= 15
        assert device.names()[-2:] == ["button_down", "button_up"]


def test_click_timing_is_a_persons_own(device):
    me = human(device)
    for _ in range(50):
        me.click()
    times = [entry[0] for entry in device.log]
    holds = [up - down for down, up in zip(times[::2], times[1::2], strict=True)]
    recorded = [click.hold for click in me.person.clicks]
    assert all(min(abs(hold - r) for r in recorded) < 1e-6 for hold in holds)


def test_double_clicks_are_quick(device):
    for seed in range(50):
        device.log.clear()
        human(device, seed).click(count=2)
        assert [entry[2] for entry in device.log] == [
            ("left", 1),
            ("left", 1),
            ("left", 2),
            ("left", 2),
        ]
        assert device.log[2][0] - device.log[0][0] < 0.4


def test_drags_with_the_button_down(device):
    human(device).drag((100, 100), (500, 300), 20)
    names = [name for _, name, _ in device.log]
    down, up = names.index("button_down"), names.index("button_up")
    assert up == len(names) - 1
    assert set(names[down + 1 : up]) == {"move"}
    assert abs(device.position()[0] - 500) <= 10


@pytest.mark.parametrize("notches", [1, 7, 40, -12])
def test_scrolls_as_far_as_asked(device, notches):
    human(device).scroll(notches)
    assert sum(down for _, _, (_, down) in device.log) == notches
    assert len(device.log) >= abs(notches)  # People sometimes go back a little.


def test_reads_its_way_down(device):
    human(device).browse(30)
    assert sum(down for _, _, (_, down) in device.log) == 30


def test_scrolls_sideways(device):
    human(device).scroll(3, sideways=True)
    assert sum(right for _, _, (right, _) in device.log) == 3
    assert all(down == 0 for _, _, (_, down) in device.log)


def test_types_and_inserts_other_characters(device):
    human(device).type("Olá, 世界", typos=2)
    text = []
    for _, name, arguments in device.log:
        if name == "insert" or (name == "key_down" and len(arguments[0]) == 1):
            text.append(arguments[0])
        elif name == "key_down" and arguments[0] == "Backspace":
            text.pop()
    assert "".join(text) == "Olá, 世界"


def test_presses_shortcuts_in_order(device):
    human(device).press("ctrl+shift+t")
    assert [(name, *arguments) for _, name, arguments in device.log] == [
        ("key_down", "Control"),
        ("key_down", "Shift"),
        ("key_down", "t"),
        ("key_up", "t"),
        ("key_up", "Shift"),
        ("key_up", "Control"),
    ]
    times = [entry[0] for entry in device.log]
    assert times == sorted(set(times))


@pytest.mark.parametrize(
    ("shortcut", "keys"),
    [
        ("a", ["a"]),
        ("+", ["+"]),
        ("Ctrl++", ["Control", "+"]),
        ("cmd+ArrowLeft", ["Meta", "ArrowLeft"]),
        ("f5", ["F5"]),
        ("space", [" "]),
    ],
)
def test_shortcut_names(shortcut, keys):
    assert parse_shortcut(shortcut) == keys


@pytest.mark.parametrize("shortcut", ["", "ctrl+", "hyper+x", "ctrl+control", "+a"])
def test_bad_shortcuts_are_rejected(shortcut):
    with pytest.raises(ValueError):
        parse_shortcut(shortcut)


def test_nothing_stays_down_after_an_interruption(device):
    for action in (
        lambda me: me.press("ctrl+shift+t"),
        lambda me: me.type("Several Words HERE"),
        lambda me: me.drag((100, 100), (500, 300), 20),
    ):
        for step in range(1, 60, 3):
            device.log.clear()
            device.fail_at = step
            try:
                action(human(device, step))
            except KeyboardInterrupt:
                pass
            assert not device.still_down()


def test_late_movements_catch_up(device, monkeypatch):
    me = human(device)
    plan = Planner(me.person, random.Random(1)).move((0, 0), (900, 500), 40)
    original = Recorder.__getattr__

    def slow(self, name):
        act = original(self, name)

        def act_slowly(*arguments):
            act(*arguments)
            self.now += 0.03

        return act_slowly

    monkeypatch.setattr(Recorder, "__getattr__", slow)
    finish(BlockingPerformer(device).perform(plan))
    assert len(device.log) < len(plan) / 2
    assert device.log[-1][2] == plan[-1].arguments
    assert device.now < plan[-1].time + 0.1


def test_the_async_version_does_the_same(device):
    def act(me):
        yield me.click((800, 400), 40)
        yield me.scroll(5)
        yield me.type("Hi there")
        yield me.press("ctrl+a")

    list(act(human(device)))
    expected = [entry[1:] for entry in device.log]
    device.log.clear()

    class Async(Recorder):
        def __getattr__(self, name):
            async def acting(*arguments):
                getattr(device, name)(*arguments)

            return acting

        def position(self):
            return device.position()

    async def main():
        rng = random.Random(1)
        for step in act(AsyncHuman(Async(), Person.sample(rng=rng), rng=rng)):
            await step

    asyncio.run(main())
    assert [entry[1:] for entry in device.log] == expected


def test_a_seed_gives_the_same_person():
    first, second = (Person.sample(rng=random.Random(4)) for _ in range(2))
    assert first == second
    people = [Person.sample(wpm=80, rng=random.Random(i)) for i in range(20)]
    assert median(p.typist.wpm for p in people) == pytest.approx(80, rel=0.1)


class Page(Recorder):
    """A page 600 pixels high, with elements further down or up."""

    def __init__(self, stuck=False):
        super().__init__()
        self.stuck = stuck

    def viewport(self):
        return 800, 600

    def locate(self, element):
        turned = sum(entry[2][1] for entry in self.log if entry[1] == "scroll")
        y = element["y"] - (0 if self.stuck else 100 * turned)
        return {**element, "y": y}


@pytest.mark.parametrize("y", [5000, -3000])
def test_scrolls_to_elements_out_of_sight(device, y):
    page = Page()
    button = {"x": 100, "y": y, "width": 80, "height": 30}
    human(page).click(button)
    top = page.locate(button)["y"]
    assert 0 <= top <= 600
    assert 100 <= page.position()[0] <= 180
    assert top <= page.position()[1] <= top + 30
    assert page.names()[-2:] == ["button_down", "button_up"]


def test_aims_at_the_visible_part(device):
    for y in (-28, 570):  # Two pixels more than half of it can be seen.
        button = {"x": 100, "y": y, "width": 80, "height": 56}
        for seed in range(40):
            page = Page()
            human(page, seed).click(button)
            assert 0 <= page.position()[1] <= 600
            assert "scroll" not in page.names()


def test_stays_off_the_edge(device):
    button = {"x": 100, "y": 200, "width": 60, "height": 12}
    for seed in range(300):
        device.log.clear()
        human(device, seed).move(button)
        x, y = device.position()
        assert 101 <= x <= 159 and 201 <= y <= 211


def test_gives_up_on_elements_that_stay_out_of_sight(device):
    page = Page(stuck=True)
    with pytest.raises(ValueError, match="scrolled into view"):
        human(page).click({"x": 0, "y": 5000, "width": 9, "height": 9})
    assert set(page.names()) == {"scroll"}


def test_drags_between_elements(device):
    source = {"x": 100, "y": 100, "width": 20, "height": 20}
    target = {"x": 500, "y": 300, "width": 40, "height": 40}
    human(device).drag(source, target)
    down = next(i for i, entry in enumerate(device.log) if entry[1] == "button_down")
    x, y = device.log[down - 1][2]
    assert 100 <= x <= 120 and 100 <= y <= 120
    x, y = device.position()
    assert 500 <= x <= 540 and 300 <= y <= 340


def test_drags_from_an_element_to_a_point(device):
    source = {"x": 100, "y": 100, "width": 20, "height": 20}
    human(device).drag(source, (500, 300), 40)
    down = next(i for i, entry in enumerate(device.log) if entry[1] == "button_down")
    x, y = device.log[down - 1][2]
    assert 100 <= x <= 120 and 100 <= y <= 120
    x, y = device.position()
    assert abs(x - 500) <= 20 and abs(y - 300) <= 20


@pytest.mark.parametrize("ends", [(300, 780), (5000, 5490), (5490, 5000), (-900, -500)])
def test_scrolls_until_both_ends_of_a_drag_are_visible(device, ends):
    for seed in range(20):
        page = Page()
        source, target = ({"x": 90, "y": y, "width": 20, "height": 20} for y in ends)
        human(page, seed).drag(source, target)
        assert "scroll" not in page.names()[page.names().index("button_down") :]
        assert all(0 <= page.locate(end)["y"] + 10 <= 600 for end in (source, target))
        assert abs(page.position()[1] - page.locate(target)["y"] - 10) <= 10


def test_impossible_drags_do_nothing(device):
    near, far = ({"x": 0, "y": y, "width": 20, "height": 20} for y in (100, 5000))
    for source, target, size, error, message in (
        (near, far, None, ValueError, "into view together"),
        ((5, 5), far, 20, ValueError, "out of sight"),
        (near, (5, 5), None, TypeError, "needs a size"),
        (near, near, 20, TypeError, "measured"),
    ):
        page = Page()
        with pytest.raises(error, match=message):
            human(page).drag(source, target, size)
        assert not page.log


def test_nothing_stays_down_after_a_cancellation():
    class Async(Recorder):
        def __getattr__(self, name):
            async def acting(*arguments):
                self.log.append((0, name, arguments))
                if arguments == ("Shift",) and name == "key_down":
                    asyncio.current_task().cancel()

            return acting

    device = Async()

    async def main():
        task = asyncio.ensure_future(AsyncHuman(device).press("ctrl+shift+t"))
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())
    assert [(name, *arguments) for _, name, arguments in device.log] == [
        ("key_down", "Control"),
        ("key_down", "Shift"),
        ("key_up", "Shift"),
        ("key_up", "Control"),
    ]


def test_a_seed_repeats_everything_on_a_playwright_page(device):
    page = SimpleNamespace(viewport_size={"width": 1280, "height": 720}, mouse=device)
    paths = []
    for _ in range(2):
        device.log.clear()
        device.now = 0.0
        Human(page, rng=random.Random(5)).move((400, 300), 20)
        paths.append(list(device.log))
    assert paths[0] == paths[1]


def test_points_need_a_size_and_elements_do_not(device):
    with pytest.raises(TypeError, match="needs a size"):
        human(device).click((5, 5))
    with pytest.raises(TypeError, match="measured"):
        human(device).click({"x": 0, "y": 0, "width": 9, "height": 9}, 5)


def test_speed_shortens_everything_alike(device):
    times = []
    for speed in (1, 4):
        device.now = 0.0
        device.log.clear()
        rng = random.Random(1)
        me = Human(device, Person.sample(rng=rng), rng=rng, speed=speed)
        me.click((800, 400), 40)
        me.type("Dear Sir or Madam")
        times.append([entry[0] for entry in device.log])
    assert times[1] == pytest.approx([time / 4 for time in times[0]])


def test_speed_can_change_but_double_clicks_stay_quick(device):
    me = human(device)
    me.speed = 0.1
    me.click(count=2)
    assert device.log[2][0] - device.log[0][0] < 0.4
    for speed in (0, -1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="positive"):
            me.speed = speed
    assert me.speed == 0.1


def test_fill_selects_the_old_text_where_it_cannot_look(device):
    human(device).fill((300, 200), "new", size=30)
    keys = [entry[2][0] for entry in device.log if entry[1] == "key_down"]
    assert keys[1:] == ["a", "n", "e", "w"]
    device.log.clear()
    human(device).fill((300, 200), "", size=30)
    keys = [entry[2][0] for entry in device.log if entry[1] == "key_down"]
    assert keys[1:] == ["a", "Backspace"]


def test_searches_in_lists_never_pause_for_long(device):
    for seed in range(100):
        rng = random.Random(seed)
        plan = Planner(Person.sample(rng=rng), rng).find("new z", -3)
        times = [action.time for action in plan]
        assert times == sorted(times)
        assert max(b - a for a, b in pairwise(times)) < 0.71
        assert [a.arguments[0] for a in plan if a.name == "key_down"] == [
            *"new z",
            *["ArrowUp"] * 3,
        ]
