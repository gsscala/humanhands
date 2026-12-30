/** The keyboard: which finger presses what. A port of humankeys.keyboard. */

export const SPACE = " ";
const FINGERS = [
  "`1qaz",
  "2wsx",
  "3edc",
  "45rtfgvb",
  "", // The thumb.
  "67yuhjnm",
  "8ik,",
  "9ol.",
  "0-=p[]\\;'/",
];
const SHIFTED = new Map(
  [...'~!@#$%^&*()_+{}|:"<>?'].map((character, i) => [
    character,
    "`1234567890-=[]\\;',./"[i],
  ]),
);

export const baseKey = (character: string) =>
  SHIFTED.get(character) ?? character.toLowerCase();
export const needsShift = (character: string) =>
  SHIFTED.has(character) || /^[A-Z]$/.test(character);
const isLetter = (key: string) => /^\p{L}+$/u.test(key);

/** How the hand gets from one key to the next. */
export function relation(first: string, second: string): string {
  if (first === second) return "repeat";
  if (first === SPACE || second === SPACE) {
    const kind = isLetter(first === SPACE ? second : first) ? "letter" : "symbol";
    return first === SPACE ? `space-${kind}` : `${kind}-space`;
  }
  const [a, b] = [first, second].map((key) =>
    FINGERS.findIndex((keys) => keys.includes(key)),
  );
  if (a < 0 || b < 0) return "unknown";
  if (!isLetter(first) || !isLetter(second)) return "symbol";
  if (a === b) return "finger";
  return a < 4 === b < 4 ? "hand" : "alternate";
}
