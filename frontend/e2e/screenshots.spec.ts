import { expect, test } from "@playwright/test";
import path from "node:path";

// Captures the running app into docs/screenshots. Needs P38_API_KEY (engineer) from the local .env.
const apiKey = process.env.P38_API_KEY || "";
const outDir = process.env.P38_SCREENSHOT_DIR || path.resolve(process.cwd(), "../docs/screenshots");
test.beforeAll(() => {
  if (!apiKey) throw new Error("P38_API_KEY is required for screenshot scenarios");
});

async function connect(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("API key").fill(apiKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();
}

test("capture the main screens", async ({ page }) => {
  test.setTimeout(120000);
  await page.setViewportSize({ width: 1440, height: 1100 });
  await connect(page);

  await page.getByLabel("Cassette").selectOption("refund-over-limit");
  await page.getByRole("radio", { name: /Candidate/ }).click();
  await page.getByRole("button", { name: "Run regression check" }).click();
  await expect(page.getByLabel("Regression diff")).toBeVisible({ timeout: 20000 });
  await page.getByLabel("Animated replay").scrollIntoViewIfNeeded();
  await expect(page.locator(".replay-row.state-diverged").first()).toBeAttached({ timeout: 20000 });
  await page.screenshot({ path: path.join(outDir, "replay-studio-regression.png"), fullPage: false });

  await page.getByLabel("Cassette").selectOption("order-lookup-happy");
  await page.getByRole("radio", { name: /Stable/ }).click();
  await page.getByRole("button", { name: "Replay deterministically" }).click();
  await expect(page.getByLabel("Determinism check")).toBeVisible({ timeout: 20000 });
  await page.getByLabel("Animated replay").scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(outDir, "replay-animation-deterministic.png"), fullPage: false });

  await page.getByRole("button", { name: "Check History" }).click();
  await expect(page.getByLabel("Check history")).toBeVisible();
  await page.screenshot({ path: path.join(outDir, "check-history.png"), fullPage: false });

  for (const [label, file] of [
    ["About this Project", "knowledge-about.png"],
    ["Term Glossary", "knowledge-glossary.png"],
    ["Tools & Frameworks", "knowledge-tools.png"],
    ["Code Explained", "knowledge-code.png"],
    ["API Explorer", "api-explorer.png"],
  ] as const) {
    await page.getByRole("navigation", { name: "Main navigation" }).getByRole("button", { name: label }).click();
    await expect(page.locator("main h1").first()).toBeVisible();
    if (label === "Code Explained") await expect(page.locator(".source-code")).toContainText("def ");
    if (label === "API Explorer") await expect(page.getByText("/api/v1/checks/regression").first()).toBeVisible();
    await page.screenshot({ path: path.join(outDir, file), fullPage: false });
  }

  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
  const questions = page.locator("article.question");
  await expect(questions.nth(6)).toBeVisible();
  const count = await questions.count();
  expect(count).toBeGreaterThanOrEqual(7);
  for (let index = 0; index < count; index += 1) await questions.nth(index).getByRole("button").first().click();
  await page.getByRole("button", { name: `Check all ${count} answers` }).click();
  await expect(page.locator(".quiz-score[role='status']")).toContainText(`/ ${count} correct`);
  await page.screenshot({ path: path.join(outDir, "check-my-understanding.png"), fullPage: false });
});
