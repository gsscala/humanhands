import { inspect } from "node:util";

/** The page does not allow what was asked for. The message says what is in the way. */
export class ActionError extends Error {
  override readonly name = "ActionError";
}

/** What to call something in a message, such as `locator('#name')`. */
export function describe(value: unknown): string {
  const text = typeof value === "object" && value !== null ? String(value) : "";
  return text && !text.startsWith("[object ") ? text : inspect(value);
}

/** Do something that may fail, such as because a frame went away meanwhile. */
export async function attempt<T>(act: () => Promise<T>): Promise<T | undefined> {
  try {
    return await act();
  } catch {
    return undefined;
  }
}
