import { expect, test } from "@playwright/test";
import { actorOf, feedRows, modelOnlyLanes, runState, usageHostId } from "../../src/lib/run-feed";
import {
  EMPTY_TIMELINE,
  LANE_ORDER,
  reduceTimeline,
  type Timeline,
  type TimelineInput,
  type TimelineStep,
} from "../../src/lib/timeline-reducer";

// The titles start with "offline." so the offline project plays them.
const fold = (inputs: TimelineInput[], from: Timeline = EMPTY_TIMELINE): Timeline =>
  inputs.reduce(reduceTimeline, from);

const step = (lane: TimelineStep["lane"], tech: string, parent: string | null, extra: Partial<TimelineStep> = {}): TimelineStep => ({
  lane,
  kind: "tool",
  tech,
  parentToolCallId: parent,
  data: {},
  ...extra,
});

const interrupted = (): Timeline =>
  fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", parentMessageId: "M", at: 10 },
    { type: "step", step: step("substitution", "get_shortage", "A"), at: 20 },
    { type: "step", step: step("substitution", "list_alternatives", "A"), at: 30 },
    { type: "tool_result", toolCallId: "A", content: "{}", at: 40 },
    { type: "tool_start", toolCallId: "B", name: "request_approval", parentMessageId: "N", at: 50 },
    { type: "run_finished", outcome: "interrupt", interruptReason: "request_approval", at: 60 },
  ]);

const resumed = (): Timeline => reduceTimeline(interrupted(), { type: "run_started", resume: true, at: 100 });

test("offline.run-feed rows follow the column order and nest subagent steps", () => {
  const rows = feedRows(interrupted());
  expect(rows.map((r) => r.items.map((i) => i.cell.tech))).toEqual([
    ["assess_substitution"], ["get_shortage"], ["list_alternatives"],
    ["request_approval"], ["request_approval"], ["approval"],
  ]);
  expect(rows.map((r) => r.items[0].depth)).toEqual([0, 1, 1, 0, 0, 0]);
});

test("offline.run-feed two tool calls of one message share a row", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", parentMessageId: "M", at: 1 },
    { type: "tool_start", toolCallId: "B", name: "assess_upstream", parentMessageId: "M", at: 2 },
  ]);
  const rows = feedRows(t);
  expect(rows).toHaveLength(1);
  expect(rows[0].items.map((i) => i.cell.toolCallId)).toEqual(["A", "B"]);
});

test("offline.run-feed a code step of the same column follows the agent step on its own row", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", parentMessageId: "M", at: 1 },
    { type: "step", step: step("substitution", "get_shortage", "A"), at: 2 },
    { type: "step", step: step("code", "priority", "A", { kind: "code" }), at: 3 },
  ]);
  const rows = feedRows(t);
  expect(rows.map((r) => r.items.map((i) => i.cell.tech))).toEqual([["assess_substitution"], ["get_shortage"], ["priority"]]);
  expect(rows[1].column).toBe(rows[2].column);
  expect(rows[2].items[0].depth).toBe(1);
  expect(new Set(rows.map((r) => r.id)).size).toBe(rows.length);
});

test("offline.run-feed maps the six lanes to four actors", () => {
  expect(LANE_ORDER.map(actorOf)).toEqual(["llm", "llm", "llm", "code", "guard", "you"]);
});

test("offline.run-feed a finished lane with model calls and no cell is model-only", () => {
  const model = { type: "step", at: 1, step: { lane: "supervisor", kind: "model", tech: "ministral-14b-2512", parentToolCallId: null, data: { input: 1, output: 1, costUsd: 0 } } } as const;
  const chatOnly = fold([{ type: "run_started", resume: false, at: 0 }, model]);
  // A model call that precedes the lane's first step is not an answer in the chat yet.
  expect(modelOnlyLanes(chatOnly)).toEqual([]);
  expect(modelOnlyLanes(reduceTimeline(chatOnly, { type: "run_finished", outcome: "success", at: 2 }))).toEqual(["supervisor"]);
  // A failed run draws its own failure step on the supervisor lane.
  expect(modelOnlyLanes(reduceTimeline(chatOnly, { type: "run_failed", at: 2 }))).toEqual([]);
  expect(modelOnlyLanes(reduceTimeline(interrupted(), model))).toEqual([]);
});

const retry = (): TimelineStep => step("supervisor", "retry", null, { kind: "retry" });

test("offline.run-feed usage sits on the first step of the lane that is not a retry", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "step", step: retry(), at: 1 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", parentMessageId: "M", at: 2 },
    { type: "step", step: step("substitution", "get_shortage", "A"), at: 3 },
  ]);
  const rows = feedRows(t);
  const host = t.cells.find((c) => c.tech === "assess_substitution");
  expect(t.cells.find((c) => c.kind === "retry")?.lane).toBe("supervisor");
  expect(usageHostId(rows, "supervisor")).toBe(host?.id);
  expect(usageHostId(rows, "substitution")).toBe(t.cells.find((c) => c.tech === "get_shortage")?.id);
  expect(usageHostId(rows, "guard")).toBeNull();
});

test("offline.run-feed usage falls back to the retry step when it is the only one of the lane", () => {
  const t = fold([{ type: "run_started", resume: false, at: 0 }, { type: "step", step: retry(), at: 1 }]);
  expect(usageHostId(feedRows(t), "supervisor")).toBe(t.cells[0].id);
});

test("offline.run-feed run state across a run", () => {
  expect(runState(EMPTY_TIMELINE)).toBe("idle");
  expect(runState(fold([{ type: "run_started", resume: false, at: 0 }]))).toBe("running");
  expect(runState(interrupted())).toBe("waiting");
  expect(runState(resumed())).toBe("running");
  expect(runState(fold([{ type: "run_finished", outcome: "success", at: 200 }], resumed()))).toBe("done");
  expect(runState(fold([{ type: "run_failed", at: 200 }], resumed()))).toBe("failed");
});
