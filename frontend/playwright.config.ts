import { defineConfig, devices } from "@playwright/test"
import nextEnv from "@next/env"

nextEnv.loadEnvConfig(process.cwd())

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: "http://localhost:3100",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: "node e2e/mock-backend.mjs",
      url: "http://127.0.0.1:18100/health",
      reuseExistingServer: false,
    },
    {
      command: "npm run dev -- --hostname localhost --port 3100",
      url: "http://localhost:3100/favicon.ico",
      reuseExistingServer: false,
      env: {
        BACKEND_URL: "http://127.0.0.1:18100",
      },
    },
  ],
  projects: [
    {
      name: "setup",
      testMatch: /global\.setup\.ts/,
    },
    {
      name: "chromium",
      testMatch: /chat-tools\.spec\.ts/,
      use: {
        ...devices["Desktop Chrome"],
        storageState: "playwright/.clerk/user.json",
      },
      dependencies: ["setup"],
    },
  ],
})
