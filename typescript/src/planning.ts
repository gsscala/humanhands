/** Plan movements, clicks, scrolling, and typing for one person. */

import {
  type Action,
  type Button,
  chain,
  durationOf,
  type Plan,
  type Point,
  type Size,
} from "./actions.ts";
import { generateMovement } from "./engines/movement.ts";
import { generateBrowsing, generateScroll, type Notch } from "./engines/scrolling.ts";
import { generateTyping } from "./engines/typing/typist.ts";
import { isAscii, parseShortcut } from "./keys.ts";
import { clamp } from "./numbers.ts";
import type { Person } from "./person.ts";
import type { Random } from "./random.ts";

// Seconds from a release to the next press of a double click. An estimate, because the
// recordings have too few of them.
const DOUBLE_CLICK_GAP = [0.06, 0.14] as const;
const SHORT_HOLD = 0.15; // Longest hold within a double click, which has to be quick.

const BEFORE_ARROWS = [0.15, 0.4] as const; // From typing to pressing an arrow key.
// Longest pause while typing in a list, which starts over after a second.
const FORGETS = 0.7;

const CHORD_GAP = [0.005, 0.6] as const; // Between two keys of a shortcut.

export interface TypingOptions {
  /** Words per minute. By default the person's own speed. */
  wpm?: number;
  /** How often they mistype and correct it: 1 is as often as the person did. */
  typos?: number;
}

export class Planner {
  readonly person: Person;
  readonly #rng: Random;

  constructor(person: Person, rng: Random) {
    this.person = person;
    this.#rng = rng;
  }

  move(start: Point, target: Point, size: Size): Plan {
    const tempo = this.person.mouseTempo;
    return generateMovement(start, target, size, tempo, this.#rng).map(
      ({ x, y, time }) => ({ time, name: "move", arguments: [x, y] }),
    );
  }

  /** Rest, press, and release, `count` times in quick succession. */
  click(button: Button = "left", count = 1): Plan {
    if (!Number.isInteger(count) || count < 1) {
      throw new RangeError("The count of clicks has to be at least 1.");
    }
    const clicks = Array.from({ length: count }, () =>
      this.#rng.choice(this.person.clicks),
    );
    const plan: Plan = [];
    let now = clicks[0].wait;
    clicks.forEach((click, i) => {
      const hold = count === 1 ? click.hold : Math.min(click.hold, SHORT_HOLD);
      plan.push({ time: now, name: "buttonDown", arguments: [button, i + 1] });
      plan.push({ time: now + hold, name: "buttonUp", arguments: [button, i + 1] });
      now += hold + this.#rng.uniform(...DOUBLE_CLICK_GAP);
    });
    return plan;
  }

  /** Move with the left button down. */
  drag(start: Point, target: Point, size: Size): Plan {
    const [press, release] = this.#rng.sample(this.person.clicks, 2);
    const down: Plan = [{ time: press.wait, name: "buttonDown", arguments: ["left", 1] }];
    const moved = chain(down, this.move(start, target, size), press.hold);
    return chain(moved, [
      { time: release.hold, name: "buttonUp", arguments: ["left", 1] },
    ]);
  }

  /** Turn the wheel down, or up if negative, to get somewhere. */
  scroll(notches: number, sideways = false): Plan {
    return wheel(generateScroll(notches, this.person.scroller, this.#rng), sideways);
  }

  /** Turn the wheel like somebody who reads on the way. */
  browse(notches: number): Plan {
    return wheel(generateBrowsing(notches, this.person.scroller, this.#rng));
  }

  /**
   * Type a text. Unless `sending`, it stays in the field.
   *
   * Then new lines are made with Shift and Enter, and tabs are inserted.
   */
  type(text: string, options: TypingOptions = {}, sending = true): Plan {
    const strokes = generateTyping(
      text.replace(/\r\n?/g, "\n"),
      this.person.typist,
      options,
      this.#rng,
    );
    const events = [
      ...strokes.map(({ key, down }) => ({ time: down, name: "keyDown" as const, key })),
      ...strokes.map(({ key, up }) => ({ time: up, name: "keyUp" as const, key })),
    ].sort((a, b) => a.time - b.time);
    const plan: Plan = [];
    for (const { time, name, key } of events) {
      if (isAscii(key)) plan.push({ time, name, arguments: [key] });
      else if (name === "keyDown") {
        plan.push({ time, name: "insert", arguments: [key] }); // Not on every keyboard.
      }
    }
    return sending ? plan : this.#staying(plan);
  }

  /**
   * Hold Shift while pressing Enter, because many pages send a text without it.
   *
   * The Tab key would go to the next field, and the rest of the text with it.
   */
  #staying(plan: Plan): Plan {
    const result: Plan = [];
    for (const action of plan) {
      const [key] = action.arguments;
      if (key === "Tab") {
        if (action.name === "keyDown") {
          result.push({ time: action.time, name: "insert", arguments: ["\t"] });
        }
      } else if (key !== "Enter") {
        result.push(action);
      } else if (action.name === "keyDown") {
        const lead = chordGap(this.#rng.choice(this.person.typist.shifts)[0]);
        const time = Math.max(durationOf(result), action.time - lead);
        result.push({ time, name: "keyDown", arguments: ["Shift"] }, action);
      } else {
        result.push(action, { time: action.time, name: "keyUp", arguments: ["Shift"] });
      }
    }
    return result;
  }

  /** Type the start of an option's name, then press down, or up if negative. */
  find(typed: string, steps: number): Plan {
    let plan = typed ? this.type(typed) : [];
    if (steps) {
      // Timed like a letter that is typed as often.
      const arrow = steps > 0 ? "ArrowDown" : "ArrowUp";
      const presses = this.type("j".repeat(Math.abs(steps))).map(
        (action): Action => ({ ...action, arguments: [arrow] }) as Action,
      );
      plan = chain(plan, presses, this.#rng.uniform(...BEFORE_ARROWS));
    }
    return withoutPauses(plan, FORGETS);
  }

  /**
   * Press keys one after the other and release them in reverse.
   *
   * Modifiers are timed like Shift when this person types a capital letter.
   */
  press(shortcut: string): Plan {
    const { shifts, holds } = this.person.typist;
    const keys = parseShortcut(shortcut);
    let plan: Plan = [{ time: 0, name: "keyDown", arguments: [keys[0]] }];
    for (const key of keys.slice(1)) {
      const [lead] = this.#rng.choice(shifts);
      plan = chain(plan, [{ time: chordGap(lead), name: "keyDown", arguments: [key] }]);
    }
    const hold = this.#rng.choice(holds);
    plan = chain(plan, [{ time: hold, name: "keyUp", arguments: [keys.at(-1)!] }]);
    for (const key of keys.slice(0, -1).reverse()) {
      const [, rest] = this.#rng.choice(shifts);
      const time = chordGap(rest - hold);
      plan = chain(plan, [{ time, name: "keyUp", arguments: [key] }]);
    }
    return plan;
  }
}

const wheel = (notches: Notch[], sideways = false): Plan =>
  notches.map(({ time, step }) => ({
    time,
    name: "scroll",
    arguments: sideways ? [step, 0] : [0, step],
  }));

function withoutPauses(plan: Plan, longest: number): Plan {
  let now = 0;
  let before = 0;
  return plan.map((action) => {
    now += Math.min(longest, action.time - before);
    before = action.time;
    return { ...action, time: now };
  });
}

const chordGap = (seconds: number) => clamp(seconds, ...CHORD_GAP);
