/**
 * What is special to this version, in a real browser. Everything else that can happen in a
 * page is tested by tests/typescript.py.
 */

import assert from "node:assert/strict";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { pathToFileURL } from "node:url";
import { type Browser, chromium, type Page } from "playwright";
import { ActionError, Human } from "../dist/index.js";

let browser: Browser;
let page: Page;
before(async () => {
  browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
});
after(() => browser.close());

async function open(html: string): Promise<Human> {
  page = await browser.newPage();
  await page.setContent(`<!doctype html>${html}`);
  return new Human(page, { seed: 3, speed: 5 });
}

test("fills in and sends a form", async () => {
  const folder = await mkdtemp(join(tmpdir(), "humanhands-"));
  const files = ["cv.pdf", "letter.txt"].map((name) => join(folder, name));
  for (const file of files) await writeFile(file, "x");
  const me = await open(`<form style="padding: 40px 0 3000px">
    <label>Name <input name=name value=old></label>
    <label>Born <input name=born type=date></label>
    <select name=land aria-label=Country><option>Peru<option>New Zealand</select>
    <input type=file id=f multiple hidden>
    <button type=button onclick="f.click()">Attach</button></form>
    <button onclick="document.title = 'sent'">Send</button>`);
  await me.fill(page.getByLabel("Name"), "Zoë O'Neil", { typos: 2 });
  await me.fill(page.getByLabel("Born"), "1991-03-09");
  await me.select(page.getByLabel("Country"), "New Zealand");
  await me.upload(page.getByText("Attach"), files[0], pathToFileURL(files[1]));
  await me.click((await page.getByText("Send").elementHandle())!);
  assert.deepEqual(
    await page.evaluate(`[...document.querySelectorAll("input:not([type=file]), select")]
      .map(e => e.value).concat([...f.files].map(f => f.name), document.title)`),
    ["Zoë O'Neil", "1991-03-09", "New Zealand", "cv.pdf", "letter.txt", "sent"],
  );
  await assert.rejects(
    me.upload(page.getByText("Attach"), join(folder, "missing")),
    /There is no file/,
  );
  await rm(folder, { recursive: true });
  await page.close();
});

test("tells what is in the way", async () => {
  const me = await open(`<button>Buy</button>
    <div id=banner style="position: fixed; inset: 0">Cookies</div>`);
  await assert.rejects(me.click(page.getByRole("button")), (error) => {
    assert.ok(error instanceof ActionError);
    assert.equal(
      error.message,
      `getByRole('button') is covered by <div id="banner"> (Cookies).`,
    );
    return true;
  });
  await page.close();
});

test("a signal stops a click on what is not there yet", async () => {
  await open(`<button disabled>Later</button>`);
  const me = new Human(page, { signal: AbortSignal.timeout(300) });
  const start = performance.now();
  await assert.rejects(me.click(page.getByRole("button")), { name: "TimeoutError" });
  assert.ok(performance.now() - start < 1500);
  await page.close();
});

test("draws the pointer on request", async () => {
  await open("<p>Hi");
  const me = new Human(page, { showCursor: true, speed: 5 });
  await me.move([300, 200], { size: 20 });
  const box = await page.locator("humanhands-cursor").evaluate((cursor) => {
    const { x, y } = cursor.getBoundingClientRect();
    return [x, y];
  });
  assert.ok(Math.abs(box[0] - 300) <= 10 && Math.abs(box[1] - 200) <= 10);
  await page.close();
});

test("keys come on time", async () => {
  await open(`<input><script>window.times = [];
    addEventListener("keydown", () => times.push(performance.now()), true)</script>`);
  const me = new Human(page, { seed: 1 });
  await me.click(page.locator("input"));
  const start = performance.now();
  await me.type("The quick brown fox");
  const took = performance.now() - start;
  const times: number[] = await page.evaluate("times");
  const span = times.at(-1)! - times[0];
  assert.ok(took - span < 400, `${took} ms for keys within ${span} ms`);
  await page.close();
});
