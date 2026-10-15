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
export const SAMPLE_EVIDENCE = [
  { x: 0.42, y: 0.205 },
  { x: 0.62, y: 0.205 },
  { x: 0.62, y: 0.23 },
  { x: 0.42, y: 0.23 },
];
