"use client";

import { Shell } from "@/components/layout/shell";
import { Header } from "@/components/layout/header";
import { SignalsPanel } from "@/components/signals/signals-panel";
import { signalsPanelText } from "@/content/ui-text";

export default function SignalsPage() {
  return (
    <Shell>
      <Header
        title={signalsPanelText.title}
        subtitle={signalsPanelText.subtitle}
      />
      <SignalsPanel />
    </Shell>
  );
}
