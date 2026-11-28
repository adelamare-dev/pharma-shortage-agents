import { expect, test } from "@playwright/test";
import {
  EMPTY_TIMELINE,
  LANE_ORDER,
  RUN_FAILED_TECH,
  durationMs,
  laneUsage,
  parseTimelineStep,
  reduceTimeline,
  runUsage,
  type Lane,
  type Timeline,
  type TimelineInput,
  type TimelineStep,
} from "../../src/lib/timeline-reducer";

// The titles start with "offline." so the offline project plays them.
const fold = (inputs: TimelineInput[], from: Timeline = EMPTY_TIMELINE): Timeline =>
  inputs.reduce(reduceTimeline, from);

const lanesOf = (t: Timeline): Lane[] =>
  LANE_ORDER.filter((lane) => t.cells.some((c) => c.lane === lane));
const cell = (t: Timeline, lane: Lane) => {
  const found = t.cells.find((c) => c.lane === lane);
  if (!found) throw new Error(`no cell in lane ${lane}`);
  return found;
};
const byCall = (t: Timeline, toolCallId: string) => {
  const found = t.cells.find((c) => c.toolCallId === toolCallId);
  if (!found) throw new Error(`no cell for ${toolCallId}`);
  return found;
};
const colOf = (t: Timeline, toolCallId: string) => byCall(t, toolCallId).column;
const statuses = (t: Timeline) => t.cells.map((c) => c.status);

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

test("offline.timeline a nominal run fills supervisor, substitution and pharmacist lanes", () => {
  const t = interrupted();
  expect(lanesOf(t)).toEqual(["supervisor", "substitution", "code", "pharmacist"]);
  expect(cell(t, "pharmacist").status).toBe("waiting");
  expect(cell(t, "pharmacist").endedAt).toBeNull();
  expect(t.awaitingResume).toBe(true);
  expect(byCall(t, "B").status).toBe("running");
});

test("offline.timeline a resume continues the interrupted run", () => {
  const before = resumed();
  expect(before.awaitingResume).toBe(false);
  expect(before.cells.length).toBe(interrupted().cells.length);
  const t = reduceTimeline(before, {
    type: "tool_result",
    toolCallId: "B",
    content: '{"outcome":"approved","approved":["prescriber_note"],"declined":[]}',
    at: 120,
  });
  expect(cell(t, "pharmacist")).toMatchObject({ status: "ok", data: { approved: 1, shown: 1 }, endedAt: 120 });
  expect(byCall(t, "B")).toMatchObject({ status: "ok", endedAt: 120 });
  expect(t.cells.length).toBeGreaterThan(3);
});

test("offline.timeline a new prompt after an interrupt starts afresh", () => {
  const t = reduceTimeline(interrupted(), { type: "run_started", resume: false, at: 200 });
  expect(t.cells).toEqual([]);
  expect(t.awaitingResume).toBe(false);
  expect(t.startedAt).toBe(200);
});

test("offline.timeline a resume without a pending interrupt starts afresh", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 5 },
    { type: "run_started", resume: true, at: 9 },
  ]);
  expect(t.cells).toEqual([]);
  expect(t.startedAt).toBe(9);
});

test("offline.timeline a refused plan shows in the code lane", () => {
  const reason = "not a same-substance alternative: 12345678";
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "B", name: "request_approval", at: 10 },
    { type: "tool_result", toolCallId: "B", content: JSON.stringify({ outcome: "refused", reason }), at: 20 },
  ]);
  expect(cell(t, "code")).toMatchObject({
    kind: "code",
    tech: "request_approval",
    status: "refused",
    data: { reason },
    startedAt: 20,
    endedAt: 20,
  });
  expect(cell(t, "code").column).toBeGreaterThan(colOf(t, "B"));
  expect(byCall(t, "B").status).toBe("ok");
});

test("offline.timeline a rejection marks the pharmacist lane", () => {
  const t = reduceTimeline(resumed(), {
    type: "tool_result",
    toolCallId: "B",
    content: '{"outcome":"rejected","approved":[],"declined":["prescriber_note"]}',
    at: 120,
  });
  expect(cell(t, "pharmacist")).toMatchObject({ status: "rejected", endedAt: 120 });
});

test("offline.timeline a receipt that cannot be read only closes the tool cell", () => {
  for (const content of ["not json", '{"outcome":"mystery"}', "[]", "null"]) {
    const t = reduceTimeline(resumed(), { type: "tool_result", toolCallId: "B", content, at: 120 });
    expect(byCall(t, "B")).toMatchObject({ status: "ok", endedAt: 120 });
    expect(cell(t, "pharmacist")).toMatchObject({ status: "waiting", endedAt: null });
    expect(t.cells.length).toBe(interrupted().cells.length);
  }
});

