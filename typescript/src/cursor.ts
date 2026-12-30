/** Draw the pointer in a page, because a browser under automation does not show one. */

import { attempt } from "./errors.ts";
import type { PlaywrightPage } from "./playwright.ts";
import { cursorSource } from "./scripts.ts";

/** Draw the pointer from now on, in this page and those it goes to. */
export async function showCursor(page: PlaywrightPage): Promise<void> {
  await page.addInitScript(cursorSource);
  await page.evaluate(cursorSource);
  for (const frame of page.frames()) {
    // Those without an address are not loaded yet, and would not reply until then.
    if (frame !== page.mainFrame() && frame.url()) {
      // It may be gone by now, as advertisements are.
      await attempt(() => frame.evaluate(cursorSource));
    }
  }
}
