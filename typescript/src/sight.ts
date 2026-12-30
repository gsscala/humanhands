/**
 * See where to aim for something, and what is in the way.
 *
 * Everything about an element is read at once, in its own document. If that is an iframe,
 * the documents around it are asked as well, and all positions are converted to the page's.
 */

import type { Point, Size } from "./actions.ts";
import type { Performer } from "./performing.ts";
import { type Handle, isElement, isLocator } from "./playwright.ts";
import { scripts } from "./scripts.ts";

/** Left, top, right, and bottom. */
export type Edges = readonly [number, number, number, number];

/** Pixels that something may move and still count as resting. */
export const STILL = 1;
const EDGE = 1; // Pixels. Browsers round positions, so the last one is uncertain.
// Pixels to the edge of what moves, as it may go on while we click.
const MARGIN = 6;
const NOWHERE: Edges = [0, 0, -1, -1];

/** Where to aim: the center and the size of something. */
export interface Spot {
  center: Point;
  size: readonly [width: number, height: number];
}

/**
 * What was seen of an element. Positions are those of the page.
 *
 * Its `state` is one of these:
 *
 * - `clear`: `place` can be hit
 * - `scroll`: it is `beyond` what a list, panel, or iframe shows at `place`
 * - `page`: it is outside of the window
 * - `covered` or `clipped`: it is hidden `by` something. If that has a `place`, the wheel
 *   may still scroll it, because some pages do that themselves
 * - `unseen`: it is not drawn at all
 */
export interface Look {
  state: "clear" | "scroll" | "page" | "covered" | "clipped" | "unseen";
  center: Point;
  place: Spot | null;
  beyond: Point;
  by: string;
  /** Most of the window is covered. */
  wide: boolean;
  /** `center` is that of the list it is in, which comes first. */
  inner: boolean;
  /** Where what covers it is. */
  cover: Edges | null;
  /** The pointer is on that, which can be what keeps it open. */
  hovered: boolean;
  /** Turning the wheel at `place` could uncover it. */
  aside: boolean;
  disabled: boolean;
  /** The mouse goes through it. */
  ignores: boolean;
  /** What has to be scrolled is in the page itself, not an iframe. */
  top: boolean;
  /** Whether the pointer is over it. */
  over: boolean;
  /** Where to go first to stay in a menu. */
  via: Point | null;
  /** The element that was looked at. */
  handle: Handle | null;
}

const look = (state: Look["state"], seen: Partial<Look> = {}): Look => ({
  state,
  center: [0, 0],
  place: null,
  beyond: [0, 0],
  by: "",
  wide: false,
  inner: false,
  cover: null,
  hovered: false,
  aside: false,
  disabled: false,
  ignores: false,
  top: false,
  over: false,
  via: null,
  handle: null,
  ...seen,
});

/** What scripts/look.js replies. */
interface Reply {
  state: "in" | "scroll" | "page" | "clipped" | "unseen";
  center?: Point;
  pending?: Need | null;
  place?: Edges | null;
  around?: Edges | null;
  over?: Edges | boolean;
  beyond?: Point;
  by?: string;
  aside?: Need;
  cover?: Edges;
  hovered?: boolean;
  wide?: boolean;
  disabled?: boolean;
  ignores?: boolean;
  via?: Point;
}

/** What has to be scrolled, and how far. */
interface Need {
  over: Edges;
  beyond: Point;
}

/** Where the inside of an iframe, or the page itself, is in the page. */
class View {
  readonly #origin: Point;
  readonly #scale: Point;

  constructor(origin: Point = [0, 0], scale: Point = [1, 1]) {
    this.#origin = origin;
    this.#scale = scale;
  }

  inner(frame: { origin: Point; scale: Point }): View {
    return new View(this.out(frame.origin), this.stretch(frame.scale));
  }