test("offline.timeline a replayed tool start adds no cell", () => {
  const once = interrupted();
  const twice = reduceTimeline(once, { type: "tool_start", toolCallId: "B", name: "request_approval", at: 70 });
  expect(twice).toEqual(once);
});

test("offline.timeline a result for an unknown call is ignored", () => {
  const once = interrupted();
  const t = reduceTimeline(once, { type: "tool_result", toolCallId: "nope", content: "{}", at: 70 });
  expect(t).toEqual(once);
});

test("offline.timeline a step's duration runs to the next step of its lane", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 500 },
    { type: "step", step: step("substitution", "get_shortage", "A"), at: 1000 },
    { type: "step", step: step("substitution", "list_alternatives", "A"), at: 1600 },
  ]);
  const subs = t.cells.filter((c) => c.lane === "substitution");
  expect(durationMs(subs[0])).toBe(600);
  expect(durationMs(subs[1])).toBeNull();
});

test("offline.timeline code and guard steps are instant", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 5 },
    { type: "step", step: step("code", "priority", "A", { kind: "code", data: { priority: "HIGH" } }), at: 10 },
    { type: "step", step: step("code", "find_alternatives", "A", { kind: "code" }), at: 40 },
    { type: "step", step: step("guard", "figure_guard", null, { kind: "guard", data: { outcome: "ok" } }), at: 50 },
  ]);
  const codes = t.cells.filter((c) => c.lane === "code");
  expect(codes.map((c) => c.endedAt)).toEqual([10, 40]);
  expect(codes.map(durationMs)).toEqual([null, null]);
  expect(cell(t, "guard").endedAt).toBe(50);
  expect(durationMs(cell(t, "guard"))).toBeNull();
});

test("offline.timeline the parent result closes its open steps", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 5 },
    { type: "step", step: step("substitution", "get_shortage", "A"), at: 10 },
    { type: "tool_result", toolCallId: "A", content: "{}", at: 90 },
  ]);
  expect(durationMs(cell(t, "substitution"))).toBe(80);
});

test("offline.timeline the parent result keeps the status of its open steps", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 5 },
    { type: "step", step: step("guard", "g", "A", { kind: "guard", data: { outcome: "marked" } }), at: 10 },
    { type: "step", step: step("code", "r", "A", { kind: "retry" }), at: 11 },
    { type: "tool_result", toolCallId: "A", content: "{}", at: 90 },
  ]);
  expect(cell(t, "guard")).toMatchObject({ status: "unverified", endedAt: 10 });
  expect(cell(t, "code")).toMatchObject({ status: "retry", endedAt: 11 });
  expect(byCall(t, "A").status).toBe("ok");
});

test("offline.timeline step statuses follow the kind and the guard outcome", () => {
  const status = (s: TimelineStep) =>
    fold([{ type: "run_started", resume: false, at: 0 }, { type: "step", step: s, at: 1 }]).cells[0].status;
  expect(status(step("code", "x", null, { kind: "retry" }))).toBe("retry");
  expect(status(step("guard", "g", null, { kind: "guard", data: { outcome: "retry" } }))).toBe("retry");
  expect(status(step("guard", "g", null, { kind: "guard", data: { outcome: "marked" } }))).toBe("unverified");
  expect(status(step("guard", "g", null, { kind: "guard", data: { outcome: "ok" } }))).toBe("ok");
  expect(status(step("guard", "g", null, { kind: "guard" }))).toBe("ok");
  expect(status(step("code", "find_alternatives", null, { kind: "code" }))).toBe("ok");
});

test("offline.timeline tool calls of one model message share a column", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "X", name: "assess_substitution", parentMessageId: "M", at: 1 },
    { type: "tool_start", toolCallId: "Y", name: "assess_substitution", parentMessageId: "M", at: 2 },
    { type: "tool_start", toolCallId: "Z", name: "request_approval", parentMessageId: "N", at: 3 },
  ]);
  expect(colOf(t, "X")).toBe(colOf(t, "Y"));
  expect(colOf(t, "Z")).toBeGreaterThan(colOf(t, "X"));
});

test("offline.timeline steps of two parallel parents share columns", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "X", name: "assess_substitution", parentMessageId: "M", at: 1 },
    { type: "tool_start", toolCallId: "Y", name: "assess_other", parentMessageId: "M", at: 2 },
    { type: "step", step: step("substitution", "x1", "X"), at: 10 },
    { type: "step", step: step("upstream", "y1", "Y"), at: 11 },
    { type: "step", step: step("substitution", "x2", "X"), at: 12 },
  ]);
  const c = colOf(t, "X");
  const col = (tech: string) => t.cells.find((cl) => cl.tech === tech)!.column;
  expect([col("x1"), col("y1"), col("x2")]).toEqual([c + 1, c + 1, c + 2]);
});

