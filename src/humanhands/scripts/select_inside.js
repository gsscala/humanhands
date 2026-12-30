e => {  // Of a label or a wrapper.
  if (e.tagName === "SELECT") return null;
  const inside = e.control ? [e.control] : e.querySelectorAll("select");
  return inside.length === 1 && inside[0].tagName === "SELECT" &&
    inside[0].getClientRects().length ? inside[0] : null;
}
