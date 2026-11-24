"use client";

import { Fragment } from "react";
import { cn } from "@/lib/utils";
import { useRunTimeline } from "@/lib/run-timeline";
import { stepLabel } from "@/lib/subagent-steps";
import {
  LANE_ORDER,
  durationMs,
  laneUsage,
  runUsage,
  type CellStatus,
  type TimelineCell,
} from "@/lib/timeline-reducer";
import { timelineText } from "@/content/ui-text";

const STATUS_STYLE: Record<CellStatus, string> = {
  running: "animate-pulse border-border bg-card",
  ok: "border-emerald-500/40 bg-card",
  waiting: "border-primary bg-primary/10 ring-2 ring-primary/30",
  retry: "border-amber-500/60 bg-amber-500/10",
  unverified: "border-amber-500/60 bg-amber-500/10",
  refused: "border-red-500/60 bg-red-500/10",
  rejected: "border-red-500/60 bg-red-500/10",
  error: "border-red-500/60 bg-red-500/10",
};

const knownTools: Record<string, string> = timelineText.tools;

// The plain-language label of a cell and the extra line under it, if any.
function describe(cell: TimelineCell): { label: string; note?: string } {
  const { lane, kind, tech, status, data } = cell;
  if (lane === "pharmacist") {
    if (status === "waiting") return { label: timelineText.waiting };
    if (status === "ok") {
      return { label: timelineText.approved(Number(data.approved), Number(data.shown)) };
    }
    if (status === "rejected") return { label: timelineText.rejected };
  }
  if (kind === "retry") return { label: timelineText.retry(Number(data.waitS)) };
  // The cell a failed run adds when no step was open to turn red.
  if (status === "error" && tech === "run") return { label: timelineText.failed };
  if (kind === "tool") return { label: knownTools[tech] ?? stepLabel(tech) };
  if (lane === "code" && tech === "request_approval") {
    if (status === "refused") {
      const reason = typeof data.reason === "string" && data.reason ? data.reason : undefined;
      return { label: timelineText.refused, note: reason };
    }
    if (status === "ok") return { label: timelineText.checksPlan };
  }
  if (lane === "code" && tech === "priority") {
    return { label: timelineText.code.priority(String(data.priority)) };
  }
  if (lane === "code" && tech === "find_alternatives") {
    return { label: timelineText.code.find_alternatives(Number(data.available), Number(data.total)) };
  }
  if (kind === "guard") {
    if (status === "retry") return { label: timelineText.guard.retry(Number(data.failed)) };
    if (status === "unverified") return { label: timelineText.guard.marked(Number(data.failed)) };
    return { label: timelineText.guard.ok(Number(data.checked)) };
  }
  return { label: stepLabel(tech) };
}

// Sizes in rem: the narrowest a column may get, and the gap between columns.
const CELL_MIN_REM = 5.5;
const GAP_REM = 0.5;

// A technical name breaks only after an underscore, unless one segment is too long.
function TechName({ tech }: { tech: string }) {
  const parts = tech.split("_");
  return (
    <>
        {parts.map((part, i) => (
          <Fragment key={i}>
            {i < parts.length - 1 ? `${part}_` : part}
            {i < parts.length - 1 && <wbr />}
          </Fragment>
        ))}
    </>
  );
}

function Cell({ cell }: { cell: TimelineCell }) {
  const { label, note } = describe(cell);
  const duration = durationMs(cell);
  return (
      <div
        data-testid="run-cell"
        data-lane={cell.lane}
        data-status={cell.status}
        data-column={cell.column}
        className={cn(
          "min-w-0 rounded-md border px-2 py-1.5 text-xs text-foreground",
          STATUS_STYLE[cell.status],
        )}
        style={{ gridColumn: cell.column + 1 }}
      >
        <p className="font-medium leading-snug">{label}</p>
        {note && <p className="mt-0.5 leading-snug text-muted-foreground">{note}</p>}
        {cell.lane !== "pharmacist" && (
          <p className="mt-0.5 break-normal font-mono text-[10px] text-muted-foreground [overflow-wrap:anywhere]">
            <TechName tech={cell.tech} />
          </p>
        )}
        {duration !== null && (
          <p className="mt-0.5 text-[10px] text-muted-foreground">
            {timelineText.duration(duration)}
          </p>
        )}
      </div>
  );
}

export function RunPanel() {
  const timeline = useRunTimeline();
  const { cells, modelCalls, startedAt } = timeline;
  const lanes = LANE_ORDER.filter(
    (lane) => cells.some((c) => c.lane === lane) || modelCalls.some((m) => m.lane === lane),
  );
  const total = runUsage(timeline);
  // A lane that only has model calls still draws one (empty) column.
  const columns = cells.length === 0 ? 1 : 1 + Math.max(...cells.map((c) => c.column));
  const template = `repeat(${columns}, minmax(${CELL_MIN_REM}rem, 1fr))`;
  // The narrowest the grid may get before its own container scrolls.
  const minWidth = `${columns * CELL_MIN_REM + (columns - 1) * GAP_REM}rem`;

  return (
    <section
      data-testid="run-panel"
      className="h-[calc(100vh-3rem)] overflow-y-auto p-4"
    >
      {lanes.length === 0 ? (
        startedAt === null ? (
          <p data-testid="run-empty" className="text-sm text-muted-foreground">
            {timelineText.empty}
          </p>
        ) : (
          <p data-testid="run-no-steps" className="text-sm text-muted-foreground">
            {timelineText.noSteps}
          </p>
        )
      ) : (
        <>
          {total.calls > 0 && (
            <p data-testid="run-total" className="mb-2 text-xs font-medium text-foreground">
              {timelineText.runTotal(total.input, total.output, total.usd)}
            </p>
          )}
          <div className="overflow-x-auto pb-2">
            <div className="flex flex-col gap-3" style={{ minWidth }}>
              {lanes.map((lane) => {
                const usage = laneUsage(timeline, lane);
                return (
                  <div
                    key={lane}
                    data-testid="run-lane"
                    data-lane={lane}
                  >
                    <h2 className="mb-1 rounded bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
                      {timelineText.lanes[lane]}
                      {usage.calls > 0 && (
                        <span data-testid="lane-usage" data-lane={lane} className="ml-2 font-normal">
                          {timelineText.laneUsage(usage.models.join(", "), usage.calls, usage.input, usage.output, usage.usd)}
                        </span>
                      )}
                    </h2>
                    <div
                      className="grid items-start gap-2"
                      style={{ gridTemplateColumns: template }}
                    >
                      {cells
                        .filter((c) => c.lane === lane)
                        .map((c) => (
                          <Cell key={c.id} cell={c} />
                        ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
