# humanhands

[![PyPI](https://img.shields.io/pypi/v/humanhands)](https://pypi.org/project/humanhands/)
[![npm](https://img.shields.io/npm/v/humanhands)](https://www.npmjs.com/package/humanhands)
[![Python versions](https://img.shields.io/pypi/pyversions/humanhands)](https://pypi.org/project/humanhands/)
[![Tests](https://img.shields.io/github/actions/workflow/status/gsscala/humanhands/test.yml?label=tests)](https://github.com/gsscala/humanhands/actions/workflows/test.yml)
[![License: MIT and CC-BY-4.0](https://img.shields.io/badge/license-MIT%20%2B%20CC--BY--4.0-blue)](LICENSE)
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/gsscala/humanhands)

**Give your AI agent human hands.** humanhands is an MCP server that lets agents such as
Claude Code and Cursor move, click, scroll, and type in Chrome like one particular person
would. The timing comes from recordings of real people, and it is the state of the art: in
[our benchmarks](#where-the-movements-come-from), it comes closer to real people than every
other open-source tool.

**It gets through reCAPTCHA.** Agents have used humanhands to fill in and send forms on three
live sites protected by Google's reCAPTCHA. All three were accepted, and none showed a
challenge.

Watch it write a postcard on [humanhands.gsscala.com](https://humanhands.gsscala.com).

[MCP server listing on Glama](https://glama.ai/mcp/servers/gsscala/humanhands).

<!-- mcp-name: io.github.gsscala/humanhands -->

## Connect your agent

humanhands only acts. To see the page, the agent uses another MCP server in the same Chrome,
such as [chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp). You
need [uv](https://docs.astral.sh/uv/) and Node.

1. Start a Chrome that both can connect to. It needs a profile of its own:

   ```console
   google-chrome --remote-debugging-port=9222 --user-data-dir=$HOME/.humanhands-chrome
   ```

   On a Mac, write `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"` instead
   of `google-chrome`.

   Any program on your computer can control a Chrome that was started this way, so close it
   when you are done.

2. Add both servers. In Claude Code:

   ```console
   claude mcp add chrome -- npx -y chrome-devtools-mcp@latest --browserUrl http://127.0.0.1:9222
   claude mcp add humanhands -- uvx --from 'humanhands[mcp]@latest' humanhands-mcp
   ```

   In the settings of other agents:

   ```json
   {
     "mcpServers": {
       "chrome": {
         "command": "npx",
         "args": ["-y", "chrome-devtools-mcp@latest", "--browserUrl", "http://127.0.0.1:9222"]
       },
       "humanhands": {
         "command": "uvx",
         "args": ["--from", "humanhands[mcp]@latest", "humanhands-mcp"]
       }
     }
   }
   ```

   humanhands uses the Chrome you started, so there is no `playwright install` to run. The
   server needs Python 3.11 or later. If uv picks an older one, add `--python 3.13` after
   `uvx`. With `@latest`, you get new versions when the agent starts. Without it, uv keeps the
   one it downloaded first.

3. Optionally, add the skill that teaches your agent to use its hands well:

   ```console
   npx skills add gsscala/humanhands
   ```

Then open a page in that Chrome and ask: *Fill in the form in the open tab with my details.
Use humanhands to click and type.*

### Tools

| Tool | What it does |
| --- | --- |
| `click` | Clicks something, after scrolling to it if it is out of sight |
| `fill` | Clicks a field and replaces what it contains. Dates are written like `1991-03-09` |
| `type` | Types a text, with typos and corrections if you like |
| `press` | Presses a key or shortcut |
| `select` | Chooses an option of a dropdown |
| `upload` | Clicks what opens a file chooser and chooses files |
| `drag` | Drags one thing onto another |
| `move` | Moves to something, such as a menu that opens on hover |
| `scroll` | Turns the wheel |
| `browse` | Reads on, with pauses and sometimes going back |
| `wait` | Waits for an action that takes long, such as typing a letter |
| `script` | Returns everything done so far as a Python script, to run it again |

The agent keeps the same hands for the whole session. If it is interrupted, every key and
button that was down is released.

### Options

Add these after `humanhands-mcp`:

| Option | What it does |
| --- | --- |
| `--wpm 80` | Picks somebody who types at about this speed |
| `--seed 1` | Gives the agent the same person's hands every time |
| `--speed 2` | Does everything twice as fast |
| `--show-cursor` | Draws the pointer in the page, so that you can watch |
| `--cdp-url` | Where Chrome listens, if not at `http://127.0.0.1:9222` |

## In your own scripts

Everything an agent can do is also a method in [TypeScript](#in-typescript) and Python.

### In Python

Use a [Playwright](https://playwright.dev/python/) page or your desktop:

```console
pip install humanhands             # For Playwright, which you install yourself
pip install 'humanhands[desktop]'  # For the desktop
```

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

If something is out of sight, `click` and `move` scroll to it first, also in lists and
panels inside the page. They follow what moves, and raise `ValueError` if something else
covers it.

### In TypeScript

The [npm package](https://github.com/gsscala/humanhands/tree/main/typescript#readme) has the
same actions, for the Playwright you already use in Node:

```console
npm install humanhands
```

```ts
import { Human } from "humanhands";

const me = new Human(page);
await me.click(page.getByRole("searchbox").first());
await me.type("Typewriter", { typos: 1 });
await me.press("Enter");
```

What follows is written for Python. In TypeScript, options go into an object, and a seed is
just a number: `Person.sample({ wpm: 70, seed: 42 })`.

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

### Filling in forms

```python
me.fill(page.get_by_label("Name"), "Ada Lovelace")
me.select(page.get_by_label("Country"), "New Zealand")
me.upload(page.get_by_text("Attach your CV"), "cv.pdf")
```

`fill` replaces what is in the field. A line break or tab in the text stays in the field,
and doesn't send the form or go to the next field. `select` works with `<select>` and with dropdowns that
a page builds itself, if their options have the ARIA role `option`. In a `<select>`, it
finds the option with the keyboard; on a Mac, Playwright sets it. For `upload`, pass the
button that opens the file chooser. The chooser itself never appears.

### With asyncio

`AsyncHuman` has the same methods for Playwright's async API:

```python
me = AsyncHuman(page)
await me.click(page.get_by_role("button"))
```

### On the desktop

There are no elements to measure, so say where something is and how large:

```python
from humanhands import Desktop, Human

me = Human(Desktop())
me.click((800, 450), size=(120, 40))
me.type("Hello!")
```

On Linux, the desktop version compiles a dependency, which takes a C compiler and Python's
headers (`sudo apt install gcc python3-dev`). It needs X11; under Wayland, only windows
that run through XWayland react. macOS asks you to allow controlling the computer.

### The same person every time

Each `Human` is a different person unless you say otherwise. Pass a seed to get somebody
back, and `wpm` to choose how fast they type:

```python
import random
from humanhands import Human, Person

anna = Person.sample(wpm=70, rng=random.Random(42))
me = Human(page, anna)
```

### Showing the pointer

```python
me = Human(page, speed=2, show_cursor=True)
me.speed = 6  # Hurry through the cover letter
me.fill(page.get_by_label("Cover letter"), letter)
me.speed = 2
```

Playwright doesn't move the real pointer, so `show_cursor` draws one in the page. `speed`
applies to everything, pauses included. Leave both out when the input should pass for a
person's: the page can see the drawn pointer, and nobody types at six times their speed.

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

The TypeScript version is in `typescript`, and has to do the same as the Python version. Both
have the same modules, and use the files in `src/humanhands/scripts`, which run inside of
pages. After changing either version, also run:

```console
cd typescript
npm ci
npx playwright install chromium
npm run check
npm test
cd ..
HUMANHANDS_LANGUAGE=typescript uv run pytest
```

The last command runs the tests of the Python version with the TypeScript one, in the same
browser. If you change how movements or typing are planned, `uv run
tools/plan_like_typescript.py` records the new plans that both have to agree on.

## License

The code is under the [MIT license](https://github.com/gsscala/humanhands/blob/main/LICENSE).
The clicks in `clicks.bin` are adapted from Latifzadeh, Gwizdka, and Leiva,
[A Versatile Dataset of Mouse and Eye Movements on Search Engine Results
Pages](https://zenodo.org/records/15236546), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See
[NOTICE](https://github.com/gsscala/humanhands/blob/main/NOTICE).
