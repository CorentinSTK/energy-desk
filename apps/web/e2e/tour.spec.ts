import { expect, test } from "@playwright/test";

test.describe("tour", () => {
  test("the home page links to a six-stop tour whose links all open", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name: /two-minute tour/ }).click();
    await expect(page).toHaveURL(/\/tour$/);
    await expect(page.getByRole("heading", { level: 1, name: "A two-minute tour" })).toBeVisible();
    const stops = page.getByRole("main").getByRole("listitem");
    await expect(stops).toHaveCount(6);
    const hrefs = await stops
      .getByRole("link", { name: "Open" })
      .evaluateAll((links) => links.map((l) => l.getAttribute("href")));
    expect(hrefs).toEqual([
      "/today",
      "/outlook",
      "/forecasts/de_lu_da_price",
      "/markets/gas",
      "/lab",
      "/methodology",
    ]);
  });
});
