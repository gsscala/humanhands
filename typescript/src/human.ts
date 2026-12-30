import type { Button, Device, Point, Size } from "./actions.ts";
import { select } from "./dropdowns.ts";
import { fill } from "./fields.ts";
import { Hands } from "./hands.ts";
import { Performer } from "./performing.ts";
import { type Person, samplePerson } from "./person.ts";
import type { TypingOptions } from "./planning.ts";
import {
  PlaywrightDevice,
  type PlaywrightElement,
  type PlaywrightPage,
} from "./playwright.ts";
import { Random } from "./random.ts";
import { upload } from "./uploads.ts";

export interface HumanOptions {
  /** Whose hands these are. By default somebody is picked at random. */
  person?: Person;
  /** A whole number, for repeatable results. */
  seed?: number;
  /**
   * How many times faster to do everything. Above 1, it is no longer how people move and
   * type, so use it for demos.
   */
  speed?: number;
  /** Draw the pointer in the page, for recordings and for watching. */
  showCursor?: boolean;
  /**
   * Stops what is going on when it is aborted, and everything after that. Keys and buttons
   * that are down are released.
   */
  signal?: AbortSignal;
}

export interface TargetOptions {
  /** How large the thing at a point is. Elements are measured, so leave it out for them. */
  size?: Size;
}

export interface ClickOptions extends TargetOptions {
  button?: Button;
  /** 2 for a double click. */
  count?: number;
}

export interface FillOptions extends TargetOptions, TypingOptions {}

/**
 * A person using a mouse and a keyboard.
 *
 * ```ts
 * const me = new Human(page);
 * await me.click(page.getByRole("button", { name: "Sign up" }));
 * await me.fill(page.getByLabel("Name"), "Ada Lovelace");
 * ```
 *
 * Targets are Playwright locators or element handles, or points with a size. If something
 * is out of sight, it is scrolled to first. If something is in the way, an `ActionError`
 * tells what it is.
 */
export class Human<Element = PlaywrightElement> {
  /** Whose hands these are. */
  readonly person: Person;
  readonly #hands: Hands;
  #isBusy = false;

  /** @param target - A Playwright `Page`, or any `Device`. */
  constructor(target: PlaywrightPage | Device<Element>, options: HumanOptions = {}) {
    const { seed, speed = 1, showCursor = false, signal } = options;
    const rng = new Random(seed);
    const isDevice = "buttonDown" in target;
    if (showCursor && isDevice) {
      throw new TypeError("The cursor can only be drawn in a Playwright page.");
    }
    const device = isDevice ? target : new PlaywrightDevice(target, rng);
    this.person = options.person ?? samplePerson(rng);
    const performer = new Performer(device as Device, { showCursor, signal });
    this.#hands = new Hands(performer, this.person, rng);
    this.speed = speed;
  }

  /** How many times faster than the person everything happens. Can be changed. */
  get speed(): number {
    return this.#hands.performer.speed;
  }

  set speed(speed: number) {
    if (!(speed > 0 && speed < Infinity)) {
      throw new RangeError(`The speed has to be positive, not ${speed}.`);
    }
    this.#hands.performer.speed = speed;
  }

  /** Move to an element, or to a point given how large the thing there is. */
  move(target: Element | Point, options: TargetOptions = {}): Promise<void> {
    return this.#do((hands) => hands.move(target, options.size));
  }

  /** Click something, or whatever is under the pointer. `count: 2` double-clicks. */
  click(target?: Element | Point, options: ClickOptions = {}): Promise<void> {
    const { size, button, count } = options;
    return this.#do((hands) => hands.click(target, size, button, count));
  }

  /** Drag from one element or point to another. `size` is that of the points. */
  drag(
    source: Element | Point,
    target: Element | Point,
    options: TargetOptions = {},
  ): Promise<void> {
    return this.#do((hands) => hands.drag(source, target, options.size));
  }

  /** Turn the wheel down, or up if negative. A notch is about 100 pixels. */
  scroll(notches: number, options: { sideways?: boolean } = {}): Promise<void> {
    return this.#do((hands) => hands.scroll(notches, options.sideways));
  }

  /** Read on for this many notches, with pauses and sometimes going back. */
  browse(notches: number): Promise<void> {
    return this.#do((hands) => hands.browse(notches));
  }

  /** Type with this person's rhythm. `typos: 1` errs as often as they do. */
  type(text: string, options: TypingOptions = {}): Promise<void> {
    return this.#do((hands) => hands.type(text, options));
  }

  /**
   * Click a field and type a text in place of what it contains.
   *
   * Dates and times are written like 1991-03-09 and 18:30.
   */
  fill(target: Element | Point, text: string, options: FillOptions = {}): Promise<void> {
    return this.#do((hands) => fill(hands, target, text, options.size, options));
  }

  /** Choose an option of a dropdown by its label. Needs a Playwright page. */
  select(target: Element, option: string): Promise<void> {
    return this.#do((hands) => select(hands, target, option));
  }

  /** Click what opens a file chooser, and choose these files. Needs a Playwright page. */
  upload(target: Element, ...files: (string | URL)[]): Promise<void> {
    return this.#do((hands) => upload(hands, target, files));
  }

  /** Press a key or a shortcut such as `"ctrl+c"`. */
  press(shortcut: string): Promise<void> {
    return this.#do((hands) => hands.press(shortcut));
  }

  /** There is only one pair of hands. */
  async #do(act: (hands: Hands) => Promise<void>): Promise<void> {
    if (this.#isBusy) {
      throw new Error(
        "These hands are still busy with the last action. Is there an await missing?",
      );
    }
    this.#isBusy = true;
    try {
      await act(this.#hands);
    } finally {
      this.#isBusy = false;
    }
  }
}
