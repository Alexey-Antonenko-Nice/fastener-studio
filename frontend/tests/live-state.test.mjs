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
  liveResolvePayload,
  liveThreadLengthOptions,
  normalizeLiveSelection,
  normalizeOptions,
  preferredIdentitySelection,
  selectLiveFamily,
  updateLiveSelection,
  visibleControls,
  washerSeriesLabel,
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

test("washer series labels reflect their catalogue standards", () => {
  const variants = [
    item("washer", { washer_geometry: "flat", standards: [{ system: "ISO", number: "7089" }] }),
    item("washer", { washer_geometry: "large_flat", standards: [{ system: "ISO", number: "7093", part: "1" }] }),
  ];
  assert.equal(washerSeriesLabel("flat", variants), "Normal series — ISO 7089");
  assert.equal(washerSeriesLabel("large_flat", variants), "Large series — ISO 7093-1");
  assert.equal(washerSeriesLabel("flat", []), "Normal series");
});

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

test("washer series round trip retains size and selects the corresponding standard", () => {
  const normal = { system: "ISO", number: "7089", edition: "2000", dataset_id: "normal" };
  const large = { system: "ISO", number: "7093", part: "1", edition: "2000", dataset_id: "large" };
  const raw = (standard) => options({
    category: "washer",
    options: { ...options().options, diameters_mm: ["6.0", "8.0", "10.0"], representations: ["not_applicable"] },
    standards: [standard],
  });
  for (const size of ["6.0", "8.0", "10.0"]) {
    let state = selectLiveFamily(applyCatalogue(createLiveState(), CATALOGUE), "washer");
    state = updateLiveSelection(state, { diameterMm: size });
    for (const [form, standard] of [["flat", normal], ["large_flat", large], ["flat", normal]]) {
      state = updateLiveSelection(state, { washerForm: form });
      const request = beginLiveOptionsRequest(state);
      state = applyLiveOptions(request.state, request.token, raw(standard));
      assert.equal(state.selections.diameterMm, size);
      assert.equal(state.selections.washerForm, form);
      assert.equal(state.selections.appearance, "not_applicable");
      assert.equal(state.selectedIdentity.number, standard.number);
    }
  }
});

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


test("drive controls are driven by compatible option counts", () => {
  assert.equal(visibleControls("hex-bolt", { drives: ["external_hex"] }).includes("drive"), false);
  assert.equal(visibleControls("socket-cap", { drives: ["internal_hex"] }).includes("drive"), false);
  assert.equal(visibleControls("countersunk", { drives: ["phillips"] }).includes("drive"), false);
  assert.equal(visibleControls("countersunk", { drives: [] }).includes("drive"), false);
  assert.equal(
    visibleControls("countersunk", { drives: ["phillips", "slotted", "pozidriv", "internal_hex", "hexalobular"] }).includes("drive"),
    true,
  );
  assert.equal(visibleControls("set-screw", { drives: ["internal_hex", "slotted"] }).includes("drive"), true);
  // Static family control lists remain available when no live options are supplied.
  assert.equal(visibleControls("hex-bolt").includes("drive"), true);
});

test("hidden canonical drive remains committed and present in option and resolve payloads", () => {
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  assert.equal(state.selections.drive, "external_hex");
  assert.equal(visibleControls(state.familyId, state.availableOptions).includes("drive"), false);
  let optionsPayload = liveOptionsPayload("hex-bolt", state.selections, { diameter: true, length: true });
  assert.equal(optionsPayload.drive, "external_hex");

  state = updateLiveSelection(state, { headForm: "flanged_hex" });
  assert.equal(state.selections.drive, "external_hex");
  assert.equal(liveOptionsPayload("hex-bolt", state.selections, { diameter: true }).drive, "external_hex");

  state = selectLiveFamily(state, "socket-cap");
  assert.equal(state.selections.drive, "internal_hex");
  assert.equal(visibleControls(state.familyId, state.availableOptions).includes("drive"), false);
  state = updateLiveSelection(state, { headForm: "button" });
  assert.equal(state.selections.drive, "internal_hex");
  optionsPayload = liveOptionsPayload("socket-cap", state.selections, { diameter: true, length: true });
  assert.equal(optionsPayload.drive, "internal_hex");

  const complete = {
    ...state.selections,
    diameterMm: "6.0", lengthMm: "20.0", pitchMm: "1.0",
    threadLength: { mode: "full" },
  };
  const resolvePayload = liveResolvePayload("socket-cap", complete, null, "simplified");
  assert.equal(resolvePayload.drive, "internal_hex");
  assert.equal(resolvePayload.head, "button");
  assert.equal(resolvePayload.category, "headed_fastener");
});

test("multiple compatible drives remain visible and selectable", () => {
  let state = selectLiveFamily(applyCatalogue(createLiveState(), CATALOGUE), "countersunk");
  const multi = options({
    options: { ...options().options, drives: ["phillips", "slotted"] },
  });
  const started = beginLiveOptionsRequest(state);
  state = applyLiveOptions(started.state, started.token, multi, {
    ...started.state.selections,
    headForm: "countersunk",
    diameterMm: null,
  });
  assert.equal(visibleControls("countersunk", state.availableOptions).includes("drive"), true);
  const next = updateLiveSelection(state, { drive: "slotted" });
  assert.equal(next.selections.drive, "slotted");
  assert.equal(liveOptionsPayload("countersunk", next.selections, { diameter: true }).drive, "slotted");
});


