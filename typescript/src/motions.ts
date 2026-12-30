/** What hands do without looking for anything: move, turn the wheel, and press keys. */

import type { Plan, Point, Size } from "./actions.ts";
import { isPoint } from "./actions.ts";
import { ActionError, attempt } from "./errors.ts";
import type { Performer } from "./performing.ts";
import type { Person } from "./person.ts";
import { Planner, type TypingOptions } from "./planning.ts";
import type { Frame, Handle } from "./playwright.ts";
import type { Random } from "./random.ts";
import { scripts } from "./scripts.ts";

const CAREFUL = 12; // Of how many movements the straightest is used within menus.
const BESIDE_SIZE: Size = [12, 12]; // How exactly to go beside something.

export class Motions {
  readonly performer: Performer;
  readonly planner: Planner;
  readonly rng: Random;

  constructor(performer: Performer, person: Person, rng: Random) {
    this.performer = performer;
    this.planner = new Planner(person, rng);
    this.rng = rng;
  }

  get position(): Point {
    return this.performer.device.position();
  }

  /** Move somewhere, `carefully` if leaving the straight way closes a menu. */
  async reach(target: Point, size: Size, carefully = false): Promise<void> {
    const start = this.position;
    const plans = Array.from({ length: carefully ? CAREFUL : 1 }, () =>
      this.planner.move(start, target, size),
    );
    const detours = plans.map((plan) => detour(start, plan));
    await this.performer.perform(plans[detours.indexOf(Math.min(...detours))]);
  }

  /** Move to a place that only matters for what the wheel does there. */
  async reachBeside(place: Point): Promise<void> {
    await this.reach(place, BESIDE_SIZE);
  }

  async scroll(notches: number, sideways = false): Promise<void> {
    await this.#leaveNumber(notches);
    await this.performer.perform(this.planner.scroll(notches, sideways));
  }

  async browse(notches: number): Promise<void> {
    await this.#leaveNumber(notches);
    await this.performer.perform(this.planner.browse(notches));
  }

  /** Move off a number field that the wheel would change instead of scrolling. */
  async #leaveNumber(notches: number): Promise<void> {
    let frame = this.performer.page?.mainFrame() as Frame | null | undefined;
    // Only where the focus is. Other frames may never load, and never reply.
    while (frame) {
      const current: Frame = frame;
      const run = async (script: unknown): Promise<Handle | null> =>
        (await current.evaluateHandle(script)).asElement();
      let place: Point | "nowhere" | null = null;
      let inside: Frame | null = null;
      // Frames can go away at any time.
      await attempt(async () => {
        const field = await run(scripts.numberField);
        const box = await field?.boundingBox();
        if (field && box) {
          const [x, y] = this.position;
          const pointer = [x - box.x, y - box.y, notches > 0];
          place = await field.evaluate(scripts.beside, pointer);
          if (isPoint(place)) place = [box.x + place[0], box.y + place[1]];
        }
        inside = (await (await run("document.activeElement"))?.contentFrame()) ?? null;
      });
      if ((place as unknown) === "nowhere") {
        throw new ActionError(
          "Scrolling here would change the number in the field that has the focus. " +
            "Click something else first.",
        );
      }
      if (place) await this.reachBeside(place);
      frame = inside;
    }
  }

  /** Type a text. Unless `sending`, it stays in the field. */
  async type(text: string, options?: TypingOptions, sending = true): Promise<void> {
    await this.performer.perform(this.planner.type(text, options, sending));
  }

  async press(shortcut: string): Promise<void> {
    await this.performer.perform(this.planner.press(shortcut));
  }

  /** Go to an option of an open list by typing, then with the arrow keys. */
  async findInList(typed: string, steps: number): Promise<void> {
    await this.performer.perform(this.planner.find(typed, steps), { brisk: true });
  }

  /** Take a moment, as people do before what comes next. */
  async pause([shortest, longest]: readonly [number, number]): Promise<void> {
    await this.performer.wait(this.rng.uniform(shortest, longest) / this.performer.speed);
  }
}

/** How far a movement gets from the straight line to its end. */
function detour(start: Point, plan: Plan): number {
  const points = plan.map((action) => action.arguments as [number, number]);
  const [x, y] = start;
  const [endX, endY] = points[points.length - 1];
  const length = Math.hypot(endX - x, endY - y) || 1;
  return Math.max(
    ...points.map(
      ([a, b]) => Math.abs((endX - x) * (b - y) - (endY - y) * (a - x)) / length,
    ),
  );
}
