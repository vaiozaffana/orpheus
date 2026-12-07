import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [origin, output] = process.argv.slice(2);
assert(origin && output && process.env.PLAYWRIGHT_MODULE);
const { chromium } = await import(pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE)).href);
const browser = await chromium.launch({ executablePath: process.env.ORPHEUS_CHROME_EXECUTABLE });

try {
  const owner = await browser.newPage();
  const outsider = await browser.newPage();
  const errors = [];
  owner.on("pageerror", (error) => errors.push(error.message));
  for (const [page, name] of [
    [owner, "creator"],
    [outsider, "viewer"],
  ]) {
    const response = await page.request.post(`${origin}/api/api/auth/sign-up/email`, {
      data: { name, email: `${name}@example.com`, password: "offline-fixture-password" },
    });
    assert.equal(response.status(), 200);
  }

  await owner.goto(`${origin}/projects/new`);
  await owner.getByLabel("Project title").fill("M4 Moon phases");
  await owner.getByRole("button", { name: "Create project" }).click();
  await owner.getByRole("heading", { name: "Find a topic" }).waitFor();
  assert.deepEqual(await owner.getByLabel("Category").locator("option").allTextContents(), [
    "Trending",
    "Emerging",
    "Underrated",
    "Evergreen",
  ]);
  await owner.getByRole("button", { name: "Find topics" }).click();
  await owner.getByText("Offline example results").waitFor();
  const topic = owner.getByRole("article").filter({ hasText: "How the Moon changes shape" });
  await topic.getByText(/Evergreen candidate · low confidence/).waitFor();
  assert.equal(
    await topic.getByRole("link").getAttribute("href"),
    "https://science.nasa.gov/moon/moon-phases/",
  );
  await topic.getByText(/Publication date unavailable · Retrieved/).waitFor();
  const projectUrl = new URL(owner.url());
  const lookupUrl = `${origin}/api${projectUrl.pathname}/discovery`;
  const discovered = await (await owner.request.get(lookupUrl)).json();
  assert.deepEqual(discovered.research.result.attemptedProviders, ["fixture"]);
  assert.equal(discovered.research.result.topics[0].score, null);
  assert.equal((await outsider.request.get(lookupUrl)).status(), 404);

  await topic.getByRole("button", { name: "Use topic" }).click();
  await owner.getByRole("button", { name: "Generate offline draft" }).click();
  await owner.getByText(/Offline draft · about \d+s narration/).waitFor();
  await owner.getByRole("button", { name: "Load draft into editor" }).click();
  const editor = owner.getByLabel("Script", { exact: true });
  const generated = await editor.inputValue();
  assert.match(generated, /The Moon's phases reflect/);
  await editor.fill(generated.replace("Try explaining it", "Try describing it"));
  await owner.getByRole("button", { name: "Save script revision" }).click();
  await owner.getByRole("heading", { name: "Creative settings" }).waitFor();
  await owner.getByLabel("Template").selectOption("fact_cards");
  await owner.getByRole("button", { name: "Save settings" }).click();
  await owner.getByRole("heading", { name: "Review video" }).waitFor();
  await owner.getByText("Script revision 1").waitFor();
  await owner.getByText("Offline draft · edited, with sources from the original draft").waitFor();
  const detail = await (await owner.request.get(`${origin}/api${projectUrl.pathname}`)).json();
  assert.equal(detail.template, "fact_cards");
  assert.equal(detail.selectedTopic.origin, "fixture");
  assert.equal(detail.script.inputMode, "generated");
  assert.equal(detail.script.provenance.edited, true);
  assert.equal(detail.script.provenance.draft.sources.length, 1);
  assert(
    detail.script.provenance.draft.segments.some((part) => part.text.includes("Try explaining it")),
  );

  await owner.getByRole("button", { name: "Prepare fixture video" }).click();
  await owner.getByRole("button", { name: "Start production" }).click();
  const link = owner.getByRole("link", { name: /Download 30s MP4/ }).last();
  await link.waitFor({ timeout: 360_000 });
  const asset = new URL(await link.getAttribute("href"), origin).href;
  assert.equal((await outsider.request.get(asset)).status(), 404);
  const download = owner.waitForEvent("download");
  await link.click();
  await (await download).saveAs(output);

  await owner.goto(`${origin}/projects/new`);
  await owner.getByLabel("Project title").fill("Manual fallback");
  await owner.getByRole("button", { name: "Create project" }).click();
  await owner.getByLabel("Manual topic").fill("A manual topic");
  await owner.getByRole("button", { name: "Use manual topic" }).click();
  await owner.getByLabel("Script", { exact: true }).fill("An original manual script.");
  await owner.getByRole("button", { name: "Save script revision" }).click();
  await owner.getByRole("heading", { name: "Creative settings" }).waitFor();
  assert.deepEqual(errors, []);
  console.log(
    "Chromium passed discovery, sources, edited draft, settings, review, owner-only MP4, and manual entry.",
  );
} finally {
  await browser.close();
}
