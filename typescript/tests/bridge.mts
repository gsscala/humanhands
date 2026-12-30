/**
 * Lets the Python tests use the TypeScript version, in the same browser.
 *
 * Reads one JSON request per line and replies with one line. See tests/typescript.py.
 */

import { createInterface } from "node:readline";
import { type Browser, chromium, type Locator, type Page } from "playwright";
import { Human, Person, type Point } from "../dist/index.js";

/** An element, by the frames to go through from the page's own, or a point. */
type Target = { frames: number[]; selector: string } | { point: Point } | null;

interface Request {
  human: number;
  /** For a new one. */
  create?: { url: string; target: string; person: boolean; options: object };
  speed?: number;
  action?: keyof Human;
  targets?: Target[];
  given?: unknown[];
}

const browsers = new Map<string, Browser>();
const humans = new Map<number, { page: Page; human: Human }>();

async function findPage(url: string, target: string): Promise<Page> {
  let browser = browsers.get(url);
  if (!browser?.isConnected()) {
    browser = await chromium.connectOverCDP(url);
    browsers.set(url, browser);
  }
  for (let i = 0; i < 100; i++) {
    for (const page of browser.contexts().flatMap((context) => context.pages())) {
      const session = await page.context().newCDPSession(page);
      const { targetInfo } = await session.send("Target.getTargetInfo");
      await session.detach();
      if (targetInfo.targetId === target) return page;
    }
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  throw new Error("The page of the test is missing.");
}

function resolve(page: Page, target: Target): Locator | Point | undefined {
  if (!target) return undefined;
  if ("point" in target) return target.point;
  let frame = page.mainFrame();
  for (const index of target.frames) frame = frame.childFrames()[index];
  return frame.locator(target.selector);
}

async function handle(request: Request): Promise<void> {
  if (request.create) {
    const { url, target, person, options } = request.create;
    const page = await findPage(url, target);
    // As person() of tests/conftest.py.
    const own = person ? { person: Person.sample({ wpm: 90, seed: 2 }) } : {};
    humans.set(request.human, { page, human: new Human(page, { ...own, ...options }) });
  }
  const { page, human } = humans.get(request.human)!;
  if (request.speed) human.speed = request.speed;
  if (request.action) {
    const targets = (request.targets ?? []).map((target) => resolve(page, target));
    await (human[request.action] as any)(...targets, ...(request.given ?? []));
  }
}

for await (const line of createInterface({ input: process.stdin })) {
  let reply = {};
  try {
    await handle(JSON.parse(line));
  } catch (error) {
    const { name, message } = error as Error;
    reply = { name, message };
  }
  process.stdout.write(`${JSON.stringify(reply)}\n`);
}
process.exit();
