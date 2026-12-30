e => e.tagName === "INPUT" && !e.readOnly &&
  !(e.ariaReadOnly === "true" || e.inputMode === "none")
