"""Draw the pointer in a page, because a browser under automation does not show one."""

from __future__ import annotations

from contextlib import suppress
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .performing import Performer

# Every frame draws the pointer while it is over that frame, since frames get their own
# mouse events. Being a popover keeps it above dialogs. After a page change it waits where
# it last was.
_SCRIPT = r"""(() => {
  const mark = Symbol.for("humanhands.cursor");
  if (window[mark]) return;
  window[mark] = true;
  const SVG = "http://www.w3.org/2000/svg";
  const STORED = "humanhands.cursor";
  const add = (parent, name, attributes) => {
    const element = document.createElementNS(SVG, name);
    for (const key in attributes) element.setAttribute(key, attributes[key]);
    return parent.appendChild(element);
  };
  let cursor, ring;
  const build = () => {
    cursor = document.createElement("humanhands-cursor");
    cursor.setAttribute("aria-hidden", "true");
    cursor.setAttribute("popover", "manual");
    cursor.style.cssText = "all: initial; position: fixed; left: 0; top: 0; " +
      "width: 0; height: 0; z-index: 2147483647; pointer-events: none";
    const picture = add(cursor, "svg", {width: 60, height: 60, viewBox: "-30 -30 60 60"});
    picture.style.cssText =
      "position: absolute; left: -30px; top: -30px; pointer-events: none";
    ring = add(picture, "circle", {r: 15, fill: "#3b82f6", "fill-opacity": 0.45});
    ring.style.display = "none";
    add(picture, "path", {
      d: "M0 0V17.5L4.3 13.7 7 20 10 18.7 7.3 12.5H13Z",
      fill: "#000", stroke: "#fff", "stroke-width": 1.5, "stroke-linejoin": "round",
    });
  };
  const raise = () => {  // Above whatever opened since.
    if (!cursor?.isConnected || !cursor.showPopover) return;
    if (cursor.matches(":popover-open")) cursor.hidePopover();
    cursor.showPopover();
  };
  const show = (x, y) => {
    if (!cursor) build();
    if (!cursor.isConnected) {
      if (!document.documentElement) return;
      document.documentElement.append(cursor);
      raise();
    }
    cursor.style.transform = `translate(${x}px, ${y}px)`;
    cursor.style.visibility = "visible";
  };
  const hide = () => { if (cursor) cursor.style.visibility = "hidden"; };
  const press = (down) => { if (ring) ring.style.display = down ? "" : "none"; };
  const on = (type, act) =>
    addEventListener(type, act, {capture: true, passive: true});

  const overFrame = (event) => /^I?FRAME$/.test(event.target.tagName);

  for (const type of ["mousemove", "dragover"])
    on(type, (event) => {  // The edge of a frame still belongs to this page.
      if (overFrame(event)) hide(); else show(event.clientX, event.clientY);
    });
  on("mouseover", (event) => { if (overFrame(event)) hide(); else raise(); });
  on("mousedown", (event) => { show(event.clientX, event.clientY); press(true); });
  on("mouseup", () => { press(false); raise(); });
  for (const type of ["drop", "dragend"]) on(type, () => press(false));

  if (window !== top) {
    document.addEventListener("mouseleave", hide);
    return;
  }
  let last;
  for (const type of ["mousemove", "dragover"])
    on(type, (event) => { last = [event.clientX, event.clientY]; });
  on("pagehide", () => {
    try { if (last) sessionStorage.setItem(STORED, JSON.stringify(last)); } catch {}
  });
  const restore = () => {
    try {
      const stored = JSON.parse(sessionStorage.getItem(STORED));
      sessionStorage.removeItem(STORED);
      if (stored && !last) show(...(last = stored));
    } catch {}
  };
  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", restore);
  else restore();
})()"""


async def show(performer: Performer, page: Any) -> None:
    """Draw the pointer from now on, in this page and those it goes to."""
    await performer.call(page.add_init_script, _SCRIPT)
    await performer.call(page.evaluate, _SCRIPT)
    for frame in page.frames:
        # Those without an address are not loaded yet, and would not reply until then.
        if frame is not page.main_frame and frame.url:
            with suppress(Exception):  # It may be gone by now, as advertisements are.
                await performer.call(frame.evaluate, _SCRIPT)
