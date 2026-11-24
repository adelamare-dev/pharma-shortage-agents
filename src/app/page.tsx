"use client";

import { Shell } from "@/components/layout/shell";
import { Header } from "@/components/layout/header";
import { MainTabs } from "@/components/layout/main-tabs";
import { RunPanel } from "@/components/run/run-panel";
import { SignalsPanel } from "@/components/signals/signals-panel";
import { signalsPanelText } from "@/content/ui-text";

export default function SignalsPage() {
  return (
    <Shell>
      <MainTabs
        signals={
          <>
            <Header
              title={signalsPanelText.title}
              subtitle={signalsPanelText.subtitle}
            />
            <SignalsPanel />
          </>
        }
        run={<RunPanel />}
      />
    </Shell>
  );
}
