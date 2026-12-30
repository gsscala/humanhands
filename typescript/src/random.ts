import { randomInt } from "node:crypto";

const LENGTH = 624;
const MIDDLE = 397;

/**
 * Python's random.Random with everything that humanhands uses of it.
 *
 * A seed leads to the same numbers in both languages, and so to the same person.
 */
export class Random {
  readonly #state = new Uint32Array(LENGTH);
  #next = LENGTH;
  #spare: number | null = null;

  constructor(seed: number = randomInt(2 ** 48 - 1)) {
    if (!Number.isSafeInteger(seed) || seed < 0) {
      throw new RangeError(`A seed has to be a whole number from 0, not ${seed}.`);
    }
    const low = seed >>> 0;
    const high = Math.floor(seed / 2 ** 32);
    this.#seed(high ? [low, high] : [low]);
  }

  /** The 32-bit Mersenne Twister's init_by_array. */
  #seed(key: number[]): void {
    const state = this.#state;
    state[0] = 19650218;
    for (let i = 1; i < LENGTH; i++) {
      state[i] = Math.imul(1812433253, state[i - 1] ^ (state[i - 1] >>> 30)) + i;
    }
    let i = 1;
    const mixed = (factor: number) =>
      state[i] ^ Math.imul(state[i - 1] ^ (state[i - 1] >>> 30), factor);
    const advance = () => {
      if (++i < LENGTH) return;
      state[0] = state[LENGTH - 1];
      i = 1;
    };
    for (let step = 0; step < LENGTH; step++) {
      const j = step % key.length;
      state[i] = mixed(1664525) + key[j] + j;
      advance();
    }
    for (let step = 1; step < LENGTH; step++) {
      state[i] = mixed(1566083941) - i;
      advance();
    }
    state[0] = 0x80000000;
  }

  #word(): number {
    const state = this.#state;
    if (this.#next === LENGTH) {
      for (let i = 0; i < LENGTH; i++) {
        const joined = (state[i] & 0x80000000) | (state[(i + 1) % LENGTH] & 0x7fffffff);
        const twisted = (joined >>> 1) ^ (joined & 1 ? 0x9908b0df : 0);
        state[i] = state[(i + MIDDLE) % LENGTH] ^ twisted;
      }
      this.#next = 0;
    }
    let word = state[this.#next++];
    word ^= word >>> 11;
    word ^= (word << 7) & 0x9d2c5680;
    word ^= (word << 15) & 0xefc60000;
    word ^= word >>> 18;
    return word >>> 0;
  }

  /** From 0 up to, but not including, 1. */
  random(): number {
    const high = this.#word() >>> 5;
    const low = this.#word() >>> 6;
    return (high * 2 ** 26 + low) / 2 ** 53;
  }

  /** A whole number from 0 up to, but not including, `count`. */
  below(count: number): number {
    if (count < 1) throw new RangeError("There is nothing to choose from.");
    const unused = Math.clz32(count);
    let drawn = this.#word() >>> unused;
    while (drawn >= count) drawn = this.#word() >>> unused;
    return drawn;
  }

  /** A whole number from `low` to `high`, both included. */
  integer(low: number, high: number): number {
    return low + this.below(high - low + 1);
  }

  uniform(low: number, high: number): number {
    return low + (high - low) * this.random();
  }

  gauss(): number {
    let z = this.#spare;
    this.#spare = null;
    if (z === null) {
      const angle = this.random() * 2 * Math.PI;
      const radius = Math.sqrt(-2 * Math.log(1 - this.random()));
      z = Math.cos(angle) * radius;
      this.#spare = Math.sin(angle) * radius;
    }
    return z;
  }

  choice<T>(items: ArrayLike<T>): T {
    return items[this.below(items.length)];
  }

  weighted<T>(items: readonly T[], weights: readonly number[]): T {
    let total = 0;
    const sums = weights.map((weight) => (total += weight));
    const drawn = this.random() * total;
    const index = sums.findIndex((sum) => sum > drawn);
    return items[index < 0 ? items.length - 1 : index];
  }

  /** Different ones, in random order. */
  sample<T>(items: readonly T[], count: number): T[] {
    const total = items.length;
    const small =
      21 + (count > 5 ? 4 ** Math.ceil(Math.log(count * 3) / Math.log(4)) : 0);
    if (total <= small) {
      const pool = [...items];
      return Array.from({ length: count }, (_, i) => {
        const j = this.below(total - i);
        const picked = pool[j];
        pool[j] = pool[total - i - 1];
        return picked;
      });
    }
    const seen = new Set<number>();
    return Array.from({ length: count }, () => {
      let j = this.below(total);
      while (seen.has(j)) j = this.below(total);
      seen.add(j);
      return items[j];
    });
  }
}
