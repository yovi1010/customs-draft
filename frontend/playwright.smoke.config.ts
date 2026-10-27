import { defineConfig, devices } from "@playwright/test";
import { SMOKE_USER } from "./smoke/user";

/**
 * The end-to-end smoke test (`uv run poe web-smoke`): the real API, worker and Postgres,
 * driven through the browser. tools/e2e_stack.py prepares a database of its own (docuai_e2e)
 * and replays a synthetic corpus packet's recordings, so no provider is ever called.
 * Needs Postgres (`docker compose up -d db`). The ports differ from the dev servers' ones.
 */
const API_PORT = 8100;
const WEB_PORT = 5175;

export default defineConfig({
  testDir: "./smoke",
  workers: 1,
  forbidOnly: true,
  timeout: 120_000,
  reporter: [["list"]],
  use: {
    ...devices["Desktop Chrome"],
    baseURL: `http://localhost:${WEB_PORT}`,
    viewport: { width: 1440, height: 900 },
  },
  webServer: [
    {
      command: `uv run python -m tools.e2e_stack --port ${API_PORT}`,
      cwd: "..",
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      env: { DOCUAI_SMOKE_USERNAME: SMOKE_USER.username, DOCUAI_SMOKE_PASSWORD: SMOKE_USER.password },
      reuseExistingServer: false,
      stdout: "pipe",
      timeout: 180_000,
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      env: { DOCUAI_API_URL: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
