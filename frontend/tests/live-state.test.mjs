import test from "node:test";
import assert from "node:assert/strict";

import {
  applyCatalogue,
  applyLiveOptions,
  applyLiveOptionsError,
  beginLiveOptionsRequest,
  canDownload,
  createLiveState,
  liveOptionsPayload,
  liveThreadLengthOptions,
  normalizeLiveSelection,
  normalizeOptions,
  selectLiveFamily,
  visibleControls,
} from "../live-state.js";

function item(category, extra) {
  return {
    category,
    standards: [{ designation: "SYNTH 0001:2026", system: "SYNTH", number: "0001", edition: "2026", dataset_id: "synth-0001", dataset_revision: "r1" }],
    diameters_mm: ["6.0", "8.0"],
    pitches_mm: ["1.0", "1.25"],
    lengths_mm: ["20.0", "30.0"],
    coverages: ["full"],
    representations: ["simplified", "visual"],
    ...extra,
  };
}

const CATALOGUE = {
  mode: "development",
  empty: false,
  families: [
    item("headed_fastener", { head: "hex", drive: "external_hex" }),
    item("headed_fastener", { head: "flanged_hex", drive: "external_hex" }),
    item("headed_fastener", { head: "cylindrical", drive: "internal_hex" }),
    item("headed_fastener", { head: "button", drive: "internal_hex" }),
    item("headed_fastener", { head: "countersunk", drive: "phillips" }),
    item("headed_fastener", { head: "countersunk", drive: "slotted" }),
    item("set_screw", { point: "cup", drive: "internal_hex" }),
    item("set_screw", { point: "flat", drive: "internal_hex" }),
    item("nut", { nut_geometry: "hex" }),
    item("nut", { nut_geometry: "flanged" }),
    item("washer", { washer_geometry: "flat" }),
    item("washer", { washer_geometry: "large_flat" }),
  ],
  enumerations: {},
};

function options(overrides = {}) {
  return {
    available: true,
    category: "headed_fastener",
    options: {
      heads: ["hex"],
      drives: ["external_hex"],
      points: [],
      nut_forms: [],
      washer_forms: [],
      diameters_mm: ["6.0", "8.0"],
      pitches_mm: ["1.0", "1.25"],
      lengths_mm: ["20.0", "30.0"],
      thread_coverages: ["full", "partial"],
      thread_length_options: [{ thread_coverage: "full" }, { thread_coverage: "partial", threaded_length_mm: "16.0" }],
      thread_length_options_require_length: false,
      representations: ["simplified", "visual"],
    },
    standards: [{ designation: "SYNTH 0001:2026", system: "SYNTH", number: "0001", edition: "2026", dataset_id: "synth-0001", dataset_revision: "r1" }],
    standard_ambiguous: false,
    ...overrides,
  };
}

test("catalogue maps static families to authoritative variants and starts loading options", () => {
  const loaded = applyCatalogue(createLiveState(), CATALOGUE);
  assert.equal(loaded.catalogueRequest.status, "ready");
  assert.equal(loaded.catalogueEmpty, false);
  assert.equal(loaded.familyId, "hex-bolt");
  assert.deepEqual(loaded.availableOptions.heads, ["hex", "flanged_hex"]);
  assert.equal(loaded.selections.headForm, "hex");
  assert.equal(loaded.selections.diameterMm, null);
  assert.equal(loaded.optionsRequest.status, "idle");
});

test("empty catalogue is represented without fabricated options", () => {
  const empty = applyCatalogue(createLiveState(), { mode: "production", empty: true, families: [], enumerations: {} });
  assert.equal(empty.catalogueEmpty, true);
  assert.equal(empty.familyId, null);
  assert.equal(empty.selections, null);
  assert.equal(empty.availableOptions.diameters.length, 0);
  assert.equal(empty.availableOptions.available, false);
});

test("family switching resets dimensions and preserves authoritative variant lists", () => {
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  state = selectLiveFamily(state, "socket-cap");
  assert.equal(state.familyId, "socket-cap");
  assert.deepEqual(state.availableOptions.heads, ["cylindrical", "button"]);
  assert.equal(state.selections.headForm, "cylindrical");
  assert.equal(state.selections.diameterMm, null);
  assert.equal(state.selections.threadLength, null);
});

