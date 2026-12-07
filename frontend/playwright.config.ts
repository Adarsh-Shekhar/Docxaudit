import { defineConfig, devices } from "@playwright/test";

/**
 * Playwright configuration (Phase 32).
 *
 * Runs against a throwaway SQLite backend on port 8010 with
 * `LLM_PROVIDER=mock` (deterministic keyword rules, no API key) and a Vite
 * dev server on port 5180. `e2e/start-backend.mjs` resets the database,
 * applies migrations, then starts uvicorn. Nothing here touches the real
 * `uploads/` folder or a Neon database.
 */
const FRONTEND_PORT = 5180;
const BACKEND_PORT = 8010;
const baseURL = `http://localhost:${FRONTEND_PORT}`;

export default defineConfig({
  testDir: "./e2e",
  // The suite is one ordered flow: register -> review -> task -> alerts.
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 180_000,
  expect: { timeout: 20_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  outputDir: "test-results",
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "node e2e/start-backend.mjs",
      url: `http://127.0.0.1:${BACKEND_PORT}/health`,
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: "pipe",
      stderr: "pipe",
    },
    {
      command: `npm run dev -- --port ${FRONTEND_PORT} --strictPort`,
      url: baseURL,
      timeout: 120_000,
      reuseExistingServer: false,
      env: { VITE_API_BASE_URL: `http://127.0.0.1:${BACKEND_PORT}` },
    },
  ],
});
