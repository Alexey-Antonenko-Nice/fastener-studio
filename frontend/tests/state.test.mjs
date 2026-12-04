import test from "node:test";
import assert from "node:assert/strict";

import {
  FAMILIES,
  canDownload,
  createInitialState,
  mapThreadLengthToApi,
  parseThreadLengthValue,
  selectFamily,
  threadLengthOptions,
  threadLengthValue,
  updateSelection,
  visibleControls,
  applyOptionsResponse,
  beginOptionsRequest,
} from "../state.js";
import { MOCK_OPTIONS } from "../mock-data.js";

test("six permanent family choices are defined", () => {
  assert.deepEqual(
    FAMILIES.map((family) => family.label),
    [
      "Hexagonal bolts",
      "Socket-head cap screws",
      "Countersunk screws",
      "Set screws",
      "Hexagonal nuts",
      "Plain washers",
    ],
  );
});

test("initial state has a selected family and no artifact or download", () => {
  const state = createInitialState();
  assert.equal(state.familyId, "hex-bolt");
  assert.equal(state.artifact, null);
  assert.equal(canDownload(state), false);
  assert.equal(state.request.status, "idle");
});

test("family-specific controls remain relevant", () => {
  assert.equal(visibleControls("washer").includes("threadLength"), false);
  assert.equal(visibleControls("washer").includes("appearance"), false);
  assert.equal(visibleControls("hex-nut").includes("length"), false);
  assert.equal(visibleControls("hex-nut").includes("appearance"), true);
  assert.equal(visibleControls("set-screw").includes("point"), true);
  assert.equal(visibleControls("set-screw").includes("threadLength"), false);
  assert.equal(visibleControls("countersunk").includes("threadLength"), true);
});

test("thread length is one combined control with full and specific values", () => {
  let state = createInitialState("countersunk");
  const options = threadLengthOptions(state);
  assert.equal(options[0].label, "Full length");
  assert.ok(options.length > 1);
  assert.equal(threadLengthValue(state), "full");
  state = updateSelection(state, { threadLength: { mode: "specific", mm: "16" } });
  assert.equal(threadLengthValue(state), "specific:16");
  assert.deepEqual(mapThreadLengthToApi(state.selections), {
    thread_coverage: "partial",
    threaded_length_mm: 16,
  });
  assert.deepEqual(mapThreadLengthToApi({ ...state.selections, threadLength: { mode: "full" } }), {
    thread_coverage: "full",
  });
  assert.deepEqual(parseThreadLengthValue("specific:20"), { mode: "specific", mm: "20" });
});

test("changing diameter resets an incompatible pitch and downstream artifact", () => {
  let state = createInitialState("hex-bolt");
  state.artifact = { sha256: "abc", epoch: state.request.epoch };
  state.request = { ...state.request, status: "artifact-ready" };
  state = updateSelection(state, { diameterMm: "8" });
  assert.equal(state.selections.pitchMm, "1.25");
  assert.equal(state.artifact, null);
  assert.equal(state.resolved, null);
});

test("changing length invalidates an unsupported specific thread length", () => {
  let state = createInitialState("hex-bolt");
  state = updateSelection(state, { lengthMm: "20", threadLength: { mode: "specific", mm: "16" } });
  assert.equal(state.selections.threadLength.mm, "16");
  state = updateSelection(state, { lengthMm: "12" });
  assert.deepEqual(state.selections.threadLength, { mode: "full" });
});

test("set screws are always full length and clear a specific thread length", () => {
  let state = createInitialState("countersunk");
  state = updateSelection(state, { threadLength: { mode: "specific", mm: "16" } });
  assert.equal(state.selections.threadLength.mm, "16");
  state = selectFamily(state, "set-screw");
  assert.equal(state.selections.threadLength, null);
  assert.equal(visibleControls("set-screw").includes("threadLength"), false);
  assert.deepEqual(mapThreadLengthToApi(state.selections), { thread_coverage: "full" });
});

test("family changes reset family-specific selections and artifact state", () => {
  let state = createInitialState("hex-bolt");
  state = updateSelection(state, { drive: "external_hex", lengthMm: "30" });
  state = selectFamily(state, "washer");
  assert.equal(state.familyId, "washer");
  assert.equal(state.selections.lengthMm, null);
  assert.equal(state.selections.threadLength, null);
  assert.equal(state.artifact, null);
  assert.equal(state.availableOptions.washerForms.length, 2);
});

test("stale option responses are ignored", () => {
  let state = createInitialState();
  const first = beginOptionsRequest(state);
  const second = beginOptionsRequest(first.state);
  const stale = applyOptionsResponse(second.state, first.token, { stale: true });
  assert.equal(stale, second.state);
  const fresh = applyOptionsResponse(second.state, second.token, { fresh: true });
  assert.deepEqual(fresh.availableOptions, { fresh: true });
});

test("mock data is explicitly illustrative and not the production target range", () => {
  assert.equal(MOCK_OPTIONS.illustrative, true);
  assert.match(MOCK_OPTIONS.note, /not a production catalogue/i);
  assert.ok(MOCK_OPTIONS["hex-bolt"].diameters.length < 25);
  assert.ok(!MOCK_OPTIONS["hex-bolt"].diameters.includes("36"));
});
