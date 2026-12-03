import { expect, test } from "@playwright/test";

// Runs against a database: the CI fixture (no outlook rows) or a local one.

test("the weather outlook renders its three variables and the demand link", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto("/outlook");
  await expect(page.getByRole("heading", { level: 1, name: "Weather" })).toBeVisible();
  for (const name of [
    "Will France be colder than normal?",
    "Will Germany be windy?",
    "Will Germany be sunny?",
    "What does it mean for French demand?",
  ]) {
    await expect(page.getByRole("heading", { name })).toBeVisible();
  }
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});
