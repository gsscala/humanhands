---
name: humanhands
description: Control a web page or desktop with human-like mouse movement, scrolling, and typing, using the humanhands Python package or its MCP server. Use when the user wants to record a product demo or screen recording of a website, wants browser automation that moves and types like a person, or mentions humanhands.
---

# humanhands

humanhands moves the mouse, scrolls, and types with the timing of recorded people. It only
acts. Reading the page and opening addresses is up to Playwright or another browser tool.

## Choose a way

- **Write a script** when the result has to be repeatable, which includes every demo video.
  A script has no pauses for thinking, and one bad scene can be fixed and recorded again.
- **Use the MCP tools** (`click`, `fill`, `script`, and so on from the `humanhands` server)
  when each step depends on what the last one showed. If they are missing, set them up as in
  the [README](https://github.com/gsscala/humanhands#with-an-ai-agent), or write a script.

For a demo of an unfamiliar site, do both: find the way through with the MCP tools, call
`script`, and edit what it returns.

## Write a script

First look at the real page, with a browser tool or a short Playwright script that prints
`page.locator("body").aria_snapshot()`. Don't guess the names of buttons and fields.

```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["humanhands>=0.3", "playwright"]
# ///
import random

from humanhands import Human, Person
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=False)
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto("https://example.com/apply")

    anna = Person.sample(wpm=80, rng=random.Random(1))
    me = Human(page, anna, show_cursor=True)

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
| `me.fill(target, text, typos=0, wpm=None)` | Clicks the field and replaces its text |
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
  the drawn pointer is then in the wrong place. Use `page` only to open addresses, wait,
  and check.
- Don't scroll before a click. humanhands scrolls to what is out of sight.
- Wait for what an action should cause (`wait_for`, `page.wait_for_url`) and not for a
  number of seconds.
- Before an action that opens a dialog, say how to answer it:
  `page.once("dialog", lambda dialog: dialog.accept())`. Playwright dismisses it otherwise.
- Keep one `Human` per tab, and give them all the same `Person`.

## Record a demo

1. Rehearse with `me.speed = 5` until the script runs through without errors. Send forms
   for real only if the user agreed to it, and use a test account or made-up data.
2. Record at normal speed or a little faster (`speed=1.5`). Hurry through long texts only:
   `me.speed = 6`, fill in the text, then set it back.
3. Give viewers time to look: `me.browse(6)` over a page, or `page.wait_for_timeout(1500)`
   on a result.
4. Record the window with a screen recorder such as OBS for the best quality. Without one,
   Playwright can record the page itself, after `uvx playwright install ffmpeg`:

   ```python
   size = {"width": 1280, "height": 720}
   context = browser.new_context(
       viewport=size, record_video_dir="video", record_video_size=size
   )
   page = context.new_page()
   ...
   context.close()  # Saves the video.
   ```

   It misses the open lists of `<select>` dropdowns, which are windows of their own.
5. Look at a few frames of the video before you hand it over.

Leave `show_cursor` and `speed` out if the input should pass for a person's. The page can
see the drawn pointer.

## Use the MCP tools

- Look at the page with your other browser tool, then act. A snapshot's `button "Save"` is
  the target `role=button[name="Save"]`.
- If a reply says that several elements match, append ` >> nth=0`, ` >> nth=1`, and so on.
- If a reply says that a dialog opened, answer it with the other tool, then call `wait`.
- If an action is still going on, call `wait`. Don't repeat it.
- Open addresses with the other tool. Don't click or type with it, because the pointer would
  be in two places.
- In the script that `script` returns, replace typed passwords with
  `os.environ["..."]`, and check the answers to dialogs, which are only assumed.

## On the desktop

`pip install 'humanhands[desktop]'`, then `Human(Desktop())`. There are no elements, so pass
the center and size of things: `me.click((800, 450), size=(120, 40))`. This moves the user's
real mouse, so ask before you run it.
