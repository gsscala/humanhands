// Looks at an element from inside its document. All positions are relative to its window.
//   limits    what of the window can be seen
//   point     what to bring into sight, if not the element's own center
//   pointer   where the mouse is
//   framed    whether the document is that of an iframe
//   anywhere  whether any visible part will do, even if the center is out of sight
(e, {limits, point, pointer, framed, anywhere}) => {
  const doc = e.ownerDocument, win = doc.defaultView;
  if (!e.isConnected || !win) return {state: "unseen"};

  // The tree, with what is in web components as if it was in the page.
  // A form has its fields as properties, so one named "children" hides the real ones.
  const own = (type, name) => {
    const {get} = Object.getOwnPropertyDescriptor(win[type].prototype, name);
    return n => get.call(n);
  };
  const [parent, children] = [own("Node", "parentElement"), own("Element", "children")];
  const up = n => n.assignedSlot ?? parent(n) ?? n.getRootNode?.().host;
  const holds = (a, n) => { for (; n; n = up(n)) if (n === a) return true; return false; };
  const under = ([x, y]) => {
    let t = doc.elementFromPoint(x, y);
    while (t?.shadowRoot) {
      const inner = t.shadowRoot.elementFromPoint(x, y);
      if (!inner || inner === t) break;
      t = inner;
    }
    return t;
  };

  // Boxes are [left, top, right, bottom].
  const cut = (a, b) => [Math.max(a[0], b[0]), Math.max(a[1], b[1]),
    Math.min(a[2], b[2]), Math.min(a[3], b[3])];
  const room = b => Math.min(b[2] - b[0], b[3] - b[1]);
  const area = b => room(b) <= 0 ? 0 : (b[2] - b[0]) * (b[3] - b[1]);
  const middle = b => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
  const within = ([x, y], b) => b[0] <= x && x <= b[2] && b[1] <= y && y <= b[3];
  const edges = r => [r.left, r.top, r.right, r.bottom];
  const beyond = ([x, y], b) => [
    x < b[0] || x > b[2] ? x - (b[0] + b[2]) / 2 : 0,
    y < b[1] || y > b[3] ? y - (b[1] + b[3]) / 2 : 0];
  const view = [0, 0, win.innerWidth, win.innerHeight];

  // Links that wrap have several boxes. Others have none, but their children do.
  const boxes = n => {
    if (win.getComputedStyle(n).visibility !== "visible") return [];
    const own = [...n.getClientRects()].map(edges).filter(b => area(b) > 0);
    return own.length ? own : [...children(n)].flatMap(boxes);
  };
  const largest = list => list.reduce((a, b) => area(b) > area(a) ? b : a);

  const CONTROL = "a[href], button, input, select, textarea, summary, [role=button], " +
    "[role=link], [role=checkbox], [role=switch], [contenteditable='']," +
    "[contenteditable=true]";
  const labels = e.tagName === "INPUT" ? [...e.labels ?? []] : [];
  const describe = n => {
    const names = [n.id && `id="${n.id}"`,
      typeof n.className === "string" && n.className && `class="${n.className.trim()}"`];
    const text = (n.innerText ?? "").trim().replace(/\s+/g, " ");
    return ("<" + [n.localName, ...names.filter(Boolean)].join(" ")).slice(0, 80) + ">" +
      (text && ` (${text.slice(0, 50)}${text.length > 50 ? "..." : ""})`);
  };

  // What is folded away still has a size.
  const isFolded = () => {
    for (let n = e, p; (p = up(n)); n = p)
      if (p.localName === "details" && !p.open && n.localName !== "summary") return true;
    return false;
  };

  // What people see and use as the element, with the boxes of it. Null if there is nothing.
  const appearance = () => {
    // Checkboxes are often hidden, with a label in their place.
    let start = e, places = boxes(e);
    const map = e.tagName === "AREA" && e.closest("map");
    if (map) places = [...doc.images].filter(i => i.useMap === "#" + map.name).flatMap(boxes);
    // Fields for typing in a dropdown are often parked beyond the start of the page.
    const parked = ["INPUT", "TEXTAREA"].includes(e.tagName) && places.length &&
      win.getComputedStyle(doc.documentElement).direction === "ltr" &&
      (largest(places)[2] + win.scrollX <= 0 || largest(places)[3] + win.scrollY <= 0);
    const drawn = places.length && room(largest(places)) > 2 && !parked;
    if (!drawn && labels.some(l => boxes(l).length)) {
      start = labels.find(l => boxes(l).length);
      places = boxes(start);
    }
    if (!drawn && start === e && ["INPUT", "TEXTAREA"].includes(e.tagName)) {
      // Dropdowns often hide the field in a box that takes the clicks.
      for (let n = up(e); n && n !== doc.body; n = up(n)) {
        if ([...n.querySelectorAll(CONTROL)].some(other => other !== e)) break;
        const box = boxes(n).length ? largest(boxes(n)) : [0, 0, 0, 0];
        if (room(box) <= 10) continue;
        if (box[3] - box[1] <= 120) [start, places] = [n, [box]];
        break;
      }
    }
    if (!places.length) {
      const r = e.getBoundingClientRect();
      if (!e.getClientRects().length || win.getComputedStyle(e).visibility !== "visible")
        return null;
      places = [[r.left, r.top, Math.max(r.right, r.left + 1), Math.max(r.bottom, r.top + 1)]];
    }
    return {start, places};
  };

  // What hides parts of it, from the inside out. Absolute and fixed elements stay where
  // they are when something scrolls that does not position them.
  const hiders = start => {
    const around = [];
    let {position} = win.getComputedStyle(start);
    for (let p = up(start); p && p !== doc.body && p !== doc.documentElement; p = up(p)) {
      const style = win.getComputedStyle(p);
      const moved = ["transform", "translate", "rotate", "scale", "perspective", "filter",
        "backdropFilter"].some(name => (style[name] || "none") !== "none") ||
        /paint|layout|strict|content/.test(style.contain) ||
        /transform|translate|rotate|scale|perspective|filter/.test(style.willChange);
      if (position === "absolute" && style.position === "static" && !moved) continue;
      if (position === "fixed" && !moved) continue;
      position = style.position;
      if (style.overflowX === "visible" && style.overflowY === "visible") continue;
      if (["inline", "contents"].includes(style.display)) continue;
      const r = p.getBoundingClientRect();
      let inside = edges(r);
      if (p.offsetWidth && p.offsetHeight) {
        const [x, y] = [r.width / p.offsetWidth, r.height / p.offsetHeight];
        const [left, top] = [r.left + p.clientLeft * x, r.top + p.clientTop * y];
        inside = [left, top, left + p.clientWidth * x, top + p.clientHeight * y];
      }
      // Only "clip" can hide one direction and show the other.
      if (style.overflowX === "visible") [inside[0], inside[2]] = [-1e9, 1e9];
      if (style.overflowY === "visible") [inside[1], inside[3]] = [-1e9, 1e9];
      const turns = overflow => /auto|scroll/.test(overflow);
      around.push({p, inside,
        across: turns(style.overflowX) && p.scrollWidth > p.clientWidth + 1,
        down: turns(style.overflowY) && p.scrollHeight > p.clientHeight + 1});
    }
    return around;
  };

  // Of a text that is cut off, people click what is left.
  const centerOf = (places, around) => {
    let left = largest(places);
    if (anywhere) return middle(left);
    for (const {inside, across, down} of around) {
      if (across || down) break;
      left = cut(left, inside);
    }
    return middle(room(left) >= 4 ? left : largest(places));
  };

  // What has to be scrolled before a place in here can be seen: a reply if that is known,
  // or else what to bring into sight in the document around this one.
  const reach = (center, around) => {
    let wanted = center, pending = null;
    for (const [i, {p, inside, across, down}] of anywhere ? [] : around.entries()) {
      if (within(wanted, inside)) continue;
      const by = beyond(wanted, inside);
      const seen = around.slice(i + 1).reduce((b, o) => cut(b, o.inside), cut(inside, limits));
      if ((by[0] && !across) || (by[1] && !down)) {
        // Some pages turn the wheel into scrolling themselves.
        const may = !by[0] && p.scrollHeight > p.clientHeight + 1 && room(seen) >= 20;
        return {state: "clipped", center, by: describe(p), ...may && {over: seen, beyond: by}};
      }
      if (room(seen) >= Math.min(20, room(inside)))
        return {state: "scroll", center, over: seen, beyond: by};
      // Bring the list itself into sight first.
      pending ??= {over: seen, beyond: by};
      wanted = middle(inside);
    }
    if (!anywhere && !within(wanted, view)) {
      if (!framed) return {state: "page", center: wanted, pending};
      const root = doc.scrollingElement ?? doc.documentElement;
      if (root.scrollHeight > view[3] + 1 || root.scrollWidth > view[2] + 1) {
        const by = beyond(wanted, view);
        if (room(limits) >= 20) return {state: "scroll", center, over: limits, beyond: by};
        pending ??= {over: limits, beyond: by};
        wanted = middle(view);
      }
    }
    return {state: "in", center: wanted, pending};
  };

  // Whether something is part of the element, and of which control in it. The middle of
  // a card tells whether to avoid the buttons in it or to use the link that fills it.
  const controlIn = (a, n) => {
    for (; n && n !== a; n = up(n)) if (n.matches(CONTROL)) return n;
    return null;
  };
  const button = e.parentElement?.closest("a[href], button, [role=button], [role=link]");
  const together = t => {
    // Such as the placeholder on top of a field: next to it, and nothing else there.
    let both = up(e);
    while (both && !holds(both, t)) both = up(both);
    if (!both || both === t || both === doc.body || both === doc.documentElement) return false;
    for (let n = t; n && n !== both; n = up(n))
      if (win.getComputedStyle(n).position === "fixed") return false;
    if (both.getBoundingClientRect().height >
        Math.max(120, 2 * e.getBoundingClientRect().height)) return false;
    return [...both.querySelectorAll(CONTROL)].every(n => holds(e, n) || holds(n, e));
  };
  const part = t => {
    if (!t) return null;
    if (holds(e, t)) {
      const control = controlIn(e, t);
      if (e.tagName === "LABEL") return !control || control === e.control ? e : null;
      return control ?? e;
    }
    for (const label of labels)
      if (holds(label, t)) return controlIn(label, t) ? null : e;
    if (start !== e && holds(start, t) && !controlIn(start, t)) return e;
    if (button && holds(button, t) && !controlIn(button, t)) return e;
    return together(t) ? e : null;
  };

  // The largest box in which a click arrives, and which control in the element gets it.
  const target = (places, first, seen) => {
    let use = area(first) ? part(under(middle(first))) : null;
    const clear = list => {
      let best = null;
      for (const whole of list) {
        const b = cut(whole, seen);
        if (!area(b)) continue;
        const [width, height] = [b[2] - b[0], b[3] - b[1]];
        const count = length => Math.max(1, Math.min(13, Math.ceil(length / 2)));
        const [columns, rows] = [count(width), count(height)];
        const [w, h] = [width / columns, height / rows];
        const hits = Array.from({length: rows}, (_, i) => Array.from({length: columns},
          (_, j) => part(under([b[0] + (j + .5) * w, b[1] + (i + .5) * h]))));
        if (!use) {
          const all = hits.flat().filter(Boolean);
          use = all.includes(e) ? e : all[0] ?? null;
        }
        if (!use) continue;
        // The largest rectangle in which it is hit everywhere.
        const free = Array(columns).fill(0);
        for (let i = 0; i < rows; i++) {
          for (let j = 0; j < columns; j++) free[j] = hits[i][j] === use ? free[j] + 1 : 0;
          for (let j = 0; j < columns; j++) {
            let low = Infinity;
            for (let k = j; k < columns && free[k]; k++) {
              low = Math.min(low, free[k]);
              const size = low * h * (k - j + 1) * w;
              if (best && size <= best.size + .01) continue;
              const full = low === rows && k - j + 1 === columns;
              best = {size, box: full ? b : [b[0] + j * w, b[1] + (i + 1 - low) * h,
                b[0] + (k + 1) * w, b[1] + (i + 1) * h]};
            }
          }
        }
      }
      return best?.box ?? null;
    };
    const place = clear(places) ??
      (start === e ? clear(labels.flatMap(boxes)) : null);
    return {place, use};
  };

  // Suggestions for the field that was filled in before are usually right below it.
  const isSuggestion = t => {
    let focus = doc.activeElement;
    while (focus?.shadowRoot?.activeElement) focus = focus.shadowRoot.activeElement;
    if (!focus?.matches("input, textarea") || focus === e) return false;
    if (holds(t, e) || holds(t, focus)) return false;
    const field = focus.getBoundingClientRect(), list = t.getBoundingClientRect();
    return Math.abs(list.top - field.bottom) < 16 &&
      list.left < field.right && list.right > field.left;
  };

  // The open menu that something belongs to, unless the element is in it as well.
  const menuOf = t => {
    let menu = t;
    while (menu && !menu.matches("[role=listbox], [role=menu]")) menu = up(menu);
    return menu && holds(menu, e) ? null : menu;
  };

  // What is on top of the element.
  const hindrance = (first, center, around) => {
    let t = area(first) ? under(middle(first)) : null;
    if (!t) return {by: "something", ignores: false, wide: false};
    const found = {};
    // A header that sticks to the top of a list, rather than of the page.
    const list = around.find(o => o.down && holds(o.p, t));
    if (list) found.aside = {over: cut(list.inside, limits),
      beyond: [0, center[1] - middle(list.inside)[1]]};
    const menu = menuOf(t);
    // All of it, rather than just the part in the middle.
    if (!holds(t, e)) while (up(t) && !holds(up(t), e)) t = up(t);
    // Name an open menu itself, because Escape closes it.
    found.by = menu ? `an open menu, ${describe(menu)}. Escape usually closes it`
      : isSuggestion(t) ? `${describe(t)}, which looks like suggestions for ` +
        "the field above. Escape or Tab usually closes them" : describe(t);
    found.ignores = holds(t, e) &&
      (win.getComputedStyle(e).pointerEvents === "none" || !!e.closest("[inert]"));
    const box = cut(edges(t.getBoundingClientRect()), view);
    if (!holds(t, e)) [found.cover, found.hovered] = [box, t.matches(":hover")];
    found.wide = area(box) > .7 * area(view);
    return found;
  };

  // Menus close if the pointer leaves them on its way to an entry. Where to turn, if the
  // straight way does that.
  const turn = place => {
    let menu = up(e);
    while (menu && !menu.matches(":hover")) menu = up(menu);
    if (!menu) return undefined;
    const [from, to] = [pointer, middle(place)];
    const stays = (a, b) => Array.from({length: 24}, (_, i) => (i + 1) / 24).every(
      s => holds(menu, under([a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s])));
    if (stays(from, to)) return undefined;
    const middleOfMenu = middle(edges(menu.getBoundingClientRect()))[1];
    return [[to[0], middleOfMenu], [to[0], from[1]], [from[0], to[1]]].find(
      corner => stays(from, corner) && stays(corner, to));
  };

  if (isFolded())
    return {state: "unseen", by: "a closed <details>. Click its summary first"};
  const seenAs = appearance();
  if (!seenAs) return {state: "unseen"};
  const {start, places} = seenAs;
  const around = hiders(start);
  const center = point ?? centerOf(places, around);
  const reached = reach(center, around);
  if (reached.state !== "in") return reached;

  const seen = around.reduce((b, o) => cut(b, o.inside), cut(view, limits));
  const first = cut(largest(places), seen);
  const {place, use} = target(places, first, seen);
  const out = {...reached, place, around: area(first) ? first : null,
    disabled: !!(e.matches(":disabled") || e.control?.matches(":disabled") ||
      e.closest("[aria-disabled=true]"))};
  if (!place) Object.assign(out, hindrance(first, center, around));
  if (pointer) {
    const now = part(under(pointer));
    out.over = !!now && (!use || now === use);
    if (place && !out.over) out.via = turn(place);
  }
  return out;
}
