/** A sample document page for /design: an SVG data URL, so the viewer needs no backend. */
const LINES = [
  "COMMERCIAL INVOICE No 2024-118",
  "Ball valve DN50   240 PCS   18.240,00 EUR",
  "Gate valve DN80   120 PCS   30.080,00 EUR",
  "Total gross weight   1.226,00 kg",
  "Total   48.320,00 EUR",
];

const svg = [
  '<svg xmlns="http://www.w3.org/2000/svg" width="595" height="842" viewBox="0 0 595 842">',
  '<rect width="595" height="842" fill="white"/>',
  ...LINES.map(
    (line, index) =>
      `<text x="60" y="${100 + index * 40}" font-family="sans-serif" font-size="16">${line}</text>`,
  ),
  "</svg>",
].join("");

export const SAMPLE_PAGE_URL = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;

/** Where "1.226,00 kg" sits on the sample page, normalised like real evidence. */
// Line 4 has its baseline at y = 220 of 842; measured on the rendered sample.
export const SAMPLE_EVIDENCE = [
  { x: 0.335, y: 0.243 },
  { x: 0.49, y: 0.243 },
  { x: 0.49, y: 0.268 },
  { x: 0.335, y: 0.268 },
];

/** The sample page's lines as debug-view regions, one per OCR confidence tone. */
const TONES = ["exact", "high", "medium", "low", "high"] as const;
export const SAMPLE_REGIONS = LINES.map((_, index) => {
  const top = (100 + index * 40 - 18) / 842;
  const bottom = (100 + index * 40 + 6) / 842;
  return {
    id: `L${index + 1}`,
    page: 1,
    tone: TONES[index] ?? "exact",
    selected: index === 1,
    polygon: [
      { x: 0.09, y: top },
      { x: 0.8, y: top },
      { x: 0.8, y: bottom },
      { x: 0.09, y: bottom },
    ],
  };
});
