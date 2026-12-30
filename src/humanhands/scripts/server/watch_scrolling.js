// Whether the page or anything in it scrolls from now on.
() => {
  let any = false;
  const note = () => { any = true; };
  addEventListener("scroll", note, true);
  return {stop() { removeEventListener("scroll", note, true); return any; }};
}
