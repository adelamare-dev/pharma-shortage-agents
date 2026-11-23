"use client";

import { useEffect, useState } from "react";
import {
  UseAgentUpdate,
  useAgent,
  useCopilotKit,
} from "@copilotkit/react-core/v2";
import { ChevronDown } from "lucide-react";
import { SourceFooter } from "@/components/layout/source-footer";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  alternativesText,
  analyzeMessage,
  groupCountText,
  localhostHintText,
  noChangeText,
  pinnedSignalKindLabels,
  presentationText,
  signalCountText,
  signalKindLabels,
  signalWindowText,
  signalsPanelText,
  unknownSpecialtyText,
} from "@/content/ui-text";
import { fetchSignals } from "@/lib/shortage-api";
import { cn } from "@/lib/utils";
import type { Priority, Signal, SignalsResponse } from "@/types/shortage";

const PRIORITY_STYLES: Record<Priority, string> = {
  HIGH: "bg-destructive/10 text-destructive",
  MEDIUM: "bg-amber-100 text-amber-800",
  LOW: "bg-secondary text-secondary-foreground",
};

type State =
  | { phase: "loading" }
  | { phase: "error"; message: string }
  | { phase: "ready"; data: SignalsResponse };

type Item =
  | { type: "row"; signal: Signal }
  | { type: "group"; key: string; label: string; signals: Signal[]; hasDemo: boolean };

// One item per active substance: a lone signal stays a plain row, several become a group.
// Items holding a demo case come first; the rest keep the served order (an item sits where
// its first signal sits), and the signals inside a group keep it too.
export function groupSignals(signals: Signal[]): Item[] {
  const bySubstance = new Map<string, Signal[]>();
  for (const s of signals) {
    const rows = bySubstance.get(s.substance.key);
    if (rows) rows.push(s);
    else bySubstance.set(s.substance.key, [s]);
  }
  const items: Item[] = [...bySubstance.entries()].map(([key, rows]) =>
    rows.length === 1
      ? { type: "row", signal: rows[0] }
      : {
          type: "group",
          key,
          label: rows[0].substance.label,
          signals: rows,
          hasDemo: rows.some((s) => s.demoCase),
        },
  );
  const hasDemo = (item: Item) =>
    item.type === "row" ? item.signal.demoCase : item.hasDemo;
  return [...items.filter(hasDemo), ...items.filter((item) => !hasDemo(item))];
}

const PRIORITY_ORDER: Priority[] = ["HIGH", "MEDIUM", "LOW"];

function SignalGroup({
  group,
  since,
  onAnalyze,
  disabled,
}: {
  group: Extract<Item, { type: "group" }>;
  since: string;
  onAnalyze: (cis: string) => void;
  disabled: boolean;
}) {
  const top = PRIORITY_ORDER.find((p) => group.signals.some((s) => s.priority === p))!;
  const holders = new Set(group.signals.map((s) => s.holder).filter(Boolean)).size;
  return (
    <li
      data-testid="signal-group"
      data-substance={group.key}
      className="rounded-2xl border border-border bg-background"
    >
      <Accordion type="multiple" defaultValue={group.hasDemo ? [group.key] : []}>
        <AccordionItem value={group.key}>
          <AccordionTrigger className="rounded-2xl px-4 py-3">
            <span
              className="block min-w-0 truncate text-sm font-medium text-foreground"
              title={group.label}
            >
              {group.label}
            </span>
            <span className="flex shrink-0 items-center gap-2">
              <span className="text-xs text-muted-foreground">
                {groupCountText(group.signals.length, holders)}
              </span>
              {group.signals.some((s) => s.isMitm) && (
                <Badge variant="outline">{signalsPanelText.mitm}</Badge>
              )}
              <Badge className={cn(PRIORITY_STYLES[top])}>{top}</Badge>
              <ChevronDown
                aria-hidden
                className="size-4 text-muted-foreground transition-transform group-data-[state=open]/accordion-trigger:rotate-180"
              />
            </span>
          </AccordionTrigger>
          <AccordionContent>
            <ul className="space-y-2 px-2 pb-2">
              {group.signals.map((signal, index) => (
                <SignalRow
                  key={`${index}-${signal.cis}-${signal.cip13 ?? "all"}-${signal.kind}`}
                  signal={signal}
                  since={since}
                  onAnalyze={onAnalyze}
                  disabled={disabled}
                />
              ))}
            </ul>
          </AccordionContent>
        </AccordionItem>
      </Accordion>
    </li>
  );
}

