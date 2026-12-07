/**
 * Deterministic orthographic fitting for the CAD preview.
 *
 * The mesh remains in source millimetres and its original origin. Only camera
 * position/projection are derived here.
 */

const DEFAULT_DIRECTION = [1.35, -1.75, 1.2];
const DEFAULT_MARGIN = 1.18;

function normalize(vector) {
  const length = Math.hypot(vector[0], vector[1], vector[2]);
  if (!Number.isFinite(length) || length <= 0) return [1, -1, 1];
  return [vector[0] / length, vector[1] / length, vector[2] / length];
}

export function fitOrthographicCamera(bbox, {
  aspect = 1,
  margin = DEFAULT_MARGIN,
  direction = DEFAULT_DIRECTION,
} = {}) {
  if (!Array.isArray(bbox) || bbox.length !== 6 || !bbox.every(Number.isFinite)) {
    throw new Error("A finite mesh bounding box is required.");
  }
  const [xmin, xmax, ymin, ymax, zmin, zmax] = bbox;
  const center = [(xmin + xmax) / 2, (ymin + ymax) / 2, (zmin + zmax) / 2];
  const extents = [xmax - xmin, ymax - ymin, zmax - zmin];
  const radius = Math.max(0.5 * Math.hypot(...extents), 1e-6);
  const safeAspect = Number.isFinite(aspect) && aspect > 0.05 ? aspect : 1;
  const directionUnit = normalize(direction);
  const distance = radius * 4;
  const halfHeight = (radius * Math.max(margin, 1.01)) / Math.min(1, safeAspect);
  const halfWidth = halfHeight * safeAspect;
  const near = Math.max(radius * 0.01, 1e-6);
  const far = distance + radius * 2.5;
  return {
    target: center,
    position: [
      center[0] + directionUnit[0] * distance,
      center[1] + directionUnit[1] * distance,
      center[2] + directionUnit[2] * distance,
    ],
    up: [0, 0, 1],
    left: -halfWidth,
    right: halfWidth,
    top: halfHeight,
    bottom: -halfHeight,
    near,
    far,
    radius,
    aspect: safeAspect,
  };
}