test("live options normalize diameter, pitch, length and exact thread choice", () => {
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  const started = beginLiveOptionsRequest(state);
  const working = { ...started.state.selections, diameterMm: "6.0" };
  state = applyLiveOptions(started.state, started.token, options(), working);
  assert.equal(state.optionsRequest.status, "ready");
  assert.equal(state.selections.diameterMm, "6.0");
  assert.equal(state.selections.pitchMm, "1.0");
  assert.equal(state.selections.lengthMm, "20.0");
  assert.deepEqual(state.selections.threadLength, { mode: "full" });
  assert.deepEqual(liveThreadLengthOptions(state), [
    { value: "specific:16.0", label: "16.0 mm" },
    { value: "full", label: "Full length" },
  ]);
});

test("partial-only thread options fall back to an exact nominal length", () => {
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  const partial = options({
    options: {
      ...options().options,
      thread_coverages: ["partial"],
      thread_length_options: [{ thread_coverage: "partial", threaded_length_mm: "16.0" }],
    },
  });
  const started = beginLiveOptionsRequest(state);
  state = applyLiveOptions(started.state, started.token, partial, started.state.selections);
  assert.deepEqual(state.selections.threadLength, { mode: "specific", mm: "16.0" });
  assert.deepEqual(liveThreadLengthOptions(state), [{ value: "specific:16.0", label: "16.0 mm" }]);
});

test("stale options responses are ignored and control applicability is preserved", () => {
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  const first = beginLiveOptionsRequest(state);
  const second = beginLiveOptionsRequest(first.state);
  assert.equal(applyLiveOptions(second.state, first.token, options(), second.state.selections), second.state);
  assert.equal(visibleControls("hex-nut").includes("length"), false);
  assert.equal(visibleControls("washer").includes("pitch"), false);
  assert.equal(visibleControls("set-screw").includes("threadLength"), false);
  assert.equal(canDownload(second.state), false);
});

test("normalizeOptions retains catalogue standards and ambiguity metadata", () => {
  const raw = options({ standard_ambiguous: true, standards: [{ number: "1" }, { number: "2" }] });
  const normalized = normalizeOptions(raw, { diameterMm: "6.0" });
  assert.equal(normalized.standardAmbiguous, true);
  assert.equal(normalized.standards.length, 2);
  assert.deepEqual(normalized.pitches["6.0"], ["1.0", "1.25"]);
});


test("options failure clears obsolete dependent options but keeps constraints for retry", () => {
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  const started = beginLiveOptionsRequest(state);
  state = applyLiveOptions(started.state, started.token, options(), { ...started.state.selections, diameterMm: "6.0" });
  assert.ok(state.availableOptions.diameters.length > 0);
  state = applyLiveOptionsError(state, state.optionsRequest.epoch, { message: "Controlled failure", code: "failed" });
  assert.equal(state.optionsRequest.status, "error");
  assert.equal(state.availableOptions.available, false);
  assert.deepEqual(state.availableOptions.diameters, []);
  assert.deepEqual(state.availableOptions.lengths, []);
  assert.deepEqual(state.availableOptions.standards, []);
  assert.equal(state.selections.diameterMm, "6.0");
});


test("options request includes exact thread criteria and no private flags", () => {
  const base = {
    headForm: "hex",
    drive: "external_hex",
    diameterMm: "8.0",
    pitchMm: "1.25",
    lengthMm: "40.0",
    threadLength: { mode: "specific", mm: "22.0" },
  };
  const exact = liveOptionsPayload("hex-bolt", base, { diameter: true, pitch: true, length: true, thread: true });
  assert.equal(exact.thread_coverage, "partial");
  assert.equal(exact.threaded_length_mm, "22.0");
  assert.equal("trusted_development" in exact, false);
  const full = liveOptionsPayload("hex-bolt", { ...base, threadLength: { mode: "full" } }, { thread: true });
  assert.equal(full.thread_coverage, "full");
  assert.equal("threaded_length_mm" in full, false);
});


