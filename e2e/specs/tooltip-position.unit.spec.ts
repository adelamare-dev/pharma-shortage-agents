import { expect, test } from "@playwright/test";
import { tooltipShift } from "../../src/lib/tooltip-position";

// The titles start with "offline." so the offline project plays them.
test("offline.tooltip-position leaves a tooltip that fits where it is", () => {
  expect(tooltipShift(900, 200, 800, 1270)).toBe(0);
});

test("offline.tooltip-position pulls a tooltip back from the right bound", () => {
  // Right edge would be 1340: it must end 4 px before 1270.
  expect(tooltipShift(1120, 220, 800, 1270)).toBe(1270 - 4 - 220 - 1120);
});

test("offline.tooltip-position pushes a tooltip in from the left bound", () => {
  expect(tooltipShift(790, 200, 800, 1270)).toBe(804 - 790);
});

test("offline.tooltip-position starts at the left bound when the room is too small", () => {
  expect(tooltipShift(900, 600, 800, 1270)).toBe(804 - 900);
});
