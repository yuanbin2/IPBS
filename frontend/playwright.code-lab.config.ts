import { defineConfig, devices } from "@playwright/test";

// The interface preview is deliberately independent of Django and test accounts.
const port = process.env.CODE_LAB_PREVIEW_PORT || "5176";
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "./e2e",
  testMatch: "code-lab-*.spec.ts",
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 6_000 },
  reporter: "list",
  outputDir: "test-results/code-lab-runs",
  use: {
    ...devices["Desktop Chrome"],
    channel: (process.env.E2E_BROWSER_CHANNEL || "msedge") as "msedge" | "chrome",
    viewport: { width: 1440, height: 1000 },
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [{
    command: `npm run dev -- --host 127.0.0.1 --port ${port} --strictPort`,
    url: `${baseURL}/blog/code-lab/preview`,
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  }, {
    command: "npm --prefix ../code-lab-runtime run build && npm --prefix ../code-lab-runtime start",
    url: "http://127.0.0.1:5175/config.json",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  }],
});
