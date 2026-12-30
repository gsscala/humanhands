// Turn the recordings and what runs in pages into modules, so that nothing has to be found
// at run time and bundlers cannot leave it out.

import { mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";

const root = new URL("../", import.meta.url);
const python = new URL("../src/humanhands/", root);
const output = new URL("src/embedded/", root);

await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });

const save = (name, lines) =>
  writeFile(
    new URL(`${name}.ts`, output),
    `// Made by tools/embed.mjs.\n\n${lines.join("\n")}\n`,
  );

for (const [name, folder] of [
  ["movements", new URL("data/", root)],
  ["scrolling", new URL("data/", root)],
  ["typing", new URL("data/", root)],
  ["clicks", new URL("data/", python)],
]) {
  const data = await readFile(new URL(`${name}.bin`, folder));
  await save(name, [`export const ${name}: string =\n  "${data.toString("base64")}";`]);
}

const scripts = new URL("scripts/", python);
const names = (await readdir(scripts)).filter((name) => name.endsWith(".js")).sort();
const lines = [];
for (const file of names) {
  const name = file.slice(0, -3).replace(/_(\w)/g, (_, letter) => letter.toUpperCase());
  // Git writes other line ends on Windows.
  const source = (await readFile(new URL(file, scripts), "utf8")).replaceAll(
    "\r\n",
    "\n",
  );
  lines.push(`export const ${name}: string =\n  ${JSON.stringify(source)};`);
}
await save("scripts", lines);
