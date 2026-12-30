/** Keystrokes, stitched together from recordings. A port of humankeys.typist. */

import { clamp } from "../../numbers.ts";
import type { Random } from "../../random.ts";
import { baseKey, needsShift, SPACE } from "./keyboard.ts";
import { checkSpeed, type Effects, type Slip, type Typist } from "./library.ts";
import { withSlips } from "./slips.ts";
import { stitch } from "./stitching.ts";

const HOLD_SHARE = 0.35; // How much holds follow a change of speed, on a log scale.
const GAP_NOISE = 0.05;
const HOLD_NOISE = 0.04;
const SHORTEST_HOLD = 0.01;
const CLEARANCE = 0.005; // Between two events that must not change places.
const NAMES: Record<string, string> = { "\n": "Enter", "\t": "Tab" };

/** One press of a key, in seconds from the first press. */
export interface Keystroke {
  key: string; // The character, or "Shift", "Backspace", "Enter", or "Tab".
  down: number;
  up: number;
}

/**
 * Keystrokes with which a person could have typed a text, in the order of their presses.
 *
 * `typos` is how often they make and correct one, relative to their own habit.
 */
export function generateTyping(
  text: string,
  person: Typist,
  { wpm, typos = 0 }: { wpm?: number; typos?: number },
  rng: Random,
): Keystroke[] {
  if (!(typos >= 0)) throw new RangeError("Typos must not be negative.");
  if (wpm !== undefined) checkSpeed(wpm);
  const hand = new Hand(person, wpm ? person.wpm / wpm : 1, rng);
  for (const [passage, slip] of withSlips([...text], person, typos, rng)) {
    hand.type(passage);
    if (slip) hand.correct(slip);
  }
  return hand.finish();
}

/** Types passages one after another in the manner of one person. */
class Hand {
  readonly #person: Typist;
  readonly #slowdown: number;
  readonly #rng: Random;
  readonly #strokes: Keystroke[] = [];
  #now = 0;

  constructor(person: Typist, slowdown: number, rng: Random) {
    this.#person = person;
    this.#slowdown = slowdown;
    this.#rng = rng;
  }

  type(passage: readonly string[]): void {
    if (!passage.length) return;
    const { text, holds, gaps, holdEffects, gapEffects } = this.#person.recording;
    const keys = passage.map((character) => (/^\s$/.test(character) ? SPACE : character));
    let i = 0;
    for (const source of stitch(this.#person, keys, this.#rng)) {
      const fitted = (time: number, effects: Effects) =>
        time *
        Math.exp(
          effects.of(keys[i], keys[i + 1]) - effects.of(text[source], text[source + 1]),
        );
      const hold = fitted(holds[source], holdEffects);
      const gap = fitted(gaps[source], gapEffects);
      this.#press(passage[i++], hold, gap);
    }
    this.#press(passage[passage.length - 1], this.#rng.choice(holds), 0);
  }

  correct(slip: Slip): void {
    this.#now += slip.waits[0] * this.#slowdown;
    slip.holds.forEach((hold, i) => {
      this.#press("Backspace", hold, slip.waits[i + 1]);
    });
  }

  #press(key: string, hold: number, gap: number): void {
    const held = hold * this.#slowdown ** HOLD_SHARE * this.#vary(HOLD_NOISE);
    this.#strokes.push({ key, down: this.#now, up: this.#now + held });
    this.#now += gap * this.#slowdown * this.#vary(GAP_NOISE);
  }

  #vary(scale: number): number {
    return Math.exp(clamp(this.#rng.gauss(), -2.5, 2.5) * scale);
  }

  finish(): Keystroke[] {
    const strokes = separateRepeats(this.#strokes);
    const typed = [...strokes, ...this.#shifts(strokes)].sort((a, b) => a.down - b.down);
    const start = typed[0]?.down ?? 0;
    return typed.map(({ key, down, up }) => ({
      key: NAMES[key] ?? key,
      down: down - start,
      up: up - start,
    }));
  }

  /** Press Shift around characters that need it, and around no others. */
  #shifts(strokes: readonly Keystroke[]): Keystroke[] {
    const shifts: Keystroke[] = [];
    let held = false; // Whether Shift may still be down from the previous character.
    strokes.forEach((stroke, i) => {
      if (!needsShift(stroke.key)) {
        held = false;
        return;
      }
      const [lead, rest] = this.#rng.choice(this.#person.shifts);
      let down = stroke.down - Math.max(CLEARANCE, lead * this.#slowdown);
      let up = stroke.down + Math.max(SHORTEST_HOLD, rest * this.#slowdown ** HOLD_SHARE);
      if (i) down = Math.max(down, justAfter(strokes[i - 1], stroke));
      if (i + 1 < strokes.length && !needsShift(strokes[i + 1].key)) {
        up = Math.min(up, justBefore(strokes[i + 1], stroke));
      }
      const last = shifts[shifts.length - 1];
      if (held && down <= last.up + CLEARANCE) last.up = up;
      else shifts.push({ key: "Shift", down, up });
      held = true;
    });
    return shifts;
  }
}

const justAfter = (earlier: Keystroke, later: Keystroke) =>
  earlier.down + Math.min(CLEARANCE, (later.down - earlier.down) / 2);
const justBefore = (later: Keystroke, earlier: Keystroke) =>
  later.down - Math.min(CLEARANCE, (later.down - earlier.down) / 2);

/** Release a key before it is pressed again. */
function separateRepeats(strokes: readonly Keystroke[]): Keystroke[] {
  const separated = [...strokes];
  const latest = new Map<string, number>();
  strokes.forEach((stroke, i) => {
    const key = baseKey(stroke.key);
    const index = latest.get(key);
    if (index !== undefined) {
      const earlier = separated[index];
      const up = Math.min(earlier.up, justBefore(stroke, earlier));
      separated[index] = { ...earlier, up };
    }
    latest.set(key, i);
  });
  return separated;
}
