"use client";

import { CopilotChatAssistantMessage } from "@copilotkit/react-core/v2";
import { Badge, BADGE_HREF, VerifiedMarkdown, asBadgeLink } from "@/components/chat/verified-markdown";
import { provenanceText } from "@/content/ui-text";
import {
  PROVENANCE_HREF_RE,
  asProvenanceLinks,
  type ProvenanceEntry,
} from "@/lib/provenance-links";

function ProvenanceMark({
  entry,
  snapshotDate,
  children,
}: {
  entry: ProvenanceEntry;
  snapshotDate: string;
  children?: React.ReactNode;
}) {
  return (
    <span
      data-testid="provenance-mark"
      data-source={entry.source}
      tabIndex={0}
      className="group relative cursor-help underline decoration-dotted underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {children}
      <span
        role="tooltip"
        data-testid="provenance-tooltip"
        className="pointer-events-none absolute left-0 top-full z-20 mt-1 whitespace-nowrap rounded-lg bg-foreground px-2 py-1 text-xs font-medium text-background opacity-0 shadow-lg transition-opacity group-hover:opacity-100 group-focus:opacity-100"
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
  if (!provenance || !snapshotDate) return <VerifiedMarkdown content={note} />;
  return (
    <CopilotChatAssistantMessage.MarkdownRenderer
      content={asProvenanceLinks(note, provenance, asBadgeLink)}
      components={{
        a: ({ href, children }: { href?: string; children?: React.ReactNode }) => {
          if (href === BADGE_HREF) return <Badge>{children}</Badge>;
          const index = href?.match(PROVENANCE_HREF_RE)?.[1];
          const entry = index === undefined ? undefined : provenance[Number(index)];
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
