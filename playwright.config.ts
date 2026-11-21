import { resolve } from "node:path";
import { defineConfig } from "@playwright/test";

// The stack is the one e2e/fixtures/stack.mjs starts: the Mistral stub, the
// agent pointed at it with a fake key, then the built web app (`pnpm build`).
const server = { reuseExistingServer: false, timeout: 120_000 };

export default defineConfig({
  testDir: "e2e/specs",
  // The stub's answer queue is shared, so tests run one at a time.
  workers: 1,
  fullyParallel: false,
  timeout: 300_000,
  use: {
    baseURL: "http://localhost:3000",
    viewport: { width: 1280, height: 720 },
  },
  projects: [
    { name: "offline", grep: /offline\./ },
    { name: "stub", grep: /stub\./ },
    { name: "live", grep: /live\./ },
    // Reads the agent log once the other projects are done.
    { name: "agent-log", grep: /(^|\s)guard\./, dependencies: ["offline", "stub"] },
  ],
  webServer: [
    {
      command: "node e2e/fixtures/mistral-stub.mjs --port 8790",
      url: "http://127.0.0.1:8790/__health",
      ...server,
    },
    {
      command: "node e2e/fixtures/run-agent.mjs .playwright-mcp/e2e-agent.log",
      env: {
        MISTRAL_BASE_URL: "http://127.0.0.1:8790/v1",
        MISTRAL_API_KEY: "stub-key",
        PYTHONUNBUFFERED: "1",
        // The frozen two-snapshot fixture, not the data collected each month.
        SNAPSHOT_ROOT: resolve("e2e/fixtures/snapshots"),
        CASES_FILE: resolve("e2e/fixtures/cases.json"),
      },
      url: "http://127.0.0.1:8123/health",
      ...server,
    },
    {
      command: "pnpm start",
      url: "http://localhost:3000",
      ...server,
    },
  ],
});
