/**
 * Pure engineering-camera math for the CAD preview.
 *
 * Geometry is never altered here. All operations return a new immutable camera
 * state; the viewer applies it to the Three.js orthographic camera.
 */

export const DEFAULT_DIRECTION = [1.35, -1.75, 1.2];
export const DEFAULT_MARGIN = 1.18;
export const MIN_ZOOM = 0.25;
export const MAX_ZOOM = 8;
const MAX_PITCH_DEGREE = 89;
const ORBIT_SENSITIVITY = 0.0075;

function clamp(value, low, high) {
  return Math.min(high, Math.max(low, value));
}

function length(vector) {
  return Math.hypot(vector[0], vector[1], vector[2]);
}

function normalize(vector) {
  const magnitude = length(vector);
  if (!Number.isFinite(magnitude) || magnitude <= 0) return [0, 0, 1];
  return [vector[0] / magnitude, vector[1] / magnitude, vector[2] / magnitude];
}

function cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function add(a, b) {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
}

function subtract(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function scale(vector, factor) {
  return [vector[0] * factor, vector[1] * factor, vector[2] * factor];
}

function bboxCenter(bbox) {
  return [(bbox[0] + bbox[1]) / 2, (bbox[2] + bbox[3]) / 2, (bbox[4] + bbox[5]) / 2];
}

function bboxRadius(bbox) {
  const extents = [bbox[1] - bbox[0], bbox[3] - bbox[2], bbox[5] - bbox[4]];
  return Math.max(0.5 * Math.hypot(...extents), 1e-6);
}

function fittedWorldHeight(radius, aspect) {
  const safeAspect = Number.isFinite(aspect) && aspect > 0.05 ? aspect : 1;
  return (2 * radius * DEFAULT_MARGIN) / Math.min(1, safeAspect);
}

function directionFrom(yaw, pitch) {
  const cosPitch = Math.cos(pitch);
  return [cosPitch * Math.cos(yaw), cosPitch * Math.sin(yaw), Math.sin(pitch)];
}

function viewBasis(state) {
  const direction = directionFrom(state.yaw, state.pitch);
  const right = normalize(cross([0, 0, 1], direction));
  const forward = scale(direction, -1);
  const screenUp = normalize(cross(right, forward));
  return { direction, right, screenUp };
}

export function cameraView(state) {
  const { direction, right, screenUp } = viewBasis(state);
  const halfHeight = state.fitHeight / (2 * state.zoom);
  const halfWidth = halfHeight * state.aspect;
  const distance = state.radius * 4;
  return {
    target: [...state.target],
    position: add(state.target, scale(direction, distance)),
    up: [0, 0, 1],
    left: -halfWidth,
    right: halfWidth,
    top: halfHeight,
    bottom: -halfHeight,
    near: Math.max(distance - state.radius * 1.5, state.radius * 0.01),
    far: distance + state.radius * 2.5,
    distance,
    rightVector: right,
    upVector: screenUp,
    forward: scale(direction, -1),
  };
}

export function createCameraState(bbox, { aspect = 1 } = {}) {
  if (!Array.isArray(bbox) || bbox.length !== 6 || !bbox.every(Number.isFinite)) {
    throw new Error("A finite mesh bounding box is required.");
  }
  const initialDirection = normalize(DEFAULT_DIRECTION);
  const yaw = Math.atan2(initialDirection[1], initialDirection[0]);
  const pitch = Math.asin(clamp(initialDirection[2], -1, 1));
  const target = bboxCenter(bbox);
  const radius = bboxRadius(bbox);
  const safeAspect = Number.isFinite(aspect) && aspect > 0.05 ? aspect : 1;
  return {
    bbox: [...bbox],
    target,
    yaw,
    pitch,
    zoom: 1,
    radius,
    aspect: safeAspect,
    fitHeight: fittedWorldHeight(radius, safeAspect),
    initial: { target: [...target], yaw, pitch, zoom: 1 },
  };
}

export function orbitCamera(state, deltaX, deltaY) {
  const yaw = state.yaw - deltaX * ORBIT_SENSITIVITY;
  const maxPitch = (MAX_PITCH_DEGREE * Math.PI) / 180;
  const pitch = clamp(state.pitch + deltaY * ORBIT_SENSITIVITY, -maxPitch, maxPitch);
  return { ...state, yaw, pitch };
}

export function panCamera(state, deltaX, deltaY, viewportWidth, viewportHeight) {
  const width = Math.max(1, viewportWidth);
  const height = Math.max(1, viewportHeight);
  const distance = cameraView(state);
  const worldPerPixel = (distance.top - distance.bottom) / height;
  const target = add(
    state.target,
    add(scale(distance.rightVector, -deltaX * worldPerPixel), scale(distance.upVector, deltaY * worldPerPixel)),
  );
  return { ...state, target };
}

export function zoomCamera(state, factor, ndcX = 0, ndcY = 0) {
  if (!Number.isFinite(factor) || factor <= 0) return state;
  const zoom = clamp(state.zoom * factor, MIN_ZOOM, MAX_ZOOM);
  const applied = zoom / state.zoom;
  if (applied === 1) return state;
  const view = cameraView(state);
  const halfHeight = (view.top - view.bottom) / 2;
  const halfWidth = (view.right - view.left) / 2;
  const cursorPoint = add(
    state.target,
    add(scale(view.rightVector, ndcX * halfWidth), scale(view.upVector, ndcY * halfHeight)),
  );
  const target = subtract(cursorPoint, scale(subtract(cursorPoint, state.target), 1 / applied));
  return { ...state, zoom, target };
}

export function fitCamera(state, { aspect = state.aspect } = {}) {
  const safeAspect = Number.isFinite(aspect) && aspect > 0.05 ? aspect : 1;
  return {
    ...state,
    target: bboxCenter(state.bbox),
    zoom: 1,
    aspect: safeAspect,
    fitHeight: fittedWorldHeight(state.radius, safeAspect),
  };
}

export function resetCamera(state, { aspect = state.aspect } = {}) {
  const safeAspect = Number.isFinite(aspect) && aspect > 0.05 ? aspect : 1;
  return {
    ...state,
    target: [...state.initial.target],
    yaw: state.initial.yaw,
    pitch: state.initial.pitch,
    zoom: state.initial.zoom,
    aspect: safeAspect,
    fitHeight: fittedWorldHeight(state.radius, safeAspect),
  };
}

export function resizeCamera(state, aspect) {
  const safeAspect = Number.isFinite(aspect) && aspect > 0.05 ? aspect : 1;
  return {
    ...state,
    aspect: safeAspect,
    fitHeight: fittedWorldHeight(state.radius, safeAspect),
  };
}

export function cameraStateIsValid(state) {
  return Boolean(
    state &&
    Array.isArray(state.target) && state.target.every(Number.isFinite) &&
    Number.isFinite(state.yaw) && Number.isFinite(state.pitch) &&
    Number.isFinite(state.zoom) && state.zoom >= MIN_ZOOM && state.zoom <= MAX_ZOOM &&
    Number.isFinite(state.aspect) && state.aspect > 0 &&
    Number.isFinite(state.fitHeight) && state.fitHeight > 0 &&
    state.pitch >= -Math.PI / 2 && state.pitch <= Math.PI / 2,
  );
}

export function orientationAxes(state) {
  const { right, screenUp, direction } = viewBasis(state);
  const axis = (vector) => ({
    x: dot(vector, right),
    y: -dot(vector, screenUp),
    z: dot(vector, direction),
  });
  return { x: axis([1, 0, 0]), y: axis([0, 1, 0]), z: axis([0, 0, 1]) };
}

export function cameraSignature(state) {
  return {
    target: state.target.map((value) => Number(value.toFixed(6))),
    yaw: Number(state.yaw.toFixed(6)),
    pitch: Number(state.pitch.toFixed(6)),
    zoom: Number(state.zoom.toFixed(6)),
    aspect: Number(state.aspect.toFixed(6)),
  };
}
