/** Carry out plans on a device, on time and without leaving anything held down. */

import type { Action, Device, Plan, Point } from "./actions.ts";
import { showCursor } from "./cursor.ts";
import { attempt } from "./errors.ts";
import { PlaywrightDevice, type PlaywrightPage } from "./playwright.ts";

/** Seconds between two looks at something that may change. */
export const POLL = 0.05;
const LATE = 0.008; // Seconds behind schedule at which pointer positions are left out.

/** Real time. Tests replace it. */
export const clock = {
  /** Seconds since some fixed moment. */
  now: (): number => performance.now() / 1000,

  sleep: (seconds: number, signal?: AbortSignal): Promise<void> =>
    new Promise((resolve, reject) => {
      const stop = () => {
        clearTimeout(timer);
        reject(signal?.reason);
      };
      const timer = setTimeout(() => {
        signal?.removeEventListener("abort", stop);
        resolve();
      }, 1000 * seconds);
      signal?.addEventListener("abort", stop, { once: true });
    }),
};

export interface PerformerOptions {
  speed?: number;
  showCursor?: boolean;
  signal?: AbortSignal;
}

export class Performer {
  readonly device: Device;
  speed: number;
  readonly #signal: AbortSignal | undefined;
  #cursorIsDue: boolean;

  constructor(device: Device, options: PerformerOptions = {}) {
    this.device = device;
    this.speed = options.speed ?? 1;
    this.#signal = options.signal;
    this.#cursorIsDue = options.showCursor ?? false;
  }

  /** The page that is used, unless it is another device. */
  get page(): PlaywrightPage | undefined {
    return this.device instanceof PlaywrightDevice ? this.device.page : undefined;
  }

  pageFor(action: string): PlaywrightPage {
    if (!this.page) throw new TypeError(`${action} needs a Playwright page.`);
    return this.page;
  }

  /** Wait in real time, whatever the speed. */
  async wait(seconds: number): Promise<void> {
    this.#signal?.throwIfAborted();
    if (seconds > 0) await clock.sleep(seconds, this.#signal);
  }

  async viewport(): Promise<Point | null> {
    return await this.device.viewport();
  }

  /**
   * Keep a plan on schedule. If it is interrupted, let go of everything.
   *
   * `brisk` plans, which mean something else when slow, are never slowed down.
   */
  async perform(plan: Plan, { brisk = false } = {}): Promise<void> {
    if (this.#cursorIsDue && this.page) {
      await showCursor(this.page);
      this.#cursorIsDue = false;
    }
    const usesPointer = plan[0]?.name === "scroll" || plan[0]?.name === "buttonDown";
    if (usesPointer && this.device instanceof PlaywrightDevice && !this.device.isThere) {
      await this.device.move(...this.device.position());
    }
    const speed = brisk ? Math.max(1, this.speed) : this.speed;
    let held: Action[] = [];
    const start = clock.now();
    try {
      for (const [i, action] of plan.entries()) {
        const delay = action.time / speed - (clock.now() - start);
        const passing = action.name === "move" && plan[i + 1]?.name === "move";
        if (passing && delay < -LATE) continue; // Catch up instead of stretching it.
        await this.wait(delay);
        if (releaseOf(action)) held.push(action);
        await this.#do(action);
        // Only now is it released, so that a failed release is tried again.
        held = held.filter((other) => !releases(action, other));
      }
    } finally {
      for (const action of held.reverse()) {
        // One failure must not strand the others.
        await attempt(() => this.#do(releaseOf(action)!));
      }
    }
  }

  async #do(action: Action): Promise<void> {
    const method = this.device[action.name] as (...given: unknown[]) => unknown;
    await method.apply(this.device, action.arguments);
  }
}

/** What undoes an action that holds something down. */
function releaseOf(action: Action): Action | null {
  if (action.name === "buttonDown") return { ...action, name: "buttonUp" };
  if (action.name === "keyDown") return { ...action, name: "keyUp" };
  return null;
}

function releases(action: Action, held: Action): boolean {
  return (
    action.name === releaseOf(held)?.name &&
    action.arguments.every((argument, i) => argument === held.arguments[i])
  );
}
