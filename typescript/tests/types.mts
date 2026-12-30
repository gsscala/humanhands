/** Only compiled, to see that the types fit those of Playwright. Never run. */

import { test as base } from "@playwright/test";
import type { ElementHandle, Locator, Page } from "playwright";
import type { Page as CorePage } from "playwright-core";
import { type Box, type Device, Human, Person, type Point } from "../dist/index.js";

export const test = base.extend<{ me: Human }>({
  me: async ({ page }, use) => use(new Human(page, { seed: 1 })),
});

export async function use(
  page: Page,
  core: CorePage,
  locator: Locator,
  handle: ElementHandle<HTMLElement | SVGElement>,
  device: Device<Box>,
): Promise<void> {
  const me: Human = new Human(page, { person: Person.sample({ wpm: 80 }), speed: 2 });
  new Human(core);
  await me.click(locator, { button: "right", count: 2 });
  await me.drag(handle, locator);
  await me.fill(page.getByLabel("Name"), "Ada", { typos: 1, wpm: 90 });
  await me.upload(locator, "a.pdf", new URL("file:///b.pdf"));
  const point: Point = [1, 2];
  await me.click(point, { size: [3, 4] });
  await me.move([1, 2], { size: 3 });

  const other = new Human(device);
  await other.click({ x: 1, y: 2, width: 3, height: 4 });
  // @ts-expect-error A selector is not an element.
  await me.click("#name");
  // @ts-expect-error A page is not an element.
  await me.click(page);
  // @ts-expect-error A device has its own elements.
  await other.click(locator);
  // @ts-expect-error
  await me.click(locator, { button: "primary" });
  // @ts-expect-error
  new Human(locator);
}
