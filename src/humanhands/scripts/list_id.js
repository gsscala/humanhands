e => {
  const names = ["aria-controls", "aria-owns"];
  const query = names.map(name => `[${name}]`).join();
  const box = e.closest(query) ?? e.querySelector(query);
  return box && (box.getAttribute(names[0]) || box.getAttribute(names[1]));
}
