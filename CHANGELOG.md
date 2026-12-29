# Changelog

## 0.3.1

- The README starts with AI agents and how to connect them. The code is that of 0.3.0.

## 0.3.0

- An MCP server for AI agents, `humanhands-mcp`. It uses the Chrome tab that the agent reads
  with another tool, and can return what it did as a script. Install `humanhands[mcp]`.
- `show_cursor` no longer leaves a second pointer behind at the edge of an iframe.
- Clicks stay a pixel away from the edge of their target. Close to it, they could hit what
  is next to it. Results for a given seed differ from 0.2.0.

## 0.2.0

- New actions: `fill` replaces the text of a field, `select` chooses an option of a
  dropdown, and `upload` chooses files.
- `Human(page, show_cursor=True)` draws the pointer in the page, for recordings.
- `Human(page, speed=2)` does everything twice as fast. `me.speed` can be changed later.
- `click`, `move`, and `drag` scroll to what is out of sight in a Chrome that was already
  open, or whenever Playwright doesn't set the window size. They used to miss it.
- Something partly outside the window is aimed at where it is visible. Clicks could land
  below the edge before.

## 0.1.2

- Requires humankeys 0.1.1, which no longer holds keys for seconds at a time.
- Results for a given seed can differ from 0.1.1.
- Updated the README, and added a link to the new website.

## 0.1.1

- `drag` works from an element to a point. The size you pass is the point's.
- `drag` scrolls until both elements are visible. It raises `ValueError` if they are too
  far apart for that, or if you drag from a point to an element that is out of sight.
- With a seeded `rng`, the pointer also starts at the same place on a Playwright page.
  Results for a given seed differ from 0.1.0.
- Cancelling just before a key or button goes down no longer releases it.

## 0.1.0

First release.
