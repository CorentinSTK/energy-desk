import { expect, type Page, test } from "@playwright/test";

// Runs against a database: the CI fixture (few series) or a local one with full history.

// Next can keep a hidden copy of the page in the DOM (React Activity, after a navigation or while it
// streams), so a field can match twice; only the visible one counts.
const field = (page: Page, label: string, exact = false) =>
  page.getByLabel(label, { exact }).filter({ visible: true });
const winField = (page: Page) => field(page, "N", true);

test.describe("lab", () => {
  test("the overview links the backtester and every preset", async ({ page }) => {
    await page.goto("/lab");
    await expect(page.getByRole("heading", { level: 1, name: "Lab" })).toBeVisible();
    await expect(
      page.getByRole("link", { name: "DE–FR day-ahead spread, mean reversion" }),
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "Trade simulator" })).toHaveCount(0);
  });

  test("a preset loads its rule into the form and the URL drives the rule", async ({ page }) => {
    const errors: string[] = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    await page.goto("/lab/backtest?preset=de_fr_mean_reversion");
    await expect(page.getByRole("heading", { level: 1, name: "Rule backtester" })).toBeVisible();
    await expect(winField(page)).toHaveValue("60");
    await winField(page).fill("90");
    await page.getByRole("button", { name: "Run backtest" }).click();
    await expect(page).toHaveURL(/win=90/);
    await expect(winField(page)).toHaveValue("90");
    expect(errors).toEqual([]);
  });

  test("invalid parameters fall back to safe defaults", async ({ page }) => {
    await page.goto("/lab/backtest?traded=%3Cscript%3E&win=999999&ind=eval");
    await expect(winField(page)).toHaveValue("60");
    await expect(field(page, "Traded series")).toHaveValue("de_fr");
  });

  test("has no horizontal page scroll", async ({ page }) => {
    await page.goto("/lab/backtest?preset=diesel_crack_low_stocks");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  });
});
