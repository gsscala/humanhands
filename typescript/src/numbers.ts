export const clamp = (value: number, low: number, high: number): number =>
  Math.max(low, Math.min(high, value));

export const sum = (values: readonly number[]): number =>
  values.reduce((total, value) => total + value, 0);

export const distance = (
  [x, y]: readonly [number, number],
  [toX, toY]: readonly [number, number],
): number => Math.hypot(toX - x, toY - y);

/** Halves go to the even number, as in Python. */
export function round(value: number): number {
  const rounded = Math.round(value);
  return Math.abs(value % 1) === 0.5 && rounded % 2 ? rounded - 1 : rounded;
}
