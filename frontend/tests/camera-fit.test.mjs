import test from "node:test";
import assert from "node:assert/strict";

import { fitOrthographicCamera } from "../camera-fit.js";

test("fits a long screw with finite camera values and no normalization", () => {
  const bbox = [-5, 5, -5, 5, -20, 4];
  const fit = fitOrthographicCamera(bbox, { aspect: 16 / 9 });
  assert.deepEqual(fit.target, [0, 0, -8]);
  assert.ok(fit.position.every(Number.isFinite));
  assert.ok(fit.left < 0 && fit.right > 0 && fit.top > 0 && fit.bottom < 0);
  assert.ok(fit.right - fit.left >= 10);
  assert.ok(fit.top - fit.bottom >= 10);
  assert.ok(fit.near > 0 && fit.far > fit.near);
  assert.deepEqual(fit.up, [0, 0, 1]);
});

test("portrait viewport expands the vertical frustum to contain width", () => {
  const bbox = [-5, 5, -5, 5, -20, 4];
  const wide = fitOrthographicCamera(bbox, { aspect: 2 });
  const tall = fitOrthographicCamera(bbox, { aspect: 0.5 });
  assert.ok(tall.top - tall.bottom > wide.top - wide.bottom);
  assert.ok(tall.right - tall.left >= 10);
  assert.ok(wide.right - wide.left >= 10);
});

test("thin washer and compact nut remain finite and centered", () => {
  for (const bbox of [[-10, 10, -10, 10, 0, 2], [-4, 4, -4, 4, 0, 8], [-0.1, 0.1, -0.1, 0.1, 0, 0.2]]) {
    const fit = fitOrthographicCamera(bbox, { aspect: 1366 / 768 });
    assert.ok(fit.position.every(Number.isFinite));
    assert.ok(fit.left < fit.right && fit.bottom < fit.top);
    assert.ok(fit.near > 0 && fit.far > fit.near);
  }
});

test("rejects invalid bounding boxes", () => {
  assert.throws(() => fitOrthographicCamera(null));
  assert.throws(() => fitOrthographicCamera([0, 1, 0, 1, 0, Infinity]));
});
