/** What hands do to a device that only takes notes, on a clock that skips all waiting. */

import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { route } from "../dist/dropdowns.js";
import { keysFor } from "../dist/fields.js";
import { type Box, type Device, Human, Person, type Point } from "../dist/index.js";
import { parseShortcut } from "../dist/keys.js";
import { clock } from "../dist/performing.js";
import { Random } from "../dist/random.js";

let now = 0;
beforeEach(() => {
  now = 0;
});
clock.now = () => now;
clock.sleep = async (seconds) => {
  now += seconds;
};

type Entry = { time: number; name: string; given: any[] };

class Recorder implements Device<Box> {
  log: Entry[] = [];
  failAt = -1;
  takes = 0; // Seconds for each action.
  onAction: (name: string, given: any[]) => void = () => {};
  protected at: Point = [10, 10];

  position = () => this.at;
  viewport(): Point | null {
    return null;
  }
  locate(element: Box): Box | null {
    return element;
  }
  // Some answer at once and some later, as both are allowed.
  move = (x: number, y: number) => {
    this.at = [x, y];
    this.note("move", x, y);
  };
  buttonDown = async (...given: unknown[]) => this.note("buttonDown", ...given);
  buttonUp = async (...given: unknown[]) => this.note("buttonUp", ...given);
  scroll = (...given: unknown[]) => this.note("scroll", ...given);
  keyDown = async (...given: unknown[]) => this.note("keyDown", ...given);
  keyUp = async (...given: unknown[]) => this.note("keyUp", ...given);
  insert = async (...given: unknown[]) => this.note("insert", ...given);

  protected note(name: string, ...given: unknown[]): void {
    if (this.log.length === this.failAt) {
      this.failAt = -1;
      throw new Error("interrupted");
    }
    this.log.push({ time: now, name, given });
    now += this.takes;
    this.onAction(name, given);
  }

  named = (name: string) => this.log.filter((entry) => entry.name === name);

  stillDown(): string[] {
    const down = new Set<string>();
    for (const { name, given } of this.log) {
      if (name.endsWith("Down")) down.add(String(given));
      if (name.endsWith("Up")) down.delete(String(given));
    }
    return [...down];
  }
}

test("clicks inside the target", async () => {
  for (let seed = 0; seed < 30; seed++) {
    const device = new Recorder();
    await new Human(device, { seed }).click([800, 400], { size: [60, 30] });
    const [x, y] = device.position();
    assert.ok(Math.abs(x - 800) <= 30 && Math.abs(y - 400) <= 15);
    assert.deepEqual(
      device.log.slice(-2).map(({ name }) => name),
      ["buttonDown", "buttonUp"],
    );
  }
});

test("click timing is a person's own", async () => {
  const device = new Recorder();
  const me = new Human(device, { seed: 1 });
  for (let i = 0; i < 30; i++) await me.click();
  const holds = me.person.clicks.map(({ hold }) => hold);
  for (let i = 0; i < device.log.length; i += 2) {
    const hold = device.log[i + 1].time - device.log[i].time;
    assert.ok(holds.some((own) => Math.abs(own - hold) < 1e-6));
  }
});

test("double clicks are quick, even in slow motion", async () => {
  const device = new Recorder();
  const me = new Human(device, { seed: 1, speed: 0.1 });
  await me.click(undefined, { count: 2, button: "right" });
  assert.deepEqual(
    device.log.map(({ given }) => given),
    [
      ["right", 1],
      ["right", 1],
      ["right", 2],
      ["right", 2],
    ],
  );
  assert.ok(device.log[2].time - device.log[0].time < 0.4);
});

test("scrolls as far as asked", async () => {
  const total = (device: Recorder, axis: 0 | 1) =>
    device.named("scroll").reduce((sum, { given }) => sum + given[axis], 0);
  for (const notches of [1, 7, 40, 90, -12, 0]) {
    for (const act of ["scroll", "browse"] as const) {
      const device = new Recorder();
      await new Human(device, { seed: 3 })[act](notches);
      assert.equal(total(device, 1), notches);
    }
  }
  const device = new Recorder();
  await new Human(device).scroll(-3, { sideways: true });
  assert.deepEqual([total(device, 0), total(device, 1)], [-3, 0]);
});

test("types what it was given", async () => {
  for (const text of ["Olá, 世界 👩‍👩‍👧!", "Hello THERE", "", "a\tb\nc"]) {
    const device = new Recorder();
    await new Human(device, { seed: 5 }).type(text, { typos: 5, wpm: 90 });
    const typed: string[] = [];
    for (const { name, given } of device.log) {
      const key = { Enter: "\n", Tab: "\t" }[given[0] as string] ?? given[0];
      if (key === "Backspace") name === "keyDown" && typed.pop();
      else if (name === "insert" || (name === "keyDown" && key.length === 1)) {
        typed.push(key);
      }
    }
    assert.equal(typed.join(""), text);
  }
});

