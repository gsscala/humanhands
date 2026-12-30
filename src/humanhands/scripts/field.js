// The field that a label or a wrapper stands for.
e => {
  const fields = "input:not([type=hidden]), textarea, select, [contenteditable]" +
    ":not([contenteditable=false])";
  if (e.matches(fields) || e.isContentEditable) return null;
  if (e.control) return e.control;
  const inside = e.querySelectorAll(fields);
  return inside.length === 1 ? inside[0] : null;
}
