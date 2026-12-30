---
name: humanhands
description: Use a web page or desktop with human hands - move, click, scroll, and type like a real person - through the humanhands MCP server, Python package, or npm package. Use when the user wants an agent or script to click, type, or fill in forms in a browser like a person, or mentions humanhands.
---

# humanhands

humanhands moves the mouse, scrolls, and types with the timing of recorded people. It only
acts. Reading the page and opening addresses is up to Playwright or another browser tool.

## Choose a way

- **Use the MCP tools** (`click`, `fill`, `type`, and so on from the `humanhands` server) to
  do something in a page yourself. If they are missing, help the user to
  [connect them](https://github.com/gsscala/humanhands#connect-your-agent).
- **Write a script** if the user wants to run the same thing again. If the site is
  unfamiliar, do it once with the MCP tools, call `script`, and edit what it returns.

## Use the MCP tools

- Look at the page with your other browser tool, then act. A snapshot's `button "Save"` is
  the target `role=button[name="Save"]`.
- Upper and lower case have to match, and pages can show a name in capitals that is not
  written so. If a name matches nothing, ignore case: `role=link[name="Apply now" i]`.
- An id that starts with a digit is written `[id="7a-b"]`, not `#7a-b`.
- A date field is one target, such as `input[type=date]`. Fill it with `1991-03-09`,
  however the page shows dates.
- If a reply says that several elements match, append ` >> nth=0`, ` >> nth=1`, and so on.
- If a reply says that something is covered, look at the page and close what is in the way,
  such as a cookie banner. If it is an open menu or a list of suggestions,
  `press` Escape, or Tab if that leaves it open.
- If a reply says that a field now contains something else than you typed, the page cut or
  changed it. Check whether that is what you want.
- If a reply says that a dialog opened, answer it with the other tool, then call `wait`.
- If an action is still going on, call `wait`. Don't repeat it.
- Open addresses with the other tool. Don't click or type with it, because the pointer would
  be in two places.
- In the script that `script` returns, replace typed passwords with
  `os.environ["..."]`, and check the answers to dialogs, which are only assumed.
- Don't scroll before a click or fill, which scroll by themselves.
- After filling in a form, read the values back with the other tool before you send it.
- Before you send, buy, or delete something, make sure that the user wants it.

## Write a script

First look at the real page, with a browser tool or a short Playwright script that prints
`page.locator("body").aria_snapshot()`. Don't guess the names of buttons and fields.

```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["humanhands>=0.4", "playwright"]
# ///
import random

from humanhands import Human, Person
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=False)
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto("https://example.com/apply")

    anna = Person.sample(wpm=80, rng=random.Random(1))
    me = Human(page, anna)

    me.fill(page.get_by_label("Name"), "Ada Lovelace", typos=1)
    me.select(page.get_by_label("Country"), "New Zealand")
    me.upload(page.get_by_role("button", name="Attach CV"), "cv.pdf")
    me.click(page.get_by_role("button", name="Send"))
    page.get_by_text("Thank you").wait_for()
    browser.close()
```

Run it with `uv run demo.py`. Without Chrome installed, leave out `channel` and run
`uvx playwright install chromium` once.

| Action | Notes |
| --- | --- |
| `me.click(target, button="left", count=1)` | `count=2` double-clicks. Without a target, clicks where the pointer is |
| `me.move(target)` | For menus that open on hover |
| `me.drag(source, target)` | |
| `me.fill(target, text, typos=0, wpm=None)` | Clicks the field and replaces its text. Dates are written like `1991-03-09` |
| `me.type(text, typos=0, wpm=None)` | Types where the focus is |
| `me.press("ControlOrMeta+a")` | A key or shortcut |
| `me.select(target, option)` | Any dropdown, by the option's label. Don't open it first |
| `me.upload(target, *files)` | `target` is the button that opens the file chooser |
| `me.scroll(notches)` | A notch is about 100 pixels. Negative goes up |
| `me.browse(notches)` | Scrolls slowly like somebody who is reading |

Targets are Playwright locators that match one element, also in iframes
(`page.frame_locator(...)`). With Playwright's async API, use `AsyncHuman` and `await`.

Rules that prevent most mistakes:

- Do everything through `me`. `page.click()`, `locator.fill()`, and `page.mouse` jump, and
  the pointer is then not where humanhands thinks it is. Use `page` only to open addresses, wait,
  and check.
- Don't scroll before a click. humanhands scrolls to what is out of sight.
- Wait for what an action should cause (`wait_for`, `page.wait_for_url`) and not for a
  number of seconds.
- Before an action that opens a dialog, say how to answer it:
  `page.once("dialog", lambda dialog: dialog.accept())`. Playwright dismisses it otherwise.
- Keep one `Human` per tab, and give them all the same `Person`.

To let the user watch, pass `show_cursor=True` to `Human`, which draws the pointer in the
page, and `speed=2` to do everything twice as fast. The page can see the drawn pointer, and
nobody types that fast, so leave both out if the input should pass for a person's.

## In TypeScript

Write the script in TypeScript if the project does. `npm install humanhands` works with the
Playwright that is already there. The actions and rules are the same, everything needs
`await`, and options go into an object:

```ts
import { chromium } from "playwright";
import { Human, Person } from "humanhands";

const browser = await chromium.launch({ channel: "chrome", headless: false });
const page = await browser.newPage();
await page.goto("https://example.com/apply");

const anna = Person.sample({ wpm: 80, seed: 1 });
const me = new Human(page, { person: anna });

await me.fill(page.getByLabel("Name"), "Ada Lovelace", { typos: 1 });
await me.select(page.getByLabel("Country"), "New Zealand");
await me.upload(page.getByRole("button", { name: "Attach CV" }), "cv.pdf");
await me.click(page.getByRole("button", { name: "Send" }));
await page.getByText("Thank you").waitFor();
await browser.close();
```

- A right click is `me.click(target, { button: "right" })`, a double click `{ count: 2 }`.
- To watch, pass `{ showCursor: true, speed: 2 }` to `Human`.
- An `ActionError` says what is in the way.

## On the desktop

`pip install 'humanhands[desktop]'`, then `Human(Desktop())`. There are no elements, so pass
the center and size of things: `me.click((800, 450), size=(120, 40))`. This moves the user's
real mouse, so ask before you run it.
