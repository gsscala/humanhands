import asyncio
import random
import time
from statistics import median

import pytest

from humanhands import AsyncHuman, Human, Person
from humanhands.keys import parse_shortcut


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
            down = set()
            for _, name, arguments in device.log:
                if name.endswith("_down"):
                    down.add(arguments)
                elif name.endswith("_up"):
                    down.discard(arguments)
            assert not down


def test_late_movements_catch_up(device, monkeypatch):
    me = human(device)
    plan = me._plan.move((0, 0), (900, 500), 40)
    original = Recorder.__getattr__

    def slow(self, name):
        act = original(self, name)

        def act_slowly(*arguments):
            act(*arguments)
            self.now += 0.03

        return act_slowly

    monkeypatch.setattr(Recorder, "__getattr__", slow)
    me._perform(plan)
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


def test_points_need_a_size_and_elements_do_not(device):
    with pytest.raises(TypeError, match="needs a size"):
        human(device).click((5, 5))
    with pytest.raises(TypeError, match="measured"):
        human(device).click({"x": 0, "y": 0, "width": 9, "height": 9}, 5)
