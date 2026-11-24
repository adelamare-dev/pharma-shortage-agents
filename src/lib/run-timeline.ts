import { useSyncExternalStore } from "react";
import {
  EMPTY_TIMELINE,
  reduceTimeline,
  type Timeline,
  type TimelineInput,
} from "@/lib/timeline-reducer";

// The last run only: a page reload empties it. The object is replaced on every
// change, which is what lets `useSyncExternalStore` see a new snapshot.
let timeline: Timeline = EMPTY_TIMELINE;
// A failed run is reported both as an error event and as a failed run; only
// the first one counts.
let failureRecorded = false;
const listeners = new Set<() => void>();

export function recordTimelineInput(input: TimelineInput) {
  if (input.type === "run_started") failureRecorded = false;
  if (input.type === "run_failed") {
    if (failureRecorded) return;
    failureRecorded = true;
  }
  timeline = reduceTimeline(timeline, input);
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useRunTimeline(): Timeline {
  return useSyncExternalStore(
    subscribe,
    () => timeline,
    () => EMPTY_TIMELINE,
  );
}

// Changes on every fresh (non-resume) run: it drives the switch to the Run tab.
export function useRunStartedAt(): number | null {
  return useSyncExternalStore(
    subscribe,
    () => timeline.startedAt,
    () => null,
  );
}