test("shortcuts are pressed in order and released in reverse", async () => {
  const device = new Recorder();
  await new Human(device).press("ctrl+shift+t");
  assert.deepEqual(
    device.log.map(({ name, given }) => `${name} ${given}`),
    [
      "keyDown Control",
      "keyDown Shift",
      "keyDown t",
      "keyUp t",
      "keyUp Shift",
      "keyUp Control",
    ],
  );
  for (const [shortcut, keys] of Object.entries({
    "+": ["+"],
    "Ctrl++": ["Control", "+"],
    "Ctrl + A": ["Control", "A"],
    "cmd+ArrowLeft": ["Meta", "ArrowLeft"],
    f5: ["F5"],
    space: [" "],
    " ": [" "],
    ControlOrMeta: [process.platform === "darwin" ? "Meta" : "Control"],
  })) {
    assert.deepEqual(parseShortcut(shortcut), keys);
  }
  for (const bad of ["", "ctrl+", "hyper+x", "ctrl+control", "+a", "constructor"]) {
    assert.throws(() => parseShortcut(bad), RangeError, bad);
  }
});

const HOLDING: ((me: Human<Box>) => Promise<void>)[] = [
  (me) => me.press("ctrl+shift+t"),
  (me) => me.type("Several Words HERE"),
  (me) => me.drag([100, 100], [500, 300], { size: 20 }),
];

test("nothing stays down after a failure", async () => {
  for (const act of HOLDING) {
    for (let failAt = 0; failAt < 60; failAt++) {
      const device = new Recorder();
      device.failAt = failAt;
      await act(new Human(device, { seed: failAt })).catch((error) =>
        assert.match(String(error), /interrupted/),
      );
      assert.deepEqual(device.stillDown(), []);
    }
  }
});

test("a signal stops everything, releases what is down, and gives its reason", async () => {
  for (const act of HOLDING) {
    const device = new Recorder();
    const controller = new AbortController();
    device.onAction = (name) => {
      if (name.endsWith("Down")) controller.abort(new Error("enough"));
    };
    const me = new Human(device, { signal: controller.signal });
    await assert.rejects(act(me), /enough/);
    assert.equal(device.log.filter(({ name }) => name.endsWith("Down")).length, 1);
    assert.deepEqual(device.stillDown(), []);
    await assert.rejects(me.press("a"), /enough/);
  }
});

test("late movements catch up", async () => {
  const [punctual, late] = [new Recorder(), new Recorder()];
  late.takes = 0.03;
  for (const device of [punctual, late]) {
    now = 0;
    await new Human(device, { seed: 1 }).move([900, 500], { size: 40 });
  }
  assert.ok(late.log.length < punctual.log.length / 2);
  assert.deepEqual(late.position(), punctual.position());
  assert.ok(late.log.at(-1)!.time < punctual.log.at(-1)!.time + 0.1);
});

test("a forgotten await is reported, and the first action goes on", async () => {
  const device = new Recorder();
  const me = new Human(device);
  const first = me.type("Hello");
  await assert.rejects(me.click(), /await missing/);
  await first;
  assert.equal(device.named("buttonDown").length, 0);
  await me.click();
  assert.equal(device.named("buttonDown").length, 1);
});

test("speed shortens everything alike", async () => {
  const times: number[][] = [];
  for (const speed of [1, 4]) {
    now = 0;
    const device = new Recorder();
    const me = new Human(device, { seed: 1, speed });
    await me.click([800, 400], { size: 40 });
    await me.type("Dear Sir or Madam");
    times.push(device.log.map(({ time }) => time));
  }
  assert.ok(times[1].every((time, i) => Math.abs(4 * time - times[0][i]) < 1e-9));
  for (const speed of [0, -1, Number.NaN, Infinity]) {
    assert.throws(() => new Human(new Recorder(), { speed }), /positive/);
  }
});

test("a seed gives the same person and movements", async () => {
  const logs = [];
  for (let i = 0; i < 2; i++) {
    now = 0;
    const device = new Recorder();
    await new Human(device, { seed: 5 }).click([400, 300], { size: 20 });
    logs.push(device.log);
  }
  assert.deepEqual(logs[0], logs[1]);
  assert.deepEqual(Person.sample({ seed: 4 }), Person.sample({ seed: 4 }));
  assert.notEqual(
    Person.sample({ seed: 4 }).mouseTempo,
    Person.sample({ seed: 5 }).mouseTempo,
  );
  assert.notEqual(Person.sample().mouseTempo, Person.sample().mouseTempo);
  const speeds = Array.from(
    { length: 21 },
    (_, seed) => Person.sample({ wpm: 80, seed }).typist.wpm,
  ).sort((a, b) => a - b);
  assert.ok(Math.abs(speeds[10] - 80) < 8);
  const anna = Person.sample();
  assert.equal(new Human(new Recorder(), { person: anna }).person, anna);
});

