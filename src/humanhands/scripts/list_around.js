e => {
  for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
    if (p.scrollHeight > p.clientHeight + 1 &&
        /auto|scroll/.test(getComputedStyle(p).overflowY)) return p;
  return null;
}
