// What a field contains, so that the agent hears of it if the page changed that.
e => {
  const fields = "input:not([type=hidden]), textarea";
  const inside = e.control ? [e.control] : e.querySelectorAll(fields);
  const field = e.matches(fields) ? e : inside.length === 1 ? inside[0] : null;
  if (!field && e.isContentEditable) return {value: e.innerText};
  return field && {value: field.value, secret: field.type === "password"};
}