test("preferred identity follows catalogue ordering and active standard is in options payload", () => {
  const A = { designation: "SYNTH A", system: "SYNTH", number: "9001", edition: "2026", dataset_id: "synth-a", dataset_revision: "r1" };
  const B = { designation: "SYNTH B", system: "SYNTH", number: "9002", edition: "2026", dataset_id: "synth-b", dataset_revision: "r1" };
  assert.equal(preferredIdentitySelection([B, A], null, null).identity.dataset_id, "synth-b");
  assert.equal(preferredIdentitySelection([A, B], null, null).source, "auto");
  const explicit = preferredIdentitySelection([A, B], B, "explicit");
  assert.equal(explicit.identity.dataset_id, "synth-b");
  assert.equal(explicit.source, "explicit");
  const fallback = preferredIdentitySelection([B], A, "explicit");
  assert.equal(fallback.identity.dataset_id, "synth-b");
  assert.equal(fallback.source, "auto");
  const payload = liveOptionsPayload("hex-bolt", {
    headForm: "hex", drive: "external_hex", diameterMm: "6.0", lengthMm: "20.0",
    pitchMm: "1.0", threadLength: { mode: "full" },
  }, { diameter: true, length: true, thread: true, pitch: true }, A);
  assert.deepEqual(payload.standard, {
    system: "SYNTH", number: "9001", edition: "2026", dataset_id: "synth-a",
  });
});

test("geometry changes clear the active identity; dimensional changes preserve explicit identity", () => {
  const A = { designation: "SYNTH 9001:2026", system: "SYNTH", number: "9001", edition: "2026", dataset_id: "synth-a", dataset_revision: "r1" };
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  state = { ...state, selectedIdentity: A, selectedIdentitySource: "explicit" };
  state = updateLiveSelection(state, { diameterMm: "8.0" });
  assert.equal(state.selectedIdentity.dataset_id, "synth-a");
  assert.equal(state.selectedIdentitySource, "explicit");
  state = updateLiveSelection(state, { headForm: "flanged_hex" });
  assert.equal(state.selectedIdentity, null);
  assert.equal(state.selectedIdentitySource, null);
});

test("an incompatible explicit identity falls back to the current preferred identity", () => {
  const A = { designation: "SYNTH 9001:2026", system: "SYNTH", number: "9001", edition: "2026", dataset_id: "synth-a", dataset_revision: "r1" };
  const B = { designation: "SYNTH 9002:2026", system: "SYNTH", number: "9002", edition: "2026", dataset_id: "synth-b", dataset_revision: "r1" };
  let state = applyCatalogue(createLiveState(), CATALOGUE);
  state = { ...state, selectedIdentity: A, selectedIdentitySource: "explicit" };
  state = applyLiveOptions(state, state.optionsRequest.epoch, {
    available: true,
    options: { ...options().options },
    standards: [B],
    standard_ambiguous: false,
  }, state.selections);
  assert.equal(state.selectedIdentity.dataset_id, "synth-b");
  assert.equal(state.selectedIdentitySource, "auto");
});


test("standard-filtered thread options preserve an exact compatible length", () => {
  const raw = {
    available: true,
    options: {
      diameters_mm: ["8.0"], pitches_mm: ["1.25"], lengths_mm: ["40.0"],
      thread_coverages: ["partial"],
      thread_length_options: [{ thread_coverage: "partial", threaded_length_mm: "24.0" }],
      thread_length_options_require_length: false,
      representations: ["simplified"],
    },
    standards: [],
  };
  const options = normalizeOptions(raw, { diameterMm: "8.0" });
  const availability = applyCatalogue(createLiveState(), CATALOGUE).familyAvailability;
  const normalized = normalizeLiveSelection("hex-bolt", {
    headForm: "hex", drive: "external_hex", diameterMm: "8.0",
    lengthMm: "40.0", pitchMm: "1.25", threadLength: { mode: "specific", mm: "24.0" },
  }, options, availability);
  assert.deepEqual(normalized.threadLength, { mode: "specific", mm: "24.0" });
});

test("resolve payload carries the complete explicit standard identity", () => {
  const identity = {
    designation: "SYNTH 9092:2026", system: "SYNTH", number: "9092",
    edition: "2026", dataset_id: "synth-flange-hex-wrench-9092",
    dataset_revision: "2026-12-05.2",
  };
  const payload = liveResolvePayload("hex-bolt", {
    headForm: "flanged_hex", drive: "external_hex", diameterMm: "16.0",
    lengthMm: "40.0", pitchMm: "2.0", threadLength: { mode: "full" },
    appearance: "simplified",
  }, identity, "simplified");
  assert.deepEqual(payload.standard, {
    system: "SYNTH", number: "9092", edition: "2026",
    dataset_id: "synth-flange-hex-wrench-9092",
  });
});
