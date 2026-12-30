/** Pointer movements, adapted from recordings. A port of the Python package humanpath. */

import type { Point, Size } from "../actions.ts";
import { movements } from "../embedded/movements.ts";
import { clamp } from "../numbers.ts";
import type { Random } from "../random.ts";
import { once, unpack } from "./unpack.ts";

const DIFFICULTY_WIDTH = 0.15;
const TEMPO_WIDTH = 0.4;
const DIRECTION_FOCUS = 4;

const DURATION_NOISE = 0.07;
const TIMING_NOISE = 0.02;
const CURVATURE_NOISE = 0.15;
const LANDING_NOISE = 0.2;
const MAX_LANDING_ERROR = 0.95;

const REPORT_RATE = 125; // Per second, as a standard USB mouse.
const [SHORTEST, LONGEST] = [0.01, 5]; // Seconds.

/** A position of the pointer, `time` seconds after the start. */
export interface Position {
  x: number;
  y: number;
  time: number;
}

interface Library {
  bins: number;
  fitts: [number, number];
  positionScale: number;
  difficulty: Float64Array;
  tempo: Float64Array;
  angle: Float64Array;
  alongError: Float64Array;
  lateralError: Float64Array;
  duration: Float64Array;
  steps: Int16Array;
}

const loadLibrary = once((): Library => {
  const { header, view } = unpack(movements);
  const values = new Int16Array(view.byteLength / 2);
  for (let i = 0; i < values.length; i++) values[i] = view.getInt16(2 * i, true);

  const { count, trait_scale: scale } = header;
  const trait = (row: number) =>
    Float64Array.from(
      values.subarray(row * count, (row + 1) * count),
      (value) => value / scale,
    );
  return {
    bins: header.bins,
    fitts: header.fitts,
    positionScale: header.position_scale,
    difficulty: trait(0),
    tempo: trait(1),
    angle: trait(2),
    alongError: trait(3),
    lateralError: trait(4),
    duration: trait(5),
    steps: values.subarray(6 * count),
  };
});

/** The first index for which a test passes that all later ones pass as well. */
function firstIndex(sorted: ArrayLike<number>, test: (value: number) => boolean): number {
  let low = 0;
  let high = sorted.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (test(sorted[middle])) high = middle;
    else low = middle + 1;
  }
  return low;
}

function positions(library: Library, first: number): number[] {
  const result = [0];
  let position = 0;
  for (let i = first; i < first + library.bins; i++) {
    position += library.steps[i];
    result.push(position / library.positionScale);
  }
  return result;
}

/** Pick a recorded movement, favoring similar conditions. */
function match(
  library: Library,
  difficulty: number,
  tempo: number,
  angle: number,
  rng: Random,
) {
  const reach = 3 * DIFFICULTY_WIDTH;
  const first = firstIndex(library.difficulty, (d) => d >= difficulty - reach);
  const last = firstIndex(library.difficulty, (d) => d > difficulty + reach);
  const logs: number[] = [];
  for (let i = first; i < last; i++) {
    const a = (library.difficulty[i] - difficulty) / DIFFICULTY_WIDTH;
    const b = (library.tempo[i] - tempo) / TEMPO_WIDTH;
    logs.push(
      DIRECTION_FOCUS * Math.cos(library.angle[i] - angle) - 0.5 * (a * a + b * b),
    );
  }
  const peak = logs.reduce((a, b) => Math.max(a, b), -Infinity);
  let total = 0;
  const sums = logs.map((value) => (total += Math.exp(value - peak)));
  const drawn = rng.random() * total;
  const picked = firstIndex(sums, (sum) => sum > drawn);
  const index = first + Math.min(picked, sums.length - 1);
  const offset = 2 * library.bins * index;
  return {
    alongError: library.alongError[index],
    lateralError: library.lateralError[index],
    duration: library.duration[index],
    along: positions(library, offset),
    lateral: positions(library, offset + library.bins),
  };
}

function interpolate(values: readonly number[], position: number): number {
  const index = Math.min(Math.trunc(position), values.length - 2);
  const fraction = position - index;
  return values[index] * (1 - fraction) + values[index + 1] * fraction;
}

