// Lays a run out as lanes (rows) and columns (causal order). Pure: the web
// feeds it run events and steps, and it returns the next timeline without
// touching the one it received. It imports nothing from the app.

export type Lane = "supervisor" | "substitution" | "upstream" | "code" | "guard" | "pharmacist";

export const LANE_ORDER: readonly Lane[] = ["supervisor", "substitution", "upstream", "code", "guard", "pharmacist"];

type Scalar = string | number | boolean | null;
type Data = Record<string, Scalar>;

const STEP_LANES = ["supervisor", "substitution", "upstream", "code", "guard"] as const;
const STEP_KINDS = ["tool", "code", "guard", "model", "retry"] as const;

// Lanes whose steps hang under the supervisor tool call that started them.
const CHILD_LANES: readonly Lane[] = ["substitution", "upstream", "code"];

export type TimelineStep = {
  lane: Exclude<Lane, "pharmacist">;
  kind: (typeof STEP_KINDS)[number];
  tech: string;
  parentToolCallId: string | null;
  data: Data;
};

export type TimelineInput = { at: number } & (
  | { type: "run_started"; resume: boolean }
  | { type: "run_finished"; outcome: "success" | "interrupt" | "cancelled"; interruptReason?: string }
  | { type: "run_failed" }
  | { type: "tool_start"; toolCallId: string; name: string; parentMessageId?: string }
  | { type: "tool_result"; toolCallId: string; content: string }
  | { type: "step"; step: TimelineStep }
);

export type CellStatus = "running" | "ok" | "waiting" | "retry" | "unverified" | "refused" | "rejected" | "error";

export type TimelineCell = {
  id: string;
  lane: Lane;
  column: number;
  kind: string;
  tech: string;
  data: Data;
  status: CellStatus;
  startedAt: number;
  endedAt: number | null;
  toolCallId?: string;
  parentToolCallId?: string | null;
  // The model message that issued the tool call: calls of one message run in parallel.
  messageId?: string;
};

// One model answer: its tokens and cost, both computed agent-side.
export type ModelCall = {
  lane: Lane;
  tech: string;
  input: number;
  output: number;
  costUsd: number | null;
};

export type Timeline = {
  cells: TimelineCell[];
  // Model usage is reported per lane and for the run, not as cells.
  modelCalls: ModelCall[];
  awaitingResume: boolean;
  startedAt: number | null;
  // When the last failure was recorded: a failure is reported by two callbacks
  // for the same event, so a second one right after the first is ignored.
  failedAt: number | null;
  // When the run last ended, by finishing, pausing for approval or failing.
  finishedAt: number | null;
};

// The technical name of the cell a failed run adds when no step was open.
export const RUN_FAILED_TECH = "run";

export const EMPTY_TIMELINE: Timeline = { cells: [], modelCalls: [], awaitingResume: false, startedAt: null, failedAt: null, finishedAt: null };

const FAILURE_DEDUPE_MS = 250;

const isScalar = (value: unknown): value is Scalar =>
  value === null || ["string", "number", "boolean"].includes(typeof value);

const isPlainObject = (value: unknown): value is Record<string, unknown> => {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return false;
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
};

export function parseTimelineStep(value: unknown): TimelineStep | null {
  if (!isPlainObject(value)) return null;
  const { lane, kind, tech, parentToolCallId, data } = value;
  if (!STEP_LANES.some((l) => l === lane)) return null;
  if (!STEP_KINDS.some((k) => k === kind)) return null;
  if (typeof tech !== "string") return null;
  if (parentToolCallId !== null && typeof parentToolCallId !== "string") return null;
  if (!isPlainObject(data) || !Object.values(data).every(isScalar)) return null;
  return {
    lane: lane as TimelineStep["lane"],
    kind: kind as TimelineStep["kind"],
    tech,
    parentToolCallId,
    data: data as Data,
  };
}

// Code decisions, guard verdicts and retries are point facts: they have no duration.
const INSTANT_KINDS: readonly string[] = ["code", "guard", "retry"];

export function durationMs(cell: TimelineCell): number | null {
  if (INSTANT_KINDS.includes(cell.kind)) return null;
  return cell.endedAt === null ? null : cell.endedAt - cell.startedAt;
}

