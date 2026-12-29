// Replays recordings of humanhands on the page they were made on. See dev/record.py.

const $ = (selector) => document.querySelector(selector);
const frame = $("iframe");
const stage = $(".stage");
const pane = $(".window");
const cursor = $(".pointer g");
const trail = $(".pointer polyline");
const play = $(".play");
const another = $(".another");
const slider = $(".rows input");
const lines = [...document.querySelectorAll(".steps button")];
const SIZES = { wide: [760, 450], narrow: [340, 520] };
const TRAIL = 700; // Milliseconds of movement that stay visible.
const REST = 900; // How long the end stays before the run counts as over.
const calm = matchMedia("(prefers-reduced-motion: reduce)");

let layout;
let people = [];
let person = 0;
let run;
let next = 0; // The first event that has not happened yet.
let now = 0;
let playing = false;
let last = 0;
let page; // The replay functions of postcard.html.

function apply([, name, ...details]) {
  if (name === "move") cursor.setAttribute("transform", `translate(${details})`);
  if (name.startsWith("button")) cursor.classList.toggle("down", name === "button_down");
  page[name](...details);
}

function show(time) {
  if (time < now) {
    page.reset();
    cursor.classList.remove("down");
    next = 0;
  }
  now = Math.min(time, run.end);
  while (next < run.events.length && run.events[next][0] <= now) apply(run.events[next++]);
  const recent = run.moves.filter(([at]) => at <= now && at > now - TRAIL);
  trail.setAttribute("points", recent.map(([, , x, y]) => `${x},${y}`).join(" "));
  slider.value = (1000 * now) / run.end;
  $(".rows").style.setProperty("--at", now / run.end);
  const step = run.steps.findLastIndex((start) => start <= now);
  lines.forEach((line, i) => {
    if (i === step && now < run.end) line.setAttribute("aria-current", "step");
    else line.removeAttribute("aria-current");
  });
}

function setPlaying(value) {
  playing = value;
  play.textContent = value ? "Pause" : now >= run.end ? "Play again" : "Play";
  if (value) requestAnimationFrame((time) => { last = time; requestAnimationFrame(tick); });
}

function tick(time) {
  if (!playing) return;
  show(now + Math.min(100, time - last)); // Not everything at once after a hidden tab.
  last = time;
  if (now >= run.end) setPlaying(false);
  else requestAnimationFrame(tick);
}

function choose(index) {
  person = index;
  run = people[person];
  now = Infinity;
  show(0);
  draw();
  $(".who").textContent = `Person ${person + 1} of ${people.length} types ${Math.round(run.wpm)} words per minute.`;
}

// The two rows under the demo.
function draw() {
  const { events, moves, end } = run;
  const box = `0 0 ${end} 100`;
  const speeds = moves.slice(1).map(([at, , x, y], i) => {
    const [before, , a, b] = moves[i];
    return [at, Math.hypot(x - a, y - b) / Math.max(4, at - before), at - before];
  });
  const top = Math.max(...speeds.map(([, speed]) => speed));
  let line = "M0 100";
  for (const [at, speed, gap] of speeds) {
    if (gap > 100) line += `V100H${at - 16}`;
    line += `L${at} ${(100 - 92 * Math.sqrt(speed / top)).toFixed(1)}`;
  }
  const bars = (down, up) => {
    const held = new Map();
    const free = [0, 0];
    return events.map(([at, name, key]) => {
      if (name === down) held.set(key, at);
      if (name !== up || !held.has(key)) return "";
      const start = held.get(key);
      held.delete(key);
      const lane = down === "button_down" ? 0 : Math.max(0, free.findIndex((until) => until <= start));
      free[lane] = at;
      const [y, height] = down === "button_down" ? [0, 100] : [10 + 42 * lane, 38];
      return `<rect x="${start}" y="${y}" width="${Math.max(at - start, 20)}" height="${height}"/>`;
    }).join("");
  };
  const wheel = events.filter(([, name]) => name === "scroll").map(([at]) => `M${at} 20V100`).join("");
  $("svg.mouse").setAttribute("viewBox", box);
  $("svg.mouse").innerHTML = `<g class="held" opacity="0.55">${bars("button_down", "button_up")}</g><path class="speed" d="${line}V100Z"/><path class="wheel" d="${wheel}"/>`;
  $("svg.keys").setAttribute("viewBox", box);
  $("svg.keys").innerHTML = `<g class="bars">${bars("key_down", "key_up")}</g>`;
}

const loaded = {};
const load = (name) => (loaded[name] ??= fetch(`assets/demo-${name}.json`).then((file) => file.json()).then((all) => {
  for (const one of all) {
    one.end = one.events.at(-1)[0] + REST;
    one.moves = one.events.filter(([, name]) => name === "move");
  }
  return all;
}));

async function fit() {
  const width = stage.clientWidth;
  const name = width < 560 ? "narrow" : "wide";
  pane.style.setProperty("--ratio", width / SIZES[name][0]);
  if (name === layout) return;
  layout = name;
  pane.style.setProperty("--width", SIZES[name][0]);
  pane.style.setProperty("--height", SIZES[name][1]);
  const found = await load(name);
  if (layout !== name) return;
  const share = run ? now / run.end : 0;
  people = found;
  choose(person);
  show(share * run.end);
}

async function ready() {
  while (!frame.contentWindow?.replay) await new Promise((done) => setTimeout(done, 30));
  page = frame.contentWindow.replay;
}

await ready();
await fit();
new ResizeObserver(fit).observe(stage);
for (const control of [play, another, slider, ...lines]) control.disabled = false;

play.addEventListener("click", () => {
  if (!playing && now >= run.end) show(0);
  setPlaying(!playing);
});
another.addEventListener("click", () => {
  const was = playing;
  choose((person + 1) % people.length);
  if (!was) setPlaying(true);
});
slider.addEventListener("input", () => {
  const time = (slider.value / 1000) * run.end;
  show(time);
  setPlaying(false);
});
lines.forEach((line, i) => line.addEventListener("click", () => {
  show(run.steps[i]);
  if (!playing) setPlaying(true);
}));

setPlaying(false);
if (calm.matches) {
  show(run.end);
  setPlaying(false);
} else {
  // Starts by itself once, when it can be seen.
  const seen = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    seen.disconnect();
    if (now === 0) setPlaying(true);
  }, { threshold: 0.4 });
  seen.observe(pane);
}

for (const copy of navigator.clipboard ? document.querySelectorAll(".copy") : []) {
  copy.hidden = false;
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(copy.previousElementSibling.textContent);
      copy.textContent = "Copied";
    } catch {
      copy.textContent = "Failed";
    }
    setTimeout(() => { copy.textContent = "Copy"; }, 1500);
  });
}
