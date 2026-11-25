"use client";

import { CopilotChatAssistantMessage } from "@copilotkit/react-core/v2";
import { figureCheckText } from "@/content/ui-text";
import { MARK_RE } from "@/lib/figure-guard";
import { cn } from "@/lib/utils";

export const BADGE_HREF = "#unverified-figure";

export function Badge({ children }: { children?: React.ReactNode }) {
  return (
    <span
      data-testid="unverified-figure"
      className={cn(
        "rounded bg-amber-100 px-1 py-0.5 font-medium text-amber-950",
        "underline decoration-amber-600 decoration-dotted underline-offset-2",
      )}
    >
      {children}
      <em className="ml-1 text-xs font-semibold not-italic tracking-wide text-amber-800">
        {figureCheckText.unverified}
      </em>
    </span>
  );
}

// Each mark becomes a link to a fixed fragment, which the renderer below draws
// as the badge. Brackets in the figure are escaped so they cannot end the link.
export const asBadgeLink = (marked: string) =>
  marked.replace(MARK_RE, (_all, raw: string) => `[${raw.replace(/([\[\]])/g, "\\$1")}](${BADGE_HREF})`);

const components = {
  a: ({ href, children }: { href?: string; children?: React.ReactNode }) =>
    href === BADGE_HREF ? (
      <Badge>{children}</Badge>
    ) : (
      <a href={href} target="_blank" rel="noreferrer">
        {children}
      </a>
    ),
};

// Draws a reply as written, with a badge on each mark the agent put on a figure
// or identifier it could not verify. The rule lives in the agent; this judges
// nothing.
export const VerifiedMarkdown: typeof CopilotChatAssistantMessage.MarkdownRenderer = ({
  content,
  ...props
}) => (
  <CopilotChatAssistantMessage.MarkdownRenderer
    {...props}
    content={asBadgeLink(content ?? "")}
    components={components}
  />
);
