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
// as the badge. The model may write a mark itself, so its body is made safe for
// a link text: whitespace runs become one space (a blank line would end the
// paragraph, and the link with it), then every ASCII punctuation character is
// backslash-escaped, which Markdown always reads as the literal character. A
// trailing backslash would otherwise escape the closing bracket, a bracket
// could close the text early, and an autolink or raw HTML in the body would
// empty the badge into a link of the model's own.
export const asBadgeLink = (marked: string) =>
  marked.replace(
    MARK_RE,
    (_all, raw: string) => `[${raw.replace(/\s+/g, " ").replace(/[!-/:-@[-`{-~]/g, "\\$&")}](${BADGE_HREF})`,
  );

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
