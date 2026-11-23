// Substrings that must never appear in the agent log of an e2e run. LangGraph
// warns "Deserializing unregistered type" when no allowlist is set and "Blocked
// deserialization of" when one is set and a type is missing from it: the agent
// has an allowlist, so the second is the one a regression would print. The
// third is printed when a resume still travels in `forwardedProps.command`
// instead of the standard `resume[]`.
export const FORBIDDEN_LOG_LINES = [
  "Deserializing unregistered type",
  "Blocked deserialization of",
  "forwardedProps.command.resume is deprecated",
];

// The lines of a log that hold a forbidden substring, with 1-based numbers.
export function findForbiddenLines(text) {
  return text
    .split(/\r?\n/)
    .map((line, index) => ({ number: index + 1, line }))
    .filter(({ line }) => FORBIDDEN_LOG_LINES.some((pattern) => line.includes(pattern)));
}