const nextColumn = (cells: TimelineCell[]): number =>
  cells.length === 0 ? 0 : 1 + Math.max(...cells.map((c) => c.column));

const isOpen = (cell: TimelineCell) => cell.endedAt === null;

// A running cell that is closed without a verdict succeeded; any other status is kept.
const closed = (cell: TimelineCell, at: number, status?: CellStatus): TimelineCell => ({
  ...cell,
  status: status ?? (cell.status === "running" ? "ok" : cell.status),
  endedAt: at,
});

const closeWhere = (
  cells: TimelineCell[],
  match: (cell: TimelineCell) => boolean,
  at: number,
  status?: CellStatus,
): TimelineCell[] => cells.map((cell) => (isOpen(cell) && match(cell) ? closed(cell, at, status) : cell));

function addCell(
  cells: TimelineCell[],
  fields: Omit<TimelineCell, "id" | "column" | "startedAt" | "endedAt" | "data"> &
    Partial<Pick<TimelineCell, "column" | "data" | "endedAt">>,
  at: number,
): TimelineCell[] {
  const cell: TimelineCell = {
    data: {},
    endedAt: null,
    column: nextColumn(cells),
    ...fields,
    id: `cell-${cells.length}`,
    startedAt: at,
  };
  return [...cells, cell];
}

const stepStatus = (step: TimelineStep): CellStatus => {
  if (step.kind === "retry") return "retry";
  if (step.kind === "guard") {
    if (step.data.outcome === "retry") return "retry";
    if (step.data.outcome === "marked") return "unverified";
  }
  return "ok";
};

function onToolStart(state: Timeline, input: Extract<TimelineInput, { type: "tool_start" }>): Timeline {
  const { cells } = state;
  // A resumed run may replay the start of the interrupted tool.
  if (cells.some((c) => c.toolCallId === input.toolCallId)) return state;
  const sibling =
    input.parentMessageId === undefined
      ? undefined
      : cells.find((c) => c.lane === "supervisor" && c.messageId === input.parentMessageId);
  return {
    ...state,
    cells: addCell(
      cells,
      {
        lane: "supervisor",
        kind: "tool",
        tech: input.name,
        status: "running",
        toolCallId: input.toolCallId,
        messageId: input.parentMessageId,
        column: sibling?.column ?? nextColumn(cells),
      },
      input.at,
    ),
  };
}

type Receipt = { outcome: string; reason?: unknown; approved?: unknown; declined?: unknown };

function readReceipt(content: string): Receipt | null {
  try {
    const parsed: unknown = JSON.parse(content);
    if (!isPlainObject(parsed) || typeof parsed.outcome !== "string") return null;
    return parsed as Receipt;
  } catch {
    return null;
  }
}

const countOf = (value: unknown) => (Array.isArray(value) ? value.length : 0);

function onToolResult(state: Timeline, input: Extract<TimelineInput, { type: "tool_result" }>): Timeline {
  const call = state.cells.find((c) => c.toolCallId === input.toolCallId);
  if (!call) return state;
  const { at } = input;
  // Only the call itself is forced to ok; its open steps keep the status they earned.
  let cells = closeWhere(state.cells, (c) => c.id === call.id, at, "ok");
  cells = closeWhere(cells, (c) => c.parentToolCallId === input.toolCallId, at);
  if (call.tech !== "request_approval") return { ...state, cells };

  const receipt = readReceipt(input.content);
  if (receipt?.outcome === "refused") {
    const reason = typeof receipt.reason === "string" ? receipt.reason : "";
    cells = addCell(
      cells,
      { lane: "code", kind: "code", tech: "request_approval", status: "refused", data: { reason }, endedAt: at },
      at,
    );
  } else if (receipt?.outcome === "approved" || receipt?.outcome === "rejected") {
    const approved = receipt.outcome === "approved";
    const approvedCount = countOf(receipt.approved);
    cells = cells.map((c) => {
      if (c.lane !== "pharmacist" || !isOpen(c)) return c;
      return approved
        ? {
            ...closed(c, at, "ok"),
            data: { approved: approvedCount, shown: approvedCount + countOf(receipt.declined) },
          }
        : closed(c, at, "rejected");
    });
  }
  return { ...state, cells };
}

