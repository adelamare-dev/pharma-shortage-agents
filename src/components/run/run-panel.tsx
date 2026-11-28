"use client";

import { useLayoutEffect, useRef } from "react";
import { Check, CircleX, Hourglass, LoaderCircle, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { useRunTimeline } from "@/lib/run-timeline";
import { feedRows, firstRowOfLane, modelOnlyLanes, runState, type FeedItem, type RunState } from "@/lib/run-feed";
import { laneUsage, runUsage, type Lane, type Timeline } from "@/lib/timeline-reducer";
import { timelineText } from "@/content/ui-text";
import { FeedItemView, ModelOnlyRow, type LaneUsageDetail } from "./feed-row";

const STATE_STYLE: Record<Exclude<RunState, "idle">, { Icon: LucideIcon; className: string; iconClass?: string }> = {
  running: { Icon: LoaderCircle, className: "text-muted-foreground", iconClass: "motion-safe:animate-spin" },
  waiting: { Icon: Hourglass, className: "text-foreground" },
  done: { Icon: Check, className: "text-emerald-700" },
  failed: { Icon: CircleX, className: "text-red-700" },
};

// How close to the bottom the reader must be for the feed to follow new steps.
const FOLLOW_PX = 48;

function usageOf(t: Timeline, lane: Lane): LaneUsageDetail | undefined {
  const total = laneUsage(t, lane);
  if (total.calls === 0) return undefined;
  return { lane, calls: t.modelCalls.filter((c) => c.lane === lane), total };
}

export function RunPanel() {
  const timeline = useRunTimeline();
  const rows = feedRows(timeline);
  const modelOnly = modelOnlyLanes(timeline);
  const state = runState(timeline);
  const total = runUsage(timeline);
  const panel = useRef<HTMLElement>(null);
  const follow = useRef(true);
  const count = rows.length + modelOnly.length;

  useLayoutEffect(() => {
    const el = panel.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  }, [count]);

  // An agent's model calls show once, on the first of its steps.
  const usageFor = (rowIndex: number, item: FeedItem, items: FeedItem[]) => {
    const { lane } = item.cell;
    if (firstRowOfLane(rows, lane) !== rowIndex) return undefined;
    if (items.find((i) => i.cell.lane === lane) !== item) return undefined;
    return usageOf(timeline, lane);
  };

  const stateStyle = state === "idle" ? null : STATE_STYLE[state];
  const header = stateStyle && (
    <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-border bg-background/95 px-4 py-2 backdrop-blur-sm">
      <p
        data-testid="run-state"
        data-state={state}
        className={cn("flex items-center gap-1.5 text-sm font-semibold", stateStyle.className)}
      >
        <stateStyle.Icon aria-hidden className={cn("size-4", stateStyle.iconClass)} />
        {timelineText.state[state]}
      </p>
      {total.calls > 0 && (
        <p data-testid="run-total" className="text-xs tabular-nums text-muted-foreground">
          {timelineText.runTotal(total.input, total.output, total.usd)}
        </p>
      )}
    </div>
  );

  return (
    <section
      ref={panel}
      data-testid="run-panel"
      onScroll={(e) => {
        const el = e.currentTarget;
        follow.current = el.scrollHeight - el.scrollTop - el.clientHeight <= FOLLOW_PX;
      }}
      className="min-h-0 flex-1 overflow-y-auto"
    >
      {header}
      <div className="px-4 py-3">
        {count === 0 ? (
          <p data-testid={timeline.startedAt === null ? "run-empty" : "run-no-steps"} className="text-sm text-muted-foreground">
            {timeline.startedAt === null ? timelineText.empty : timelineText.noSteps}
          </p>
        ) : (
          <ol className="space-y-1">
            {rows.map((row, i) => (
              <li
                key={row.column}
                data-testid="run-row"
                data-column={row.column}
                className="grid gap-2"
                style={{ gridTemplateColumns: `repeat(${row.items.length}, minmax(0, 1fr))` }}
              >
                {row.items.map((item) => (
                  <FeedItemView key={item.cell.id} item={item} usage={usageFor(i, item, row.items)} />
                ))}
              </li>
            ))}
            {modelOnly.map((lane) => {
              const usage = usageOf(timeline, lane);
              return usage && <li key={lane}><ModelOnlyRow usage={usage} /></li>;
            })}
          </ol>
        )}
      </div>
    </section>
  );
}
