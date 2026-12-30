import { inflateSync } from "node:zlib";
import { clicks } from "./embedded/clicks.ts";
import { chooseScroller, type Scroller } from "./engines/scrolling.ts";
import { chooseTypist, type Typist } from "./engines/typing/library.ts";
import { once } from "./engines/unpack.ts";
import { clamp } from "./numbers.ts";
import { Random } from "./random.ts";

/** One recorded click, in seconds. */
export interface Click {
  /** From the pointer coming to rest until the press. */
  wait: number;
  hold: number;
}

/** The clicks of every person who was recorded. */
const loadClicks = once((): Click[][] => {
  const people: [number, number][][] = JSON.parse(
    inflateSync(Buffer.from(clicks, "base64")).toString(),
  );
  return people.map((person) =>
    person.map(([wait, hold]) => ({ wait: wait / 1000, hold: hold / 1000 })),
  );
});

/**
 * One simulated person. Keep the same one for a whole session.
 *
 * Typing, scrolling, and clicks are each taken from one real person.
 */
export class Person {
  /**
   * How slowly they move the mouse, in standard deviations between people: zero is average
   * and positive is slower.
   */
  readonly mouseTempo: number;
  readonly typist: Typist;
  readonly scroller: Scroller;
  readonly clicks: readonly Click[];

  /** Use `Person.sample` instead, unless you want to put somebody together. */
  constructor(parts: {
    mouseTempo: number;
    typist: Typist;
    scroller: Scroller;
    clicks: readonly Click[];
  }) {
    this.mouseTempo = parts.mouseTempo;
    this.typist = parts.typist;
    this.scroller = parts.scroller;
    this.clicks = parts.clicks;
  }

  /**
   * Draw somebody at random.
   *
   * @param options.wpm - About how fast they type, in words per minute.
   * @param options.seed - A whole number, to get the same person every time.
   */
  static sample(options: { wpm?: number; seed?: number } = {}): Person {
    return samplePerson(new Random(options.seed), options.wpm);
  }
}

export function samplePerson(rng: Random, wpm?: number): Person {
  return new Person({
    mouseTempo: clamp(rng.gauss(), -2, 2),
    typist: chooseTypist(wpm, rng),
    scroller: chooseScroller(rng),
    clicks: rng.choice(loadClicks()),
  });
}
