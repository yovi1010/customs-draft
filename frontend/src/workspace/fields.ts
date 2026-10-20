/** Pure helpers that turn the projected draft into what the screen shows. */
import type { components } from "../api/generated/schema";
import {
  formatCommodityCode,
  formatCountry,
  formatMass,
  formatMoney,
  formatEditable,
  formatNumber,
  parseEditable,
  type Locale,
} from "../format";
import type { FieldDisplayStatus } from "../ui/status";

export type DraftField = components["schemas"]["DraftField"];
export type FieldSpec = components["schemas"]["FieldSpec"];
export type ValueKind = components["schemas"]["ValueKind"];
export type Finding = components["schemas"]["Finding"];

/** Edited fields whose document value changed since the edit show as "stale" (DESIGN.md §4). */
export function displayStatus(field: DraftField): FieldDisplayStatus {
  const stale = field.decision.finding_ids?.some((id) => id.startsWith("CMD-02:")) ?? false;
  return field.status === "edited" && stale ? "stale" : field.status;
}

/** Format a value for its registry kind; amounts get the invoice currency when known. */
export function formatField(
  kind: ValueKind | undefined,
  value: string | null | undefined,
  locale: Locale,
  currency?: string | null,
): string | null {
  if (value === null || value === undefined) return null;
  switch (kind) {
    case "amount":
      return currency ? formatMoney(value, currency, locale) : formatNumber(value, locale);
    case "mass":
      return formatMass(value, locale);
    case "quantity":
    case "count":
      return formatNumber(value, locale);
    case "country":
      return formatCountry(value);
    case "code":
      return formatCommodityCode(value);
    default:
      return value;
  }
}

const NUMERIC_KINDS: ReadonlySet<ValueKind | undefined> = new Set(["amount", "mass", "quantity", "count"]);

/** A value as the editor shows it: numbers in the locale's format, everything else as stored. */
export function toEditable(kind: ValueKind | undefined, value: string | null | undefined, locale: Locale): string {
  if (value === null || value === undefined) return "";
  return NUMERIC_KINDS.has(kind) ? formatEditable(value, locale) : value;
}

/** What the user typed, back in the stored form (numbers with a dot, no grouping). */
export function fromEditable(kind: ValueKind | undefined, text: string, locale: Locale): string {
  return NUMERIC_KINDS.has(kind) ? parseEditable(text, locale) : text.trim();
}

/** Codes (CN/TARIC, EORI, …) are shown in the mono font. */
export function isMono(kind: ValueKind | undefined): boolean {
  return kind === "code";
}

export function specIndex(specs: readonly FieldSpec[]): Map<string, FieldSpec> {
  return new Map(specs.map((spec) => [spec.name, spec]));
}

/** Findings that still need input, most important first (severity, then impact). */
export function openFindings(findings: readonly Finding[]): Finding[] {
  const rank = { blocker: 0, decision: 1, check: 2, info: 3 } as const;
  return findings
    .filter((finding) => !finding.accepted)
    .sort(
      (a, b) =>
        rank[a.severity] - rank[b.severity] || Number(b.impact) - Number(a.impact),
    );
}

/**
 * The document most of a column's automatic values come from: it is named once in the
 * column header, and cells repeat their source only when it differs (DESIGN.md §5).
 * Null unless one document type supplies more than half of at least two such values.
 */
export function usualSource(fields: readonly (DraftField | undefined)[]): string | null {
  const counts = new Map<string, number>();
  let auto = 0;
  for (const field of fields) {
    const docType = field && displayStatus(field) === "auto" ? field.decision.candidates?.[0]?.doc_type : undefined;
    if (!docType) continue;
    auto += 1;
    counts.set(docType, (counts.get(docType) ?? 0) + 1);
  }
  for (const [docType, count] of counts) {
    if (auto >= 2 && count * 2 > auto) return docType;
  }
  return null;
}

/** An automatic value from the column's usual document: its source line would repeat the header. */
export function fromUsualSource(field: DraftField | undefined, usual: string | null): boolean {
  return Boolean(
    usual && field && displayStatus(field) === "auto" && field.decision.candidates?.[0]?.doc_type === usual,
  );
}

/** Every line misses this field (two lines or more): the column header says so once (DESIGN.md §5). */
export function missingInEveryLine(fields: readonly (DraftField | undefined)[]): boolean {
  return fields.length >= 2 && fields.every((field) => !field || displayStatus(field) === "missing");
}
