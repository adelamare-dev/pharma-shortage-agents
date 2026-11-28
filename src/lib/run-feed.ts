// Reads a run timeline as a vertical feed: one row per causal column, the
// actor behind each step, and the state of the run. Pure: it derives from the
// timeline it receives and imports nothing but the reducer's types.

import { LANE_ORDER, type Lane, type Timeline, type TimelineCell } from "@/lib/timeline-reducer";

export type Actor = "llm" | "code" | "guard" | "you";

const LLM_LANES: readonly Lane[] = ["supervisor", "substitution", "upstream"];

export function actorOf(lane: Lane): Actor {
  if (LLM_LANES.includes(lane)) return "llm";
  if (lane === "code") return "code";
  if (lane === "guard") return "guard";
  return "you";
}

// A step that hangs under a supervisor tool call is drawn one level in.
export type FeedItem = { cell: TimelineCell; depth: 0 | 1 };

// Agent steps of one column ran side by side. A code, guard or pharmacist
// step of that column follows on a row of its own: it acts on what the agent
// step returned, it does not run beside it.
// A row is named after its first cell: several rows may share a column.
export type FeedRow = { id: string; column: number; items: FeedItem[] };

export function feedRows(t: Timeline): FeedRow[] {
  const calls = new Set(
    t.cells.filter((c) => c.lane === "supervisor" && c.toolCallId !== undefined).map((c) => c.toolCallId),
  );
  const columns = [...new Set(t.cells.map((c) => c.column))].sort((a, b) => a - b);
  return columns.flatMap((column) => {
    const items: FeedItem[] = t.cells
      .filter((c) => c.column === column)
      .sort((a, b) => LANE_ORDER.indexOf(a.lane) - LANE_ORDER.indexOf(b.lane))
      .map((cell) => ({ cell, depth: cell.parentToolCallId && calls.has(cell.parentToolCallId) ? 1 : 0 }));
    const agents = items.filter((i) => actorOf(i.cell.lane) === "llm");
    const others = items.filter((i) => actorOf(i.cell.lane) !== "llm");
    const groups = [...(agents.length > 0 ? [agents] : []), ...others.map((i) => [i])];
    return groups.map((group) => ({ id: group[0].cell.id, column, items: group }));
  });
}

// A lane that only answered in the chat has model calls but no step. It is
// known only once the run has ended: until then its first step may still come.
export const modelOnlyLanes = (t: Timeline): Lane[] =>
  ["done", "failed"].includes(runState(t))
    ? LLM_LANES.filter((lane) => t.modelCalls.some((c) => c.lane === lane) && !t.cells.some((c) => c.lane === lane))
    : [];

// The step that carries an agent's model usage: its first step that is not a
// retry, or its first retry when it has nothing else.
export function usageHostId(rows: FeedRow[], lane: Lane): string | null {
  const cells = rows.flatMap((r) => r.items.map((i) => i.cell)).filter((c) => c.lane === lane);
  return (cells.find((c) => c.status !== "retry") ?? cells[0])?.id ?? null;
}

export type RunState = "idle" | "running" | "waiting" | "done" | "failed";

export function runState(t: Timeline): RunState {
  if (t.startedAt === null) return "idle";
  if (t.failedAt !== null) return "failed";
  if (t.awaitingResume) return "waiting";
  if (t.finishedAt !== null) return "done";
  return "running";
}
