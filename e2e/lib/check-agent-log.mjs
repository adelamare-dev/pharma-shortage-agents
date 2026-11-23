// Checks one agent log file against FORBIDDEN_LOG_LINES, the list `pnpm e2e`
// applies through specs/agent-log.guard.spec.ts. Usable on any log: the stub
// stack's agent.log, a `pnpm demo` log. Plain Node, no dependency.
//
//   node e2e/lib/check-agent-log.mjs <logfile>
//
// Exit 0: no forbidden line. Exit 1: forbidden lines (quoted with their
// numbers on stderr). Exit 2: no argument, or the file is missing or empty.
import { readFileSync } from "node:fs";
import { findForbiddenLines } from "./forbidden-log-lines.mjs";

const file = process.argv[2];
if (!file) {
  console.error("Usage: node e2e/lib/check-agent-log.mjs <logfile>");
  process.exit(2);
}

let text;
try {
  text = readFileSync(file, "utf8");
} catch {
  console.error(`The agent log is missing: ${file}`);
  process.exit(2);
}
if (text.trim().length === 0) {
  console.error(`The agent log is empty: ${file}`);
  process.exit(2);
}

const offending = findForbiddenLines(text);
if (offending.length > 0) {
  console.error(`Forbidden lines in ${file}:`);
  for (const { number, line } of offending) console.error(`  line ${number}: ${line}`);
  process.exit(1);
}
console.log(`${file}: no forbidden line (${text.split(/\r?\n/).length} lines checked)`);