function onStep(state: Timeline, input: Extract<TimelineInput, { type: "step" }>): Timeline {
  const { step, at } = input;
  const { cells } = state;
  if (step.kind === "model") {
    const { input: tokensIn, output: tokensOut, costUsd } = step.data;
    const call: ModelCall = {
      lane: step.lane,
      tech: step.tech,
      input: typeof tokensIn === "number" ? tokensIn : 0,
      output: typeof tokensOut === "number" ? tokensOut : 0,
      costUsd: typeof costUsd === "number" ? costUsd : null,
    };
    // A model answer means the lane's previous tool result was consumed.
    return {
      ...state,
      cells: closeWhere(cells, (c) => c.lane === step.lane && c.toolCallId === undefined, at),
      modelCalls: [...state.modelCalls, call],
    };
  }
  const parent = cells.find(
    (c) => c.lane === "supervisor" && c.toolCallId !== undefined && c.toolCallId === step.parentToolCallId,
  );
  let column = nextColumn(cells);
  if (parent && CHILD_LANES.includes(step.lane)) {
    const used = cells.filter((c) => c.lane === step.lane).map((c) => c.column);
    column = Math.max(parent.column + 1, used.length === 0 ? 0 : 1 + Math.max(...used));
  }
  // The duration of a step reads as the time until the lane's next step.
  const settled = closeWhere(cells, (c) => c.lane === step.lane && c.toolCallId === undefined, at);
  return {
    ...state,
    cells: addCell(
      settled,
      {
        lane: step.lane,
        kind: step.kind,
        tech: step.tech,
        data: step.data,
        status: stepStatus(step),
        parentToolCallId: step.parentToolCallId,
        column,
        ...(INSTANT_KINDS.includes(step.kind) ? { endedAt: at } : {}),
      },
      at,
    ),
  };
}

function onRunFinished(state: Timeline, input: Extract<TimelineInput, { type: "run_finished" }>): Timeline {
  const { at } = input;
  if (input.outcome !== "interrupt" || input.interruptReason !== "request_approval") {
    return { ...state, cells: closeWhere(state.cells, () => true, at), awaitingResume: false, finishedAt: at };
  }
  // The supervisor's own cell stays open while the pharmacist decides.
  let cells = addCell(state.cells, { lane: "code", kind: "code", tech: "request_approval", status: "ok", endedAt: at }, at);
  cells = addCell(cells, { lane: "pharmacist", kind: "human", tech: "approval", status: "waiting" }, at);
  return { ...state, cells, awaitingResume: true, finishedAt: at };
}

export function reduceTimeline(state: Timeline, input: TimelineInput): Timeline {
  switch (input.type) {
    case "run_started":
      if (state.awaitingResume && input.resume) return { ...state, awaitingResume: false, finishedAt: null };
      return { ...EMPTY_TIMELINE, startedAt: input.at };
    case "run_finished":
      return onRunFinished(state, input);
    case "run_failed": {
      if (state.failedAt !== null && input.at - state.failedAt < FAILURE_DEDUPE_MS) return state;
      const hadOpen = state.cells.some(isOpen);
      const cells = closeWhere(state.cells, () => true, input.at, "error");
      return {
        ...state,
        awaitingResume: false,
        failedAt: input.at,
        finishedAt: input.at,
        cells: hadOpen
          ? cells
          : addCell(cells, { lane: "supervisor", kind: "tool", tech: RUN_FAILED_TECH, status: "error", endedAt: input.at }, input.at),
      };
    }
    case "tool_start":
      return onToolStart(state, input);
    case "tool_result":
      return onToolResult(state, input);
    case "step":
      return onStep(state, input);
  }
}

export type Usage = { calls: number; input: number; output: number; usd: number | null; models: string[] };

const usageOf = (calls: ModelCall[]): Usage => ({
  calls: calls.length,
  input: calls.reduce((sum, c) => sum + c.input, 0),
  output: calls.reduce((sum, c) => sum + c.output, 0),
  usd: calls.some((c) => c.costUsd === null) ? null : calls.reduce((sum, c) => sum + (c.costUsd ?? 0), 0),
  models: [...new Set(calls.map((c) => c.tech))],
});

export const runUsage = (t: Timeline): Usage => usageOf(t.modelCalls);

export const laneUsage = (t: Timeline, lane: Lane): Usage =>
  usageOf(t.modelCalls.filter((c) => c.lane === lane));
