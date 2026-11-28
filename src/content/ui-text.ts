import { brand } from "@/content/brand";
import type { Signal } from "@/types/shortage";

export const welcomeTitle = "Ask about a drug shortage.";

export const chatTitle = `${brand.product} AI`;

export const assistantInstructions = `You are the ${brand.product} AI assistant. Demo, not for clinical use. Answer only from tool results; never state a figure of your own.`;

export const navItems = [{ name: "Signals", href: "/" }] as const;

export const signalsPanelText = {
  title: "Signals",
  subtitle: "Drug shortage signals",
  loading: "Loading signals…",
  error: "Signals could not be loaded.",
  analyze: "Analyze",
  mitm: "MITM",
  synthetic: "synthetic",
  demoCase: "demo case",
} as const;

export const localhostHintText = (port: string) =>
  `Open http://localhost:${port || "3000"}`;

export const noChangeText = (since: string) => `No change since ${since}.`;

export const signalWindowText = (since: string, snapshotDate: string) =>
  `BDPM ${since} → ${snapshotDate}`;

// Window signals and pinned demo cases are counted apart: the pinned rows can fall
// outside the date window shown next to the count.
export const signalCountText = (
  windowCount: number,
  demoCaseCount: number,
  substanceCount: number,
) => {
  const parts = [
    `${windowCount} ${windowCount === 1 ? "signal" : "signals"}`,
    `${substanceCount} ${substanceCount === 1 ? "substance" : "substances"}`,
  ];
  if (demoCaseCount > 0) {
    parts.push(`${demoCaseCount} ${demoCaseCount === 1 ? "demo case" : "demo cases"}`);
  }
  return parts.join(" · ");
};

export const groupCountText = (signals: number, holders: number) =>
  `${signals} ${signals === 1 ? "signal" : "signals"} · ${holders} ${holders === 1 ? "holder" : "holders"}`;

export const alternativesText = (count: number) =>
  `${count} ${count === 1 ? "alternative" : "alternatives"}`;

export const presentationText = (cip13: string | null) =>
  cip13 ? `CIP13 ${cip13}` : "All presentations";

export const unknownSpecialtyText = (cis: string) => `CIS ${cis}`;

// The message the Analyze button sends to the chat.
export const analyzeMessage = (cis: string) =>
  `Analyze the shortage of CIS ${cis}.`;

export const signalKindLabels = {
  new_shortage: "New shortage",
  new_tension: "New tension",
  discontinued: "Discontinued",
  back_in_stock: "Back in stock",
  status_change: "Status change",
  removed: "No longer listed",
} as const;

// A pinned demo case older than the window was not a change in it: plain status wording.
export const pinnedSignalKindLabels = {
  ...signalKindLabels,
  new_shortage: "Shortage",
  new_tension: "Tension",
} as const;

export const signalStatusLabels: Record<number, string> = {
  1: "Shortage",
  2: "Tension",
  3: "Discontinued",
  4: "Back in stock",
};

const statusLabel = (status: number) =>
  signalStatusLabels[status] ?? `Status ${status}`;

// The kind column of a signal row: a status change names both statuses, a removed row
// names its last status, anything else keeps the kind label.
export const signalKindText = (
  signal: Pick<Signal, "kind" | "status" | "previousStatus" | "updated">,
  since: string,
): string => {
  if (signal.kind === "removed") {
    return `${signalKindLabels.removed} (was ${statusLabel(signal.status)})`;
  }
  if (signal.previousStatus !== undefined) {
    return `${statusLabel(signal.previousStatus)} → ${statusLabel(signal.status)}`;
  }
  const labels = signal.updated < since ? pinnedSignalKindLabels : signalKindLabels;
  return labels[signal.kind];
};

export const sourceFooterText = (sourceUpdated: string | null) =>
  `Source: Base de données publique des médicaments, updated ${sourceUpdated ?? "unknown"}, Licence Ouverte (Etalab). Not endorsed by ANSM. Demo, not for clinical use.`;

// The receipt that stays in the thread once the plan card is answered.
export const approvalReceiptText = {
  rejected: "Rejected",
  approved: (count: number) =>
    `Approved by you · ${count} ${count === 1 ? "effect" : "effects"}`,
} as const;

export const planCardText = {
  title: "Substitution plan",
  priority: "Priority",
  effects: "Effects applied on approval",
  sources: "Source",
  approve: "Approve selected",
  reject: "Reject plan",
  escalation: "Escalation",
} as const;

const usdText = (v: number | null) =>
  v === null ? "cost unavailable" : v < 0.0001 ? "< $0.0001" : `$${v.toFixed(4)}`;

export const timelineText = {
  tabSignals: "Signals",
  tabRun: "Run",
  empty: "No run yet. Analyze a signal to see the agents work.",
  noSteps: "No agent step in this run yet.",
  lanes: {
    supervisor: "Supervisor",
    substitution: "Substitution sub-agent",
    upstream: "Upstream sub-agent",
    code: "Code (no LLM)",
    guard: "Figure guard",
    pharmacist: "Pharmacist (you)",
  },
  tools: {
    assess_substitution: "Delegates the substitution check",
    request_approval: "Asks you to approve the plan",
    get_shortage: "Reads the shortage record",
    list_alternatives: "Lists same-substance alternatives",
  },
  waiting: "Waiting for approval…",
  approved: (n: number, shown: number) => `Approved ${n}/${shown} effects`,
  rejected: "Rejected",
  refused: "Refused by code",
  retry: (s: number) => `Rate-limited · retried after ${s} s`,
  failed: "Failed",
  checksPlan: "Checks the plan against the data",
  code: {
    priority: (p: string) => `Ranks priority · ${p}`,
    find_alternatives: (available: number, total: number) =>
      `Finds same-substance alternatives · ${available} available of ${total}`,
  },
  guard: {
    ok: (n: number) => `${n}/${n} figures traced to data`,
    retry: (failed: number) => `${failed} figure(s) not in the data · asked again`,
    marked: (failed: number) => `${failed} figure(s) marked unverified`,
  },
  duration: (ms: number) => `${(ms / 1000).toFixed(1)} s`,
  laneUsage: (models: string, calls: number, input: number, output: number, usd: number | null) =>
    `${models} · ${calls} ${calls === 1 ? "call" : "calls"} · ${input} in · ${output} out · ${usdText(usd)}`,
  runTotal: (input: number, output: number, usd: number | null) =>
    `Run total · ${input} in · ${output} out · ${usdText(usd)}`,
  actors: { llm: "LLM", code: "Code", guard: "Guard", you: "You" },
  state: { idle: "", running: "Running…", waiting: "Waiting for you", done: "Done", failed: "Failed" },
  answersInChat: "Answers in the chat",
  showDetails: "Show details",
  hideDetails: "Hide details",
  modelCall: (model: string, input: number, output: number, usd: number | null) =>
    `${model} · ${input} in · ${output} out · ${usdText(usd)}`,
  agentTotal: "This agent",
  viewInRun: "View in Run",
  reviewPlan: "Review the plan",
} as const;

export const figureCheckText = {
  unverified: "unverified",
} as const;

export const provenanceText = (source: string, date: string) => `from ${source} · BDPM ${date}`;
