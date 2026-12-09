"use client";

import { createElement, useMemo, type ComponentType } from "react";
import { CopilotChatAssistantMessage } from "@copilotkit/react-core/v2";
import { defaultRemarkPlugins, type StreamdownProps } from "streamdown";
import { figureCheckText } from "@/content/ui-text";
import { BADGE_HREF, protectMarks, remarkMarks } from "@/lib/marks";
import { cn } from "@/lib/utils";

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

type LinkProps = { href?: string; children?: React.ReactNode };
type RemarkPlugin = NonNullable<StreamdownProps["remarkPlugins"]>[number];

const DEFAULT_PLUGINS = Object.values(defaultRemarkPlugins);

// Draws a reply as written, with a badge on each mark the agent put on a figure
// or identifier it could not verify. The rule lives in the agent; this judges
// nothing. The marks are cut out of the text before Markdown reads it and put
// back into the parsed tree as badge links (see src/lib/marks.ts), so a mark
// draws as a badge whatever surrounds it: code, a link, an image, an escape.
// A link that is not a badge goes to the `a` the caller passed, else opens as an
// external link.
export const VerifiedMarkdown: typeof CopilotChatAssistantMessage.MarkdownRenderer = ({
  content,
  components,
  ...props
}) => {
  const { text, bodies } = useMemo(() => protectMarks(content ?? ""), [content]);
  const bodiesKey = JSON.stringify(bodies);
  // The same array for as long as the bodies stay the same: Streamdown compares
  // plugins by identity per block, and caches the parser by their content.
  const remarkPlugins = useMemo<RemarkPlugin[]>(
    () => [...DEFAULT_PLUGINS, [remarkMarks, JSON.parse(bodiesKey) as string[]] as RemarkPlugin],
    [bodiesKey],
  );
  const outer = components?.a as ComponentType<LinkProps> | undefined;
  const a = useMemo(
    () =>
      function Link(linkProps: LinkProps) {
        if (linkProps.href === BADGE_HREF) return <Badge>{linkProps.children}</Badge>;
        if (outer) return createElement(outer, linkProps);
        return (
          <a href={linkProps.href} target="_blank" rel="noreferrer">
            {linkProps.children}
          </a>
        );
      },
    [outer],
  );
  const merged = useMemo(() => ({ ...components, a }), [components, a]);
  return (
    <CopilotChatAssistantMessage.MarkdownRenderer
      {...props}
      content={text}
      remarkPlugins={remarkPlugins}
      components={merged}
    />
  );
};
