/** Choose an option of a `<select>`, or of a dropdown that a page made itself. */

import { inspect } from "node:util";
import { NOTCH } from "./actions.ts";
import { ActionError, attempt, describe } from "./errors.ts";
import { fillText } from "./fields.ts";
import type { Hands } from "./hands.ts";
import { isAscii } from "./keys.ts";
import { sum } from "./numbers.ts";
import { POLL } from "./performing.ts";
import {
  type Frame,
  type Handle,
  isElement,
  isLocator,
  type Locator,
  type Place,
} from "./playwright.ts";
import { scripts } from "./scripts.ts";

// Seconds.
const OPENS_WITHIN = 5; // A list, after the click.
const NAMED_LIST_FIRST = 1; // How long to wait for the list a dropdown says is its own.
const CHOSEN_WITHIN = 1; // An option, after pressing Enter.
const LIST_SETTLES = 0.2;
const LOOK = [0.3, 0.8] as const; // Finding the option in a list.
const CONFIRM = [0.15, 0.4] as const;

// Some dropdowns are menus.
const ENTRIES =
  ":is([role=option], [role=menuitem], [role=menuitemradio])" +
  ":not(nav *, header *, [role=navigation] *, [role=menubar] *, select *)";
const NAMED = 20; // Options that a message tells.

/** What scripts/read_select.js tells of a `<select>`. */
interface Select {
  labels: string[];
  values: string[];
  enabled: boolean[];
  shown: boolean[];
  current: number;
  disabled: boolean;
  open: boolean;
  mac: boolean;
}

const squeeze = (text: string) => text.trim().replace(/\s+/g, " ");

/** Choose an option of a `<select>`, or of a dropdown that a page made itself. */
export async function select(
  hands: Hands,
  target: unknown,
  option: string,
): Promise<void> {
  hands.performer.pageFor("select");
  if (!isElement(target)) throw new TypeError("select needs an element of the page.");
  const name = describe(target);
  // A locator could match others later.
  const given = isLocator(target) ? await target.elementHandle() : (target as Handle);
  const inside = (await given.evaluateHandle(scripts.selectInside)).asElement();
  const element: Handle = inside ?? given;
  const state: Select | null = await element.evaluate(scripts.readSelect);
  if (!state) {
    await selectCustom(hands, element, name, option);
    return;
  }
  const index = findOption(state, option);
  if (state.disabled || !state.enabled[index]) {
    throw new ActionError(`${inspect(option)} is disabled.`);
  }
  if ((await hands.look(element)).state === "unseen") {
    throw new ActionError(
      `The page hides the <select> with ${inspect(option)} and shows something else in ` +
        "its place. Use select or click on what people see.",
    );
  }
  if (state.open) {
    const found = await element.evaluateHandle(scripts.optionAt, index);
    await clickOption(hands, found.asElement());
  } else if (index !== state.current) {
    await selectNative(hands, element, state, index);
  }
}

function findOption(state: Select, option: string): number {
  const wanted = squeeze(option);
  for (const names of [state.labels, state.values]) {
    const matches = [...names.keys()].filter(
      (i) => names[i] === wanted && state.shown[i],
    );
    if (matches.length) return matches.find((i) => state.enabled[i]) ?? matches[0];
  }
  const lowercase = state.labels.map((label) => label.toLowerCase());
  const first = lowercase.indexOf(wanted.toLowerCase());
  if (first >= 0 && first === lowercase.lastIndexOf(wanted.toLowerCase())) return first;
  throw new ActionError(
    `There is no option ${inspect(option)}, only ${listed(state.labels)}.`,
  );
}

const listed = (names: readonly string[]) =>
  inspect(names, { maxArrayLength: null, breakLength: Infinity });

