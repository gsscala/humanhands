e => {  // Often invisible, over what people see and aim at.
  const {left, right, top, bottom} = e.getBoundingClientRect();
  const [x, y] = [(left + right) / 2, (top + bottom) / 2];
  const up = n => n.assignedSlot ?? n.parentElement ?? n.getRootNode().host;
  const invisible = n => {
    for (; n; n = up(n)) if (getComputedStyle(n).opacity === "0") return true;
    return false;
  };
  const roots = new Set();
  for (let n = e; n; n = up(n)) roots.add(n.getRootNode());
  for (const root of roots)
    for (const field of root.querySelectorAll("input[type=file]:enabled")) {
      const box = field.getBoundingClientRect();
      if (field !== e && x > box.left && x < box.right && y > box.top && y < box.bottom &&
          getComputedStyle(field).pointerEvents !== "none" && invisible(field))
        return field;
    }
  return null;
}
