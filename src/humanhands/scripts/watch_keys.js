// Whether any key arrives. Events in an iframe that is the field itself cannot be seen.
e => {
  const win = e.ownerDocument.defaultView ?? window;
  let any = win.document.activeElement?.tagName === "IFRAME";
  const note = () => { any = true; };
  const types = ["keydown", "beforeinput", "input"];
  for (const type of types) win.addEventListener(type, note, true);
  return {stop() {
    for (const type of types) win.removeEventListener(type, note, true);
    return any;
  }};
}
