e => {
  if (e.tagName !== "SELECT") return null;
  const options = [...e.options];
  return {
    labels: options.map(o => o.label.trim().replace(/\s+/g, " ")),
    values: options.map(o => o.value),
    enabled: options.map(o => !o.matches(":disabled")),
    shown: options.map(o => getComputedStyle(o).display !== "none"),
    current: e.selectedIndex,
    disabled: e.matches(":disabled"),
    open: e.multiple || e.size > 1,
    mac: navigator.platform.startsWith("Mac"),
  };
}
