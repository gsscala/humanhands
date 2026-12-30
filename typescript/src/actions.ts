/** What hands do to a device, as data, so that planning needs neither device nor clock. */

/** Pixels that a page scrolls per notch of the wheel. */
export const NOTCH = 100;

export type Point = readonly [x: number, y: number];
/** A diameter, or a width and a height. */
export type Size = number | readonly [width: number, height: number];
export type Button = "left" | "right" | "middle";

export const isPoint = (target: unknown): target is Point => Array.isArray(target);

/** Where something is. Its position is that of the upper left corner. */
export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

/**
 * A mouse and a keyboard, such as those of a remote desktop.
 *
 * The methods can return promises, except `position`. `Element` is what the device calls
 * the things that people aim at.
 */
export interface Device<Element = unknown> {
  position(): Point;
  /** Width and height of what is visible, or null if nothing is ever out of sight. */
  viewport(): Point | null | Promise<Point | null>;
  /** Where an element is, or null if it is not visible. */
  locate(element: Element): Box | null | Promise<Box | null>;
  move(x: number, y: number): unknown;
  /** `count` is 2 for the second press of a double click. */
  buttonDown(button: Button, count: number): unknown;
  buttonUp(button: Button, count: number): unknown;
  /** Turn the wheel by whole notches. */
  scroll(right: number, down: number): unknown;
  /** Press a key. It has the name that Playwright uses, such as "a" or "ArrowLeft". */
  keyDown(key: string): unknown;
  keyUp(key: string): unknown;
  /** Write a text for which there is no key. */
  insert(text: string): unknown;
}

/** What to do, `time` seconds after the start. */
export type Action = { time: number } & (
  | { name: "move" | "scroll"; arguments: [number, number] }
  | { name: "buttonDown" | "buttonUp"; arguments: [Button, number] }
  | { name: "keyDown" | "keyUp" | "insert"; arguments: [string] }
);

export type Plan = Action[];

export const shifted = (plan: Plan, seconds: number): Plan =>
  plan.map((action) => ({ ...action, time: action.time + seconds }));

export const durationOf = (plan: Plan): number => plan.at(-1)?.time ?? 0;

/** Do one thing after another. */
export const chain = (first: Plan, second: Plan, wait = 0): Plan => [
  ...first,
  ...shifted(second, durationOf(first) + wait),
];
