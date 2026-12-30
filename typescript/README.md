# humanhands

**Human hands for your Playwright scripts.** humanhands moves the mouse, clicks, scrolls, and
types like one particular person would. The timing comes from recordings of real people, and
it is the state of the art: in
[our benchmarks](https://github.com/gsscala/humanhands#where-the-movements-come-from), it
comes closer to real people than every other open-source tool.

**It gets through reCAPTCHA.** Agents have used humanhands to fill in and send forms on three
live sites protected by Google's reCAPTCHA. All three were accepted, and none showed a
challenge.

Watch it write a postcard on [humanhands.gsscala.com](https://humanhands.gsscala.com).

```console
npm install humanhands
```

```ts
import { chromium } from "playwright";
import { Human } from "humanhands";

const browser = await chromium.launch({ headless: false });
const page = await browser.newPage();
await page.goto("https://en.wikipedia.org");

const me = new Human(page);
await me.click(page.getByRole("searchbox").first());
await me.type("Typewriter", { typos: 1 });
await me.press("Enter");
```

It works with the Playwright you already have, whether that is `playwright`,
`playwright-core`, or `@playwright/test`, and has no dependencies. It needs Node 20 or later,
and you can use `import` or `require`.

If something is out of sight, `click` and `move` scroll to it first, also in lists and
panels inside the page. They follow what moves. If something else covers it, you get an
`ActionError` that says what is in the way.

Do you want to give an AI agent these hands? Use the
[MCP server](https://github.com/gsscala/humanhands#connect-your-agent), which works with
Claude Code, Cursor, and others.

## Actions

| Action | What it does |
| --- | --- |
| `move(target, { size })` | Moves to an element, or to a point given its size |
| `click(target, { size, button, count })` | Clicks a target, or where the pointer is without one; `count: 2` double-clicks |
| `drag(source, target, { size })` | Drags from one element or point to another. `size` is that of the points |
| `scroll(notches, { sideways })` | Turns the wheel down, or up if negative; a notch is about 100 pixels |
| `browse(notches)` | Reads on for that many notches, with pauses and sometimes going back |
| `type(text, { wpm, typos })` | Types a text; `typos: 1` mistypes and corrects as often as the person did |
| `fill(target, text, { size, wpm, typos })` | Clicks a field and replaces what it contains |
| `select(target, option)` | Chooses an option of a dropdown by its label |
| `upload(target, ...files)` | Clicks what opens a file chooser and chooses files |
| `press("ctrl+shift+t")` | Presses a key or shortcut |

Targets are Playwright locators or element handles. A point is written like `[800, 450]`, and
needs the `size` of what is there: a diameter, or `[width, height]`.

Keys have the names that Playwright uses, such as `ArrowLeft` and `Escape`. Upper and lower
case don't matter, and common short names such as `ctrl`, `cmd`, and `esc` work too.
`ControlOrMeta` is Cmd on a Mac and Ctrl elsewhere.

Do everything through `me`. `page.click()` and `page.mouse` jump, and the pointer is then not
where humanhands thinks it is.

## Filling in forms

```ts
await me.fill(page.getByLabel("Name"), "Ada Lovelace");
await me.fill(page.getByLabel("Date of birth"), "1991-03-09");
await me.select(page.getByLabel("Country"), "New Zealand");
await me.upload(page.getByText("Attach your CV"), "cv.pdf");
```

`fill` replaces what is in the field. A line break or tab in the text stays in the field, and
doesn't send the form or go to the next field. Dates and times are written like `1991-03-09`
and `18:30`, however the page shows them. `select` works with `<select>` and with dropdowns
that a page builds itself, if their options have the ARIA role `option`. For `upload`, pass
the button that opens the file chooser. The chooser itself never appears.

## In Playwright Test

Add the hands as a fixture:

```ts
import { test as base } from "@playwright/test";
import { Human } from "humanhands";

const test = base.extend<{ me: Human }>({
  me: async ({ page }, use) => use(new Human(page)),
});

test("signs up", async ({ page, me }) => {
  await page.goto("/signup");
  await me.fill(page.getByLabel("Name"), "Ada Lovelace");
  await me.click(page.getByRole("button", { name: "Sign up" }));
});
```

People take their time, so a long form may need a higher `test.setTimeout`, or a `speed`.

## The same person every time

Each `Human` is a different person unless you say otherwise. Pass a seed to get somebody
back, and `wpm` to choose how fast they type:

```ts
import { Human, Person } from "humanhands";

const anna = Person.sample({ wpm: 70, seed: 42 });
const me = new Human(page, { person: anna });
```

With several tabs, give each its own `Human` and all of them the same person.
`new Human(page, { seed: 1 })` also repeats every movement.

A seed means the same person as in the
[Python version](https://github.com/gsscala/humanhands#in-your-own-scripts), where Anna is
`Person.sample(wpm=70, rng=random.Random(42))`.

## Showing the pointer

```ts
const me = new Human(page, { speed: 2, showCursor: true });
me.speed = 6; // Hurry through the cover letter
await me.fill(page.getByLabel("Cover letter"), letter);
me.speed = 2;
```

Playwright doesn't move the real pointer, so `showCursor` draws one in the page. `speed`
applies to everything, pauses included. Leave both out when the input should pass for a
person's: the page can see the drawn pointer, and nobody types at six times their speed.

## Stopping halfway

```ts
const me = new Human(page, { signal: AbortSignal.timeout(60_000) });
```

When the signal is aborted, the current action fails with its reason. Every key and button
that was down is released, as after any other failure.

## Other devices

Anything with the methods of `Device` can be controlled, such as a remote desktop or a phone
emulator. Your own computer's mouse and keyboard are only available in the
[Python version](https://github.com/gsscala/humanhands#on-the-desktop).

## License

The code is under the [MIT license](https://github.com/gsscala/humanhands/blob/main/LICENSE).
The recordings are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See
[NOTICE](https://github.com/gsscala/humanhands/blob/main/typescript/NOTICE) for their
sources.
