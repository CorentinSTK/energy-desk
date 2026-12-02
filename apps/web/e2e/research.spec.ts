import { expect, test } from "@playwright/test";

test("research lists the diesel note, which shows its update and the full-note contact", async ({
  page,
}) => {
  await page.goto("/research");
  await expect(page.getByRole("heading", { level: 1, name: "Research" })).toBeVisible();
  await page.getByRole("link", { name: "Diesel cracks: right story, wrong price" }).click();
  await expect(page).toHaveURL(/\/research\/diesel-cracks-2027$/);
  await expect(page.getByRole("heading", { name: /What happened since/ })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "6. How I would adjust the trade" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "The full note" })).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});
