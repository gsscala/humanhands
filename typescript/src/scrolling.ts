/** Scroll until something is in sight and can be used, the way a person would. */

import { NOTCH, type Point } from "./actions.ts";
import { ActionError, attempt, describe } from "./errors.ts";
import type { Motions } from "./motions.ts";
import { distance, round } from "./numbers.ts";
import { type Performer, POLL } from "./performing.ts";
import { isElement } from "./playwright.ts";
import { scripts } from "./scripts.ts";
import { aim, type Edges, type Look, outermost, type Sight, STILL } from "./sight.ts";

const SCROLLS = 14; // The most to get something into view.
const STUCK = 3; // How many of them may move nothing.
const SETTLE = 0.2; // Seconds for a page to finish scrolling smoothly.
const SETTLES_WITHIN = 3;
const PATIENCE = 2; // Seconds for something to appear, be uncovered, or be enabled.
const ROOM = 60; // Pixels of the window that are enough to click something in.
const FAR = 8000; // Pixels at which people stop turning the wheel.

/**
 * One attempt to have all elements in sight at once.
 *
 * Only the first has to be uncovered (and `enabled`). Others are where something is
 * dropped, which pages often cover.
 */
export class IntoView {
  readonly #motions: Motions;
  readonly #performer: Performer;
  readonly #sight: Sight;
  readonly #elements: readonly unknown[];
  readonly #enabled: boolean;
  #waited = 0; // Seconds.
  #scrolls = 0;
  #stuck = 0; // How many scrolls in a row moved nothing.
  #turnsDown = false; // To go sideways.
  #left = false; // Whether we got out of a menu that was in the way.
  #fixed = false; // Whether scrolling cannot show more of what is clipped.

  constructor(
    motions: Motions,
    sight: Sight,
    elements: readonly unknown[],
    enabled = false,
  ) {
    this.#motions = motions;
    this.#performer = motions.performer;
    this.#sight = sight;
    this.#elements = elements;
    this.#enabled = enabled;
  }

