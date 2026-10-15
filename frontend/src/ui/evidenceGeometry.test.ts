import { rotatePoint, svgPoints } from "./evidenceGeometry";

const topLeftWord = [
  { x: 0.1, y: 0.05 },
  { x: 0.3, y: 0.05 },
  { x: 0.3, y: 0.07 },
  { x: 0.1, y: 0.07 },
];

test.each([
  [0, { x: 0.1, y: 0.05 }],
  [90, { x: 0.95, y: 0.1 }], // top-left of a portrait page ends up top-right
  [180, { x: 0.9, y: 0.95 }],
  [270, { x: 0.05, y: 0.9 }],
  [-90, { x: 0.05, y: 0.9 }],
])("rotation %i moves the corner where the page puts it", (rotation, expected) => {
  const point = rotatePoint({ x: 0.1, y: 0.05 }, rotation);
  expect(point.x).toBeCloseTo(expected.x);
  expect(point.y).toBeCloseTo(expected.y);
});

test("svg points are rotated and rounded", () => {
  expect(svgPoints(topLeftWord, 0)).toBe("0.1,0.05 0.3,0.05 0.3,0.07 0.1,0.07");
  expect(svgPoints(topLeftWord, 90)).toBe("0.95,0.1 0.95,0.3 0.93,0.3 0.93,0.1");
  expect(svgPoints([], 0)).toBe("");
});
