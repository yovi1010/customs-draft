import { toneOf } from "./DebugPage";

const line = (confidence: string | null) => ({ line_id: "L", text: "x", polygon: [], confidence });

test("lines are toned by OCR confidence; text-layer lines are exact", () => {
  expect(toneOf(line(null))).toBe("exact");
  expect(toneOf(line("0.95"))).toBe("high");
  expect(toneOf(line("0.80"))).toBe("medium");
  expect(toneOf(line("0.40"))).toBe("low");
});
