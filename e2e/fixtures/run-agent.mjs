// Runs the agent for the e2e suite and keeps a copy of everything it prints.
//
//   node e2e/fixtures/run-agent.mjs <logfile>
//
// The log is truncated at start; stdout and stderr go to the file and to this
// process's own streams. The exit code is the agent's. When the runner stops
// this process, the agent's whole process tree (uv, uvicorn, python) is stopped
// with it, so no server is left on port 8123.
import { spawn, spawnSync } from "node:child_process";
import { createWriteStream, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const logFile = process.argv[2];
if (!logFile) {
  console.error("usage: node e2e/fixtures/run-agent.mjs <logfile>");
  process.exit(2);
}

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
mkdirSync(dirname(resolve(logFile)), { recursive: true });
const log = createWriteStream(resolve(logFile), { flags: "w" });

const child = spawn("uv", ["run", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8123"], {
  cwd: join(root, "agent"),
  stdio: ["ignore", "pipe", "pipe"],
  windowsHide: true,
});

child.stdout.on("data", (chunk) => {
  log.write(chunk);
  process.stdout.write(chunk);
});
child.stderr.on("data", (chunk) => {
  log.write(chunk);
  process.stderr.write(chunk);
});

let done = false;
function stopChild() {
  if (child.exitCode !== null || child.pid === undefined) return;
  if (process.platform === "win32") {
    spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  } else {
    child.kill("SIGTERM");
  }
}

for (const signal of ["SIGINT", "SIGTERM", "SIGBREAK"]) {
  process.on(signal, () => {
    stopChild();
    process.exit(0);
  });
}
process.on("exit", stopChild);

child.on("error", (error) => {
  console.error(`could not start the agent: ${error.message}`);
  process.exit(1);
});
child.on("close", (code) => {
  if (done) return;
  done = true;
  log.end(() => process.exit(code ?? 1));
});
