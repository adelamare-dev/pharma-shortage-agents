// Substrings that must never appear in the agent log of an e2e run. LangGraph
// warns "Deserializing unregistered type" when no allowlist is set and "Blocked
// deserialization of" when one is set and a type is missing from it: the agent
// has an allowlist, so the second is the one a regression would print.
export const FORBIDDEN_LOG_LINES = [
  "Deserializing unregistered type",
  "Blocked deserialization of",
];
