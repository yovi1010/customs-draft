/** Field status as shown on screen (DESIGN.md §4). "stale" is an edit whose document value changed. */
export type FieldDisplayStatus = "auto" | "check" | "decision" | "edited" | "missing" | "stale";

export const FIELD_DISPLAY_STATUSES: readonly FieldDisplayStatus[] = [
  "auto",
  "check",
  "decision",
  "edited",
  "missing",
  "stale",
];

/** The amber bar always means "needs your input". */
export function needsInput(status: FieldDisplayStatus): boolean {
  return status === "decision" || status === "missing" || status === "stale";
}
