import { expect, test } from "@playwright/test";

const LOCALES = ["bg", "en"] as const;

test.beforeEach(async ({ page }) => {
  // /design sits behind sign-in; answer the session check so no backend is needed.
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({ json: { username: "designer", role: "admin", locale: "bg" } }),
  );
});

for (const locale of LOCALES) {
  test(`/design looks as approved (${locale})`, async ({ page }) => {
    await page.addInitScript((value) => localStorage.setItem("docuai.locale", value), locale);
    await page.goto("/design");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    // All three sample viewers loaded and the fonts are in, so nothing shifts during the shot.
    await expect(page.locator("figure[aria-busy='false']")).toHaveCount(3);
    await page.evaluate(() => document.fonts.ready);
    // The app scrolls inside its content area, not the window, which clips what is off
    // screen: make the window as tall as the page, then capture the page itself.
    const height = await page.locator("main").evaluate((element) => element.scrollHeight);
    await page.setViewportSize({ width: 1440, height: height + 48 });
    await expect(page.locator("main")).toHaveScreenshot(`design-${locale}.png`);
  });
}
