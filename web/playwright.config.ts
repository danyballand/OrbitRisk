import { defineConfig } from "@playwright/test";

const smoke = process.env.ORBITRISK_SMOKE === "1";
const smokeURL = "http://127.0.0.1:8765";

export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 90000,
  expect: { timeout: 20000 },
  webServer: smoke
    ? {
        command:
          "python -m uvicorn orbitrisk.api.main:app --host 127.0.0.1 --port 8765",
        cwd: "..",
        url: smokeURL + "/map/",
        env: {
          ORBITRISK_ENV: "local",
          ORBITRISK_API_KEYS: "dev-orbitrisk-key",
          ORBITRISK_LOCAL_WORLD: "1",
        },
      }
    : undefined,
  use: {
    channel: smoke ? undefined : "chrome",
    screenshot: "only-on-failure",
    baseURL: smoke
      ? smokeURL
      : (process.env.ORBITRISK_TEST_URL ?? "http://127.0.0.1:8000"),
    viewport: { width: 1360, height: 840 },
    launchOptions: { args: ["--enable-unsafe-swiftshader"] },
  },
});
