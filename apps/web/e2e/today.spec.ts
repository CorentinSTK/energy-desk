import { expect, test } from "@playwright/test";

// Runs against a database: the CI fixture (few series) or a local one.

test("the morning sheet shows releases, the screener and the forecast scorecard", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Next releases" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "What is unusual now" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Latest forecasts against outcomes" }),
  ).toBeVisible();
  await page
    .getByRole("navigation", { name: "Market" })
    .getByRole("link", { name: "Power" })
    .click();
  await expect(page).toHaveURL(/\/today\?m=power$/);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("unknown parameters fall back to all markets", async ({ page }) => {
  await page.goto("/today?m=%3Cscript%3E&all=yes");
  await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
});
