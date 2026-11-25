"use client";

import { useRef, useState } from "react";
import { CopilotChatAssistantMessage } from "@copilotkit/react-core/v2";
import { Badge, BADGE_HREF, VerifiedMarkdown, asBadgeLink } from "@/components/chat/verified-markdown";
import { tooltipShift } from "@/lib/tooltip-position";
import { provenanceText } from "@/content/ui-text";
import { asProvenanceLinks, provenanceIndex, type ProvenanceEntry } from "@/lib/provenance-links";

// Unpredictable and fixed for the life of the note. It never reaches the
// rendered output (a mark draws as a span), so the server and client renders agree.
const newSecret = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Math.random().toString(36).slice(2)}${Math.random().toString(36).slice(2)}`;

function ProvenanceMark({
  entry,
  snapshotDate,
  children,
}: {
  entry: ProvenanceEntry;
  snapshotDate: string;
  children?: React.ReactNode;
}) {
  const mark = useRef<HTMLSpanElement>(null);
  const tip = useRef<HTMLSpanElement>(null);
  // The chat clips what leaves its scroller, so each time the tooltip is shown
  // it is kept between the scroller's edges (and the window's).
  const place = () => {
    const tipEl = tip.current;
    const markEl = mark.current;
    if (!tipEl || !markEl) return;
    let scroller: Element = document.documentElement;
    for (let n = markEl.parentElement; n; n = n.parentElement) {
      if (getComputedStyle(n).overflowX !== "visible") {
        scroller = n;
        break;
      }
    }
    const bounds = scroller.getBoundingClientRect();
    const left = Math.max(bounds.left, 0);
    const right = Math.min(bounds.right, window.innerWidth);
    tipEl.style.left = "0px";
    tipEl.style.maxWidth = `${Math.max(right - left - 8, 0)}px`;
    const shift = tooltipShift(markEl.getBoundingClientRect().left, tipEl.getBoundingClientRect().width, left, right);
    tipEl.style.left = `${shift}px`;
  };
  return (
    <span
      ref={mark}
      onMouseEnter={place}
      onFocus={place}
      data-testid="provenance-mark"
      data-source={entry.source}
      tabIndex={0}
      className="group relative cursor-help underline decoration-dotted underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {children}
      <span
        ref={tip}
        role="tooltip"
        data-testid="provenance-tooltip"
        className="pointer-events-none absolute left-0 top-full z-20 mt-1 w-max rounded-lg bg-foreground px-2 py-1 text-xs font-medium text-background opacity-0 shadow-lg transition-opacity group-hover:opacity-100 group-focus:opacity-100"
      >
        {provenanceText(entry.source, snapshotDate)}
      </span>
    </span>
  );
}

// The plan note: marks are drawn as in the chat, and each figure or identifier
// the agent traced to a tool result carries where it came from. Without that
// data it is exactly the chat's rendering. The tracing is the agent's; this
// only draws it.
export function ProvenanceNote({
  note,
  provenance,
  snapshotDate,
}: {
  note: string;
  provenance?: ProvenanceEntry[];
  snapshotDate?: string;
}) {
  const [secret] = useState(newSecret);
  if (!provenance || !snapshotDate) return <VerifiedMarkdown content={note} />;
  return (
    <CopilotChatAssistantMessage.MarkdownRenderer
      content={asProvenanceLinks(note, provenance, asBadgeLink, secret)}
      components={{
        a: ({ href, children }: { href?: string; children?: React.ReactNode }) => {
          if (href === BADGE_HREF) return <Badge>{children}</Badge>;
          const index = provenanceIndex(href, secret);
          const entry = index === undefined ? undefined : provenance[index];
          if (entry) {
            return (
              <ProvenanceMark entry={entry} snapshotDate={snapshotDate}>
                {children}
              </ProvenanceMark>
            );
          }
          return (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          );
        },
      }}
    />
  );
}
