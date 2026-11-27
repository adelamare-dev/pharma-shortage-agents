"use client";

import { useState } from "react";
import { Shell } from "@/components/layout/shell";
import { Header } from "@/components/layout/header";
import { MainTabs } from "@/components/layout/main-tabs";
import { SourceFooter } from "@/components/layout/source-footer";
import { RunPanel } from "@/components/run/run-panel";
import { SignalsPanel } from "@/components/signals/signals-panel";
import { signalsPanelText } from "@/content/ui-text";

export default function SignalsPage() {
  // The signals answer carries the source date; the notice under both tabs shows it.
  const [sourceUpdated, setSourceUpdated] = useState<string | null>(null);
  return (
    <Shell>
      <MainTabs
        signals={
          <>
            <Header
              title={signalsPanelText.title}
              subtitle={signalsPanelText.subtitle}
            />
            <SignalsPanel onSourceUpdated={setSourceUpdated} />
          </>
        }
        run={<RunPanel />}
        footer={<SourceFooter sourceUpdated={sourceUpdated} />}
      />
    </Shell>
  );
}