async function selectNative(
  hands: Hands,
  target: Handle,
  state: Select,
  index: number,
): Promise<void> {
  if (state.mac) {
    // The list is a menu of the system there, which a browser's keys don't reach.
    await hands.move(target);
    await target.selectOption({ index });
    return;
  }
  const usable = state.enabled.map((enabled, i) => enabled && state.shown[i]);
  const [typed, steps] = route(state.labels, usable, state.current, index);
  const seen = await target.evaluateHandle(scripts.watchSelect);
  await hands.click(target);
  await hands.pause(LOOK);
  await hands.findInList(typed, steps);
  await hands.pause(CONFIRM);
  await hands.press("Enter");
  let chosen: number | null = null;
  for (let i = 0; i < Math.round(CHOSEN_WITHIN / POLL); i++) {
    try {
      chosen = await seen.evaluate(scripts.chosenIndex);
    } catch (error) {
      if (await isGone(target)) return; // Choosing led to another page.
      throw error;
    }
    if (chosen !== null) break;
    await hands.performer.wait(POLL);
  }
  if (chosen !== index) {
    await hands.press("Escape");
    await target.selectOption({ index });
  }
}

/**
 * The fewest keys to an option: what to type, and how often to press down (or up).
 *
 * Typing goes to the next option that starts with what was typed so far.
 */
export function route(
  labels: readonly string[],
  usable: readonly boolean[],
  current: number,
  target: number,
): [typed: string, steps: number] {
  const lowercase = labels.map((label) => label.toLowerCase());
  const wanted = [...lowercase[target]];
  let best: [string, number] = ["", stepsBetween(usable, current, target)];
  const cost = ([typed, steps]: [string, number]) => typed.length + Math.abs(steps);
  let at = current;
  for (let length = 1; length <= wanted.length; length++) {
    const typed = wanted.slice(0, length).join("");
    // Two equal letters look for the first one again. Others have no key.
    if (!isAscii(typed)) break;
    if (length === 2 && typed[0] === typed[1]) break;
    const first = length === 1 ? at + 1 : at;
    const order = labels.map((_, i) => (first + i) % labels.length);
    at = order.find((i) => lowercase[i].startsWith(typed))!;
    if (!usable[at]) break;
    const choice: [string, number] = [typed, stepsBetween(usable, at, target)];
    if (cost(choice) < cost(best)) best = choice;
  }
  return best;
}

function stepsBetween(usable: readonly boolean[], start: number, end: number): number {
  const count = (from: number, to: number) => sum(usable.slice(from, to).map(Number));
  return end >= start ? count(start + 1, end + 1) : -count(end, start);
}

const isGone = async (element: Handle): Promise<boolean> =>
  !(await attempt(() => element.evaluate(scripts.isConnected)));

async function selectCustom(
  hands: Hands,
  target: Handle,
  name: string,
  option: string,
): Promise<void> {
  if (!(await target.evaluate(scripts.isOpen))) await hands.click(target);
  await clickOption(hands, await findCustom(hands, target, name, option));
}

/** Wait for an option, and after a while also search for it as people would. */
async function findCustom(
  hands: Hands,
  target: Handle,
  name: string,
  option: string,
): Promise<Locator> {
  const frame = (await target.ownerFrame())!;
  let lists: List[] = [];
  let searched = false;
  for (let attempts = 0; attempts < Math.round(OPENS_WITHIN / POLL); attempts++) {
    const waited = attempts * POLL >= NAMED_LIST_FIRST;
    lists = await listsOf(target, frame, waited);
    for (const list of lists) {
      const found = await shownOf(hands, list.find(option));
      if (found) {
        await hands.pause(LOOK);
        return found;
      }
    }
    if (waited && !searched) {
      searched = true;
      const found = await search(hands, target, lists, option);
      if (found) return found;
    }
    await hands.performer.wait(POLL);
  }
  const { found, names } = await closest(lists, option);
  if (found) return found; // The search brought it.
  const others = names.length ? ` It showed ${listed(names.slice(0, NAMED))}.` : "";
  throw new ActionError(`Clicking ${name} showed no option ${inspect(option)}.${others}`);
}

/** Look for an option under a similar name, by typing it, or further down. */
async function search(
  hands: Hands,
  target: Handle,
  lists: readonly List[],
  option: string,
): Promise<Locator | null> {
  const { found } = await closest(lists, option);
  if (found) return found;
  if (await target.evaluate(scripts.takesText)) {
    await fillText(hands, target, option); // What that brings is seen later.
    return null;
  }
  return scrollToOption(hands, lists, option);
}

