/** Human hands for scripts: moves, clicks, scrolls, and types like people. */

export type { Box, Button, Device, Point, Size } from "./actions.ts";
export { ActionError } from "./errors.ts";
export {
  type ClickOptions,
  type FillOptions,
  Human,
  type HumanOptions,
  type TargetOptions,
} from "./human.ts";
export { Person } from "./person.ts";
export type { TypingOptions } from "./planning.ts";
export type { PlaywrightElement, PlaywrightPage } from "./playwright.ts";
