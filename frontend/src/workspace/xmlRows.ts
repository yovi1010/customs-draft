/**
 * Pure helpers for the Review XML view (DESIGN.md §5): a preview row as a ValueChip, its
 * label, and whether and how it can be changed. Amber means the XML needs the value.
 */
import type { PreviewRow } from "../api/exports";
import type { PacketView } from "../api/packets";
import {
  formatCommodityCode,
  formatCountry,
  formatDateTime,
  formatMass,
  formatMoney,
  formatNumber,
  type Locale,
} from "../format";
import { isMessageKey, type MessageKey, type MessageValues } from "../i18n/i18n";
import type { FieldDisplayStatus } from "../ui/status";
import { displayStatus, type DraftField, type ValueKind } from "./fields";
import { parseTarget } from "./provenance";

type T = (key: MessageKey, values?: MessageValues) => string;
export type Scope = "header" | "line";

export type RowContext = {
  view: PacketView;
  locale: Locale;
  t: T;
  provenance: (field: DraftField) => string;
  documentLabel: (docType: string) => string;
  lrnTyped: boolean;
  admin: boolean;
  /** The number of lines of the goods item a calculated row combines (0 outside an item). */
  lines: number;
};

export type RowChip = {
  value: string | null;
  provenance: string;
  status: FieldDisplayStatus;
  mono: boolean;
  readOnly: boolean;
};

/** Combined values that only repeat the line when a goods item has one line. */
export const MIRRORED: ReadonlySet<string> = new Set([
  "description", "commodity_code", "gross_mass_kg", "net_mass_kg", "supplementary_units",
  "origin", "packages_count",
]);  // prettier-ignore

/** The draft field a row's path points at ("header.x", "lines[key].x"). */
export function fieldAt(view: PacketView, path: string | null | undefined): DraftField | undefined {
  const place = parseTarget(path ?? "");
  if (!place) return undefined;
  if (place.kind === "header") return view.state.draft.header[place.field];
  return view.state.draft.lines.find((line) => line.line_key === place.lineKey)?.fields[place.field];
}

/** The field name of a path, for labels and editor hints. */
export function fieldName(path: string): string {
  return path.slice(path.lastIndexOf(".") + 1);
}

export function rowLabel(row: PreviewRow, scope: Scope, t: T): string {
  const field = scope === "line" ? ["field.line", "field.header"] : ["field.header", "field.line"];
  const keys = [
    ...(row.source === "company" ? [`export.dialog.setting.${row.label}`] : []),
    `xml.label.${row.label}`,
    ...field.map((prefix) => `${prefix}.${row.label}`),
  ];
  const key = keys.find(isMessageKey);
  return key ? t(key) : row.label;
}

/** The value as the XML writes it, formatted for the screen. */
export function rowValue(row: PreviewRow, locale: Locale): string | null {
  const { value } = row;
  if (value === null || value === undefined) return null;
  switch (row.kind) {
    case "commodity":
      return formatCommodityCode(value);
    case "money":
      return row.unit ? formatMoney(value, row.unit, locale) : formatNumber(value, locale);
    case "mass":
      return formatMass(value, locale);
    case "quantity":
    case "count":
      return formatNumber(value, locale);
    case "country":
      return formatCountry(value);
    case "datetime":
      return formatDateTime(value, locale);
    default:
      return value;
  }
}

/** The registry kind the value editor converts with (numbers in the locale's format). */
export function editKind(row: PreviewRow): ValueKind | undefined {
  const kinds: Partial<Record<PreviewRow["kind"], ValueKind>> = {
    money: "amount", mass: "mass", quantity: "quantity", count: "count", commodity: "code",
  };  // prettier-ignore
  return kinds[row.kind];
}

/** Draft fields, company settings (admins) and the LRN are changed here; nothing else. */
export function canEdit(row: PreviewRow, admin: boolean): boolean {
  if (row.source === "draft" || row.source === "lrn") return Boolean(row.path);
  return row.source === "company" && admin;
}

export function rowChip(row: PreviewRow, ctx: RowContext): RowChip {
  const { t } = ctx;
  const chip = (status: FieldDisplayStatus, provenance: string, readOnly = true): RowChip => ({
    value: rowValue(row, ctx.locale),
    provenance,
    status,
    mono: row.kind === "code" || row.kind === "commodity",
    readOnly,
  });
  if (row.status !== "ok") {
    const why =
      row.status === "format"
        ? t("xml.status.format")
        : row.source === "calculated" && ctx.lines > 0
          ? t("xml.status.missingOnLine")
          : t("provenance.missingForXml");
    return chip("missing", why, row.source !== "draft");
  }
  const empty = row.value === null || row.value === undefined;
  switch (row.source) {
    case "draft": {
      const field = fieldAt(ctx.view, row.path);
      if (!field || empty) return chip("auto", t("xml.source.optional"), false);
      return chip(displayStatus(field), ctx.provenance(field), false);
    }
    case "company":
      return chip("auto", t(ctx.admin ? "xml.source.company" : "xml.source.companyAdmin"));
    case "lrn":
      return chip(ctx.lrnTyped ? "edited" : "auto", t(ctx.lrnTyped ? "xml.source.lrnTyped" : "xml.source.lrnProposed"));
    case "document": {
      const document = ctx.view.state.documents.find((d) => d.document_id === row.document_id);
      const label = ctx.documentLabel(document?.doc_type ?? "other");
      return chip("auto", t("provenance.fromDocumentType", { document: label }), !document);
    }
    default:
      if (empty) return chip("auto", t("xml.source.optional"));
      if (row.source === "template") return chip("auto", t("xml.source.template"));
      if (row.source === "generated") return chip("auto", t("xml.source.generated"));
      return chip(
        "auto",
        ctx.lines > 1 ? t("xml.source.combined", { count: ctx.lines }) : t("xml.source.calculated"),
      );
  }
}
