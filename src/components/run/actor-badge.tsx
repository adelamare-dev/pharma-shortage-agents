import { Bot, Braces, ShieldCheck, UserRound, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Actor } from "@/lib/run-feed";
import { timelineText } from "@/content/ui-text";

// Each actor has its own colour, icon and corner: the role never rests on the
// colour alone. Amber and red stay free for incidents.
const ACTOR_STYLE: Record<Actor, { className: string; Icon: LucideIcon }> = {
  llm: { className: "rounded-full border-violet-300 bg-violet-50 text-violet-800", Icon: Bot },
  code: { className: "rounded-[3px] border-slate-300 bg-slate-100 text-slate-700", Icon: Braces },
  guard: { className: "rounded-md border-sky-300 bg-sky-50 text-sky-800", Icon: ShieldCheck },
  you: { className: "rounded-full border-foreground bg-foreground text-background", Icon: UserRound },
};

export function ActorBadge({ actor }: { actor: Actor }) {
  const { className, Icon } = ACTOR_STYLE[actor];
  return (
    <span
      data-testid="actor-badge"
      className={cn(
        "inline-flex shrink-0 items-center gap-1 border px-1.5 py-0.5 text-[11px] font-semibold leading-none",
        className,
      )}
    >
      <Icon aria-hidden className="size-3" />
      {timelineText.actors[actor]}
    </span>
  );
}