/** Spend more of the time early or late in the movement. */
function shiftEffort(values: readonly number[], warp: number): number[] {
  const bins = values.length - 1;
  return values.map((_, step) => {
    const progress = step / bins;
    const at = bins * (progress + warp * Math.sin(Math.PI * progress));
    return interpolate(values, clamp(at, 0, bins));
  });
}

/**
 * Generate a movement from `start` to somewhere in a target.
 *
 * `size` is the target's diameter, or its width and height. `tempo` is how slow the person
 * is, in standard deviations between people.
 */
export function generateMovement(
  start: Point,
  target: Point,
  size: Size,
  tempo: number,
  rng: Random,
): Position[] {
  const [width, height] = typeof size === "number" ? [size, size] : size;
  const tx = target[0] - start[0];
  const ty = target[1] - start[1];
  const far = Math.hypot(tx, ty);
  if (far < 1e-9) return render(start, start, SHORTEST, [0, 0], [0, 0]);
  const ux = tx / far;
  const uy = ty / far;

  const library = loadLibrary();
  const widthAlong = 1 / Math.hypot(ux / width, uy / height);
  const difficulty = Math.log2(1 + far / widthAlong);
  const hardest = library.difficulty[library.difficulty.length - 1];
  const known = clamp(difficulty, library.difficulty[0], hardest);
  const recording = match(library, known, tempo, Math.atan2(ty, tx), rng);
  const noise = (scale: number) => clamp(rng.gauss(), -2.5, 2.5) * scale;

  let along = recording.alongError + noise(LANDING_NOISE);
  let lateral = recording.lateralError + noise(LANDING_NOISE);
  const miss = Math.hypot(along, lateral);
  if (miss > MAX_LANDING_ERROR) {
    along *= MAX_LANDING_ERROR / miss;
    lateral *= MAX_LANDING_ERROR / miss;
  }
  const ex = tx + ((along * ux - lateral * uy) * width) / 2;
  const ey = ty + ((along * uy + lateral * ux) * height) / 2;

  const typicalDuration = (d: number) => library.fitts[0] + library.fitts[1] * d;
  let duration = recording.duration * Math.exp(noise(DURATION_NOISE));
  duration *= typicalDuration(difficulty) / typicalDuration(known);

  const precision = Math.min(1, (2 ** known - 1) / Math.max(1e-9, 2 ** difficulty - 1));
  const curvature = Math.exp(noise(CURVATURE_NOISE));
  let xs: number[] = [];
  let ys: number[] = [];
  recording.along.forEach((position, i) => {
    const remaining = position - 1;
    const aside = recording.lateral[i] * curvature;
    const shrink =
      precision + (1 - precision) * Math.min(1, Math.hypot(remaining, aside));
    const a = 1 + remaining * shrink;
    const b = aside * shrink;
    xs.push(a * ex - b * ey);
    ys.push(a * ey + b * ex);
  });

  const warp = clamp(noise(TIMING_NOISE), -0.3, 0.3);
  xs = shiftEffort(xs, warp);
  ys = shiftEffort(ys, warp);
  xs[xs.length - 1] = ex;
  ys[ys.length - 1] = ey;
  const end: Point = [start[0] + ex, start[1] + ey];
  return render(start, end, clamp(duration, SHORTEST, LONGEST), xs, ys);
}

/** Where the pointer is at every report of the mouse, and at the very end. */
function render(
  start: Point,
  end: Point,
  duration: number,
  xs: readonly number[],
  ys: readonly number[],
): Position[] {
  const last = xs.length - 1;
  const path = Array.from({ length: Math.ceil(duration * REPORT_RATE) }, (_, i) => {
    const time = i / REPORT_RATE;
    const position = last * Math.min(1, time / duration);
    return {
      x: start[0] + interpolate(xs, position),
      y: start[1] + interpolate(ys, position),
      time,
    };
  });
  path.push({ x: end[0], y: end[1], time: duration });
  return path;
}