function SignalRow({
  signal,
  since,
  onAnalyze,
  disabled,
}: {
  signal: Signal;
  since: string;
  onAnalyze: (cis: string) => void;
  disabled: boolean;
}) {
  // Analysis only makes sense while the product is in shortage (1) or tension (2), and a
  // removed signal keeps its last status, so it is never actionable.
  const actionable =
    (signal.status === 1 || signal.status === 2) && signal.kind !== "removed";
  // A discontinued product's alternatives count is what makes it HIGH, so it is shown too.
  const showAlternatives =
    signal.kind !== "removed" && (signal.status === 1 || signal.status === 2 || signal.status === 3);
  const kindLabels = signal.updated < since ? pinnedSignalKindLabels : signalKindLabels;
  return (
    <li
      data-testid="signal-row"
      data-cis={signal.cis}
      data-priority={signal.priority}
      data-demo-case={signal.demoCase ? "true" : undefined}
      className="flex items-center justify-between gap-4 rounded-2xl border border-border bg-background px-4 py-3"
    >
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-foreground">
          {signal.name ?? unknownSpecialtyText(signal.cis)}
        </p>
        <p className="truncate text-xs text-muted-foreground">
          {signal.updated} · {kindLabels[signal.kind]} ·{" "}
          {presentationText(signal.cip13)} · {signal.label}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {signal.demoCase && <Badge variant="outline">{signalsPanelText.demoCase}</Badge>}
        {signal.synthetic && <Badge variant="outline">{signalsPanelText.synthetic}</Badge>}
        {signal.isMitm && <Badge variant="outline">{signalsPanelText.mitm}</Badge>}
        <Badge className={cn(PRIORITY_STYLES[signal.priority])}>
          {signal.priority}
        </Badge>
        {showAlternatives && (
          <span className="w-24 text-right text-xs text-muted-foreground">
            {alternativesText(signal.alternatives)}
          </span>
        )}
        {actionable && (
          <Button
            size="sm"
            variant="outline"
            disabled={disabled}
            onClick={() => onAnalyze(signal.cis)}
          >
            {signalsPanelText.analyze}
          </Button>
        )}
      </div>
    </li>
  );
}

export function SignalsPanel() {
  const [state, setState] = useState<State>({ phase: "loading" });
  const { agent, isReady } = useAgent({
    agentId: "pharma_shortage_agent",
    updates: [UseAgentUpdate.OnRunStatusChanged],
  });
  const { copilotkit } = useCopilotKit();

  useEffect(() => {
    let cancelled = false;
    fetchSignals()
      .then((data) => !cancelled && setState({ phase: "ready", data }))
      .catch(
        (e: unknown) =>
          !cancelled &&
          setState({
            phase: "error",
            message: e instanceof Error ? e.message : String(e),
          }),
      );
    return () => {
      cancelled = true;
    };
  }, []);

  // Same path as a welcome suggestion: add the user message, then run the agent.
  // Until the runtime has registered the agent, `agent` is a provisional instance
  // the chat does not render, so Analyze stays disabled while `isReady` is false.
  const analyze = (cis: string) => {
    agent.addMessage({
      id: crypto.randomUUID(),
      role: "user",
      content: analyzeMessage(cis),
    });
    void copilotkit.runAgent({ agent });
  };

  return (
    <section
      data-testid="signals-panel"
      className="flex h-[calc(100vh-4rem)] flex-col"
    >
      {state.phase === "loading" && (
        <p className="flex-1 p-8 text-sm text-muted-foreground">
          {signalsPanelText.loading}
        </p>
      )}
      {state.phase === "error" && (
        <p role="alert" className="flex-1 p-8 text-sm text-destructive">
          {signalsPanelText.error} {state.message}
          {window.location.hostname !== "localhost" && (
            <span className="block">
              {localhostHintText(window.location.port)}
            </span>
          )}
        </p>
      )}
      {state.phase === "ready" && (
        <>
          <div className="flex items-center justify-between px-8 pt-6 pb-3 text-sm text-muted-foreground">
            <span data-testid="signals-window">
              {signalWindowText(state.data.since, state.data.snapshotDate)}
            </span>
            <span data-testid="signals-count">
              {signalCountText(
                state.data.signals.filter((s) => !s.demoCase).length,
                state.data.signals.filter((s) => s.demoCase).length,
                new Set(
                  state.data.signals
                    .filter((s) => !s.demoCase)
                    .map((s) => s.substance.key),
                ).size,
              )}
            </span>
          </div>
          {state.data.signals.length === 0 ? (
            <p className="flex-1 px-8 text-sm text-muted-foreground">
              {noChangeText(state.data.since)}
            </p>
          ) : (
            <ul className="flex-1 space-y-2 overflow-y-auto px-8 pb-4">
              {groupSignals(state.data.signals).map((item) =>
                item.type === "group" ? (
                  <SignalGroup
                    key={`group-${item.key}`}
                    group={item}
                    since={state.data.since}
                    onAnalyze={analyze}
                    disabled={agent.isRunning || !isReady}
                  />
                ) : (
                  <SignalRow
                    key={`${item.signal.cis}-${item.signal.cip13 ?? "all"}-${item.signal.kind}`}
                    signal={item.signal}
                    since={state.data.since}
                    onAnalyze={analyze}
                    disabled={agent.isRunning || !isReady}
                  />
                ),
              )}
            </ul>
          )}
        </>
      )}
      <SourceFooter
        sourceUpdated={
          state.phase === "ready"
            ? (state.data.sourceUpdated ?? state.data.snapshotDate)
            : null
        }
      />
    </section>
  );
}
