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
  headFormLabel,
  mockDimensions,
  nutFormLabel,
} from "../state.js";
import { mockDimensionsFor, optionsForSelection } from "../mock-data.js";
import { MOCK_OPTIONS } from "../mock-data.js";

test("six permanent family choices are defined", () => {
  assert.deepEqual(
    FAMILIES.map((family) => family.label),
    [
      "Hexagonal bolts",
      "Hex socket screws",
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
  assert.equal(visibleControls("hex-bolt").includes("headForm"), true);
  assert.equal(visibleControls("socket-cap").includes("headForm"), true);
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
  state = updateSelection(state, { lengthMm: "30", threadLength: { mode: "specific", mm: "25" } });
  assert.equal(state.selections.threadLength.mm, "25");
  state = updateSelection(state, { lengthMm: "20" });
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


test("hex bolts support standard and flanged head forms with compatible options", () => {
  let state = createInitialState("hex-bolt");
  assert.equal(state.selections.headForm, "hex");
  assert.equal(state.availableOptions.headForms.includes("flanged_hex"), true);
  state = updateSelection(state, { headForm: "flanged_hex" });
  assert.equal(state.selections.headForm, "flanged_hex");
  assert.equal(state.availableOptions.diameters.includes("16"), true);
  assert.equal(headFormLabel("flanged_hex"), "Flanged hex");
  assert.equal(mockDimensions(state).s, 10);
  assert.equal(mockDimensions(state).flangeDiameter, 13);
  state = updateSelection(state, { diameterMm: "16" });
  assert.equal(state.selections.diameterMm, "16");
  assert.equal(mockDimensions(state).s, 24);
  assert.equal(mockDimensions(state).flangeDiameter, 30);
});

test("hex nuts expose normal, thin and flanged forms without a length selector", () => {
  let state = createInitialState("hex-nut");
  assert.deepEqual(state.availableOptions.nutForms, ["hex", "thin_hex", "flanged"]);
  state = updateSelection(state, { nutForm: "flanged", diameterMm: "10", pitchMm: "1.25" });
  assert.equal(state.selections.nutForm, "flanged");
  assert.equal(state.selections.lengthMm, null);
  assert.equal(nutFormLabel("flanged"), "Flanged");
  assert.equal(mockDimensions(state).m, 10);
  assert.equal(mockDimensions(state).flangeDiameter, 20);
  assert.equal(state.availableOptions.pitches[10].includes("1.25"), true);
});

test("changing head or nut form invalidates downstream artifact state", () => {
  let state = createInitialState("hex-bolt");
  state.artifact = { sha256: "abc", epoch: state.request.epoch };
  state.request = { ...state.request, status: "artifact-ready" };
  state = updateSelection(state, { headForm: "flanged_hex" });
  assert.equal(state.artifact, null);
  assert.equal(state.resolved, null);
  state = createInitialState("hex-nut");
  state.artifact = { sha256: "abc", epoch: state.request.epoch };
  state.request = { ...state.request, status: "artifact-ready" };
  state = updateSelection(state, { nutForm: "flanged" });
  assert.equal(state.artifact, null);
  assert.equal(state.resolved, null);
});


test("external hex tool sizes come from explicit fixture records", () => {
  let state = createInitialState("hex-bolt");
  for (const diameter of state.availableOptions.diameters) {
    state = updateSelection(state, { diameterMm: diameter });
    const dimensions = mockDimensions(state);
    assert.ok(dimensions?.s != null, `missing wrench size for M${diameter}`);
    assert.ok(dimensions?.k != null, `missing head height for M${diameter}`);
  }
  state = updateInitialLike("hex-bolt", { diameterMm: "5" });
  assert.equal(mockDimensions(state).s, 8);
  assert.equal(mockDimensions(state).k, 3.5);
  state = updateInitialLike("hex-bolt", { headForm: "flanged_hex", diameterMm: "10" });
  assert.equal(mockDimensions(state).s, 16);
  assert.equal(mockDimensions(state).flangeDiameter, 20);
  state = updateInitialLike("hex-bolt", { headForm: "flanged_hex", diameterMm: "12" });
  assert.equal(mockDimensions(state).s, 18, "synthetic ISO-like M12 must remain 18 mm");
});

test("normal, thin and flanged nut tool sizes are complete and series-specific", () => {
  for (const nutForm of ["hex", "thin_hex"]) {
    for (const diameter of ["3", "4", "5", "6", "8", "10", "12"]) {
      const dims = mockDimensionsFor("hex-nut", { nutForm, diameterMm: diameter });
      assert.ok(dims?.s != null, `missing ${nutForm} wrench size for M${diameter}`);
      assert.ok(dims?.m != null, `missing ${nutForm} height for M${diameter}`);
    }
  }
  assert.equal(mockDimensionsFor("hex-nut", { nutForm: "thin_hex", diameterMm: "5" }).m, 2.7);
  assert.equal(mockDimensionsFor("hex-nut", { nutForm: "flanged", diameterMm: "10" }).s, 16);
  assert.equal(mockDimensionsFor("hex-nut", { nutForm: "flanged", diameterMm: "12" }).s, 18);
  assert.equal(mockDimensionsFor("hex-nut", { nutForm: "flanged", diameterMm: "8" }).dataset, "SYNTH 9032");
});

test("Allen key sizes require an internal hex drive", () => {
  assert.equal(mockDimensionsFor("socket-cap", { diameterMm: "3" }).recess, 2.5);
  assert.equal(mockDimensionsFor("socket-cap", { diameterMm: "6" }).recess, 5);
  assert.equal(mockDimensionsFor("countersunk", { diameterMm: "6" }).recess, 4);
  assert.equal(mockDimensionsFor("set-screw", { diameterMm: "6" }).recess, 3);
  assert.equal(mockDimensionsFor("hex-bolt", { headForm: "hex", diameterMm: "6" }).recess, undefined);
  assert.equal(mockDimensionsFor("countersunk", { diameterMm: "3" }).k, 2.2);
});

function updateInitialLike(familyId, patch) {
  return updateSelection(createInitialState(familyId), patch);
}

test("mock length coverage is fixture-backed and omits unsupported flange M4 x 20", () => {
  assert.deepEqual(optionsForSelection("hex-bolt", { headForm: "flanged_hex", diameterMm: "4" }).lengths, ["12", "16"]);
  assert.deepEqual(optionsForSelection("hex-bolt", { headForm: "flanged_hex", diameterMm: "16" }).lengths, ["40", "50"]);
  assert.deepEqual(optionsForSelection("set-screw", { diameterMm: "6" }).lengths, ["8", "12"]);
  assert.equal(MOCK_OPTIONS["hex-bolt"].diameters.includes("3"), false);
  assert.equal(mockDimensionsFor("hex-bolt", { headForm: "hex", diameterMm: "3" }), null);
});


test("hex socket screws expose cylindrical, button and flanged button forms", () => {
  let state = createInitialState("socket-cap");
  assert.equal(state.familyId, "socket-cap");
  assert.deepEqual(state.availableOptions.headForms, ["cylindrical", "button", "flanged_button"]);
  assert.equal(state.selections.headForm, "cylindrical");
  assert.equal(mockDimensions(state).headDiameter, 10);
  assert.equal(mockDimensions(state).k, 6);
  assert.equal(mockDimensions(state).recess, 5);
  state = updateSelection(state, { headForm: "button" });
  assert.equal(state.selections.headForm, "button");
  assert.equal(mockDimensions(state).headDiameter, 10.5);
  assert.equal(mockDimensions(state).k, 3.5);
  assert.equal(mockDimensions(state).recess, 4);
  assert.equal(mockDimensions(state).flangeDiameter, undefined);
  state = updateSelection(state, { headForm: "flanged_button" });
  assert.equal(mockDimensions(state).k, 3.3);
  assert.equal(mockDimensions(state).flangeDiameter, 14.5);
  assert.equal(mockDimensions(state).flangeThickness, 1.2);
  assert.equal(mockDimensions(state).recess, 4);
  state = updateSelection(state, { headForm: "cylindrical" });
  assert.equal(mockDimensions(state).flangeDiameter, undefined);
  assert.equal(mockDimensions(state).flangeThickness, undefined);
  assert.equal(mockDimensions(state).recess, 5);
});


test("slotted set screws expose only fixture-backed diameters and fall back safely", () => {
  let state = createInitialState("set-screw");
  state = updateSelection(state, { drive: "slotted" });
  assert.deepEqual(state.availableOptions.diameters, ["4", "6", "10"]);
  state = updateSelection(state, { diameterMm: "3" });
  assert.equal(state.selections.diameterMm, "4");
  assert.equal(state.availableOptions.lengths.includes("8"), true);
  state = updateSelection(state, { diameterMm: "10" });
  assert.deepEqual(state.availableOptions.lengths, ["16", "25"]);
  assert.equal(mockDimensions(state).dataset, "SYNTH 9081");
});

test("washer form changes apply distinct fixture-backed thickness and diameter", () => {
  let state = createInitialState("washer");
  state = updateSelection(state, { diameterMm: "8" });
  assert.equal(mockDimensions(state).thickness, 1.6);
  assert.equal(mockDimensions(state).externalDiameter, 16);
  state = updateSelection(state, { washerForm: "large_flat" });
  assert.equal(mockDimensions(state).thickness, 2.0);
  assert.equal(mockDimensions(state).externalDiameter, 24);
  assert.equal(mockDimensions(state).holeDiameter, 8.8);
  state = updateSelection(state, { washerForm: "flat" });
  assert.equal(mockDimensions(state).thickness, 1.6);
  assert.equal(mockDimensions(state).externalDiameter, 16);
});


test("artifact eligibility is cleared by a new selection epoch", () => {
  let state = createInitialState("hex-bolt");
  state.artifact = { sha256: "abc", epoch: state.request.epoch };
  state.request = { ...state.request, status: "artifact-ready" };
  assert.equal(canDownload(state), true);
  state = updateSelection(state, { diameterMm: "8" });
  assert.equal(state.artifact, null);
  assert.equal(canDownload(state), false);
});


test("all 23 supported variants expose dimensions at their min and max diameters", () => {
  const variants = [
    ...[["hex-bolt", { headForm: "hex" }], ["hex-bolt", { headForm: "flanged_hex" }]],
    ...[["socket-cap", { headForm: "cylindrical" }], ["socket-cap", { headForm: "button" }], ["socket-cap", { headForm: "flanged_button" }]],
    ...["slotted", "phillips", "pozidriv", "internal_hex", "hexalobular"].map((drive) => ["countersunk", { drive }]),
    ...["flat", "cone", "dog", "cup"].flatMap((point) => ["internal_hex", "slotted"].map((drive) => ["set-screw", { point, drive }])),
    ...[["hex-nut", { nutForm: "hex" }], ["hex-nut", { nutForm: "thin_hex" }], ["hex-nut", { nutForm: "flanged" }]],
    ...[["washer", { washerForm: "flat" }], ["washer", { washerForm: "large_flat" }]],
  ];
  assert.equal(variants.length, 23);
  for (const [familyId, patch] of variants) {
    let state = updateSelection(createInitialState(familyId), patch);
    const diameters = state.availableOptions.diameters;
    for (const diameterMm of [diameters[0], diameters[diameters.length - 1]]) {
      state = updateSelection(state, { diameterMm });
      assert.ok(mockDimensions(state), `${familyId} ${JSON.stringify(patch)} M${diameterMm}`);
    }
  }
});
