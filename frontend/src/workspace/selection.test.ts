import { selectionOf } from "./WorkspacePage";

test("export gap targets become workspace selections", () => {
  expect(selectionOf("header.gross_mass_kg")).toEqual({ kind: "header", field: "gross_mass_kg" });
  expect(selectionOf("lines[source-row-1].commodity_code")).toEqual({
    kind: "line",
    lineKey: "source-row-1",
    field: "commodity_code",
  });
  expect(selectionOf("export.lrn")).toBeNull();
});