test("revised stage payloads omit obsolete downstream constraints", () => {
  const selections = {
    headForm: "hex",
    drive: "external_hex",
    diameterMm: "8.0",
    lengthMm: "40.0",
    pitchMm: "1.25",
    threadLength: { mode: "specific", mm: "22.0" },
  };
  const diameter = liveOptionsPayload("hex-bolt", selections, { diameter: true });
  assert.deepEqual(diameter, {
    category: "headed_fastener", head: "hex", drive: "external_hex", diameter_mm: "8.0",
  });
  const length = liveOptionsPayload("hex-bolt", selections, { diameter: true, length: true });
  assert.equal("pitch_mm" in length, false);
  assert.equal("thread_coverage" in length, false);
  const thread = liveOptionsPayload("hex-bolt", selections, { diameter: true, length: true, thread: true });
  assert.equal("pitch_mm" in thread, false);
  assert.equal(thread.threaded_length_mm, "22.0");
  const pitch = liveOptionsPayload("hex-bolt", selections, { diameter: true, length: true, thread: true, pitch: true });
  assert.equal(pitch.pitch_mm, "1.25");
});

test("normalization preserves compatible length/thread before pitch and normalizes pitch last", () => {
  const raw = {
    available: true,
    options: {
      diameters_mm: ["8.0"],
      pitches_mm: ["1.25"],
      lengths_mm: ["40.0"],
      thread_coverages: ["partial"],
      thread_length_options: [{ thread_coverage: "partial", threaded_length_mm: "22.0" }],
      thread_length_options_require_length: false,
      representations: ["simplified", "visual"],
    },
    standards: [],
  };
  const options = normalizeOptions(raw, { diameterMm: "8.0" });
  const normalized = normalizeLiveSelection("hex-bolt", {
    headForm: "hex", drive: "external_hex", diameterMm: "8.0",
    lengthMm: "40.0", pitchMm: "1.0", threadLength: { mode: "specific", mm: "22.0" },
  }, options, applyCatalogue(createLiveState(), CATALOGUE).familyAvailability);
  assert.equal(normalized.lengthMm, "40.0");
  assert.deepEqual(normalized.threadLength, { mode: "specific", mm: "22.0" });
  assert.equal(normalized.pitchMm, "1.25");
});


test("thread-length presentation orders numeric partials ascending then Full", () => {
  const state = createLiveState();
  state.availableOptions.threadLengthOptions = [
    { thread_coverage: "full" },
    { thread_coverage: "partial", threaded_length_mm: "24.0" },
    { thread_coverage: "partial", threaded_length_mm: "22.0" },
  ];
  assert.deepEqual(liveThreadLengthOptions(state), [
    { value: "specific:22.0", label: "22.0 mm" },
    { value: "specific:24.0", label: "24.0 mm" },
    { value: "full", label: "Full length" },
  ]);
  state.availableOptions.threadLengthOptions = [
    { thread_coverage: "full" },
    { thread_coverage: "partial", threaded_length_mm: "16.0" },
  ];
  assert.deepEqual(liveThreadLengthOptions(state), [
    { value: "specific:16.0", label: "16.0 mm" },
    { value: "full", label: "Full length" },
  ]);
  state.availableOptions.threadLengthOptions = [
    { thread_coverage: "partial", threaded_length_mm: "8.0" },
  ];
  assert.deepEqual(liveThreadLengthOptions(state), [
    { value: "specific:8.0", label: "8.0 mm" },
  ]);
  state.availableOptions.threadLengthOptions = [{ thread_coverage: "full" }];
  assert.deepEqual(liveThreadLengthOptions(state), [{ value: "full", label: "Full length" }]);
});

test("presentation ordering does not change the committed Full default", () => {
  const state = createLiveState();
  state.availableOptions.threadLengthOptions = [
    { thread_coverage: "full" },
    { thread_coverage: "partial", threaded_length_mm: "24.0" },
    { thread_coverage: "partial", threaded_length_mm: "22.0" },
  ];
  const options = normalizeOptions({
    available: true,
    options: {
      diameters_mm: ["8.0"],
      pitches_mm: ["1.25"],
      lengths_mm: ["40.0"],
      thread_coverages: ["full", "partial"],
      thread_length_options: state.availableOptions.threadLengthOptions,
      thread_length_options_require_length: false,
      representations: ["simplified", "visual"],
    },
    standards: [],
  }, { diameterMm: "8.0" });
  const selection = normalizeLiveSelection("hex-bolt", {
    headForm: "hex", drive: "external_hex", diameterMm: "8.0", lengthMm: "40.0",
    pitchMm: null, threadLength: null,
  }, options, applyCatalogue(createLiveState(), CATALOGUE).familyAvailability);
  assert.deepEqual(selection.threadLength, { mode: "full" });
});
