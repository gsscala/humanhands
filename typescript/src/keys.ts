/** Names of keys. They are Playwright's, which are those of the web. */

import { inspect } from "node:util";

const ALIASES: Record<string, string> = {
  alt: "Alt",
  backspace: "Backspace",
  cmd: "Meta",
  command: "Meta",
  contextmenu: "ContextMenu",
  control: "Control",
  controlormeta: process.platform === "darwin" ? "Meta" : "Control",
  ctrl: "Control",
  del: "Delete",
  delete: "Delete",
  down: "ArrowDown",
  end: "End",
  enter: "Enter",
  esc: "Escape",
  escape: "Escape",
  home: "Home",
  insert: "Insert",
  left: "ArrowLeft",
  meta: "Meta",
  option: "Alt",
  pagedown: "PageDown",
  pageup: "PageUp",
  return: "Enter",
  right: "ArrowRight",
  shift: "Shift",
  space: " ",
  tab: "Tab",
  up: "ArrowUp",
  win: "Meta",
};
const FUNCTION_KEYS = Array.from({ length: 12 }, (_, i) => `F${i + 1}`);
const BY_LOWERCASE = new Map([
  ...[...Object.values(ALIASES), ...FUNCTION_KEYS].map((name): [string, string] => [
    name.toLowerCase(),
    name,
  ]),
  ...Object.entries(ALIASES),
]);

/** Split a shortcut such as "ctrl+shift+t" into keys, in the order given. */
export function parseShortcut(shortcut: string): string[] {
  // Also written like "Ctrl + A".
  const written =
    shortcut.length > 1 ? shortcut.trim().replace(/\s*\+\s*/g, "+") : shortcut;
  let names = written.split("+");
  if (written === "+" || written.endsWith("++")) {
    names = [...names.slice(0, -2), "+"]; // The plus key itself.
  }
  const keys = names.map((name) => {
    const key =
      [...name].length === 1 ? name : BY_LOWERCASE.get(name.trim().toLowerCase());
    if (key === undefined) {
      throw new RangeError(`Unknown key ${inspect(name)} in ${inspect(shortcut)}.`);
    }
    return key;
  });
  if (new Set(keys).size < keys.length) {
    throw new RangeError(`A key appears twice in ${inspect(shortcut)}.`);
  }
  return keys;
}

/** Whether there are keys for all of a text. */
export const isAscii = (text: string): boolean => /^[\0-\x7f]*$/.test(text);
