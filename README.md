# humanhands

humanhands gives your script state-of-the-art human mouse movement, scrolling, and typing.
It uses a mouse and keyboard like one particular person would, in a
[Playwright](https://playwright.dev/python/) page or on your desktop. The timing comes from
recordings of real people. Watch it write a postcard on
[humanhands.gsscala.com](https://humanhands.gsscala.com).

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
pip install 'humanhands[mcp]'      # For AI agents. Needs Python 3.11
```

On Linux, the desktop version compiles a dependency, which takes a C compiler and Python's
headers (`sudo apt install gcc python3-dev`). It needs X11; under Wayland, only windows
that run through XWayland react. macOS asks you to allow controlling the computer.

## Usage

### With an AI agent

humanhands has an MCP server that gives agents such as Claude Code and Cursor human hands.
It only acts. To see the page, the agent uses another MCP server in the same Chrome, such as
[chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp).

Start a Chrome that both can connect to. It needs a profile of its own:

```console
google-chrome --remote-debugging-port=9222 --user-data-dir=$HOME/.humanhands-chrome
```

Then add both servers to your agent's settings:

```json
{
  "mcpServers": {
    "chrome": {
      "command": "npx",
      "args": ["-y", "chrome-devtools-mcp@latest", "--browserUrl", "http://127.0.0.1:9222"]
    },
    "humanhands": {
      "command": "uvx",
      "args": ["--from", "humanhands[mcp]", "humanhands-mcp"]
    }
  }
}
```

The agent gets every action below as a tool. A `script` tool also returns what it did as a
Python script, so you can let it find its way through a site once and then record the
script. Add `--show-cursor`, `--speed 2`, `--wpm 80`, or `--seed 1` (always the same person)
to the arguments if you like. Any program on your computer can control a Chrome that was
started this way, so close it when you are done.

### With a coding agent

A skill teaches agents such as Claude Code to write humanhands scripts, use the MCP server,
and record demos:

```console
npx skills add gsscala/humanhands
```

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

### Filling in forms

```python
me.fill(page.get_by_label("Name"), "Ada Lovelace")
me.select(page.get_by_label("Country"), "New Zealand")
me.upload(page.get_by_text("Attach your CV"), "cv.pdf")
```

`fill` replaces what is in the field. `select` works with `<select>` and with dropdowns that
a page builds itself, if their options have the ARIA role `option`. In a `<select>`, it
finds the option with the keyboard; on a Mac, Playwright sets it. For `upload`, pass the
button that opens the file chooser. The chooser itself never appears.

### Recording a demo

```python
me = Human(page, speed=2, show_cursor=True)
me.speed = 6  # Hurry through the cover letter
me.fill(page.get_by_label("Cover letter"), letter)
me.speed = 2
```

Playwright doesn't move the real pointer, so `show_cursor` draws one in the page. `speed`
applies to everything, pauses included. Leave both out when the input should pass for a
person's: the page can see the drawn pointer, and nobody types at six times their speed.

### Actions

| Action | What it does |
| --- | --- |
| `move(target, size)` | Moves to an element, or to a point given its size |
| `click(target, size, button="left", count=1)` | Clicks a target, or where the pointer is; `count=2` double-clicks |
| `drag(source, target, size)` | Drags from one element or point to another. `size` is that of the points |
| `scroll(notches, sideways=False)` | Turns the wheel down, or up if negative; a notch is about 100 pixels |
| `browse(notches)` | Reads on for that many notches, with pauses and sometimes going back |
| `type(text, wpm=None, typos=0)` | Types a text; `typos=1` mistypes and corrects as often as the person did |
| `fill(target, text, size=None, wpm=None, typos=0)` | Clicks a field and replaces what it contains |
| `select(target, option)` | Chooses an option of a dropdown by its label. Playwright only |
| `upload(target, *files)` | Clicks what opens a file chooser and chooses files. Playwright only |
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

In our benchmarks, both libraries come closer to real people than every other open-source
tool we tested. A classifier tries to tell their input from real input. At 0.50 it is
guessing, and at 1.00 it is always right:

| | Ours | Best other tool | Real person |
| --- | ---: | ---: | ---: |
| [Mouse movement](https://humanpath.gsscala.com/#comparison), 12 other tools | **0.81** | 0.86 | 0.60 |
| [Scrolling](https://humanpath.gsscala.com/#scrolling-comparison), 35 other tools | **0.66** | 0.95 | 0.63 |
| [Typing](https://humankeys.gsscala.com/#comparison), 21 other tools | **0.84** | 0.98 | 0.50 |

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
