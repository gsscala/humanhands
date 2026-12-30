entries => entries.map(entry => {
  if (!entry.getClientRects().length) return null;
  const parts = [];
  const read = node => {  // Web components show what is elsewhere in the document.
    if (node.nodeType === Node.TEXT_NODE) parts.push(node.data);
    if (node.nodeType !== Node.ELEMENT_NODE || node.matches("style, script")) return;
    const slotted = node.tagName === "SLOT" ? node.assignedNodes() : [];
    (slotted.length ? slotted : (node.shadowRoot ?? node).childNodes).forEach(read);
  };
  read(entry);
  return parts.filter(part => part.trim());
})
