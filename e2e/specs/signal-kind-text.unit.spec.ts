import { expect, test } from "@playwright/test";
import { signalKindText } from "../../src/content/ui-text";

// The titles start with "offline." so the offline project plays them.
const since = "2026-10-27";

test("offline.signal-kind-text shows the transition", () => {
  const signal = { kind: "new_shortage", status: 1, previousStatus: 2, updated: "2026-11-24" } as const;
  expect(signalKindText(signal, since)).toBe("Tension → Shortage");
});

test("offline.signal-kind-text shows a transition on a pinned row", () => {
  const signal = { kind: "new_shortage", status: 1, previousStatus: 2, updated: "2026-09-01" } as const;
  expect(signalKindText(signal, since)).toBe("Tension → Shortage");
});

test("offline.signal-kind-text names the last status of a removed row", () => {
  const signal = { kind: "removed", status: 1, updated: "2026-11-24" } as const;
  expect(signalKindText(signal, since)).toBe("No longer listed (was Shortage)");
});

test("offline.signal-kind-text keeps the current labels without a previous status", () => {
  const inWindow = { kind: "new_shortage", status: 1, updated: "2026-11-24" } as const;
  const pinned = { kind: "new_shortage", status: 1, updated: "2026-09-01" } as const;
  expect(signalKindText(inWindow, since)).toBe("New shortage");
  expect(signalKindText(pinned, since)).toBe("Shortage");
});

test("offline.signal-kind-text names an unknown status", () => {
  const signal = { kind: "new_shortage", status: 1, previousStatus: 9, updated: "2026-11-24" } as const;
  expect(signalKindText(signal, since)).toBe("Status 9 → Shortage");
});
