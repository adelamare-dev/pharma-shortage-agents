"use client";

import { useState } from "react";
import { ActorBadge } from "@/components/run/actor-badge";
import { showInRun } from "@/lib/cross-links";
import { timelineText } from "@/content/ui-text";
import {
  Check,
  ChevronDown,
  ShieldCheck,
  Loader2,
  Search,
  type LucideIcon,
} from "lucide-react";

/**
 * ToolCard: generative UI for tool call rendering in the chat.
 *
 * A tool with an entry in `TOOL_CONFIG` gets one compact line with its own label
 * and a link to its step in the Run tab; any other tool gets the generic card.
 */

interface ToolCardProps {
  name: string;
  status: "inProgress" | "executing" | "complete";
  args: Record<string, unknown>;
  result?: unknown;
  // Id of the tool call the card draws; the Run tab finds its step by it.
  toolCallId?: string;
}

// ---------------------------------------------------------------------------
// Tool configuration map
// ---------------------------------------------------------------------------

const TOOL_CONFIG: Record<
  string,
  {
    icon: LucideIcon;
    getDisplayText: (args: Record<string, unknown>) => string;
  }
> = {
  assess_substitution: {
    icon: Search,
    getDisplayText: (args) => `Assessing substitution: CIS ${String(args.cis ?? "")}`,
  },
  request_approval: {
    icon: ShieldCheck,
    getDisplayText: () => "Requesting approval",
  },
};

// ---------------------------------------------------------------------------
// ToolCard (entry point)
// ---------------------------------------------------------------------------

export function ToolCard({
  name,
  status,
  args,
  result,
  toolCallId,
}: ToolCardProps) {
  const config = TOOL_CONFIG[name];
  if (config) {
    return (
      <SpecializedToolCard
        status={status}
        args={args}
        toolCallId={toolCallId}
        config={config}
      />
    );
  }
  return (
    <DefaultToolCard name={name} status={status} args={args} result={result} />
  );
}

// ---------------------------------------------------------------------------
// SpecializedToolCard
// ---------------------------------------------------------------------------

interface SpecializedToolCardProps extends Omit<ToolCardProps, "name"> {
  config: (typeof TOOL_CONFIG)[string];
}

function SpecializedToolCard({
  status,
  args,
  toolCallId,
  config,
}: SpecializedToolCardProps) {
  const isComplete = status === "complete";
  const isExecuting = status === "inProgress" || status === "executing";

  return (
    <div
      className={`motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-bottom-2 my-2 flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-2 motion-safe:transition-all duration-300 ease-out ${
        isComplete ? "opacity-80" : ""
      }`}
    >
      {isComplete ? (
        <Check size={16} strokeWidth={2} className="shrink-0 text-green-600" />
      ) : (
        <config.icon
          size={16}
          strokeWidth={2}
          className={`shrink-0 text-muted-foreground ${isExecuting ? "motion-safe:animate-spin" : ""}`}
        />
      )}
      <ActorBadge actor="llm" />
      <p
        className={`min-w-0 flex-1 text-sm font-medium ${
          isComplete ? "text-muted-foreground" : "text-foreground"
        }`}
      >
        {config.getDisplayText(args)}
      </p>
      {toolCallId && (
        <button
          type="button"
          data-testid="view-in-run"
          onClick={() => showInRun(toolCallId)}
          className="shrink-0 rounded-md border border-border px-2 py-1 text-xs font-medium text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {timelineText.viewInRun}
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// DefaultToolCard (fallback for unknown tools)
// ---------------------------------------------------------------------------

function DefaultToolCard({ name, status, args, result }: ToolCardProps) {
  const [expanded, setExpanded] = useState(false);
  const isComplete = status === "complete";

  return (
    <div className="my-2 motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-bottom-2 rounded-lg border border-border bg-card p-3 duration-300 ease-out">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div
            className={`flex h-8 w-8 items-center justify-center rounded-lg text-lg ${
              isComplete ? "bg-green-500/10" : "bg-purple-500/10"
            }`}
          >
            {isComplete ? (
              <Check size={16} className="text-green-600" />
            ) : (
              <Loader2 size={16} className="motion-safe:animate-spin text-purple-600" />
            )}
          </div>
          <div className="flex items-center gap-2">
            <code className="text-sm text-foreground">{name}</code>
            <span
              className={`rounded-full px-2 py-0.5 text-xs ${
                isComplete
                  ? "bg-green-500/10 text-green-700"
                  : "bg-purple-500/10 text-purple-700"
              }`}
            >
              {status}
            </span>
          </div>
        </div>
        <button
          onClick={() => setExpanded(!expanded)}
          className="text-muted-foreground transition-colors hover:text-foreground"
        >
          <ChevronDown
            className={`h-4 w-4 transition-transform ${expanded ? "rotate-180" : ""}`}
          />
        </button>
      </div>
      {expanded && (
        <div className="mt-3 space-y-2">
          <div>
            <p className="mb-1 text-xs text-muted-foreground">Arguments:</p>
            <pre className="max-h-32 overflow-auto rounded-md bg-muted p-2 text-xs">
              {JSON.stringify(args, null, 2)}
            </pre>
          </div>
          {result !== undefined && result !== null && (
            <div>
              <p className="mb-1 text-xs text-muted-foreground">Result:</p>
              <pre className="max-h-32 overflow-auto rounded-md bg-muted p-2 text-xs">
                {typeof result === "string"
                  ? result
                  : JSON.stringify(result, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
