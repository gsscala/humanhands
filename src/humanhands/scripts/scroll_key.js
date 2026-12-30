// The key that brings a position closer, if keys scroll the page and do nothing else.
([y, stuck]) => {
  const focus = document.activeElement;
  if (focus && !["BODY", "HTML", "A", "BUTTON"].includes(focus.tagName)) return null;
  if (stuck) return y > 0 ? "PageDown" : "PageUp";
  const root = document.scrollingElement ?? document.documentElement;
  const rest = y > 0 ? root.scrollHeight - root.scrollTop - y : root.scrollTop + y;
  if (rest > Math.abs(y) / 4) return null;
  return y > 0 ? "End" : "Home";
}
