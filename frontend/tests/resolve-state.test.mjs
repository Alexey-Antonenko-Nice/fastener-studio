import test from "node:test";
import assert from "node:assert/strict";

import {
  applyLiveOptions,
  applyResolveAmbiguous,
  applyResolveError,
  applyResolveSuccess,
  beginResolveRequest,
  createLiveState,
  identityKey,
  identityPreference,
  liveResolveKey,
  liveResolvePayload,
  selectLiveIdentity,
  selectionComplete,
} from "../live-state.js";

function baseState() {
  const state = createLiveState();
  state.familyId = "hex-bolt";
  state.familyAvailability["hex-bolt"] = {
    available: true, heads: ["hex"], drives: ["external_hex"],
    points: [], nutForms: [], washerForms: [], variants: [],
  };
  state.selections = {
    headForm: "hex", drive: "external_hex", diameterMm: "8.0", lengthMm: "40.0",
    pitchMm: "1.25", threadLength: { mode: "partial", mm: "22.0" },
    appearance: "simplified", standard: null,
  };
  state.optionsRequest = { status: "ready", error: null, epoch: 1 };
  return state;
}

function optionsRaw(standards, { partial = false } = {}) {
  return {
    available: true,
    options: {
      diameters_mm: ["8.0"], pitches_mm: ["1.25"], lengths_mm: ["40.0"],
      thread_coverages: partial ? ["partial"] : ["full", "partial"],
      thread_length_options: partial
        ? [{ thread_coverage: "partial", threaded_length_mm: "22.0" }]
        : [{ thread_coverage: "full" }, { thread_coverage: "partial", threaded_length_mm: "22.0" }],
      thread_length_options_require_length: false,
      representations: ["simplified", "visual"],
    },
    standards,
  };
}

const A = {
  designation: "SYNTH 9001:2019", system: "SYNTH", number: "9001", edition: "2019",
  form: null, dataset_id: "synth-headed-9001", dataset_revision: "2026-11-27.1",
};
const B = {
  designation: "SYNTH 9002:1987", system: "SYNTH", number: "9002", edition: "1987",
  form: null, dataset_id: "synth-headed-9002", dataset_revision: "2026-11-27.1",
};

test("identity keys and preferences retain stable semantic identity", () => {
  assert.notEqual(identityKey(A), identityKey(B));
  assert.notEqual(identityKey(A), identityKey({ ...A, dataset_revision: "changed" }));
  assert.notEqual(identityKey(A), identityKey({ ...A, edition: "2024" }));
  assert.notEqual(identityKey(A), identityKey({ ...A, dataset_id: "synth-headed-9001-alt" }));
  assert.notEqual(identityKey(A), identityKey({ ...A, form: "A" }));
  assert.deepEqual(identityPreference(A), {
    system: "SYNTH", number: "9001", edition: "2019", dataset_id: "synth-headed-9001",
  });
  assert.equal("designation" in identityPreference(A), false);
  assert.equal("dataset_revision" in identityPreference(A), false);
});

test("completeness and resolve payload include committed dimensions and exact threads", () => {
  const state = baseState();
  assert.equal(selectionComplete("hex-bolt", state.selections), true);
  const payload = liveResolvePayload("hex-bolt", state.selections, A, "simplified");
  assert.equal(payload.diameter_mm, "8.0");
  assert.equal(payload.length_mm, "40.0");
  assert.equal(payload.pitch_mm, "1.25");
  assert.equal(payload.thread_coverage, "partial");
  assert.equal(payload.threaded_length_mm, "22.0");
  assert.equal(payload.standard.system, "SYNTH");
  assert.equal("designation" in payload.standard, false);
  assert.equal(payload.representation, "simplified");
  assert.equal(JSON.stringify(payload).includes("M8"), false);
  assert.equal(liveResolveKey("hex-bolt", state.selections, A), JSON.stringify(payload));
  assert.equal(selectionComplete("hex-bolt", { ...state.selections, threadLength: null }), false);
  assert.equal(selectionComplete("countersunk", {
    headForm: null, drive: "internal_hex", diameterMm: "6.0", lengthMm: "20.0",
    pitchMm: "1.0", threadLength: { mode: "full" },
  }), true);
});

test("unique and multiple options auto-select the preferred identity", () => {
  let state = baseState();
  state = applyLiveOptions(state, 1, optionsRaw([A], { partial: true }), state.selections);
  assert.equal(state.selectedIdentity?.dataset_id, A.dataset_id);
  assert.equal(state.selectedIdentitySource, "auto");
  assert.equal(state.resolveRequest.status, "idle");

  state = applyLiveOptions(state, 1, optionsRaw([A, B]), state.selections);
  assert.equal(state.selectedIdentity?.dataset_id, A.dataset_id);
  assert.equal(state.selectedIdentitySource, "auto");
  assert.equal(state.compatibleIdentities.length, 2);
});

test("compatible explicit identity is preserved and incompatible identity is cleared", () => {
  let state = baseState();
  state = selectLiveIdentity(state, A);
  state = applyLiveOptions(state, 1, optionsRaw([A, B]), state.selections);
  assert.equal(state.selectedIdentity.dataset_id, A.dataset_id);
  assert.equal(state.selectedIdentitySource, "explicit");

  state = applyLiveOptions(state, 1, optionsRaw([B]), state.selections);
  assert.equal(state.selectedIdentity.dataset_id, B.dataset_id);
  assert.equal(state.selectedIdentitySource, "auto");
});

test("resolve success and ambiguity are token/key correlated", () => {
  let state = baseState();
  state = applyLiveOptions(state, 1, optionsRaw([A]), state.selections);
  const key = liveResolveKey("hex-bolt", state.selections, state.selectedIdentity);
  const started = beginResolveRequest(state, state.selectedIdentity, key);
  state = started.state;
  const raw = {
    standard: A, dimensions: {}, nominal: {}, thread: {}, selection: {},
    production_supported: false, synthetic: true,
  };
  assert.equal(applyResolveSuccess(state, started.token + 1, key, raw), state);
  state = applyResolveSuccess(state, started.token, key, raw);
  assert.equal(state.resolveRequest.status, "ready");
  assert.equal(state.resolved, raw);
  assert.equal(state.resolvedKey, key);

  const started2 = beginResolveRequest(state, null, key);
  state = started2.state;
  const ambiguity = { code: "ambiguous_standard", message: "Choose", details: { candidates: [A, B] } };
  state = applyResolveAmbiguous(state, started2.token, key, ambiguity);
  assert.equal(state.resolveRequest.status, "ambiguous");
  assert.equal(state.resolveCandidates.length, 2);
  assert.equal(state.selectedIdentity, null);
  assert.equal(state.resolved, null);
});

test("resolve errors clear obsolete resolved data and preserve current identity for retry", () => {
  let state = baseState();
  state = selectLiveIdentity(state, A);
  const key = liveResolveKey("hex-bolt", state.selections, A);
  const started = beginResolveRequest(state, A, key);
  state = started.state;
  state = applyResolveError(state, started.token, key, { message: "Resolver unavailable", code: "resolve_error" });
  assert.equal(state.resolveRequest.status, "error");
  assert.equal(state.resolveRequest.error.message, "Resolver unavailable");
  assert.equal(state.selectedIdentity.dataset_id, A.dataset_id);
  assert.equal(state.resolved, null);
  assert.equal(applyResolveError(state, started.token + 1, key, {}), state);
});
