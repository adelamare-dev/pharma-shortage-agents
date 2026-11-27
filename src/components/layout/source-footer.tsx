import { sourceFooterText } from "@/content/ui-text";

export function SourceFooter({ sourceUpdated }: { sourceUpdated: string | null }) {
  return (
    <footer
      data-testid="source-footer"
      className="shrink-0 border-t border-border px-8 py-3 text-xs text-muted-foreground"
    >
      {sourceFooterText(sourceUpdated)}
    </footer>
  );
}
