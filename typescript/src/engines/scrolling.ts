/** Turns of the wheel, adapted from recordings. A port of humanpath.scrolling. */

import { scrolling } from "../embedded/scrolling.ts";
import { sum } from "../numbers.ts";
import type { Random } from "../random.ts";
import { once, unpack } from "./unpack.ts";

const PAUSE = 0.5; // Seconds without a notch after which a scroll is over.
const CLOSE = 0.12; // How similar in length a recording has to be, in log units.
const OPPOSITE = 1; // Penalty for recordings in the other direction.
const BLUR = 0.25 / 60; // Seconds. Recorded times are rounded to frames of the screen.
const SHORTEST = 0.004; // Seconds between two notches.
const FARTHEST = 40; // Notches. Nobody goes much further without a pause.
const PACE_SPREAD = 0.06; // How much the pace of a recording is changed, in log units.

/** The wheel turning by one notch, `time` seconds after the first one. */
export interface Notch {
  time: number;
  step: number; // 1 down, -1 up.
}

interface Recorded {
  gap: number;
  step: number;
}

interface Scroll {
  steps: number[];
  gaps: number[];
  down: boolean;
  distance: number;
}

interface Group {
  distance: number;
  down: boolean;
  scrolls: Scroll[];
}

/** Everything one person scrolled. */
export class Scroller {
  readonly shelf: Group[];
  readonly pauses: number[];
  readonly shortPauses: number[];
  readonly longScrolls: Scroll[];
  readonly habits: { pause: number; distance: number }[][];

  constructor(runs: Recorded[][]) {
    const scrolls = runs.flatMap(splitRun);
    this.shelf = sortScrolls(scrolls);
    this.pauses = runs.flatMap((run) =>
      run
        .slice(1)
        .filter(({ gap }) => gap > PAUSE)
        .map(({ gap }) => gap),
    );
    this.shortPauses = this.pauses
      .toSorted((a, b) => a - b)
      .slice(0, Math.floor(this.pauses.length / 2) + 1);
    this.longScrolls = scrolls
      .toSorted((a, b) => a.distance - b.distance)
      .slice(-(Math.floor(scrolls.length / 10) + 1));
    this.habits = runs.map(habit).filter((moves) => moves.length > 0);
  }
}

/** Scrolls by distance and direction, in the order in which these first came up. */
function sortScrolls(scrolls: Scroll[]): Group[] {
  const shelf = new Map<string, Group>();
  for (const scroll of scrolls) {
    const { distance, down } = scroll;
    const key = `${distance} ${down}`;
    const group = shelf.get(key) ?? { distance, down, scrolls: [] };
    group.scrolls.push(scroll);
    shelf.set(key, group);
  }
  return [...shelf.values()];
}

function splitAtPauses(run: Recorded[]): Recorded[][] {
  const pieces: Recorded[][] = [];
  run.forEach((notch, index) => {
    if (!index || notch.gap > PAUSE) pieces.push([]);
    pieces[pieces.length - 1].push(notch);
  });
  return pieces;
}

const lengthOf = (piece: Recorded[]) => sum(piece.map(({ step }) => step));

function splitRun(run: Recorded[]): Scroll[] {
  return splitAtPauses(run)
    .map((piece) => ({ piece, total: lengthOf(piece) }))
    .filter(({ total }) => total)
    .map(({ piece, total }) => ({
      steps: piece.map(({ step }) => step * Math.sign(total)),
      gaps: piece.slice(1).map(({ gap }) => gap),
      down: total > 0,
      distance: Math.abs(total),
    }));
}

/** How far somebody went between pauses. Empty if they ended up where they started. */
function habit(run: Recorded[]) {
  const moves = splitAtPauses(run)
    .map((piece) => ({ pause: piece[0].gap, distance: lengthOf(piece) }))
    .filter(({ distance }) => distance);
  const way = Math.sign(sum(moves.map(({ distance }) => distance)));
  if (!way) return [];
  return moves.map(({ pause, distance }) => ({ pause, distance: distance * way }));
}

const loadScrollers = once((): Scroller[] => {
  const { header, view } = unpack(scrolling);
  let position = 0;
  return header.notches.map((count: number) => {
    const runs: Recorded[][] = [];
    for (let i = 0; i < count; i++, position += 2) {
      const value = view.getUint16(position, true);
      if (value < 2) runs.push([]);
      runs[runs.length - 1].push({
        gap: (value >> 1) / 1000,
        step: value & 1 ? 1 : -1,
      });
    }
    return new Scroller(runs);
  });
});

