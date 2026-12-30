/** Find recorded keystrokes for a text. A port of humankeys.stitching. */

import type { Random } from "../../random.ts";
import { baseKey, SPACE } from "./keyboard.ts";
import { Pair, type Typist } from "./library.ts";

// How much it costs if a recorded keystroke does not fit.
const CONTEXT = 2;
const TEMPO = 5;
const TOUCH = 5;
const OTHER_PAIR = 1.5;
const CONTINUE = 2.5; // Reward for going on in the same recording.
const ENOUGH = 6;
const CANDIDATES = 40;

/**
 * For each character but the last, the index of a recorded keystroke to use for it. A
 * generator, as in Python, so that random numbers are drawn in the same order.
 */
export function* stitch(person: Typist, text: readonly string[], rng: Random) {
  const { recording } = person;
  const { tempo, touch } = person.prepared();
  let expected: number | null = null;
  for (let i = 0; i + 1 < text.length; i++) {
    const pair = new Pair(text[i], text[i + 1]);
    const candidates = findCandidates(person, pair, rng);
    if (expected !== null && recording.gaps[expected]) {
      const next = new Pair(recording.text[expected], recording.text[expected + 1]);
      if (next.name === pair.name) candidates.push([expected, -CONTINUE]);
    }
    const weights = candidates.map(([source, start]) => {
      let cost = start + CONTEXT * differingNeighbors(recording.text, source, text, i);
      if (expected !== null) {
        cost +=
          TEMPO * Math.abs(tempo[source] - tempo[expected]) +
          TOUCH * Math.abs(touch[source] - touch[expected]);
      }
      return Math.exp(-cost);
    });
    const [source] = rng.weighted(candidates, weights);
    yield source;
    expected = Math.min(source + 1, recording.text.length - 1);
  }
}

function findCandidates(person: Typist, pair: Pair, rng: Random) {
  const { pairs, relations } = person.prepared();
  const some = (sources: number[]) =>
    sources.length > CANDIDATES ? rng.sample(sources, CANDIDATES) : sources;
  const exact = pairs.get(pair.name) ?? [];
  const candidates = some(exact).map((source): [number, number] => [source, 0]);
  if (exact.length < ENOUGH) {
    const similar =
      relations.get(`${pair.relation} ${pair.shifted}`) ??
      relations.get(`${pair.relation} false`) ??
      relations.get("alternate false")!;
    for (const source of some(similar)) candidates.push([source, OTHER_PAIR]);
  }
  return candidates;
}

function differingNeighbors(
  recorded: string,
  source: number,
  text: readonly string[],
  index: number,
): number {
  const differs = (offset: number) =>
    baseKey(recorded[source + offset] ?? SPACE) !==
    baseKey(text[index + offset] ?? SPACE);
  return Number(differs(-1)) + Number(differs(2));
}
