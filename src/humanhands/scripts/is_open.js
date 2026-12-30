e => {
  const box = e.closest("[aria-expanded]") ?? e.querySelector("[aria-expanded]");
  return box?.getAttribute("aria-expanded") === "true";
}