export const chooseScroller = (rng: Random): Scroller => rng.choice(loadScrollers());

/** Pick a recording, preferring about the same distance and the same direction. */
function choose(shelf: Group[], distance: number, down: boolean, rng: Random): Scroll {
  const misfits = shelf.map(
    (group) =>
      Math.abs(Math.log(group.distance / distance)) / CLOSE +
      (group.down === down ? 0 : OPPOSITE),
  );
  const best = Math.min(...misfits);
  const weights = shelf.map(
    ({ scrolls }, i) => scrolls.length * Math.exp(-0.5 * (misfits[i] ** 2 - best ** 2)),
  );
  return rng.choice(rng.weighted(shelf, weights).scrolls);
}

/** Add or remove notches in the middle, keeping how a scroll starts and ends. */
function resize(recorded: Scroll, distance: number, rng: Random) {
  const steps = [...recorded.steps];
  const gaps = [...recorded.gaps];
  for (let missing: number; (missing = distance - sum(steps)) !== 0; ) {
    const forward = [...steps.keys()].filter((i) => steps[i] > 0);
    let inner = forward.filter((i) => i >= 1 && i < steps.length - 1);
    if (!inner.length) inner = forward;
    if (missing < 0) {
      const index = rng.choice(inner);
      steps.splice(index, 1);
      if (gaps.length) gaps.splice(Math.min(index, gaps.length - 1), 1);
    } else if (inner.length >= 4 && missing > 2) {
      const length = Math.min(missing, steps.length - 2);
      const start = rng.integer(1, steps.length - 1 - length);
      const piece = steps.slice(start, start + length);
      const gained = sum(piece);
      if (gained > 0 && gained <= missing) {
        steps.splice(start + length, 0, ...piece);
        gaps.splice(start + length, 0, ...gaps.slice(start, start + length));
      } else {
        steps.splice(start, 0, 1);
        gaps.splice(start, 0, gaps[start]);
      }
    } else {
      const index = rng.choice(inner);
      steps.splice(index, 0, 1);
      gaps.splice(index, 0, gaps.length ? rng.choice(gaps) : 0.05);
    }
  }
  return { steps, gaps };
}

/** Add one scroll without pauses, starting `pause` seconds after the last notch. */
function append(
  result: Notch[],
  notches: number,
  pause: number,
  person: Scroller,
  rng: Random,
): void {
  const distance = Math.abs(notches);
  const way = Math.sign(notches);
  const recorded = choose(person.shelf, distance, notches > 0, rng);
  const { steps, gaps } = resize(recorded, distance, rng);
  const pace = Math.exp(rng.gauss() * PACE_SPREAD);
  let time = (result.at(-1)?.time ?? 0) + pause;
  result.push({ time, step: steps[0] * way });
  for (let i = 0; i < Math.min(gaps.length, steps.length - 1); i++) {
    time += Math.max(SHORTEST, gaps[i] * pace + rng.uniform(-BLUR, BLUR));
    result.push({ time, step: steps[i + 1] * way });
  }
}

function checkNotches(notches: number): void {
  if (!Number.isSafeInteger(notches)) {
    throw new TypeError(`The wheel turns by whole notches, not by ${notches}.`);
  }
}

/** Scroll down, or up if negative, to a place known in advance. */
export function generateScroll(notches: number, person: Scroller, rng: Random): Notch[] {
  checkNotches(notches);
  const result: Notch[] = [];
  const way = Math.sign(notches);
  let left = Math.abs(notches);
  while (left) {
    const part = left > FARTHEST ? rng.choice(person.longScrolls).distance : left;
    const pause = result.length ? rng.choice(person.shortPauses) : 0;
    append(result, part * way, pause, person, rng);
    left -= part;
  }
  return result;
}

/** Read through a page: scroll, pause to look, and sometimes go back a little. */
export function generateBrowsing(
  notches: number,
  person: Scroller,
  rng: Random,
): Notch[] {
  checkNotches(notches);
  const result: Notch[] = [];
  const goal = Math.abs(notches);
  const way = Math.sign(notches);
  let position = 0;
  while (position < goal) {
    for (const [index, move] of rng.choice(person.habits).entries()) {
      const distance = Math.min(move.distance, goal - position);
      if (position + distance < 0) continue;
      let pause = index ? move.pause : rng.choice(person.pauses);
      pause *= Math.exp(rng.gauss() * PACE_SPREAD);
      append(result, distance * way, result.length ? pause : 0, person, rng);
      position += distance;
      if (position === goal) break;
    }
  }
  return result;
}
