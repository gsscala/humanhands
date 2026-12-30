// Install the package the way a new user does, and use it in every way that people do.
//
//     node tools/check_package.mjs humanhands-1.2.3.tgz     (made by npm pack)
//     node tools/check_package.mjs humanhands@latest

import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { promisify } from "node:util";

const [given] = process.argv.slice(2);
if (!given) throw new Error("Which package? Pass a file or humanhands@latest.");
const spec = existsSync(given) ? resolve(given) : given;
const folder = await mkdtemp(join(tmpdir(), "humanhands-install-"));
const write = (name, text) => writeFile(join(folder, name), text);
const PATIENCE = 180_000; // Milliseconds for each command.
// npm and npx are scripts on Windows, which only a shell can start.
const shell = process.platform === "win32";
const run = (command, ...options) =>
  promisify(execFile)(command, options, { cwd: folder, shell, timeout: PATIENCE });

const USE = `
async function main() {
  const browser = await chromium
    .launch()
    .catch(() => chromium.launch({ channel: "chrome" }));
  const page = await browser.newPage();
  await page.setContent("<input aria-label=Name><button onclick='document.title = 1'>Go");
  const me = new Human(page, { speed: 5, person: Person.sample({ wpm: 90, seed: 2 }) });
  await me.fill(page.getByLabel("Name"), "Ada");
  await me.click(page.getByRole("button"));
  const [name, title] = [await page.getByLabel("Name").inputValue(), await page.title()];
  await browser.close();
  if (name !== "Ada" || title !== "1") throw new Error("It filled in " + name);
  console.log("used", me.person.typist.wpm);
}
main();
`;
const IMPORT = `import { chromium } from "playwright";
import { Human, Person } from "humanhands";
${USE}`;
const REQUIRE = `const { chromium } = require("playwright");
const { Human, Person } = require("humanhands");
${USE}`;
const PROBE = `const { chromium } = require("playwright");
chromium.launch().then((browser) => browser.close());
`;
const FIXTURE = `import { test as base, expect } from "@playwright/test";
import { Human } from "humanhands";

const test = base.extend<{ me: Human }>({
  me: async ({ page }, use) => use(new Human(page, { speed: 5 })),
});

test("fills in", async ({ page, me }) => {
  await page.setContent("<input>");
  await me.fill(page.locator("input"), "Ada");
  await expect(page.locator("input")).toHaveValue("Ada");
});
`;

const strict = ["--noEmit", "--strict", "--lib", "es2023,dom", "--types", "node"];
const checks = {
  import: () => run("node", "use.mjs"),
  require: () => run("node", "use.cjs"),
  tsx: () => run("npx", "tsx", "use.ts"),
  "a minified bundle": async () => {
    const options = ["--bundle", "--minify", "--keep-names", "--platform=node"];
    const external = ["--external:playwright", "--outfile=bundle.cjs"];
    await run("npx", "esbuild", "use.ts", ...options, ...external);
    return run("node", "bundle.cjs");
  },
  "types of a module": () => run("npx", "tsc", ...strict, "-m", "nodenext", "use.mts"),
  "types with require": () => run("npx", "tsc", ...strict, "-m", "node16", "use.ts"),
  "types for a bundler": () =>
    run(
      "npx",
      "tsc",
      ...strict,
      "-m",
      "esnext",
      "--moduleResolution",
      "bundler",
      "use.ts",
    ),
  "Playwright Test": () => run("npx", "playwright", "test"),
};

let failed = false;
try {
  await write("package.json", '{ "private": true }');
  const tools = ["typescript", "tsx", "esbuild", "@types/node@22"];
  await run("npm", "install", "--no-audit", "--no-fund", spec, "playwright", ...tools);
  await run("npm", "install", "--no-audit", "--no-fund", "@playwright/test");
  await write("use.mjs", IMPORT);
  await write("use.mts", IMPORT);
  await write("use.ts", IMPORT);
  await write("use.cjs", REQUIRE);
  await write("me.spec.ts", FIXTURE);
  await write("probe.cjs", PROBE);
  const channel = await run("node", "probe.cjs").then(
    () => "",
    () => 'channel: "chrome"',
  );
  await write("playwright.config.ts", `export default { use: { ${channel} } };`);
  await Promise.all(
    Object.entries(checks).map(async ([name, check]) => {
      try {
        await check();
        console.log(`works: ${name}`);
      } catch (error) {
        failed = true;
        console.log(`fails: ${name}\n${error.stdout ?? ""}${error.stderr ?? error}`);
      }
    }),
  );
} finally {
  await rm(folder, { recursive: true, force: true });
}
process.exitCode = failed ? 1 : 0;