test("offline.timeline a step without a known parent takes the next column", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "X", name: "assess_substitution", at: 1 },
    { type: "step", step: step("guard", "figure_guard", null, { kind: "guard" }), at: 2 },
  ]);
  expect(cell(t, "guard").column).toBe(colOf(t, "X") + 1);
});

test("offline.timeline a failure closes open cells in error", () => {
  const t = reduceTimeline(interrupted(), { type: "run_failed", at: 300 });
  expect(statuses(t)).not.toContain("running");
  expect(statuses(t)).not.toContain("waiting");
  expect(t.cells.every((c) => c.endedAt !== null)).toBe(true);
  expect(byCall(t, "B").status).toBe("error");
});

test("offline.timeline a failure with nothing open adds a supervisor error", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "run_failed", at: 5 },
  ]);
  expect(t.cells).toHaveLength(1);
  expect(t.cells[0]).toMatchObject({ lane: "supervisor", status: "error", tech: RUN_FAILED_TECH, startedAt: 5, endedAt: 5 });
});

test("offline.timeline two failures reported at the same instant give one error cell", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "run_failed", at: 5 },
    { type: "run_failed", at: 5 },
  ]);
  expect(t.cells).toHaveLength(1);
});

test("offline.timeline two failures reported 10 ms apart give one error cell", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "run_failed", at: 5 },
    { type: "run_failed", at: 15 },
  ]);
  expect(t.cells).toHaveLength(1);
  expect(t.failedAt).toBe(5);
});

test("offline.timeline a failure 5 s after a recorded one is recorded again", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "run_failed", at: 5 },
    { type: "run_failed", at: 5005 },
  ]);
  expect(t.cells).toHaveLength(2);
  expect(t.failedAt).toBe(5005);
});

test("offline.timeline a fresh run forgets the previous failure", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "run_failed", at: 5 },
    { type: "run_started", resume: false, at: 6 },
    { type: "run_failed", at: 7 },
  ]);
  expect(t.cells).toHaveLength(1);
  expect(t.cells[0]).toMatchObject({ startedAt: 7 });
});

test("offline.timeline a finished run closes every open cell", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 5 },
    { type: "step", step: step("substitution", "get_shortage", "A"), at: 6 },
    { type: "run_finished", outcome: "success", at: 50 },
  ]);
  expect(t.cells.every((c) => c.endedAt === 50)).toBe(true);
  expect(t.awaitingResume).toBe(false);
});

test("offline.timeline an interrupt for another reason ends the run", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 5 },
    { type: "run_finished", outcome: "interrupt", interruptReason: "other", at: 50 },
  ]);
  expect(t.awaitingResume).toBe(false);
  expect(t.cells.every((c) => c.endedAt === 50)).toBe(true);
  expect(lanesOf(t)).toEqual(["supervisor"]);
});

test("offline.timeline cell ids are unique and deterministic", () => {
  const ids = interrupted().cells.map((c) => c.id);
  expect(new Set(ids).size).toBe(ids.length);
  expect(interrupted().cells.map((c) => c.id)).toEqual(ids);
});

test("offline.timeline reducing leaves the received state untouched", () => {
  const deepFreeze = <T>(value: T): T => {
    if (value && typeof value === "object") {
      Object.values(value).forEach(deepFreeze);
      Object.freeze(value);
    }
    return value;
  };
  const state = deepFreeze(interrupted());
  const copy = structuredClone(state);
  const inputs: TimelineInput[] = [
    { type: "run_started", resume: true, at: 100 },
    { type: "tool_start", toolCallId: "C", name: "assess_substitution", at: 101 },
    { type: "tool_result", toolCallId: "B", content: '{"outcome":"approved","approved":["a"],"declined":[]}', at: 102 },
    { type: "step", step: step("substitution", "x", "A"), at: 103 },
    { type: "run_finished", outcome: "success", at: 104 },
    { type: "run_failed", at: 105 },
  ];
  for (const input of inputs) reduceTimeline(state, input);
  expect(state).toEqual(copy);
});

