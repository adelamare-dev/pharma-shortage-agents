"use client";

import { useState } from "react";
import type React from "react";
import { cn } from "@/lib/utils";
import { useRunStartedAt } from "@/lib/run-timeline";
import { useRunFocus } from "@/lib/cross-links";
import { timelineText } from "@/content/ui-text";

type Tab = "signals" | "run";

const TABS: readonly { id: Tab; label: string }[] = [
  { id: "signals", label: timelineText.tabSignals },
  { id: "run", label: timelineText.tabRun },
];

// Both panels stay mounted so Signals keeps its data and scroll position; the
// inactive one is hidden. A fresh run brings the Run tab forward. The footer
// sits under both panels, so every tab shows it.
export function MainTabs({
  signals,
  run,
  footer,
}: {
  signals: React.ReactNode;
  run: React.ReactNode;
  footer: React.ReactNode;
}) {
  const [tab, setTab] = useState<Tab>("signals");
  const startedAt = useRunStartedAt();
  const [seenStartedAt, setSeenStartedAt] = useState(startedAt);
  if (startedAt !== seenStartedAt) {
    setSeenStartedAt(startedAt);
    if (startedAt !== null) setTab("run");
  }
  // A "View in Run" in the chat brings the Run tab forward too.
  const { seq } = useRunFocus();
  const [seenSeq, setSeenSeq] = useState(seq);
  if (seq !== seenSeq) {
    setSeenSeq(seq);
    if (seq > 0) setTab("run");
  }

  return (
    <div className="flex h-full flex-col">
      <div
        role="tablist"
        className="flex h-12 shrink-0 items-end gap-1 border-b border-border px-8"
      >
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`main-tab-${id}`}
            data-testid={`main-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`main-panel-${id}`}
            onClick={() => setTab(id)}
            className={cn(
              "-mb-px border-b-2 px-4 py-2 text-sm font-medium transition-colors",
              tab === id
                ? "border-foreground text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {label}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id="main-panel-signals"
        aria-labelledby="main-tab-signals"
        hidden={tab !== "signals"}
        className="flex min-h-0 flex-1 flex-col"
      >
        {signals}
      </div>
      <div
        role="tabpanel"
        id="main-panel-run"
        aria-labelledby="main-tab-run"
        hidden={tab !== "run"}
        className="flex min-h-0 flex-1 flex-col"
      >
        {run}
      </div>
      {footer}
    </div>
  );
}
