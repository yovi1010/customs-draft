/**
 * Evidence polygons are stored normalised (0..1) in the page's unrotated space (backend
 * facts/layout.py). Viewers draw pages upright, so the overlay is rotated the same way.
 */
export type Point = { x: number; y: number };

/** Map an unrotated point onto the page as displayed after a clockwise rotation. */
export function rotatePoint({ x, y }: Point, rotation: number): Point {
  switch (((rotation % 360) + 360) % 360) {
    case 90:
      return { x: 1 - y, y: x };
    case 180:
      return { x: 1 - x, y: 1 - y };
    case 270:
      return { x: y, y: 1 - x };
    default:
      return { x, y };
  }
}

/** SVG `points` for a polygon in a 0..1 viewBox, rotated to match the displayed page. */
export function svgPoints(polygon: readonly Point[], rotation: number): string {
  return polygon
    .map((point) => rotatePoint(point, rotation))
    .map(({ x, y }) => `${round(x)},${round(y)}`)
    .join(" ");
}

function round(value: number): number {
  return Math.round(value * 10000) / 10000;
}
