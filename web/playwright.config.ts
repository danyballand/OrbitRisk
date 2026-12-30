import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 90000,
  expect: { timeout: 20000 },
  use: {
    channel: "chrome",
    screenshot: "only-on-failure",
    baseURL: process.env.ORBITRISK_TEST_URL ?? "http://127.0.0.1:8000",
    viewport: { width: 1360, height: 840 },
    launchOptions: { args: ["--enable-unsafe-swiftshader"] },
  },
});