  /** Scroll and wait until nothing hinders. Returns where everything is. */
  async bring(): Promise<Look[]> {
    while (true) {
      const looks: Look[] = [];
      for (const element of this.#elements) {
        looks.push(await this.#sight.look(element, this.#motions.position));
      }
      const hindered = this.#hindered(looks);
      if (hindered < 0) return looks;
      const [element, look] = [this.#elements[hindered], looks[hindered]];
      await this.#leaveMenu(look);
      if (look.state === "clipped" && look.place && !this.#fixed) {
        await this.#unclip(element, look);
      } else if (this.#shouldScroll(look)) {
        if (!(await this.#scroll(element, look, looks))) throw await this.#failure();
      } else if (look.state === "scroll" || look.state === "page") {
        throw await this.#failure();
      } else if (this.#waited >= PATIENCE) {
        throw new ActionError(`${describe(element)} ${problemOf(look)}`);
      } else {
        await this.#performer.wait(2 * POLL);
        this.#waited += 2 * POLL;
      }
    }
  }

  /** Which element cannot be used yet, or -1. */
  #hindered(looks: readonly Look[]): number {
    const hindered = looks.findIndex((look, i) => {
      const isCoveredGoal = i > 0 && look.place && look.state === "covered";
      return look.state !== "clear" && !isCoveredGoal;
    });
    return hindered < 0 && this.#enabled && looks[0].disabled ? 0 : hindered;
  }

  #shouldScroll(look: Look): boolean {
    if (this.#stuck >= STUCK || this.#scrolls >= SCROLLS) return false;
    if (look.state === "covered") {
      // First see if that goes away by itself.
      const soon = this.#waited <= PATIENCE / 5 || this.#scrolls >= SCROLLS / 2;
      return !look.wide && !soon;
    }
    return look.state === "scroll" || look.state === "page";
  }

  /** Menus close behind us. */
  async #leaveMenu(look: Look): Promise<void> {
    if (!look.hovered || this.#left || this.#waited === 0) return;
    this.#left = true;
    const [width, height] = (await this.#performer.viewport())!;
    await this.#findGround(look, [0, 0, width, height], false, 1);
  }

  /** Scroll what hides a part of something, if that is what it takes. */
  async #unclip(element: unknown, look: Look): Promise<void> {
    await this.#scrollInside(look, 0);
    await this.#settle(element);
    this.#scrolls++;
    const now = (await this.#sight.look(element)).beyond;
    this.#fixed = distance(look.beyond, now) <= STILL || this.#scrolls >= SCROLLS;
  }

  /** Scroll whatever brings an element closer. Returns whether there is a way. */
  async #scroll(element: unknown, look: Look, looks: Look[]): Promise<boolean> {
    if (look.state === "scroll" || look.aside) {
      await this.#scrollInside(look, this.#stuck);
    } else if (!(look.state === "covered" && (await this.#scrollClear(look)))) {
      if (!(await this.#scrollPage(look.inner ? [look] : looks))) return false;
    }
    const after = await this.#settle(element);
    this.#scrolls++;
    this.#stuck = distance(look.center, after) > STILL ? 0 : this.#stuck + 1;
    return true;
  }

  async #failure(): Promise<ActionError> {
    const names = this.#elements.map(describe).join(" and ");
    const together = this.#elements.length > 1 ? " together" : "";
    const { page } = this.#performer;
    const locked = page && (await attempt(() => page.evaluate(scripts.isLocked)));
    const reason = locked
      ? " The page is kept from scrolling, as it is while a dialog, menu, or cookie " +
        "banner is open. Answer that first."
      : "";
    return new ActionError(
      `${names} could not be scrolled into view${together}.${reason}`,
    );
  }

  /** Wait until scrolling is over. Returns where the element is then. */
  async #settle(element: unknown): Promise<Point> {
    await this.#performer.wait(SETTLE);
    let last = (await this.#sight.look(element)).center;
    if (!isElement(element)) return last;
    for (let i = 0; i < Math.round(SETTLES_WITHIN / POLL); i++) {
      await this.#performer.wait(POLL);
      const now = (await this.#sight.look(element)).center;
      const still = distance(last, now) < STILL;
      last = now;
      if (still) break;
    }
    return last;
  }

  /** Go where the wheel scrolls what this is in, if it does not do so here. */
  async #findGround(
    look: Look,
    area: Edges,
    sideways: boolean,
    stuck: number,
  ): Promise<void> {
    const { handle } = look;
    if (!handle) return;
    // Without it, the wheel is turned where we are.
    const place: Point | null | undefined = await attempt(async () =>
      (await outermost(handle)).evaluate(scripts.ground, {
        pointer: this.#motions.position,
        area,
        sideways,
        avoid: stuck > 0,
      }),
    );
    if (place) await this.#motions.reachBeside(place);
  }

  /** Turn the wheel over the list, panel, or iframe that something is in. */
  async #scrollInside(look: Look, stuck: number): Promise<void> {
    const effort = 1 + stuck;
    const {
      center: [x, y],
      size: [width, height],
    } = look.place!;
    const [atX, atY] = this.#motions.position;
    if (Math.abs(atX - x) >= width / 2 || Math.abs(atY - y) >= height / 2) {
      await this.#motions.reach(...aim(look));
    }
    const [across, down] = look.beyond;
    if (look.top) {
      const area: Edges = [x - width / 2, y - height / 2, x + width / 2, y + height / 2];
      await this.#findGround(look, area, !down, stuck);
    }
    if (down) await this.#motions.scroll(notchesFor(effort * down));
    if (across) await this.#motions.scroll(notchesFor(effort * across), true);
  }

  /** Scroll something to the larger part of the window that a banner leaves. */
  async #scrollClear(look: Look): Promise<boolean> {
    if (!look.cover) return false;
    const [, height] = (await this.#performer.viewport())!;
    const [, top, , bottom] = look.cover;
    if (Math.max(top, height - bottom) < ROOM) return false;
    const middle = top > height - bottom ? top / 2 : (bottom + height) / 2;
    await this.#motions.scroll(notchesFor((1 + this.#stuck) * (look.center[1] - middle)));
    return true;
  }

  /** Scroll towards showing all of these, unless they are too far apart. */
  async #scrollPage(looks: Look[]): Promise<boolean> {
    const stuck = this.#stuck;
    let effort = 1;
    if (stuck) {
      // Some pages go sideways when the wheel turns down.
      this.#turnsDown = !this.#turnsDown;
      effort = stuck;
    }
    const [width, height] = (await this.#performer.viewport())!;
    const across = looks.map((look) => look.center[0]);
    const down = looks.map((look) => look.center[1]);
    const [left, right] = [Math.min(...across), Math.max(...across)];
    const [top, bottom] = [Math.min(...down), Math.max(...down)];
    if (bottom - top > height || right - left > width) return false;
    const sideways = left < 0 || right > width;
    await this.#findGround(looks[0], [0, 0, width, height], sideways, stuck);
    // The keyboard is quicker for a long way, and works if something that fills the
    // window takes the wheel.
    const { page } = this.#performer;
    const far = top < -FAR || bottom > height + FAR;
    if (page && !sideways && (stuck > 1 || (far && !stuck))) {
      const key = await page.evaluate(scripts.scrollKey, [down[0], stuck > 1]);
      if (key) {
        await this.#motions.press(key);
        return true;
      }
    }
    if (!sideways || top < 0 || bottom > height) {
      await this.#motions.scroll(notchesFor(effort * this.#beyond(top, bottom, height)));
    }
    if (sideways) {
      const notches = notchesFor(effort * this.#beyond(left, right, width));
      await this.#motions.scroll(notches, !this.#turnsDown);
    }
    return true;
  }

  /** How far to scroll to have everything in a window of this length. */
  #beyond(first: number, last: number, length: number): number {
    // Stop with them somewhere in the middle half of the page, or closer to its middle if
    // they need the room. The wheel can be off by half a notch.
    const edge = Math.min(Math.max(length / 4, (last - first + NOTCH) / 2), length / 2);
    return (first + last) / 2 - this.#motions.rng.uniform(edge, length - edge);
  }
}

function problemOf(look: Look): string {
  if (look.ignores && !look.disabled) {
    return "takes no clicks now. The page made it inert, such as while it is busy.";
  }
  if (look.ignores) return "is disabled.";
  if (look.state === "covered") return `is covered by ${look.by}.`;
  if (look.state === "clipped") return `is in a part of ${look.by} that is not shown.`;
  if (look.state === "unseen") {
    return look.by ? `is in ${look.by}.` : "is not visible.";
  }
  return "is disabled.";
}

/** At least one, in the right direction. */
const notchesFor = (pixels: number) => round(pixels / NOTCH) || (pixels > 0 ? 1 : -1);
