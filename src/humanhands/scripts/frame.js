// Where the inside of an iframe is.
e => {
  const r = e.getBoundingClientRect(), style = getComputedStyle(e);
  const scale = [r.width / e.offsetWidth || 1, r.height / e.offsetHeight || 1];
  return {scale, origin: [
    r.left + (e.clientLeft + parseFloat(style.paddingLeft)) * scale[0],
    r.top + (e.clientTop + parseFloat(style.paddingTop)) * scale[1]]};
}
