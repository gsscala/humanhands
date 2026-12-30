/**
 * What humanhands uses of Playwright, described by its shape.
 *
 * So it works with whichever version and package you have, such as playwright-core or
 * @playwright/test, and needs none of its own.
 */

import { type Box, type Button, type Device, NOTCH, type Point } from "./actions.ts";
import type { Random } from "./random.ts";

/** A Playwright `Locator` that matches one element, or an `ElementHandle`. */
export interface PlaywrightElement {
  evaluate(script: any, argument?: any): Promise<any>;
  evaluateHandle(script: any, argument?: any): Promise<any>;
  boundingBox(): Promise<Box | null>;
  inputValue(): Promise<string>;
}

/** A Playwright `Page`. */
export interface PlaywrightPage {
  readonly mouse: {
    move(x: number, y: number): Promise<void>;
    down(options?: { button?: Button; clickCount?: number }): Promise<void>;
    up(options?: { button?: Button; clickCount?: number }): Promise<void>;
    wheel(right: number, down: number): Promise<void>;
  };
  readonly keyboard: {
    down(key: string): Promise<void>;
    up(key: string): Promise<void>;
    insertText(text: string): Promise<void>;
  };
  viewportSize(): { width: number; height: number } | null;
  evaluate(script: any, argument?: any): Promise<any>;
  addInitScript(script: any): Promise<unknown>;
  mainFrame(): PlaywrightFrame;
  frames(): PlaywrightFrame[];
  on(event: "filechooser", listener: (chooser: any) => any): unknown;
  off(event: "filechooser", listener: (chooser: any) => any): unknown;
}

export interface PlaywrightFrame {
  url(): string;
  evaluate(script: any, argument?: any): Promise<any>;
  evaluateHandle(script: any, argument?: any): Promise<any>;
}

/** What elements are searched in: a frame or another element. */
export interface Place {
  locator(selector: string): Locator;
  getByRole(role: "option", options?: { name?: string; exact?: boolean }): Locator;
  getByText(text: string, options?: { exact?: boolean }): Locator;
}

export interface Locator extends PlaywrightElement, Place {
  count(): Promise<number>;
  first(): Locator;
  nth(index: number): Locator;
  elementHandle(): Promise<Handle>;
  evaluateAll(script: any): Promise<any>;
  fill(text: string): Promise<void>;
}

export interface Frame extends PlaywrightFrame, Place {
  parentFrame(): Frame | null;
  frameElement(): Promise<Handle>;
}

export interface Handle extends PlaywrightElement {
  ownerFrame(): Promise<Frame | null>;
  contentFrame(): Promise<Frame | null>;
  selectOption(option: { index: number }): Promise<unknown>;
  fill(text: string): Promise<void>;
}

export interface FileChooser {
  setFiles(files: string[]): Promise<void>;
}

export const isElement = (target: unknown): target is PlaywrightElement =>
  typeof (target as Partial<PlaywrightElement> | null)?.evaluate === "function";

export const isLocator = (element: unknown): element is Locator =>
  typeof (element as Partial<Locator> | null)?.elementHandle === "function";

/**
 * The mouse and keyboard of a page.
 *
 * Playwright does not know where the pointer is, so it starts at a random place and should
 * not be moved by other means.
 */
export class PlaywrightDevice implements Device<PlaywrightElement> {
  readonly page: PlaywrightPage;
  /** Whether the browser knows of the pointer's place. */
  isThere = false;
  #position: Point;

  constructor(page: PlaywrightPage, rng: Random) {
    this.page = page;
    const { width, height } = page.viewportSize() ?? { width: 1280, height: 720 };
    this.#position = [rng.uniform(0, width), rng.uniform(0, height)];
  }

  position(): Point {
    return this.#position;
  }

  viewport(): Point | Promise<Point> {
    const size = this.page.viewportSize();
    if (size) return [size.width, size.height];
    // Playwright did not choose the size, such as in a browser that was already open.
    return this.page.evaluate("[innerWidth, innerHeight]");
  }

  locate(element: PlaywrightElement): Promise<Box | null> {
    return element.boundingBox();
  }

  move(x: number, y: number): Promise<void> {
    this.#position = [x, y];
    this.isThere = true;
    return this.page.mouse.move(x, y);
  }

  buttonDown(button: Button, clickCount: number): Promise<void> {
    return this.page.mouse.down({ button, clickCount });
  }

  buttonUp(button: Button, clickCount: number): Promise<void> {
    return this.page.mouse.up({ button, clickCount });
  }

  scroll(right: number, down: number): Promise<void> {
    return this.page.mouse.wheel(NOTCH * right, NOTCH * down);
  }

  keyDown(key: string): Promise<void> {
    return this.page.keyboard.down(key);
  }

  keyUp(key: string): Promise<void> {
    return this.page.keyboard.up(key);
  }

  insert(text: string): Promise<void> {
    return this.page.keyboard.insertText(text);
  }
}
