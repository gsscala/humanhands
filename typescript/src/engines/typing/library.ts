/** The recordings of people who type. A port of humankeys.library. */

import { typing } from "../../embedded/typing.ts";
import { clamp, sum } from "../../numbers.ts";
import type { Random } from "../../random.ts";
import { once, unpack } from "../unpack.ts";
import { baseKey, needsShift, relation } from "./keyboard.ts";

const NEARBY = 3; // Keystrokes on each side that tell the speed at some place.
const STRETCH = 50; // Keystrokes over which the speed of a person is measured.
const SPEED_MATCH = 0.12;

/** A typo and how it was corrected. */
export interface Slip {
  kind: "w" | "s" | "x" | "a"; // Wrong, skipped, swapped, or added.
  meant: string;
  typed: string;
  waits: number[];
  holds: number[];
}

function median(values: readonly number[]): number {
  const sorted = Float64Array.from(values).sort();
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

/** Two keys, and whether the second one needs Shift. */
export class Pair {
  readonly first: string;
  readonly second: string;
  readonly shifted: boolean;
  readonly name: string;

  constructor(first: string, second: string) {
    this.first = baseKey(first);
    this.second = baseKey(second);
    this.shifted = needsShift(second);
    this.name = `${this.first} ${this.shifted} ${this.second}`;
  }

  get relation(): string {
    return relation(this.first, this.second);
  }
}

function append<K, V>(map: Map<K, V[]>, key: K, ...values: V[]): void {
  const list = map.get(key);
  if (list) for (const value of values) list.push(value);
  else map.set(key, values);
}

/** How long something usually takes for each pair of keys, on a log scale. */
export class Effects {
  readonly #keys: string;
  readonly #values: number[];

  constructor(keys: string, values: number[]) {
    this.#keys = keys;
    this.#values = values;
  }

  of(first: string, second: string): number {
    return this.#values[this.#index(first) * this.#keys.length + this.#index(second)];
  }

  #index(character: string): number {
    const key = baseKey(character);
    const index = this.#keys.indexOf(/^[\p{Nd}¹²³]$/u.test(key) ? "0" : key);
    return index >= 0 ? index : this.#keys.indexOf("?");
  }
}

interface Recording {
  text: string;
  holds: number[];
  gaps: number[]; // From one press to the next. Zero where the recording was cut.
  shifts: [lead: number, rest: number][];
  slips: Slip[];
  holdEffects: Effects;
  gapEffects: Effects;
}

/** What is only needed of a person who types. */
interface Prepared {
  slips: Map<string, Slip[]>;
  pairs: Map<string, number[]>;
  relations: Map<string, number[]>;
  tempo: number[];
  touch: number[];
}

/** One recorded person who types. */
export class Typist {
  /** Words per minute, counting five characters as a word. */
  readonly wpm: number;
  readonly holds: readonly number[];
  /** Seconds from Shift to the key, and from the key to releasing Shift. */
  readonly shifts: readonly (readonly [lead: number, rest: number])[];
  /** @internal */
  readonly recording: Recording;
  /** @internal */
  readonly prepared: () => Prepared;

  constructor(recording: Recording) {
    this.recording = recording;
    this.holds = recording.holds;
    this.shifts = recording.shifts;
    const typed = recording.gaps.filter((gap) => gap);
    const speeds: number[] = [];
    for (let start = 0; start + STRETCH <= typed.length; start += STRETCH) {
      speeds.push((12 * STRETCH) / sum(typed.slice(start, start + STRETCH)));
    }
    this.wpm = median(speeds);
    this.prepared = once(() => prepare(recording));
  }
}

function prepare(recording: Recording): Prepared {
  const { text, gaps, holds, gapEffects, holdEffects } = recording;
  const slips = new Map<string, Slip[]>();
  for (const slip of recording.slips) append(slips, slip.meant, slip);
  const pairs = new Map<string, number[]>();
  const parts = new Map<string, Pair>();
  for (let i = 0; i + 1 < gaps.length; i++) {
    if (!gaps[i]) continue;
    const pair = new Pair(text[i], text[i + 1]);
    append(pairs, pair.name, i);
    parts.set(pair.name, pair);
  }
  const relations = new Map<string, number[]>();
  for (const [name, indices] of pairs) {
    const pair = parts.get(name)!;
    append(relations, `${pair.relation} ${pair.shifted}`, ...indices);
  }
  return {
    slips,
    pairs,
    relations,
    tempo: localLevel(text, gaps, gapEffects),
    touch: localLevel(text, holds, holdEffects),
  };
}

