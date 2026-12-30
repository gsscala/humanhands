// Whether any input arrives from now on. That in a plugin cannot be seen.
() => {
  let any = !!document.querySelector("embed, object");
  const note = () => { any = true; };
  const types = ["mousemove", "mousedown", "dragover", "keydown", "beforeinput"];
  for (const type of types) addEventListener(type, note, true);
  return {stop() {
    for (const type of types) removeEventListener(type, note, true);
    return any;
  }};
}
