/** Hands that see what they aim at. */

import { type Button, isPoint, type Point, type Size } from "./actions.ts";
import { ActionError, describe } from "./errors.ts";
import { Motions } from "./motions.ts";
import { distance } from "./numbers.ts";
import { type Performer, POLL } from "./performing.ts";
import type { Person } from "./person.ts";
import { type Handle, isLocator } from "./playwright.ts";
import type { Random } from "./random.ts";
import { IntoView } from "./scrolling.ts";
import { aim, isWellInside, type Look, Sight, STILL } from "./sight.ts";

const TRIES = 5; // To reach something that moves.
const STOPS_WITHIN = 1; // Seconds. What moves by itself.
// How large the place is where the way to a menu entry turns.
const CORNER: Size = [24, 8];

/** Adds elements to the motions, wherever they are and whatever they do. */
export class Hands extends Motions {
  readonly #sight: Sight;
  #hovered: unknown[] = []; // What we moved to since the last click.

  constructor(performer: Performer, person: Person, rng: Random) {
    super(performer, person, rng);
    this.#sight = new Sight(performer);
  }

  look(element: unknown): Promise<Look> {
    return this.#sight.look(element);
  }

  /** Scroll until all are visible at once, and wait until they can be used. */
  bringIntoView(elements: readonly unknown[], enabled = false): Promise<Look[]> {
    return new IntoView(this, this.#sight, elements, enabled).bring();
  }

  async move(target: unknown, size?: Size): Promise<void> {
    checkSize([target], size);
    if (isPoint(target)) {
      await this.reach(target, size!);
    } else {
      await this.#approach([target]);
      this.#hovered.push(target);
    }
  }

  async click(
    target?: unknown,
    size?: Size,
    button: Button = "left",
    count = 1,
  ): Promise<void> {
    if (target !== undefined) checkSize([target], size);
    if (isPoint(target)) {
      await this.reach(target, size!);
      await this.#pressOn(undefined, button, count);
    } else {
      await this.#pressOn(target, button, count);
    }
  }

  /** Click an element, and return which one it was at that time. */
  async clickField(target: unknown): Promise<Handle> {
    return (await this.#pressOn(target))!;
  }

  async drag(source: unknown, target: unknown, size?: Size): Promise<void> {
    checkSize([source, target], size);
    if (isPoint(source)) {
      if (!isPoint(target)) {
        const look = await this.#sight.look(target);
        if (!["clear", "covered"].includes(look.state) || !look.place) {
          throw new ActionError(
            `${describe(target)} is out of sight, and scrolling to it would move what ` +
              "is at the starting point. Scroll first, or drag from an element.",
          );
        }
      }
      await this.reach(source, size!);
    } else {
      await this.#approach(isPoint(target) ? [source] : [source, target]);
    }
    let [end, room] = [target, size];
    if (!isPoint(target)) {
      const look = await this.#sight.look(target);
      if (!look.place) {
        throw new ActionError(`${describe(target)} moved out of sight.`);
      }
      [end, room] = aim(look);
    }
    await this.performer.perform(this.planner.drag(this.position, end as Point, room!));
  }

  /**
   * Click where the pointer is, or on an element after moving there.
   *
   * Returns which element that was at the time.
   */
  async #pressOn(
    target?: unknown,
    button: Button = "left",
    count = 1,
  ): Promise<Handle | null> {
    let plan = this.planner.click(button, count);
    let handle: Handle | null = null;
    if (target !== undefined) {
      // Rest before the last look at it, so that it cannot move in between.
      const rest = plan[0].time;
      handle = await this.#approach([target], { enabled: true, rest });
      plan = plan.map((action) => ({ ...action, time: action.time - rest }));
    }
    await this.performer.perform(plan, { brisk: count > 1 });
    this.#hovered = [];
    return handle;
  }

  /**
   * Move to the first of these, once all are in sight. Returns its handle.
   *
   * It can move or be covered while the pointer is on its way.
   */
  async #approach(
    elements: unknown[],
    { enabled = false, rest = 0 } = {},
  ): Promise<Handle | null> {
    const wanted = elements[0];
    let restless = false;
    let moves = false;
    for (let attempts = 0; attempts < TRIES; attempts++) {
      // It can also have closed since then.
      if (this.#hovered.length) await this.#openAgain(elements[0]);
      const [look] = await this.bringIntoView(elements, enabled);
      if (look.via) await this.reach(look.via, CORNER, true);
      await this.reach(...aim(look), look.via !== null);
      await this.performer.wait(rest / this.performer.speed);
      if (!look.handle) return null;
      // Its text can change when the pointer is over it, so don't search again.
      let after = await this.#sight.look(look.handle, this.position);
      moves ||= distance(look.center, after.center) >= STILL;
      if (!restless) [after, restless] = await this.#waitUntilStill(look, after);
      const last = attempts === TRIES - 1;
      if (after.over && (!moves || last || isWellInside(after, this.position))) {
        return look.handle;
      }
      if (after.over && (await this.#isThere(look.handle))) {
        // Its new text may no longer match, but that of another one can.
        elements = [look.handle, ...elements.slice(1)];
      }
    }
    throw new ActionError(`${describe(wanted)} keeps moving away.`);
  }

  /**
   * Between pressing and releasing the button, what slides in would slip away.
   *
   * Returns the last look, and whether it never stops. If so, it has to be caught.
   */
  async #waitUntilStill(before: Look, now: Look): Promise<[Look, boolean]> {
    for (let i = 0; i < Math.round(STOPS_WITHIN / POLL); i++) {
      if (now.state !== "clear" || distance(before.center, now.center) < STILL) {
        return [now, false];
      }
      await this.performer.wait(POLL);
      before = now;
      now = await this.#sight.look(now.handle, this.position);
    }
    return [now, true];
  }

  /**
   * A menu closes if the pointer leaves it, so go back to what opened it.
   *
   * That can be in a menu itself, which closed as well.
   */
  async #openAgain(entry: unknown): Promise<void> {
    if (await this.#isThere(entry)) return;
    const openers = this.#hovered;
    this.#hovered = [];
    let first = openers.length - 1;
    while (first > 0 && !(await this.#isThere(openers[first]))) first--;
    for (const opener of openers.slice(first)) await this.move(opener);
  }

  async #isThere(element: unknown): Promise<boolean> {
    if (isLocator(element) && !(await element.count())) return false;
    return (await this.#sight.look(element)).state !== "unseen";
  }
}

/** Points need a size, which elements have themselves. */
export function checkSize(targets: unknown[], size: Size | undefined): void {
  const points = targets.filter(isPoint);
  if (points.length && size === undefined) {
    throw new TypeError("A point needs a size: how large is what you aim for?");
  }
  if (!points.length && size !== undefined) {
    throw new TypeError("The size of an element is measured, so leave it out.");
  }
  if (targets.some((target) => target === undefined || target === null)) {
    throw new TypeError("There is no target. Pass an element, or a point and its size.");
  }
  if (points.some((point) => point.length !== 2 || !point.every(Number.isFinite))) {
    throw new TypeError("A point has to be two numbers, such as [800, 450].");
  }
  const sides = typeof size === "number" ? [size] : (size ?? []);
  if (sides.some((side) => !(side > 0 && side < Infinity))) {
    throw new RangeError("A size has to be positive.");
  }
}
