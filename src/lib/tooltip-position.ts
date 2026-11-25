// How far to shift a tooltip, anchored at its mark's left edge, so that it stays
// between `boundLeft` and `boundRight` with `margin` to spare. A tooltip wider
// than the room starts at the left bound.
export function tooltipShift(
  markLeft: number,
  tipWidth: number,
  boundLeft: number,
  boundRight: number,
  margin = 4,
): number {
  const min = boundLeft + margin;
  const max = boundRight - margin - tipWidth;
  const left = max < min ? min : Math.min(Math.max(markLeft, min), max);
  return left - markLeft;
}
