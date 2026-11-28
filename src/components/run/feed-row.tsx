"use client";

import { Fragment, useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  Ban,
  Check,
  ChevronDown,
  CircleX,
  Hourglass,
  LoaderCircle,
  RotateCcw,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { stepLabel } from "@/lib/subagent-steps";
import { clearRunFocus, requestPlanReview, useRunFocus } from "@/lib/cross-links";
import { actorOf, type Actor, type FeedItem } from "@/lib/run-feed";
import {
  RUN_FAILED_TECH,
  durationMs,
  type CellStatus,
  type Lane,
  type ModelCall,
  type TimelineCell,
  type Usage,
} from "@/lib/timeline-reducer";
import { timelineText } from "@/content/ui-text";
import { ActorBadge } from "./actor-badge";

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
  if (status === "error" && tech === RUN_FAILED_TECH) return { label: timelineText.failed };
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

// Amber and red mark incidents only; waiting for you is drawn in ink.
const STATUS_FRAME: Record<CellStatus, string> = {
  running: "border-transparent",
  ok: "border-transparent",
  waiting: "border-foreground bg-muted ring-1 ring-foreground/25",
  retry: "border-amber-500 bg-amber-50",
  unverified: "border-amber-500 bg-amber-50",
  refused: "border-red-500 bg-red-50",
  rejected: "border-red-500 bg-red-50",
  error: "border-red-500 bg-red-50",
};

const STATUS_ICON: Record<CellStatus, { Icon: LucideIcon; className: string }> = {
  running: { Icon: LoaderCircle, className: "text-muted-foreground motion-safe:animate-spin" },
  ok: { Icon: Check, className: "text-emerald-600" },
  waiting: { Icon: Hourglass, className: "text-foreground" },
  retry: { Icon: RotateCcw, className: "text-amber-600" },
  unverified: { Icon: TriangleAlert, className: "text-amber-600" },
  refused: { Icon: Ban, className: "text-red-600" },
  rejected: { Icon: Ban, className: "text-red-600" },
  error: { Icon: CircleX, className: "text-red-600" },
};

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

// The model calls of one agent, shown once, on its first step.
export type LaneUsageDetail = { lane: Lane; calls: ModelCall[]; total: Usage };

function Detail({ tech, usage }: { tech?: string; usage?: LaneUsageDetail }) {
  return (
    <div className="min-w-0 space-y-1 text-xs leading-snug text-muted-foreground [overflow-wrap:anywhere]">
      {tech && (
        <p>
          <code data-testid="run-cell-tech" className="font-mono text-[11px] text-foreground/80">
            <TechName tech={tech} />
          </code>
        </p>
      )}
      {usage && (
        <>
          <ul className="space-y-0.5">
            {usage.calls.map((call, i) => (
              <li key={i} data-testid="run-model-call" className="tabular-nums">
                {timelineText.modelCall(call.tech, call.input, call.output, call.costUsd)}
              </li>
            ))}
          </ul>
          <p data-testid="lane-usage" data-lane={usage.lane} className="font-medium tabular-nums text-foreground">
            {timelineText.agentTotal} ·{" "}
            {timelineText.laneUsage(
              usage.total.models.join(", "),
              usage.total.calls,
              usage.total.input,
              usage.total.output,
              usage.total.usd,
            )}
          </p>
        </>
      )}
    </div>
  );
}

type StepProps = {
  testId: "run-cell" | "run-model-only";
  attrs: Record<`data-${string}`, string | number | undefined>;
  actor: Actor;
  agent?: string;
  label: string;
  note?: string;
  duration: number | null;
  status?: CellStatus;
  // The status whose icon is drawn, when it is not the step's own.
  iconStatus?: CellStatus;
  // Without a detail the step has no toggle.
  detail?: ReactNode;
  // Actions drawn under the step, outside the toggle.
  actions?: ReactNode;
  // Set (to the request number) while a "View in Run" points at this step.
  focus?: number;
};

// Sizes in rem: the actor column, and the indent of the detail under the label.
const ACTOR_COLUMN = "w-[7.25rem]";
const DETAIL_INDENT = "pl-[8.5rem]";

function Step({ testId, attrs, actor, agent, label, note, duration, status, iconStatus, detail, actions, focus }: StepProps) {
  const [open, setOpen] = useState(false);
  const detailId = useId();
  const root = useRef<HTMLDivElement>(null);
  // Brings the step into view, then drops the highlight on the next interaction.
  // The listeners wait a tick so the click that asked for the jump is not the one that clears it.
  useEffect(() => {
    if (focus === undefined) return;
    root.current?.scrollIntoView({ block: "nearest" });
    // A step with details hands its toggle the keyboard focus.
    root.current?.querySelector<HTMLElement>('[data-testid="run-cell-toggle"]')?.focus({ preventScroll: true });
    const timer = setTimeout(() => {
      document.addEventListener("pointerdown", clearRunFocus);
      document.addEventListener("keydown", clearRunFocus);
    }, 0);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("pointerdown", clearRunFocus);
      document.removeEventListener("keydown", clearRunFocus);
    };
  }, [focus]);
  const iconOf = iconStatus ?? status;
  const icon = iconOf ? STATUS_ICON[iconOf] : undefined;
  const head = (
    <>
      <span className={cn("flex shrink-0 flex-col items-start gap-1", ACTOR_COLUMN)}>
        <ActorBadge actor={actor} />
        {agent && <span className="text-[11px] leading-tight text-muted-foreground">{agent}</span>}
      </span>
      <span className="min-w-0 flex-1">
        <span data-testid="run-cell-label" className="block text-sm font-medium leading-snug text-foreground">
          {label}
        </span>
        {note && <span className="mt-0.5 block text-xs leading-snug text-muted-foreground">{note}</span>}
      </span>
      <span className="flex shrink-0 items-center gap-2 pt-0.5">
        {duration !== null && (
          <span data-testid="run-cell-duration" className="text-xs tabular-nums text-muted-foreground">{timelineText.duration(duration)}</span>
        )}
        {icon && <icon.Icon aria-hidden className={cn("size-4", icon.className)} />}
        {detail && (
          <ChevronDown
            aria-hidden
            className={cn("size-4 text-muted-foreground motion-safe:transition-transform", open && "rotate-180")}
          />
        )}
      </span>
    </>
  );
  const headClass = "flex w-full items-start gap-3 px-2 py-1.5 text-left";
  return (
    <div
      ref={root}
      data-testid={testId}
      {...attrs}
      className={cn(
        // scroll-mt keeps a step brought into view clear of the sticky run header.
        "scroll-mt-12 rounded-md border-l-[3px] motion-safe:animate-in motion-safe:fade-in motion-safe:duration-300",
        STATUS_FRAME[status ?? "ok"],
        focus !== undefined && "ring-2 ring-foreground",
      )}
    >
      {detail ? (
        <button
          type="button"
          data-testid="run-cell-toggle"
          aria-expanded={open}
          aria-controls={detailId}
          onClick={() => setOpen((o) => !o)}
          className={cn(
            headClass,
            "rounded-md hover:bg-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          )}
        >
          {head}
          <span className="sr-only">{open ? timelineText.hideDetails : timelineText.showDetails}</span>
        </button>
      ) : (
        <div className={headClass}>{head}</div>
      )}
      {detail && (
        <div id={detailId} data-testid="run-cell-detail" hidden={!open} className={cn("pb-2 pr-2", DETAIL_INDENT)}>
          {detail}
        </div>
      )}
      {actions && <div className={cn("pb-2 pr-2", DETAIL_INDENT)}>{actions}</div>}
    </div>
  );
}

const agentNames: Partial<Record<Lane, string>> = timelineText.lanes;
const agentOf = (lane: Lane): string | undefined => agentNames[lane];

export function FeedItemView({
  item,
  usage,
  awaitingYou,
}: {
  item: FeedItem;
  usage?: LaneUsageDetail;
  // The run waits for the pharmacist.
  awaitingYou: boolean;
}) {
  const { cell, depth } = item;
  const { label, note } = describe(cell);
  const actor = actorOf(cell.lane);
  // The approval request lasts as long as the pharmacist's wait, which the
  // pharmacist's own step already shows: no duration, an hourglass meanwhile.
  const isApprovalRequest = cell.lane === "supervisor" && cell.tech === "request_approval";
  const runFocus = useRunFocus();
  const focus = cell.toolCallId && cell.toolCallId === runFocus.toolCallId ? runFocus.seq : undefined;
  const actions =
    cell.lane === "pharmacist" && cell.status === "waiting" ? (
      <button
        type="button"
        data-testid="review-plan"
        onClick={requestPlanReview}
        className="rounded-md border border-foreground px-2 py-1 text-xs font-medium text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {timelineText.reviewPlan}
      </button>
    ) : undefined;
  const step = (
    <Step
      testId="run-cell"
      attrs={{
        "data-lane": cell.lane,
        "data-status": cell.status,
        "data-column": cell.column,
        "data-actor": actor,
        "data-depth": depth,
        "data-tool-call-id": cell.toolCallId,
        "data-focused": focus === undefined ? undefined : "true",
      }}
      focus={focus}
      actor={actor}
      agent={agentOf(cell.lane)}
      label={label}
      note={note}
      duration={isApprovalRequest ? null : durationMs(cell)}
      status={cell.status}
      iconStatus={isApprovalRequest && awaitingYou && cell.status === "running" ? "waiting" : undefined}
      detail={actor === "you" ? undefined : <Detail tech={cell.tech} usage={usage} />}
      actions={actions}
    />
  );
  // A step started by a supervisor call hangs under it, on the agent's rule.
  return depth === 1 ? <div className="ml-5 border-l-2 border-violet-200 pl-2">{step}</div> : step;
}

// A lane that answered in the chat without any step.
export function ModelOnlyRow({ usage }: { usage: LaneUsageDetail }) {
  return (
    <Step
      testId="run-model-only"
      attrs={{ "data-lane": usage.lane }}
      actor="llm"
      agent={agentOf(usage.lane)}
      label={timelineText.answersInChat}
      duration={null}
      detail={<Detail usage={usage} />}
    />
  );
}
