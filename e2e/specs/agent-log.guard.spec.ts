import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";
import { FORBIDDEN_LOG_LINES } from "../lib/forbidden-log-lines.mjs";

const LOG_FILE = resolve(".playwright-mcp/e2e-agent.log");

// Plays after the offline and stub projects, so the log holds a whole run.
test("guard.agent log holds no forbidden line", () => {
  let text: string;
  try {
    text = readFileSync(LOG_FILE, "utf8");
  } catch {
    throw new Error(`The agent log is missing: ${LOG_FILE}`);
  }
  expect(text.trim().length, `The agent log is empty: ${LOG_FILE}`).toBeGreaterThan(0);

  const offending = text
    .split(/\r?\n/)
    .map((line, index) => ({ line, number: index + 1 }))
    .filter(({ line }) => FORBIDDEN_LOG_LINES.some((pattern) => line.includes(pattern)));
  const quoted = offending.map(({ line, number }) => `  line ${number}: ${line}`).join("\n");
  expect(offending, `Forbidden lines in ${LOG_FILE}:\n${quoted}`).toEqual([]);
});