/** How much slower than usual the person was around each keystroke, on a log scale. */
function localLevel(text: string, times: number[], effects: Effects): number[] {
  const excess = times.map((time, i) =>
    time && i + 1 < text.length
      ? Math.log(time) - effects.of(text[i], text[i + 1])
      : null,
  );
  const usual = median(excess.filter((value) => value !== null));
  return excess.map((_, i) => {
    const near = excess
      .slice(Math.max(0, i - NEARBY), i + NEARBY)
      .filter((value) => value !== null)
      .map((value) => clamp(value - usual, -1, 1));
    return near.length ? sum(near) / near.length : 0;
  });
}

const loadTypists = once((): Typist[] => {
  const { header, view } = unpack(typing);
  let position = 0;
  const take = (count: number, size: number, read: (at: number) => number) =>
    Array.from({ length: count }, () => {
      const value = read(position);
      position += size;
      return value;
    });
  const bytes = (count: number) => take(count, 1, (at) => view.getUint8(at));
  const characters = (count: number) =>
    bytes(count)
      .map((code) => String.fromCharCode(code))
      .join("");
  const seconds = (count: number) =>
    take(count, 2, (at) => view.getUint16(at, true) / 1000);
  const splitter = (counts: readonly number[]) => {
    const ends: number[] = [];
    counts.reduce((total, count) => {
      ends.push(total + count);
      return total + count;
    }, 0);
    return (i: number): [number, number] => [ends[i] - counts[i], ends[i]];
  };
  const cut = <T>(values: T[], counts: readonly number[]): T[][] => {
    const range = splitter(counts);
    return counts.map((_, i) => values.slice(...range(i)));
  };

  const keystrokes: number[] = header.keystrokes;
  const text = characters(sum(keystrokes));
  const holds = seconds(text.length);
  const gaps = seconds(text.length);
  const leads = seconds(sum(header.shifts));
  const rests = seconds(leads.length);
  const shifts = leads.map((lead, i): [number, number] => [lead, rests[i]]);

  const count = sum(header.slips);
  const labels = characters(3 * count);
  const lengths = bytes(count);
  const waits = cut(
    seconds(sum(lengths) + count),
    lengths.map((length) => length + 1),
  );
  const presses = cut(seconds(sum(lengths)), lengths);
  const slips = waits.map((wait, i): Slip => {
    const [kind, meant, typed] = labels.slice(3 * i, 3 * i + 3);
    return { kind: kind as Slip["kind"], meant, typed, waits: wait, holds: presses[i] };
  });

  const { keys, effect_scale: scale } = header;
  const effects = () =>
    new Effects(
      keys,
      take(keys.length ** 2, 1, (at) => view.getInt8(at) / scale),
    );
  const holdEffects = effects();
  const gapEffects = effects();

  const range = splitter(keystrokes);
  const ownShifts = cut(shifts, header.shifts);
  const ownSlips = cut(slips, header.slips);
  return keystrokes.map(
    (_, i) =>
      new Typist({
        text: text.slice(...range(i)),
        holds: holds.slice(...range(i)),
        gaps: gaps.slice(...range(i)),
        shifts: ownShifts[i].length ? ownShifts[i] : shifts,
        slips: ownSlips[i],
        holdEffects,
        gapEffects,
      }),
  );
});

export function checkSpeed(wpm: number): void {
  if (!(wpm > 0 && wpm < Infinity)) {
    throw new RangeError(`The words per minute have to be positive, not ${wpm}.`);
  }
}

/** Pick somebody at random, or somebody who types at about `wpm`. */
export function chooseTypist(wpm: number | undefined, rng: Random): Typist {
  const people = loadTypists();
  if (wpm === undefined) return rng.choice(people);
  checkSpeed(wpm);
  const distances = people.map(
    (person) => Math.abs(Math.log(person.wpm / wpm)) / SPEED_MATCH,
  );
  const nearest = Math.min(...distances);
  return rng.weighted(
    people,
    distances.map((distance) => Math.exp(-0.5 * (distance - nearest) ** 2)),
  );
}
