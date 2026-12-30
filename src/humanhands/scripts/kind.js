// What a field takes other than text.
e => e.tagName === "SELECT" ? "select" : e.tagName !== "INPUT" ? "" :
  ["checkbox", "radio"].includes(e.type) ? "click" : e.type
