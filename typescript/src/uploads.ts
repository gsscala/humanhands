/** Choose files in the chooser that a page opens. */

import { statSync } from "node:fs";
import { homedir } from "node:os";
import { fileURLToPath } from "node:url";
import { inspect } from "node:util";
import { ActionError, describe } from "./errors.ts";
import type { Hands } from "./hands.ts";
import { POLL } from "./performing.ts";
import { type FileChooser, isElement, isLocator } from "./playwright.ts";
import { scripts } from "./scripts.ts";

const OPENS_WITHIN = 5; // Seconds from the click.
const FIND_FILE = [1, 2.5] as const;

/** Click what opens a file chooser, and choose files in it. */
export async function upload(
  hands: Hands,
  target: unknown,
  files: readonly (string | URL)[],
): Promise<void> {
  const page = hands.performer.pageFor("upload");
  if (!files.length) throw new TypeError("Which files? None were given.");
  const paths = files.map((file) =>
    typeof file === "string"
      ? file.replace(/^~(?=$|[/\\])/, homedir())
      : fileURLToPath(file),
  );
  for (const path of paths) {
    if (!statSync(path, { throwIfNoEntry: false })?.isFile()) {
      throw new ActionError(`There is no file ${inspect(path)}.`);
    }
  }
  const choosers: FileChooser[] = [];
  const note = (chooser: FileChooser) => choosers.push(chooser);
  page.on("filechooser", note); // While somebody listens, no window opens.
  try {
    try {
      await clickFileField(hands, target);
    } catch (error) {
      if (!(error instanceof ActionError)) throw error;
      if (!(await isHiddenFileField(hands, target))) throw error;
      throw new ActionError(
        `${describe(target)} is a file field that the page hides. Use the button or ` +
          "area that people click to choose a file.",
        { cause: error },
      );
    }
    for (let i = 0; !choosers.length && i < Math.round(OPENS_WITHIN / POLL); i++) {
      await hands.performer.wait(POLL);
    }
    if (!choosers.length) {
      throw new ActionError(`Clicking ${describe(target)} did not open a file chooser.`);
    }
    await hands.pause(FIND_FILE);
    await choosers[0].setFiles(paths);
  } finally {
    page.off("filechooser", note);
  }
}

/** Click what opens a file chooser, or the invisible field on top of it. */
async function clickFileField(hands: Hands, target: unknown): Promise<void> {
  const there = !isLocator(target) || (await target.count()) === 1;
  if (there && isElement(target)) {
    const over = (await target.evaluateHandle(scripts.fileFieldOver)).asElement();
    if (over) {
      try {
        await hands.click(over);
        return;
      } catch (error) {
        if (!(error instanceof ActionError)) throw error; // It can also be below.
      }
    }
  }
  await hands.click(target);
}

async function isHiddenFileField(hands: Hands, target: unknown): Promise<boolean> {
  if (!isElement(target) || (await hands.look(target)).state !== "unseen") return false;
  return target.evaluate(scripts.isFileField);
}
