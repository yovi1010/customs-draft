import { NBSP, NNBSP, THIN_SPACE } from "../format";
import { displayStatus, formatField, openFindings, type DraftField, type Finding } from "./fields";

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