/** Where the options of a dropdown can be, with the best place first. */
async function listsOf(target: Handle, frame: Frame, waited: boolean): Promise<List[]> {
  const anywhere = new List(frame, true);
  const id: string | null = await target.evaluate(scripts.listId);
  if (!id) return [anywhere];
  const own = frame.locator(`[id="${id}"]`);
  if ((await own.count()) && (await own.first().evaluate(scripts.isTiny))) {
    return [new List(own.first().locator("xpath=.."), false)];
  }
  const named = new List(own, true);
  return waited ? [named, anywhere] : [named];
}

/** The one that people can see or scroll to. Others are for screen readers. */
async function shownOf(hands: Hands, options: Locator): Promise<Locator | null> {
  for (let i = Math.min(await options.count(), NAMED) - 1; i >= 0; i--) {
    const option = options.nth(i);
    const look = await hands.look(option);
    if (look.state === "unseen" || (look.state === "clipped" && !look.place)) continue;
    // Those of a <select> have the same role, and the page made its own list for it.
    if (!(await option.evaluate(scripts.isInSelect))) return option;
  }
  return null;
}

/** An option that is called so apart from case or a description, and all names. */
async function closest(
  lists: readonly List[],
  option: string,
): Promise<{ found: Locator | null; names: string[] }> {
  const wanted = squeeze(option).toLowerCase();
  for (const { place } of lists) {
    const entries = place.locator(`${ENTRIES} >> visible=true`);
    const texts: (string[] | null)[] = await entries.evaluateAll(scripts.readEntries);
    const lines = texts.map((text) => (text ?? []).map(squeeze));
    const ways: ((text: string[]) => string)[] = [
      (text) => text.join(""),
      (text) => text.join(" "),
      (text) => text[0] ?? "",
    ];
    for (const nameOf of ways) {
      const fitting = [...lines.keys()].filter(
        (i) => nameOf(lines[i]).toLowerCase() === wanted,
      );
      if (fitting.length === 1) return { found: entries.nth(fitting[0]), names: [] };
    }
    const names = lines.filter((text) => text.length).map((text) => text.join(" "));
    if (names.length) return { found: null, names };
  }
  return { found: null, names: [] };
}

/**
 * Where options are, and how to find one.
 *
 * Some dropdowns, such as those of Ant Design, have an invisible list for screen readers.
 * What people see is next to it and has no role, so it is found by its text.
 */
class List {
  readonly place: Place;
  readonly hasRoles: boolean;

  constructor(place: Place, hasRoles: boolean) {
    this.place = place;
    this.hasRoles = hasRoles;
  }

  find(option: string): Locator {
    return this.hasRoles
      ? this.place.getByRole("option", { name: option, exact: true })
      : this.place.getByText(option, { exact: true });
  }

  /** What scrolls, if there is something. */
  async area(): Promise<Locator | Handle | null> {
    if (!this.hasRoles) return this.place as Locator;
    const first = this.place.getByRole("option").first();
    if (!(await first.count())) return null;
    return (await first.evaluateHandle(scripts.listAround)).asElement();
  }
}

/** Look for an option in a long list that only contains what it shows. */
async function scrollToOption(
  hands: Hands,
  lists: readonly List[],
  option: string,
): Promise<Locator | null> {
  for (const list of lists) {
    const area = await list.area();
    if (!area) continue;
    await hands.move(area);
    const wanted = list.find(option).first();
    for (const direction of [1, -1]) {
      let before = "";
      while (true) {
        const shown: { height: number } = await area.evaluate(scripts.shown);
        const now = JSON.stringify(shown);
        if (now === before) break;
        before = now;
        // Less than a page, so that nothing is skipped.
        const notches = Math.max(1, Math.trunc((0.6 * shown.height) / NOTCH));
        await hands.scroll(direction * notches);
        await hands.performer.wait(LIST_SETTLES);
        if ((await wanted.count()) && (await hands.look(wanted)).state !== "clipped") {
          return wanted;
        }
      }
    }
  }
  return null;
}

async function clickOption(hands: Hands, option: Locator | Handle): Promise<void> {
  if (await option.evaluate(scripts.isDisabled)) {
    throw new ActionError(`${describe(option)} is disabled.`);
  }
  await hands.click(option);
}
