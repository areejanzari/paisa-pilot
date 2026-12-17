import { defineConfig, devices } from "@playwright/test";

// Browser checks, run on this computer only (not in CI). They need the API in demo mode on
// :8000 and the site on :3000; an already-running `npm run dev` is reused.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  // next dev compiles each page the first time it is opened, which can take a while.
  timeout: 90_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: "http://localhost:3000",
    ...devices["Desktop Chrome"],
    colorScheme: "dark",
  },
  projects: [{ name: "chromium" }],
  webServer: {
    command: "npm run dev",
    url: "http://localhost:3000",
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
