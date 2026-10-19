import { fieldOf } from "./AttributionPanel";
import { byVersion } from "./AttributionPage";

test("counts are one row per extractor version with every category", () => {
  const rows = byVersion([
    { extractor_version: "v1", category: "extraction", count: 2 },
    { extractor_version: "v1", category: "possibly_ocr", count: 1 },
    { extractor_version: null, category: "missing_data", count: 3 },
  ]);
  expect(rows).toHaveLength(2);
  expect(rows[0]).toMatchObject({ version: "v1", total: 3 });
  expect(rows[0]?.counts).toMatchObject({ extraction: 2, possibly_ocr: 1, hallucination: 0 });
  expect(rows[1]).toMatchObject({ version: null, total: 3 });
});

test("a target names its scope and field", () => {
  expect(fieldOf("header.gross_mass_kg")).toEqual({ scope: "header", field: "gross_mass_kg" });
  expect(fieldOf("lines[source-row-abc].amount")).toEqual({ scope: "line", field: "amount" });
});
