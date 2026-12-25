import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60000,
  workers: 1,
  use: {
    baseURL: process.env.DASHBOARD_URL || "http://127.0.0.1:5073",
    channel: process.env.CHROME_CHANNEL || "chrome",
  },
  expect: {timeout: 15000},
});
