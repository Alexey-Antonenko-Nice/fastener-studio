import test from "node:test";
import assert from "node:assert/strict";

import {
  MAX_ZOOM,
  MIN_ZOOM,
  cameraStateIsValid,
  cameraView,
  createCameraState,
  fitCamera,
  orientationAxes,
  orbitCamera,
  panCamera,
  resetCamera,
  resizeCamera,
  zoomCamera,
} from "../camera-controller.js";

const BBOX = [-5, 5, -5, 5, -20, 4];

function screenOf(point, state) {
  const view = cameraView(state);
  const halfWidth = (view.right - view.left) / 2;
  const halfHeight = (view.top - view.bottom) / 2;
  const delta = [point[0] - state.target[0], point[1] - state.target[1], point[2] - state.target[2]];
  return [
    delta[0] * view.rightVector[0] + delta[1] * view.rightVector[1] + delta[2] * view.rightVector[2],
    (delta[0] * view.upVector[0] + delta[1] * view.upVector[1] + delta[2] * view.upVector[2]) / halfHeight,
  ].map((value, index) => value / (index === 0 ? halfWidth : 1));
}

test("creates a finite Z-up initial engineering camera around the mesh center", () => {
  const state = createCameraState(BBOX, { aspect: 16 / 9 });
  assert.deepEqual(state.target, [0, 0, -8]);
  assert.equal(state.zoom, 1);
  assert.ok(cameraStateIsValid(state));
  assert.ok(state.fitHeight > 20);
  const view = cameraView(state);
  assert.ok(view.position.every(Number.isFinite));
  assert.deepEqual(view.up, [0, 0, 1]);
  assert.ok(view.far > view.near && view.near > 0);
});

test("orbit keeps the inspection target stable and allows underside access", () => {
  const state = createCameraState(BBOX, { aspect: 1 });
  const rotated = orbitCamera(state, 120, -90);
  assert.deepEqual(rotated.target, state.target);
  assert.notEqual(rotated.yaw, state.yaw);
  assert.notEqual(rotated.pitch, state.pitch);
  assert.ok(cameraStateIsValid(rotated));
  const underside = orbitCamera(state, 0, -100000);
  assert.ok(underside.pitch < 0);
  assert.ok(underside.pitch >= -Math.PI / 2);
  assert.ok(cameraStateIsValid(underside));
});

test("pan translates target and camera together without changing orientation or zoom", () => {
  const state = createCameraState(BBOX, { aspect: 1 });
  const panned = panCamera(state, 60, 30, 800, 400);
  assert.notDeepEqual(panned.target, state.target);
  assert.equal(panned.yaw, state.yaw);
  assert.equal(panned.pitch, state.pitch);
  assert.equal(panned.zoom, state.zoom);
  const before = cameraView(state);
  const after = cameraView(panned);
  assert.ok(Math.hypot(
    after.position[0] - before.position[0],
    after.position[1] - before.position[1],
    after.position[2] - before.position[2],
  ) > 0);
});

test("zoom is bounded and cursor-centered", () => {
  const state = createCameraState(BBOX, { aspect: 4 / 3 });
  const ndc = [0.42, -0.28];
  const view = cameraView(state);
  const halfHeight = (view.top - view.bottom) / 2;
  const halfWidth = (view.right - view.left) / 2;
  const point = [
    state.target[0] + view.rightVector[0] * ndc[0] * halfWidth + view.upVector[0] * ndc[1] * halfHeight,
    state.target[1] + view.rightVector[1] * ndc[0] * halfWidth + view.upVector[1] * ndc[1] * halfHeight,
    state.target[2] + view.rightVector[2] * ndc[0] * halfWidth + view.upVector[2] * ndc[1] * halfHeight,
  ];
  const zoomed = zoomCamera(state, 2, ndc[0], ndc[1]);
  const before = screenOf(point, state);
  const after = screenOf(point, zoomed);
  assert.ok(Math.abs(before[0] - after[0]) < 1e-6);
  assert.ok(Math.abs(before[1] - after[1]) < 1e-6);
  assert.ok(zoomed.zoom > state.zoom);
  assert.equal(zoomCamera(state, 1e9).zoom, MAX_ZOOM);
  assert.equal(zoomCamera(state, 1e-9).zoom, MIN_ZOOM);
});

test("fit preserves orientation, reset restores initial orientation deterministically", () => {
  let state = createCameraState(BBOX, { aspect: 16 / 9 });
  const initial = state.initial;
  state = orbitCamera(state, 100, 40);
  const oriented = { yaw: state.yaw, pitch: state.pitch };
  const panned = panCamera(state, 100, -50, 900, 500);
  const fitted = fitCamera(panned, { aspect: 1.2 });
  assert.deepEqual({ yaw: fitted.yaw, pitch: fitted.pitch }, oriented);
  assert.equal(fitted.zoom, 1);
  assert.deepEqual(fitted.target, [0, 0, -8]);
  const first = resetCamera(fitted, { aspect: 1.2 });
  const second = resetCamera(first, { aspect: 1.2 });
  assert.deepEqual(first.target, initial.target);
  assert.equal(first.yaw, initial.yaw);
  assert.equal(first.pitch, initial.pitch);
  assert.equal(first.zoom, 1);
  assert.deepEqual(second.target, first.target);
  assert.equal(second.yaw, first.yaw);
  assert.equal(second.pitch, first.pitch);
});

test("resize preserves user target/orientation/zoom and updates aspect", () => {
  const state = orbitCamera(panCamera(createCameraState(BBOX, { aspect: 2 }), 20, 10, 800, 400), 30, 15);
  const resized = resizeCamera(state, 0.8);
  assert.equal(resized.aspect, 0.8);
  assert.deepEqual(resized.target, state.target);
  assert.equal(resized.yaw, state.yaw);
  assert.equal(resized.pitch, state.pitch);
  assert.equal(resized.zoom, state.zoom);
  assert.ok(cameraStateIsValid(resized));
});

test("orientation axes reflect the camera and geometry source is never changed", () => {
  const bbox = [...BBOX];
  const state = createCameraState(bbox, { aspect: 1 });
  assert.deepEqual(bbox, BBOX);
  const axes = orientationAxes(state);
  for (const value of Object.values(axes)) {
    assert.ok(Number.isFinite(value.x) && Number.isFinite(value.y) && Number.isFinite(value.z));
  }
  const rotated = orbitCamera(state, 200, 80);
  const rotatedAxes = orientationAxes(rotated);
  assert.notDeepEqual(rotatedAxes, axes);
  assert.deepEqual(rotated.bbox, BBOX);
});
