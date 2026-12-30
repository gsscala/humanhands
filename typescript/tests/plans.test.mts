/** The same seed leads to the same person and plans as in Python. */

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import type { Plan, Point, Size } from "../dist/actions.js";
import { samplePerson } from "../dist/person.js";
import { Planner } from "../dist/planning.js";
import { Random } from "../dist/random.js";

type Recorded = [index: number, time: number, name: string, ...arguments: unknown[]];

interface Case {
  seed: number;
  wpm: number | null;
  text: string;
  options: { wpm?: number; typos?: number };
  notches: number;
  steps: number;
  size: Size;
  end: Point;
  person: { mouseTempo: number; wpm: number; clicks: number };
  plans: Record<string, { count: number; actions: Recorded[] }>;
  next: number;
}

const cases: Case[] = JSON.parse(
  await readFile(new URL("../tests/plans.json", import.meta.url), "utf8"),
);

const close = (actual: number, expected: number, what: string) =>
  assert.ok(Math.abs(actual - expected) < 1e-6, `${what}: ${actual}, not ${expected}`);

for (const [number, expected] of cases.entries()) {
  test(`seed ${expected.seed}`, () => {
    const { text, options, notches, steps, size, end } = expected;
    const rng = new Random(expected.seed);
    const person = samplePerson(rng, expected.wpm ?? undefined);
    close(person.mouseTempo, expected.person.mouseTempo, "tempo");
    close(person.typist.wpm, expected.person.wpm, "wpm");
    assert.equal(person.clicks.length, expected.person.clicks);

    const planner = new Planner(person, rng);
    // In this order, as they share their random numbers.
    const plans: Record<string, Plan> = {
      move: planner.move([100, 200], end, size),
      still: planner.move([100, 200], [100, 200], size),
      click: planner.click("right", 1 + (number % 3)),
      drag: planner.drag([3, 4], end, size),
      scroll: planner.scroll(notches),
      sideways: planner.scroll(-notches, true),
      browse: planner.browse(notches),
      type: planner.type(text, options),
      fill: planner.type(text, options, false),
      find: planner.find("new z", steps),
      press: planner.press("ctrl+shift+t"),
    };
    assert.deepEqual(Object.keys(plans), Object.keys(expected.plans));
    for (const [name, plan] of Object.entries(plans)) {
      const { count, actions } = expected.plans[name];
      assert.equal(plan.length, count, `${name}: number of actions`);
      for (const [i, time, action, ...given] of actions) {
        const what = `${name}, action ${i}`;
        close(plan[i].time, time, what);
        assert.equal(plan[i].name.toLowerCase(), action.replace("_", ""), what);
        plan[i].arguments.forEach((argument, j) => {
          if (typeof argument === "number") close(argument, given[j] as number, what);
          else assert.equal(argument, given[j], what);
        });
      }
    }
    assert.equal(rng.random(), expected.next, "random numbers used");
  });
}
