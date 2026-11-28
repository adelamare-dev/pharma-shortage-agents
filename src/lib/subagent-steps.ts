// Name of the custom event the agent dispatches for every step of a run. The
// shell turns each one into a cell of the run timeline.
export const TIMELINE_STEP_EVENT = "timeline_step";

// "query_stock_levels" -> "Query stock levels"
export function stepLabel(tool: string): string {
  const words = tool.replace(/_/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
