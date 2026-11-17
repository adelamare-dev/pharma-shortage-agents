"use client";

import { Shell } from "@/components/layout/shell";
import { Header } from "@/components/layout/header";
import { signalsPanelText } from "@/content/ui-text";

export default function SignalsPage() {
  return (
    <Shell>
      <Header
        title={signalsPanelText.title}
        subtitle={signalsPanelText.subtitle}
      />
      <section data-testid="signals-panel" className="p-8">
        <p className="text-sm text-muted-foreground">
          {signalsPanelText.empty}
        </p>
      </section>
    </Shell>
  );
}
