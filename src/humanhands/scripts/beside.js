// Where to go so that the field stays away from the pointer while the wheel turns, but
// the same thing is scrolled. Positions are measured from the corner of the field.
(field, [x, y, down]) => {
  const box = field.getBoundingClientRect();
  const at = (x, y) => {
    let found = document.elementFromPoint(x, y);
    while (found?.shadowRoot?.elementFromPoint(x, y) &&
           found.shadowRoot.elementFromPoint(x, y) !== found)
      found = found.shadowRoot.elementFromPoint(x, y);
    return found;
  };
  const scroller = element => {
    for (let e = element; e; e = e.assignedSlot ?? e.parentElement ??
         e.getRootNode().host)
      if (e !== document.body && e !== document.documentElement &&
          e.scrollHeight > e.clientHeight + 1 &&
          /auto|scroll/.test(getComputedStyle(e).overflowY)) return e;
    return null;
  };
  x += box.left; y += box.top;
  const own = scroller(field), under = at(x, y);
  const over = x > box.left - 2 && x < box.right + 2 &&
    y > box.top - 2 && y < box.bottom + 2;
  if (!over) {
    const passes = x > box.left - 2 && x < box.right + 2 &&
      (down ? y < box.top : y > box.bottom);
    if (!passes || !under || scroller(under) !== own) return null;
  }
  const gaps = [14, 40, 90, 160];
  const places = [
    ...gaps.flatMap(gap => [[box.right + gap, y], [box.left - gap, y]]),
    ...(over ? gaps.map(gap => [x, down ? box.bottom + gap : box.top - gap]) : []),
    ...(over ? gaps.map(gap => [x, down ? box.top - gap : box.bottom + gap]) : []),
  ];
  for (const [left, top] of places) {
    const found = at(left, top);
    if (found && !["INPUT", "IFRAME"].includes(found.tagName) &&
        scroller(found) === own)
      return [left - box.left, top - box.top];
  }
  return over ? "nowhere" : null;
}
