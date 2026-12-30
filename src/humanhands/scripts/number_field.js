// The number field with the focus. Turning the wheel over it changes the number.
() => {
  let field = document.activeElement;
  while (field?.shadowRoot?.activeElement) field = field.shadowRoot.activeElement;
  return field?.tagName === "INPUT" && field.type === "number" ? field : null;
}
