/** What runs inside of web pages. The Python version uses the same files. */

import * as sources from "./embedded/scripts.ts";

/**
 * A function for Playwright, which only looks at its source.
 *
 * Written as an ordinary function, it would be changed by tools such as minifiers and tsx,
 * and then use helpers that pages don't have.
 */
export type Script = (...given: any[]) => any;

const { cursor, ...functions } = sources;

/** Not a function, but what draws the pointer as soon as it is run. */
export const cursorSource: string = cursor;

export const scripts = Object.fromEntries(
  Object.entries(functions).map(([name, source]) => [name, inPage(source)]),
) as Record<keyof typeof functions, Script>;

function inPage(source: string): Script {
  return Object.assign(() => {}, { toString: () => source });
}
