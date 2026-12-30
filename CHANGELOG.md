# Changelog

## 0.5.0

- humanhands is also an npm package for Playwright in TypeScript and JavaScript:
  `npm install humanhands`. It has the same actions as the Python version, and a seed leads to
  the same person.
- `scroll` and `browse` work in the panel where the pointer starts. The browser did not know
  of that place until the first movement, so the wheel turned in the corner of the page.
- Clicks on things that keep moving stay away from their edge. A click there could end up next
  to them without an error.
- The MCP server's hint about `:contains(` starts a new sentence instead of running into the
  selector.

## 0.4.6

- Apps that install servers from the MCP registry, such as VS Code, can install humanhands.
  For them, the MCP server can also be started as `humanhands`.

## 0.4.5

- `upload` works on the text or button that people see when an invisible file field lies over
  it, as on SmartRecruiters. It used to say that the field covers it.

## 0.4.4

- `click`, `fill`, and the others move the pointer off a map, a list, or an iframe that takes
  the wheel before they scroll the page. They used to fail with "could not be scrolled into
  view" whenever the pointer was over one.
- A tab in the text of `fill` stays in the field. It used to put the rest of the text into
  the next field.
- Scrolling no longer hangs on pages with an iframe that never loads.
- The tool `fill` tells what the field contains if the page cut or changed the text. `fill`
  raises `ValueError` for text in a number field, and for dates that don't exist.
- `select` ignores case and descriptions if no option has exactly that name, works in menus,
  labels, and wrappers, and lists the options if none fits.
- `select` reads the options of web components, such as SmartRecruiters' pickers for cities
  and phone codes.
- `select` passes over options that only exist for screen readers, as with Select2, and says
  when the page hides the `<select>`.
- Far down a long page, End and Home are used instead of minutes of turning the wheel. The
  keyboard also gets past a map that fills the window.
- What is below a large banner is scrolled to the part of the window that is free.
- Links that are cut off can be clicked where they show, and fields that a dropdown keeps
  off the page where people click.
- The pointer leaves a menu that opens on hover if it covers what comes next.
- Lists that a page scrolls by script, as with perfect-scrollbar, are scrolled as well.
- Menus in menus are opened again if they closed since the last action.
- Pages with captchas and other iframes no longer make every action of the MCP server time
  out now and then, and it says when a page does not answer.
- The MCP server says so when Chrome asks whether to open another app, such as after a click
  on a phone number. It reported success while nothing reached the page.
- Errors tell when a dialog keeps the page from scrolling, when suggestions are in the way,
  and when something is in a closed `<details>`.
- Pages that go sideways when the wheel turns down, and elements placed by a parent with
  `translate`, `filter`, or `overflow-x: clip` can be used.
- Better errors for inert elements, hidden file fields and `<select>`s, wrong selectors, and
  pages that change in the middle of an action.
- Shortcuts can be written with spaces, such as `Ctrl + A`, and `ContextMenu` is a key.
- `upload` takes paths that start with `~`.

## 0.4.3

- When the open menu of another dropdown is in the way, the error says so, and that Escape
  usually closes it.

## 0.4.2

- The pointer moves off a number field with the focus before the wheel turns. Chrome
  changed the number instead of scrolling, so `scroll` could spoil a year that had just
  been filled in, and `click` could fail with "could not be scrolled into view".
- The tools `scroll` and `browse` say so when nothing scrolled, instead of "Scrolled."
- The MCP server ignores Chrome's own tabs, such as an empty new tab, when no `tab` is given.
- It explains why selectors such as `#7a-b`, and names in the wrong case, match nothing.

## 0.4.1

- When there is no Chrome to control, the MCP server says how to start one on the port in
  `--cdp-url`. It always said 9222.
- On Python 3.10, or without the `mcp` extra, it says which command works.
- Tested on Python 3.15.

## 0.4.0

- `click`, `move`, and `drag` scroll lists, panels, and iframes inside the page to what is
  out of sight in them, and wide pages sideways. They used to click whatever was in its
  place.
- They aim only where the target can be hit. That helps with sticky headers, cookie banners,
  links that wrap, rotated elements, icons, and hidden checkboxes with a label.
- They look again before pressing the button, and follow what has moved meanwhile.
- They wait up to two seconds for what is hidden, covered, or disabled, and then raise
  `ValueError`, which says what is in the way.
- `fill` takes dates and times, written like `1991-03-09` and `18:30`, as well as colors and
  sliders. It finds the field in a label or wrapper, and raises `ValueError` if there is
  nothing to type in.
- `fill` makes new lines with Shift and Enter, so that chats don't send half a message.
- `select` types to search where that is needed, scrolls long lists that load as you go, and
  works with Ant Design.
- The MCP server brings the tab it uses to the front. Behind another tab, input could be
  lost. `fill` also checks that the page got the keys.
- If several elements match but only one is visible, the MCP server uses that one.
- Results for a given seed can differ from 0.3.1.
- After a click or another action with a target fails, the MCP server doesn't type the next
  text right away, because it could end up in the wrong field.
- The MCP server's `tab` can be a title, or the end of an address if another tab's address
  starts the same.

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
