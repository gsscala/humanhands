# humanhands

humanhands uses a mouse and keyboard like one particular person would. It moves, clicks,
scrolls, types, and presses shortcuts, in a [Playwright](https://playwright.dev/python/)
page or on your desktop. The timing comes from recordings of real people. Watch it write a
postcard on [humanhands.gsscala.com](https://humanhands.gsscala.com/).

```python
from humanhands import Human
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    page = p.chromium.launch(headless=False).new_page()
    page.goto("https://en.wikipedia.org")

    me = Human(page)
    me.click(page.get_by_role("searchbox").first)
    me.type("Typewriter", typos=1)
    me.press("Enter")
```

If something is out of sight, `click` and `move` scroll to it first.

## Installation

```console
pip install humanhands             # For Playwright, which you install yourself
pip install 'humanhands[desktop]'  # For the desktop
```

On Linux, the desktop version compiles a dependency, which takes a C compiler and Python's
headers (`sudo apt install gcc python3-dev`). It needs X11; under Wayland, only windows
that run through XWayland react. macOS asks you to allow controlling the computer.

## Usage

### On the desktop

There are no elements to measure, so say where something is and how large:

```python
from humanhands import Desktop, Human

me = Human(Desktop())
me.click((800, 450), size=(120, 40))
me.type("Hello!")
```

### With asyncio

`AsyncHuman` has the same methods for Playwright's async API:

```python
me = AsyncHuman(page)
await me.click(page.get_by_role("button"))
```

### Actions

| Action | What it does |
| --- | --- |
| `move(target, size)` | Moves to an element, or to a point given its size |
| `click(target, size, button="left", count=1)` | Clicks a target, or where the pointer is; `count=2` double-clicks |
| `drag(source, target, size)` | Drags from one element or point to another. `size` is that of the points |
| `scroll(notches, sideways=False)` | Turns the wheel down, or up if negative; a notch is about 100 pixels |
| `browse(notches)` | Reads on for that many notches, with pauses and sometimes going back |
| `type(text, wpm=None, typos=0)` | Types a text; `typos=1` mistypes and corrects as often as the person did |
| `press("ctrl+shift+t")` | Presses a key or shortcut |

Keys have the names that Playwright uses, such as `ArrowLeft` and `Escape`. Upper and lower
case don't matter, and common short names such as `ctrl`, `cmd`, and `esc` work too.
`ControlOrMeta` is Cmd on a Mac and Ctrl elsewhere.

If an action is interrupted, every key and button that was down is released.

### The same person every time

Each `Human` is a different person unless you say otherwise. Pass a seed to get somebody
back, and `wpm` to choose how fast they type:

```python
import random
from humanhands import Human, Person

anna = Person.sample(wpm=70, rng=random.Random(42))
me = Human(page, anna)
```

### Other devices

Anything with the methods of `humanhands.Device` can be controlled, such as a remote
desktop or a phone emulator.

## Where the movements come from

| | Source | Real people |
| --- | --- | ---: |
| Pointer movements | [humanpath](https://github.com/gsscala/humanpath) | 131 |
| Typing, typos, and shortcuts | [humankeys](https://github.com/gsscala/humankeys) | 74 |
| Scrolling | [humanpath](https://github.com/gsscala/humanpath) | 34 |
| Clicks | 2,145 recorded clicks, in this package | 45 |

Both libraries compare themselves with other generators, using classifiers trained to tell
generated input from real input. They come out ahead of every open-source tool tested, but
can still be told apart from real people.

These are different groups of people, so a simulated person has one's typing and another's
clicks. Real people probably combine such habits in ways that this doesn't capture. We
haven't measured how realistic the combination is, nor tried commercial bot detection.

Some details are estimates, because the recordings don't cover them: the gap within a
double click, how quickly drags begin and end, and that modifiers other than Shift are
timed like Shift.

## Contributing

You need [uv](https://docs.astral.sh/uv/). Before opening a pull request, run:

```console
uv run playwright install chromium
uv run pytest
uv run ruff check
uv run ruff format
```

`tools/build_clicks.py` rebuilds the recorded clicks.

## License

The code is under the [MIT license](https://github.com/gsscala/humanhands/blob/main/LICENSE).
The clicks in `clicks.bin` are adapted from Latifzadeh, Gwizdka, and Leiva,
[A Versatile Dataset of Mouse and Eye Movements on Search Engine Results
Pages](https://zenodo.org/records/15236546), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See
[NOTICE](https://github.com/gsscala/humanhands/blob/main/NOTICE).
