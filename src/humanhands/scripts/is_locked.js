() => Math.max(document.documentElement.scrollHeight,
  document.body.scrollHeight) > innerHeight + 1 &&
  [document.documentElement, document.body].some(e => {
    const {overflowY, position} = getComputedStyle(e);
    return ["hidden", "clip"].includes(overflowY) || position === "fixed";
  })
