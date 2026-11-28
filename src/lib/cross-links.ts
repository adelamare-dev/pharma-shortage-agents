import { useSyncExternalStore } from "react";

// Jumps between the chat and the Run tab. Each jump is a request the receiving
// side reads: a counter that grows on every request, so asking twice for the
// same target still reacts.

type RunFocus = { toolCallId: string | null; seq: number };

const NO_FOCUS: RunFocus = { toolCallId: null, seq: 0 };
let runFocus: RunFocus = NO_FOCUS;
let planReviewRequests = 0;
const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

// Asks the Run tab to come forward on the step of one tool call.
export function showInRun(toolCallId: string) {
  runFocus = { toolCallId, seq: runFocus.seq + 1 };
  emit();
}

// Drops the highlight; `seq` is kept so the request is not replayed.
export function clearRunFocus() {
  if (runFocus.toolCallId === null) return;
  runFocus = { toolCallId: null, seq: runFocus.seq };
  emit();
}

export function useRunFocus(): RunFocus {
  return useSyncExternalStore(
    subscribe,
    () => runFocus,
    () => NO_FOCUS,
  );
}

// Asks the shell to open the chat on the plan card.
export function requestPlanReview() {
  planReviewRequests += 1;
  emit();
}

export function usePlanReviewRequest(): number {
  return useSyncExternalStore(
    subscribe,
    () => planReviewRequests,
    () => 0,
  );
}

// Scrolls the last plan card to the centre and focuses it. False when there is none.
export function focusLatestPlanCard(): boolean {
  const cards = document.querySelectorAll<HTMLElement>('[data-testid="plan-card"]');
  const card = cards[cards.length - 1];
  if (!card) return false;
  card.scrollIntoView({ block: "center" });
  card.focus({ preventScroll: true });
  return true;
}