/** A window 600 pixels high, with elements further down or up. */
class Window extends Recorder {
  stuck = false;
  override viewport(): Point {
    return [800, 600];
  }
  override locate(element: Box): Box {
    const turned = this.named("scroll").reduce((sum, { given }) => sum + given[1], 0);
    return { ...element, y: element.y - (this.stuck ? 0 : 100 * turned) };
  }
}

test("scrolls to what is out of sight on other devices", async () => {
  for (const y of [5000, -3000]) {
    const device = new Window();
    const button = { x: 100, y, width: 80, height: 30 };
    await new Human(device, { seed: 1 }).click(button);
    const top = device.locate(button).y;
    assert.ok(top >= 0 && top <= 600);
    assert.ok(device.position()[1] >= top && device.position()[1] <= top + 30);
  }
  const device = new Window();
  device.stuck = true;
  await assert.rejects(
    new Human(device).click({ x: 0, y: 5000, width: 9, height: 9 }),
    /ActionError: .*scrolled into view/,
  );
});

test("drags between elements that are far apart in the window", async () => {
  for (const [from, to] of [
    [300, 780],
    [5490, 5000],
    [-900, -500],
  ]) {
    const device = new Window();
    const [source, target] = [from, to].map((y) => ({ x: 90, y, width: 20, height: 20 }));
    await new Human(device, { seed: 2 }).drag(source, target);
    const down = device.log.findIndex(({ name }) => name === "buttonDown");
    assert.ok(device.log.slice(down).every(({ name }) => name !== "scroll"));
    assert.ok(Math.abs(device.position()[1] - device.locate(target).y - 10) <= 10);
  }
});

test("mistakes in a script are type errors, and do nothing", async () => {
  const device = new Recorder();
  const me = new Human(device);
  const box = { x: 0, y: 0, width: 9, height: 9 };
  const expect = (act: Promise<void>, message: RegExp) => assert.rejects(act, message);
  await expect(me.click([5, 5]), /TypeError: A point needs a size/);
  await expect(me.click(box, { size: 5 }), /TypeError: .*measured/);
  await expect(me.click(null as any), /TypeError: There is no target/);
  await expect(me.move(undefined as any), /TypeError: There is no target/);
  await expect(me.move([Number.NaN, 5], { size: 5 }), /TypeError: A point/);
  await expect(me.move([5, 5], { size: 0 }), /RangeError: A size/);
  await expect(me.click(undefined, { count: 0 }), /RangeError/);
  await expect(me.scroll(1.5), /TypeError: .*whole notches/);
  await expect(me.type("a", { typos: -1 }), /RangeError/);
  await expect(me.type("a", { wpm: 0 }), /RangeError/);
  await expect(me.select(box, "x"), /TypeError: .*Playwright page/);
  await expect(me.upload(box, "x"), /TypeError: .*Playwright page/);
  assert.equal(device.log.length, 0);
  assert.throws(() => new Human(device, { showCursor: true }), /Playwright page/);
  assert.throws(() => new Human(device, { seed: 1.5 }), RangeError);
  assert.throws(() => new Random(-1), RangeError);
});

test("fill replaces what a device cannot look at", async () => {
  for (const [text, keys] of [
    ["new", "a n e w"],
    ["", "a Backspace"],
  ]) {
    const device = new Recorder();
    await new Human(device).fill([300, 200], text, { size: 30 });
    const pressed = device.named("keyDown").map(({ given }) => given[0]);
    assert.equal(pressed.slice(1).join(" "), keys);
  }
});

test("finds a short way to an option", () => {
  const countries = ["Aachen", "Belgium", "Brazil", "Namibia", "Nauru"].concat(
    ["New Caledonia", "New Zealand", "Nicaragua", "Niger", "Nigeria", "Norway"],
    ["Zoë", "Zürich"],
  );
  const all = countries.map(() => true);
  for (const [current, target, typed, steps] of [
    [0, 1, "", 1],
    [3, 0, "a", 0],
    [0, 6, "ne", 1],
    [12, 11, "", -1],
    [0, 12, "z", 1],
  ] as const) {
    assert.deepEqual(route(countries, all, current, target), [typed, steps]);
  }
  assert.deepEqual(route(["a", "b", "c", "d"], [false, true, false, true], 0, 3), [
    "d",
    0,
  ]);
  assert.deepEqual(route(["x1", "x2", "x3"], [false, false, true], 0, 2), ["", 1]);
});

test("dates are typed in the order of the language", () => {
  const order = ["day", "literal", "month", "literal", "year"];
  assert.equal(keysFor("1991-03-09", { type: "date", order }), "09031991");
  const time = { type: "time", order: ["hour", "literal", "minute", "dayPeriod"] };
  assert.equal(keysFor("18:05", time), "0605p");
  assert.equal(keysFor("00:30", time), "1230a");
  assert.equal(keysFor("12:00", time), "1200p");
});
