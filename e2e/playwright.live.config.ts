import { defineConfig } from "@playwright/test";
import base from "../playwright.config";

// The live scenarios run against a `pnpm demo` already started with a real
// MISTRAL_API_KEY, so this config starts no server.
export default defineConfig({
  ...base,
  testDir: "specs",
  // One test plays a whole scenario file. A live scenario can chain several
  // model runs of up to a few minutes each, so a file needs well over the 5
  // minutes of the stub project: allow 60 minutes.
  timeout: 3_600_000,
  webServer: undefined,
  projects: base.projects?.filter((p) => p.name === "live"),
});
