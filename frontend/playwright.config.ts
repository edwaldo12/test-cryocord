import { defineConfig, devices } from "@playwright/test";

/**
 * E2E config. Assumes the stack is already running (see README): backend on
 * :8000, frontend on :3000, mock-providers on :9100. Override the frontend URL
 * with E2E_BASE_URL.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  retries: 1,
  reporter: "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
