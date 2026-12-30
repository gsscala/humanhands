// Where to turn the wheel so that it scrolls what an element is in, rather than another
// list, an iframe, or a map that the pointer is over. Null if the pointer can stay.
//   avoid  whether to leave what is under the pointer in any case, as nothing scrolled
(e, {pointer, area: [left, top, right, bottom], sideways, avoid}) => {
  const up = n => n.assignedSlot ?? n.parentElement ?? n.getRootNode().host;
  const holds = (a, n) => { for (; n; n = up(n)) if (n === a) return true; return false; };
  const at = ([x, y]) => {
    let found = document.elementFromPoint(x, y);
    for (let inner; (inner = found?.shadowRoot?.elementFromPoint(x, y)) && inner !== found;)
      found = inner;
    return found;
  };
  const takes = n => {
    for (; n && n !== document.body && n !== document.documentElement; n = up(n)) {
      if (n.tagName === "IFRAME") return true;
      if (holds(n, e)) return false;
      const style = getComputedStyle(n);
      if (sideways ? n.scrollWidth > n.clientWidth + 1 && /auto|scroll/.test(style.overflowX)
          : n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(style.overflowY))
        return true;
    }
    return false;
  };
  const under = at(pointer);
  if (!under || (!avoid && !takes(under))) return null;
  let whole = under;
  while (up(whole) && !holds(up(whole), e)) whole = up(whole);
  const line = (from, to) => [6, ...[.1, .2, .3, .4, .5, .6, .7, .8, .9].map(
    share => share * (to - from)), to - from - 6].map(length => from + length);
  const far = ([x, y]) => Math.hypot(x - pointer[0], y - pointer[1]);
  const places = line(left, right).flatMap(x => line(top, bottom).map(y => [x, y]))
    .sort((a, b) => far(a) - far(b));
  // Better where nothing that takes the wheel is about to slide under the pointer.
  const lane = ([x, y]) => sideways ? line(left, right).map(x => [x, y])
    : line(top, bottom).map(y => [x, y]);
  for (const leave of [whole, under]) {
    const lets = found => !holds(leave, found) && !takes(found) &&
      !(found.tagName === "INPUT" && found.type === "number");
    // With some room, as nobody hits a point exactly.
    const free = ([x, y]) => at([x, y]) && [[0, 0], [-8, 0], [8, 0], [0, -8], [0, 8]]
      .map(([across, down]) => at([x + across, y + down])).every(n => !n || lets(n));
    const fine = places.filter(free);
    if (fine.length) return fine.find(place => lane(place).every(free)) ?? fine[0];
  }
  return null;
}