  out([x, y]: Point): Point {
    return [this.#origin[0] + x * this.#scale[0], this.#origin[1] + y * this.#scale[1]];
  }

  into([x, y]: Point): Point {
    return [
      (x - this.#origin[0]) / this.#scale[0],
      (y - this.#origin[1]) / this.#scale[1],
    ];
  }

  edgesOut([left, top, right, bottom]: Edges): Edges {
    return [...this.out([left, top]), ...this.out([right, bottom])];
  }

  edgesInto([left, top, right, bottom]: Edges): Edges {
    return [...this.into([left, top]), ...this.into([right, bottom])];
  }

  stretch([across, down]: Point): Point {
    return [across * this.#scale[0], down * this.#scale[1]];
  }
}

/** A document on the way to an element, and what can be seen of it. */
interface Level {
  view: View;
  limits: Edges;
}

interface Question {
  /** Whether it is in an iframe. */
  framed: boolean;
  point?: Point;
  pointer?: Point;
  anywhere?: boolean;
}

export class Sight {
  readonly #performer: Performer;

  constructor(performer: Performer) {
    this.#performer = performer;
  }

  async look(element: unknown, pointer?: Point): Promise<Look> {
    if (!isElement(element)) return this.#lookAtBox(element);
    // A locator can lead to another element each time.
    const handle = isLocator(element)
      ? await element.elementHandle()
      : (element as Handle);
    const frames = await framesAround(handle);
    const wayIn = await this.#goIn(frames, pointer);
    if (!wayIn) return look("unseen", { handle });
    const { levels, over } = wayIn;
    const inner = levels[levels.length - 1];
    const seen = await ask(handle, inner, { framed: frames.length > 0, pointer });
    const { state, found } = await comeOut(frames, levels, seen);
    if (state !== "in") return look(state, { ...found, handle });
    return look(seen.place ? "clear" : "covered", {
      ...found,
      ...described(seen, inner.view),
      over: over && seen.over === true,
      handle,
    });
  }

  /**
   * From the page to the element: what of each document can be seen.
   *
   * Also tells whether the pointer is over all iframes. Null if one is not drawn.
   */
  async #goIn(
    frames: readonly Handle[],
    pointer?: Point,
  ): Promise<{ levels: Level[]; over: boolean } | null> {
    let view = new View();
    let limits: Edges = [0, 0, ...(await this.#performer.viewport())!];
    let over = true;
    const levels: Level[] = [{ view, limits }];
    for (const [i, frame] of frames.entries()) {
      const question = { framed: i > 0, pointer, anywhere: true };
      const seen = await ask(frame, levels[i], question);
      if (seen.state === "unseen") return null;
      over &&= seen.over === true;
      limits = seen.place ? view.edgesOut(seen.place) : NOWHERE;
      view = view.inner(await frame.evaluate(scripts.frame));
      levels.push({ view, limits });
    }
    return { levels, over };
  }

  /** For devices that only tell where something is. */
  async #lookAtBox(element: unknown): Promise<Look> {
    const box = await this.#performer.device.locate(element);
    if (!box) return look("unseen");
    const { x: left, y } = box;
    const width = Math.max(1, box.width);
    const height = Math.max(1, box.height);
    const center: Point = [left + width / 2, y + height / 2];
    const view = await this.#performer.viewport();
    let [top, bottom] = [y, y + height];
    if (view) {
      if (center[1] < 0 || center[1] > view[1]) return look("page", { center });
      [top, bottom] = [Math.max(0, top), Math.min(view[1], bottom)];
    }
    const place = spotOf([left, top, left + width, bottom]);
    return look("clear", { center, place, over: true });
  }
}

/** The element itself, or the iframe of the page that it is in. */
export async function outermost(handle: Handle): Promise<Handle> {
  return (await framesAround(handle))[0] ?? handle;
}

/** And back: what has to be scrolled first. The state is "in" if nothing. */
async function comeOut(
  frames: readonly Handle[],
  levels: readonly Level[],
  seen: Reply,
): Promise<{ state: Look["state"] | "in"; found: Partial<Look> }> {
  let reply = seen;
  let { view } = levels[levels.length - 1];
  let need = scrollsFor(reply.pending, view);
  for (let i = frames.length - 1; i >= 0 && reply.state === "in"; i--) {
    const outer = levels[i];
    const point = outer.view.into(view.out(reply.center!));
    reply = await ask(frames[i], outer, { framed: i > 0, point });
    view = outer.view;
    need ??= scrollsFor(reply.pending, view);
  }
  const { state, center, by = "" } = reply;
  const found: Partial<Look> = { by };
  if (center) found.center = view.out(center);
  if (state === "page") return { state, found: { ...found, inner: need !== null } };
  if (state === "scroll" || state === "clipped") need = scrollsFor(reply, view);
  if (!need) return { state, found };
  Object.assign(found, need.look);
  if (state === "clipped") return { state, found };
  return { state: "scroll", found: { ...found, top: need.view === levels[0].view } };
}

/** What has to be scrolled, and in which document that is. */
function scrollsFor(
  need: Pick<Reply, "over" | "beyond"> | null | undefined,
  view: View,
): { look: Pick<Look, "place" | "beyond">; view: View } | null {
  if (!need?.over || !need.beyond) return null;
  const place = spotOf(view.edgesOut(need.over as Edges));
  return { look: { place, beyond: view.stretch(need.beyond) }, view };
}

/** What the document of an element tells of it, as nothing has to be scrolled. */
function described(seen: Reply, view: View): Partial<Look> {
  const edges = seen.place ?? seen.around;
  const aside = scrollsFor(seen.aside, view);
  return {
    by: seen.by ?? "",
    wide: seen.wide ?? false,
    disabled: seen.disabled ?? false,
    ignores: seen.ignores ?? false,
    place: edges ? spotOf(view.edgesOut(edges)) : null,
    cover: seen.cover ? view.edgesOut(seen.cover) : null,
    hovered: seen.hovered ?? false,
    via: seen.via ? view.out(seen.via) : null,
    ...(aside && { ...aside.look, aside: true }),
  };
}

function ask(
  handle: Handle,
  { view, limits }: Level,
  question: Question,
): Promise<Reply> {
  const { framed, point, pointer, anywhere = false } = question;
  return handle.evaluate(scripts.look, {
    limits: view.edgesInto(limits),
    point: point ?? null,
    pointer: pointer ? view.into(pointer) : null,
    framed,
    anywhere,
  });
}

/** The iframes around an element, outermost first. */
async function framesAround(handle: Handle): Promise<Handle[]> {
  const frames: Handle[] = [];
  let frame = await handle.ownerFrame();
  while (frame?.parentFrame()) {
    frames.unshift(await frame.frameElement());
    frame = frame.parentFrame();
  }
  return frames;
}

function spotOf([left, top, right, bottom]: Edges): Spot {
  return {
    center: [(left + right) / 2, (top + bottom) / 2],
    size: [Math.max(1, right - left), Math.max(1, bottom - top)],
  };
}

/** Leaves out the outermost pixels, which can belong to what is next to it. */
export function aim(look: Look): [Point, Size] {
  const { center, size } = look.place!;
  const [width, height] = size.map((side) => Math.max(side / 2, side - 2 * EDGE));
  return [center, [width, height]];
}

export function isWellInside({ place }: Look, point: Point): boolean {
  return (
    place !== null &&
    point.every((at, i) => {
      const side = place.size[i];
      return Math.abs(at - place.center[i]) <= side / 2 - Math.min(MARGIN, side / 4);
    })
  );
}
