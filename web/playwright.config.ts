import { defineConfig, devices } from "@playwright/test";

import { API_URL, NOTICE_PDF, WEB_URL } from "./e2e/setup";

// The site has to be built for this API first: NEXT_PUBLIC_API_URL=http://localhost:8100 pnpm build
export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/setup",
  workers: 1, // one small made-up server
  retries: process.env.CI ? 1 : 0,
  forbidOnly: Boolean(process.env.CI),
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: WEB_URL,
    channel: "chrome", // the installed browser: nothing to download
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel: "chrome" } },
    {
      name: "phone",
      use: { ...devices["Pixel 7"], channel: "chrome" },
      testMatch: "pages.spec.ts",
    },
  ],
  // Its own ports, so it never talks to a Kaghaz that is already running.
  webServer: [
    {
      command: "uv run --frozen --no-sync python -m tests.e2e.serve",
      cwd: "../api",
      env: {
        E2E_API_PORT: new URL(API_URL).port,
        E2E_WEB_ORIGIN: WEB_URL,
        E2E_NOTICE_PDF: NOTICE_PDF,
        PYTHONUTF8: "1",
      },
      url: `${API_URL}/healthz`,
      timeout: 180_000,
      gracefulShutdown: { signal: "SIGTERM", timeout: 20_000 },
    },
    {
      command: `node node_modules/next/dist/bin/next start --port ${new URL(WEB_URL).port}`,
      url: WEB_URL,
    },
  ],
});
