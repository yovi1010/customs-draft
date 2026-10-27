import { NBSP, NNBSP, THIN_SPACE } from "../format";
import {
  displayStatus,
  formatField,
  fromUsualSource,
  missingInEveryLine,
  openFindings,
  usualSource,
  type DraftField,
  type Finding,
} from "./fields";

const field = (status: DraftField["status"], findingIds: string[] = []): DraftField => ({
  value: "1",
  status,
  decision: { candidates: [], chosen_by: "rule", finding_ids: findingIds },
});

test("an edit whose document value changed is shown as stale", () => {
  expect(displayStatus(field("edited", ["CMD-02:header.gross_mass_kg"]))).toBe("stale");
  expect(displayStatus(field("edited"))).toBe("edited");
  expect(displayStatus(field("decision", ["MASS-01:header.gross_mass_kg"]))).toBe("decision");
});

test("values are formatted by their registry kind", () => {
  expect(formatField("amount", "48320.00", "bg", "EUR")).toBe(`48${NNBSP}320,00${NBSP}EUR`);
  expect(formatField("mass", "1226.500", "en")).toBe(`1,226.5${NBSP}kg`);
  expect(formatField("code", "8481808190", "en")).toBe(
    ["8481", "80", "81", "90"].join(THIN_SPACE),
  );
  expect(formatField("country", "tr", "en")).toBe("TR");
  expect(formatField("text", null, "en")).toBeNull();
});

test("open findings are ordered by severity, then impact", () => {
  const finding = (id: string, severity: Finding["severity"], impact: string, accepted = false) =>
    ({ finding_id: id, severity, impact, accepted }) as Finding;
  const ordered = openFindings([
    finding("a", "check", "0"),
    finding("b", "decision", "10"),
    finding("c", "decision", "500"),
    finding("d", "decision", "900", true),
  ]);
  expect(ordered.map((f) => f.finding_id)).toEqual(["c", "b", "a"]);
});

test("a column's usual source is the document behind most of its automatic values", () => {
  const from = (docType: string, status: DraftField["status"] = "auto"): DraftField => ({
    value: "1",
    status,
    decision: {
      candidates: [
        { doc_type: docType, document_id: "d", value: "1", observation_ids: ["o"], confidence: "0.9", remembered: false, verified: true, ambiguous_number: false },
      ],
      chosen_by: "rule",
      finding_ids: [],
    },
  });
  const lines = [from("packing_list"), from("packing_list"), from("commercial_invoice"), undefined];
  expect(usualSource(lines)).toBe("packing_list");
  expect(fromUsualSource(lines[0], "packing_list")).toBe(true);
  expect(fromUsualSource(lines[2], "packing_list")).toBe(false);
  // A value that needs a look keeps its own line, whatever its source.
  expect(fromUsualSource(from("packing_list", "check"), "packing_list")).toBe(false);
  // No majority, or a single value: nothing moves to the header.
  expect(usualSource([from("cmr"), from("packing_list")])).toBeNull();
  expect(usualSource([from("cmr")])).toBeNull();
  expect(usualSource([from("cmr", "missing"), from("cmr", "edited")])).toBeNull();
});

test("a field missing on every line is flagged once, for the column", () => {
  const missing: DraftField = { value: null, status: "missing", decision: { candidates: [], chosen_by: "no_source", finding_ids: [] } };
  expect(missingInEveryLine([missing, undefined, missing])).toBe(true);
  expect(missingInEveryLine([missing, { ...missing, value: "1", status: "auto" }])).toBe(false);
  expect(missingInEveryLine([missing])).toBe(false);
});
