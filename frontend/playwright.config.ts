import { defineConfig, devices } from "@playwright/test";

/**
 * Visual regression for /design (DESIGN.md §2): every component in every state, in bg and
 * en. The API is answered inside the test, so no backend is needed.
 * Update the baselines only when a design change is intended: `npm run e2e -- --update-snapshots`.
 */
const PORT = 5174;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: true,
  reporter: [["list"]],
  snapshotPathTemplate: "{testDir}/__screenshots__/{testFilePath}/{arg}-{platform}{ext}",
  expect: {
    // threshold: per-pixel colour tolerance (0..1). The default 0.2 let a darker action blue pass.
    toHaveScreenshot: { animations: "disabled", caret: "hide", maxDiffPixelRatio: 0.001, threshold: 0.05 },
  },
  use: {
    ...devices["Desktop Chrome"],
    baseURL: `http://localhost:${PORT}`,
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
  },
  webServer: {
    command: `npx vite --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
