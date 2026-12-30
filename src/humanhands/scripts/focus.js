// What has the focus after a field was clicked, which can have been replaced since.
e => {
  let field = e.ownerDocument.activeElement;
  while (field?.shadowRoot?.activeElement) field = field.shadowRoot.activeElement;
  const state = name => ({state: name, empty: false, line: false});
  if (!field || field === e.ownerDocument.documentElement) return state("none");
  if (field.isContentEditable || e.ownerDocument.designMode === "on")
    return {...state("ready"), empty: field === e && field.textContent === ""};
  if (field === e.ownerDocument.body) return state("none");
  if (["A", "BUTTON", "SELECT", "SUMMARY"].includes(field.tagName)) return state("none");
  if (!["INPUT", "TEXTAREA"].includes(field.tagName)) return state("ready");
  const others = ["button", "checkbox", "color", "file", "image", "radio", "range",
    "reset", "submit"];
  if (others.includes(field.type)) return state("none");
  if (field.readOnly || field.disabled) return state("read-only");
  return {state: "ready", line: field.tagName === "INPUT",
    empty: field === e && field.value === "" && !field.validity?.badInput};
}
