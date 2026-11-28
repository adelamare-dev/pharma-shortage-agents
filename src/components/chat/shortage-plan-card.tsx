"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ProvenanceNote } from "@/components/chat/provenance-note";
import { planCardText } from "@/content/ui-text";
import { httpsUrl } from "@/lib/safe-url";

export type PlanEffect = {
  id: string;
  type: string;
  label: string;
  checked: boolean;
  detail: {
    note?: string;
    sources?: { cis: string; ansmUrl: string }[];
    provenance?: { raw: string; source: string }[];
  };
};

export type PlanArgs = {
  cis?: string;
  product?: string | null;
  priority?: string;
  escalation?: boolean;
  snapshotDate?: string;
  effects?: PlanEffect[];
};

export type PlanAnswer = { approved: boolean; effectIds: string[] };

// The plan the agent proposes: one checkbox per effect, all ticked. Nothing is
// applied before the pharmacist answers; the card then locks so a second click
// cannot answer twice.
export function ShortagePlanCard({
  plan,
  respond,
}: {
  plan: PlanArgs;
  respond: (answer: PlanAnswer) => void;
}) {
  const effects = plan.effects ?? [];
  const [selected, setSelected] = useState<string[]>(() =>
    effects.filter((e) => e.checked).map((e) => e.id),
  );
  const [answered, setAnswered] = useState(false);

  const answer = (approved: boolean) => {
    if (answered) return;
    setAnswered(true);
    respond({ approved, effectIds: approved ? selected : [] });
  };
  const toggle = (id: string) =>
    setSelected((current) =>
      current.includes(id) ? current.filter((i) => i !== id) : [...current, id],
    );

  return (
    <div
      data-testid="plan-card"
      tabIndex={-1}
      className="my-2 rounded-2xl border border-border bg-card p-4 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-foreground"
    >
      <p className="flex items-center gap-2 font-medium">
        {planCardText.title}
        {plan.escalation ? (
          <span
            data-testid="plan-escalation"
            className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900"
          >
            {planCardText.escalation}
          </span>
        ) : null}
      </p>
      <p className="mt-1 text-muted-foreground">
        {plan.product ?? plan.cis}
        {plan.product ? ` · CIS ${plan.cis}` : ""}
        {plan.priority ? ` · ${planCardText.priority} ${plan.priority}` : ""}
      </p>
      <p className="mt-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {planCardText.effects}
      </p>
      <ul className="mt-1 space-y-2">
        {effects.map((effect) => (
          <li key={effect.id}>
            <label className="flex items-start gap-2">
              <input
                type="checkbox"
                data-testid="plan-effect"
                data-effect-id={effect.id}
                className="mt-1"
                checked={selected.includes(effect.id)}
                disabled={answered}
                onChange={() => toggle(effect.id)}
              />
              <span>
                <span className="font-medium">{effect.label}</span>
                {effect.detail.note ? (
                  <span className="mt-0.5 block text-muted-foreground">
                    <ProvenanceNote
                      note={effect.detail.note}
                      provenance={effect.detail.provenance}
                      snapshotDate={plan.snapshotDate}
                    />
                  </span>
                ) : null}
                {effect.detail.sources?.map((source) => {
                  const label = `${planCardText.sources}: ANSM, CIS ${source.cis}`;
                  const href = httpsUrl(source.ansmUrl);
                  return href ? (
                    <a
                      key={source.cis}
                      href={href}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-0.5 block text-xs text-muted-foreground underline"
                    >
                      {label}
                    </a>
                  ) : (
                    <span
                      key={source.cis}
                      className="mt-0.5 block text-xs text-muted-foreground"
                    >
                      {label}
                    </span>
                  );
                })}
              </span>
            </label>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex gap-2">
        <Button size="sm" disabled={answered} onClick={() => answer(true)}>
          {planCardText.approve}
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={answered}
          onClick={() => answer(false)}
        >
          {planCardText.reject}
        </Button>
      </div>
    </div>
  );
}
