e => {
  const seen = {index: null};
  e.addEventListener("input", () => { seen.index = e.selectedIndex; },
    {once: true, capture: true});
  return seen;
}
