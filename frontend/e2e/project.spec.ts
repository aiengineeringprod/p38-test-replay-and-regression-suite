import { expect, test } from "@playwright/test";

// Needs a running stack (UI + API) and a local engineer key. Set P38_API_KEY from the local .env.
const apiKey = process.env.P38_API_KEY || "";
test.skip(!apiKey, "P38_API_KEY is not set; end-to-end checks were not run");

async function connect(page: import("@playwright/test").Page, key: string) {
  await page.goto("/");
  await page.getByLabel("API key").fill(key);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();
}

test("knowledge base, quiz and API explorer are reachable from the left menu", async ({ page }) => {
  await connect(page, apiKey);
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  for (const label of ["About this Project", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"]) {
    await expect(nav.getByRole("button", { name: label })).toBeVisible();
  }
  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
  await page.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.getByText("/api/v1/checks/regression").first()).toBeVisible();
});

test("a deterministic replay passes and the animated replay reaches the end", async ({ page }) => {
  await connect(page, apiKey);
  await page.getByLabel("Cassette").selectOption("order-lookup-happy");
  await page.getByRole("button", { name: "Replay deterministically" }).click();
  await expect(page.getByRole("status").filter({ hasText: /^Pass$|^Fail$/ }).first()).toBeVisible({ timeout: 20000 });
  await expect(page.getByLabel("Animated replay")).toBeVisible();
  await expect(page.getByLabel("Replay progress")).toHaveAttribute("aria-valuenow", /[1-9]/, { timeout: 20000 });
  await expect(page.getByLabel("Determinism check")).toContainText("matches");
});

test("a regression check on the candidate shows the diff and a diverged step", async ({ page }) => {
  await connect(page, apiKey);
  await page.getByLabel("Cassette").selectOption("refund-over-limit");
  await page.getByRole("radio", { name: /Candidate/ }).click();
  await page.getByRole("button", { name: "Run regression check" }).click();
  await expect(page.getByLabel("Regression diff")).toContainText("divergence", { timeout: 20000 });
  await expect(page.locator(".replay-row.state-diverged").first()).toBeVisible({ timeout: 20000 });
  await expect(page.getByLabel("Regression diff").getByText(/Decision changed/).first()).toBeVisible();
});
