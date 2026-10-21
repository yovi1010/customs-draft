import type { PreviewRow } from "../api/exports";
import type { PacketView } from "../api/packets";
import { CATALOGUES, type MessageKey, type MessageValues } from "../i18n/i18n";
import { canEdit, rowChip, rowLabel, rowValue, type RowContext } from "./xmlRows";

const t = (key: MessageKey, values?: MessageValues) =>
  Object.entries(values ?? {}).reduce((text, [name, value]) => text.replace(`{${name}}`, String(value)), CATALOGUES.en[key]);
const VIEW = {
  state: {
    documents: [{ document_id: "cmr:1-1", doc_type: "cmr", excluded: false }],
    draft: { header: { exporter_name: { value: null, status: "missing", decision: { candidates: [] } } }, lines: [] },
  },
} as unknown as PacketView;  // prettier-ignore
const ctx: RowContext = {
  view: VIEW, locale: "en", t, provenance: () => "from invoice", documentLabel: (d) => d.toUpperCase(),
  lrnTyped: false, admin: false, lines: 3,
};  // prettier-ignore
const row = (r: Partial<PreviewRow>): PreviewRow =>
  ({ element: "X", label: "x", value: "1", kind: "code", source: "template", status: "ok", ...r }) as PreviewRow;

test("read-only rows say why; amber only when the XML needs the value", () => {
  expect(rowChip(row({ source: "template" }), ctx)).toMatchObject({ readOnly: true, status: "auto", provenance: "declaration template · fixed" });
  expect(rowChip(row({ source: "generated" }), ctx).provenance).toBe("generated when the file is written");
  expect(rowChip(row({ source: "calculated" }), ctx).provenance).toContain("edit the lines");
  expect(rowChip(row({ source: "calculated", value: null, status: "missing" }), ctx)).toMatchObject({
    status: "missing", provenance: "Missing on a line · fill in the line", readOnly: true,
  });
  // An empty draft field the XML does not need stays quiet.
  const exporter = row({ source: "draft", path: "header.exporter_name", value: null, label: "exporter_name" });
  expect(rowChip(exporter, ctx)).toMatchObject({ status: "auto", provenance: "not in the XML · optional", readOnly: false });
  expect(rowChip(row({ source: "draft", path: "header.x", status: "format" }), ctx).provenance).toBe("Not in the expected format");
});  // prettier-ignore

test("who can change what: draft fields, the LRN, and company settings for admins", () => {
  expect(canEdit(row({ source: "draft", path: "lines[k].amount" }), false)).toBe(true);
  expect(canEdit(row({ source: "lrn", path: "export.lrn" }), false)).toBe(true);
  expect(canEdit(row({ source: "company", path: "export.sender" }), false)).toBe(false);
  expect(canEdit(row({ source: "company", path: "export.sender" }), true)).toBe(true);
  for (const source of ["template", "calculated", "generated", "document"] as const) {
    expect(canEdit(row({ source }), true)).toBe(false);
  }
});

test("labels and values go through the catalogue and format.ts", () => {
  expect(rowLabel(row({ label: "statistical_value" }), "line", t)).toBe("Statistical value");
  expect(rowLabel(row({ label: "sender", source: "company" }), "header", t)).toBe("MISV sender");
  expect(rowLabel(row({ label: "gross_mass_kg" }), "line", t)).toBe("Gross (kg)");
  expect(rowLabel(row({ label: "gross_mass_kg" }), "header", t)).toBe("Gross mass");
  expect(rowValue(row({ kind: "commodity", value: "8481808190" }), "en")?.replace(/\s/g, " ")).toBe("8481 80 81 90");
  expect(rowValue(row({ kind: "money", value: "6000.00", unit: "EUR" }), "en")?.replace(/\s/g, " ")).toBe("6,000.00 EUR");
  expect(rowChip(row({ source: "document", document_id: "cmr:1-1" }), ctx).provenance).toBe("from CMR");
});
