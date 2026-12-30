/** Fill in fields, whether they take a text or have parts of their own as dates do. */

import { inspect } from "node:util";
import type { Size } from "./actions.ts";
import { ActionError, describe } from "./errors.ts";
import { checkSize, type Hands } from "./hands.ts";
import { clamp } from "./numbers.ts";
import { POLL } from "./performing.ts";
import type { TypingOptions } from "./planning.ts";
import {
  type Handle,
  isElement,
  type Locator,
  type PlaywrightElement,
} from "./playwright.ts";
import { scripts } from "./scripts.ts";

const BEFORE_TYPING = [0.1, 0.35] as const; // Seconds from having selected the old text.
const FOCUS_WITHIN = 1;

const PARTS = 3; // The most that a date or time has.
/** How browsers want the values of these fields. */
const WRITTEN: Record<string, [RegExp, string]> = {
  date: [/^\d{4}-\d\d-\d\d$/, "1991-03-09"],
  time: [/^\d\d:\d\d$/, "18:30"],
  month: [/^\d{4}-\d\d$/, "1991-03"],
  week: [/^\d{4}-W\d\d$/, "1991-W10"],
  color: [/^#[0-9a-fA-F]{6}$/, "#ff8800"],
  range: [/^-?\d+(\.\d+)?$/, "80"],
  "datetime-local": [/^\d{4}-\d\d-\d\dT\d\d:\d\d$/, "1991-03-09T18:30"],
};

const NUMBER_TEXT = /^[-+]?[\d.,\s]*\d[.,]?([eE][-+]?\d+)?$/;

interface Focus {
  state: "ready" | "read-only" | "none";
  empty: boolean;
  line: boolean;
}

/** A field that is filled in part by part. */
interface PartsField {
  type: string;
  order: string[];
  min: number;
  max: number;
}

/** Click a field and type a text in place of what it contains. */
export async function fill(
  hands: Hands,
  target: unknown,
  text: string,
  size?: Size,
  options?: TypingOptions,
): Promise<void> {
  if (isElement(target) && size === undefined) {
    const field: PartsField | null = await target.evaluate(scripts.readParts);
    if (field && (text || !["color", "range"].includes(field.type))) {
      const [pattern, example] = WRITTEN[field.type];
      if (text && !pattern.test(text)) {
        throw new ActionError(`${inspect(text)} has to be written like ${example}.`);
      }
      await fillParts(hands, target as Locator | Handle, text, field, options);
      return;
    }
  }
  await fillText(hands, target, text, size, options);
}

/** Click a field and replace its text, without sending it halfway. */
export async function fillText(
  hands: Hands,
  target: unknown,
  text: string,
  size?: Size,
  options?: TypingOptions,
): Promise<void> {
  let written = text.replace(/\r\n?/g, "\n");
  if (!isElement(target)) {
    await hands.click(target, size);
    await replaceText(hands, written, options);
    return;
  }
  checkSize([target], size);
  const name = describe(target);
  const inside = (await target.evaluateHandle(scripts.field)).asElement();
  const field: PlaywrightElement = inside ?? target;
  const kind: string = await field.evaluate(scripts.kind);
  if (kind === "select" || kind === "click") {
    // A click could already change it.
    throw new ActionError(`${name} takes no text. Use ${kind} for it.`);
  }
  if (kind === "number" && written && !NUMBER_TEXT.test(written.trim())) {
    throw new ActionError(`${name} only takes a number, not ${inspect(text)}.`);
  }
  for (let attempts = 0; attempts < 2; attempts++) {
    const handle = await hands.clickField(field);
    const focus = await waitForFocus(hands, name, handle);
    // Enter would send the form, and Tab would leave the field.
    if (focus.line) written = written.replace(/[\n\t]/g, " ");
    const arrived = await handle.evaluateHandle(scripts.watchKeys);
    await replaceText(hands, written, options, focus.empty);
    if (await arrived.evaluate(scripts.stopWatching)) return;
    if (focus.empty && !written) return;
  }
  throw new ActionError(`The page got nothing of what was typed into ${name}.`);
}

async function replaceText(
  hands: Hands,
  text: string,
  options?: TypingOptions,
  empty = false,
): Promise<void> {
  if (!empty) {
    await hands.press("ControlOrMeta+a");
    await hands.pause(BEFORE_TYPING);
    if (!text) await hands.press("Backspace");
  }
  if (text) await hands.type(text, options, false);
}

async function waitForFocus(hands: Hands, name: string, handle: Handle): Promise<Focus> {
  let focus: Focus | undefined;
  for (let i = 0; i < Math.round(FOCUS_WITHIN / POLL); i++) {
    focus = (await handle.evaluate(scripts.focus)) as Focus;
    if (focus.state === "ready") return focus;
    await hands.performer.wait(POLL);
  }
  if (focus?.state === "read-only") throw new ActionError(`${name} is read-only.`);
  throw new ActionError(`Clicking ${name} did not lead to a field to type in.`);
}

/** Fill in a date or time, whose parts are in the order that the user is used to. */
async function fillParts(
  hands: Hands,
  target: Locator | Handle,
  text: string,
  field: PartsField,
  options?: TypingOptions,
): Promise<void> {
  const [look] = await hands.bringIntoView([target], true);
  const {
    center: [x, y],
    size: [width, height],
  } = look.place!;
  if (field.type === "color") {
    await hands.move(target); // A click would open a window of the system.
  } else if (field.type === "range") {
    const share = (Number(text) - field.min) / (field.max - field.min || 1);
    const thumb = Math.min(height, width / 2);
    const across = (clamp(share, 0, 1) - 0.5) * (width - thumb);
    await hands.click([x + across, y], [4, height / 2]); // Pixels are not that exact.
  } else {
    // The first part is on the left. On the right is what opens a calendar.
    await hands.click([x - width / 4, y], [width / 2, height]);
    const keys = keysFor(text, field);
    if (keys) {
      for (let i = 1; i < PARTS; i++) await hands.press("ArrowLeft");
      await hands.type(keys, { wpm: options?.wpm });
    }
  }
  await setValue(target, text);
}

/** Give a field its exact value, and notice if it does not take it. */
async function setValue(target: Locator | Handle, text: string): Promise<void> {
  if ((await target.inputValue()) === text) return;
  await target.fill(text);
  const now = await target.inputValue();
  const same =
    now.toLowerCase() === text.toLowerCase() || // Colors are made lowercase.
    (now !== "" && text !== "" && Number(now) === Number(text));
  if (!same) {
    throw new ActionError(
      `${describe(target)} does not take ${inspect(text)}. It has ${inspect(now)} now.`,
    );
  }
}

/** What to type for a date such as 1991-03-09 or a time such as 18:30. */
export function keysFor(
  text: string,
  { type, order }: Pick<PartsField, "type" | "order">,
): string {
  const parts: Record<string, string> = {};
  if (text && type === "date") {
    [parts.year, parts.month, parts.day] = text.split("-");
  } else if (text && type === "time") {
    [parts.hour, parts.minute] = text.split(":");
    if (order.includes("dayPeriod")) {
      const hour = Number(parts.hour);
      parts.hour = String(hour % 12 || 12).padStart(2, "0");
      parts.dayPeriod = hour >= 12 ? "p" : "a";
    }
  }
  return order.map((part) => parts[part] ?? "").join("");
}