test("offline.timeline ignores a malformed step", () => {
  expect(parseTimelineStep({ name: "subagent_step" })).toBeNull();
  expect(parseTimelineStep({ lane: "nowhere", kind: "tool", tech: "x", parentToolCallId: null, data: {} })).toBeNull();
  expect(parseTimelineStep({ lane: "pharmacist", kind: "tool", tech: "x", parentToolCallId: null, data: {} })).toBeNull();
  expect(parseTimelineStep({ lane: "code", kind: "other", tech: "x", parentToolCallId: null, data: {} })).toBeNull();
  expect(parseTimelineStep({ lane: "code", kind: "tool", tech: 3, parentToolCallId: null, data: {} })).toBeNull();
  expect(parseTimelineStep({ lane: "code", kind: "tool", tech: "x", parentToolCallId: 4, data: {} })).toBeNull();
  expect(parseTimelineStep({ lane: "code", kind: "tool", tech: "x", parentToolCallId: null, data: [] })).toBeNull();
  expect(parseTimelineStep({ lane: "code", kind: "tool", tech: "x", parentToolCallId: null, data: { a: {} } })).toBeNull();
  expect(parseTimelineStep(null)).toBeNull();
  expect(parseTimelineStep("text")).toBeNull();
});

test("offline.timeline accepts a well-formed step", () => {
  const value = {
    lane: "substitution",
    kind: "tool",
    tech: "get_shortage",
    parentToolCallId: "A",
    data: { args: "cis=1", n: 2, ok: true, none: null },
  };
  expect(parseTimelineStep(value)).toEqual(value);
  expect(parseTimelineStep({ ...value, parentToolCallId: null })).not.toBeNull();
});

const modelStep = (lane: TimelineStep["lane"], input: number, output: number, costUsd: number | null, tech = "ministral-14b-2512"): TimelineStep => ({
  lane,
  kind: "model",
  tech,
  parentToolCallId: null,
  data: { input, output, costUsd },
});

const usageRun = (steps: TimelineStep[]): Timeline =>
  fold([
    { type: "run_started", resume: false, at: 0 },
    ...steps.map((s, i): TimelineInput => ({ type: "step", step: s, at: 10 * (i + 1) })),
  ]);

test("offline.timeline run cost sums priced calls", () => {
  const t = usageRun([modelStep("supervisor", 10, 5, 0.0001), modelStep("substitution", 20, 8, 0.0002)]);
  const total = runUsage(t);
  expect(total.usd).toBeCloseTo(0.0003);
  expect(total).toMatchObject({ calls: 2, input: 30, output: 13, models: ["ministral-14b-2512"] });
  expect(laneUsage(t, "substitution")).toMatchObject({ calls: 1, input: 20, output: 8 });
});

test("offline.timeline run cost is null when one call is unpriced", () => {
  const t = usageRun([modelStep("supervisor", 10, 5, 0.0001), modelStep("supervisor", 1, 1, null, "other-model")]);
  expect(runUsage(t).usd).toBeNull();
  expect(runUsage(t).models).toEqual(["ministral-14b-2512", "other-model"]);
  expect(laneUsage(t, "code")).toEqual({ calls: 0, input: 0, output: 0, usd: 0, models: [] });
});

test("offline.timeline a model step adds no cell", () => {
  const t = usageRun([modelStep("supervisor", 10, 5, 0.0001)]);
  expect(t.cells).toHaveLength(0);
  expect(t.modelCalls).toHaveLength(1);
});

test("offline.timeline a model step closes the open sub-step of its lane", () => {
  const t = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "A", name: "assess_substitution", at: 10 },
    { type: "step", step: step("substitution", "get_shortage", "A"), at: 20 },
    { type: "step", step: modelStep("substitution", 3, 2, 0.0001), at: 35 },
  ]);
  const sub = cell(t, "substitution");
  expect(sub.endedAt).toBe(35);
  expect(t.cells.filter((c) => c.lane === "substitution")).toHaveLength(1);
});

test("offline.timeline model usage survives a resume and is cleared by a fresh run", () => {
  const paused = fold([
    { type: "run_started", resume: false, at: 0 },
    { type: "tool_start", toolCallId: "B", name: "request_approval", parentMessageId: "N", at: 5 },
    { type: "step", step: modelStep("supervisor", 10, 5, 0.0001), at: 10 },
    { type: "run_finished", outcome: "interrupt", interruptReason: "request_approval", at: 20 },
  ]);
  const resumed = reduceTimeline(paused, { type: "run_started", resume: true, at: 30 });
  expect(resumed.modelCalls).toHaveLength(1);
  const fresh = reduceTimeline(resumed, { type: "run_started", resume: false, at: 40 });
  expect(fresh.modelCalls).toHaveLength(0);
});

test("offline.timeline a run records when it finished, and a resume clears it", () => {
  expect(interrupted().finishedAt).toBe(60);
  expect(resumed().finishedAt).toBeNull();
  const finished = fold([{ type: "run_finished", outcome: "success", at: 200 }], resumed());
  expect(reduceTimeline(finished, { type: "run_started", resume: false, at: 300 }).finishedAt).toBeNull();
});
