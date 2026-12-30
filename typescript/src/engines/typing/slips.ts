/** Typos that are corrected. A port of humankeys.slips. */

import type { Random } from "../../random.ts";
import type { Slip, Typist } from "./library.ts";

/** Split a text where typos are corrected, with the mistakes included. */
export function* withSlips(
  text: readonly string[],
  person: Typist,
  typos: number,
  rng: Random,
): Generator<[string[], Slip | null]> {
  const { slips } = person.prepared();
  const rate = person.recording.slips.length / person.recording.text.length;
  let passage: string[] = [];
  for (let i = 0; i < text.length; i++) {
    const own = slips.get(text[i]);
    if (typos && own && rng.random() < typos * rate) {
      const slip = rng.choice(own);
      const mistake = mistakeOf(slip, text.slice(i));
      if (mistake) {
        yield [[...passage, ...mistake], slip];
        passage = [];
      }
    }
    passage.push(text[i]);
  }
  yield [passage, null];
}

/** What gets typed instead of the beginning of a text before it is deleted. */
function mistakeOf(slip: Slip, text: readonly string[]): string[] | null {
  const [first, second, ...rest] = text;
  const after = text.slice(1);
  const variants = {
    w: [slip.typed, ...after],
    s: after,
    x: second === undefined ? [first] : [second, first, ...rest],
    a: [slip.typed, ...text],
  };
  const typed = variants[slip.kind].slice(0, slip.holds.length);
  const whole = typed.length === slip.holds.length && typed[0] !== first;
  return whole && !typed.includes("\n") ? typed : null;
}
