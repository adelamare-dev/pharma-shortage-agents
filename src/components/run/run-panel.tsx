"use client";

import { cn } from "@/lib/utils";
import { useRunTimeline } from "@/lib/run-timeline";
import { stepLabel } from "@/lib/subagent-steps";
import {
  LANE_ORDER,
  durationMs,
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
  if (kind === "tool") return { label: knownTools[tech] ?? stepLabel(tech) };
  if (lane === "code" && tech === "request_approval") {
    if (status === "refused") {
      const reason = typeof data.reason === "string" && data.reason ? data.reason : undefined;
      return { label: timelineText.refused, note: reason };
    }
    if (status === "ok") return { label: timelineText.checksPlan };
  }
  return { label: stepLabel(tech) };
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
      style={{ gridColumn: cell.column + 2 }}
    >
      <p className="font-medium leading-snug">{label}</p>
      {note && <p className="mt-0.5 leading-snug text-muted-foreground">{note}</p>}
      {cell.lane !== "pharmacist" && (
        <p className="mt-0.5 break-all font-mono text-[10px] text-muted-foreground">
          {cell.tech}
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
  const { cells } = useRunTimeline();
  const lanes = LANE_ORDER.filter((lane) => cells.some((c) => c.lane === lane));
  const columns = cells.length === 0 ? 0 : 1 + Math.max(...cells.map((c) => c.column));
  const template = `6.5rem repeat(${columns}, minmax(5rem, 1fr))`;
  // The narrowest the grid may get before its own container scrolls.
  const minWidth = `${6.5 + columns * 5.5}rem`;

  return (
    <section
      data-testid="run-panel"
      className="h-[calc(100vh-3rem)] overflow-y-auto p-4"
    >
      {cells.length === 0 ? (
        <p data-testid="run-empty" className="text-sm text-muted-foreground">
          {timelineText.empty}
        </p>
      ) : (
        <div className="overflow-x-auto pb-2">
          <div className="flex flex-col gap-2" style={{ minWidth }}>
            {lanes.map((lane) => (
              <div
                key={lane}
                data-testid="run-lane"
                data-lane={lane}
                className="grid items-start gap-2"
                style={{ gridTemplateColumns: template }}
              >
                <h2 className="pt-1.5 text-xs font-medium text-muted-foreground">
                  {timelineText.lanes[lane]}
                </h2>
                {cells
                  .filter((c) => c.lane === lane)
                  .map((c) => (
                    <Cell key={c.id} cell={c} />
                  ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
