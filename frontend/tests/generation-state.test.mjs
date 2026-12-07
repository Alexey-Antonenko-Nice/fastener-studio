import test from "node:test";
import assert from "node:assert/strict";

import {
  applyDownloadError,
  applyDownloadStarted,
  applyGenerationError,
  applyGenerationSuccess,
  beginDownloadRequest,
  beginGenerationRequest,
  canDownload,
  canGenerate,
  createLiveState,
  generationPayload,
  generationResponseMatches,
  generationSignature,
  liveResolveKey,
  updateLiveSelection,
} from "../live-state.js";

const A = {
  designation: "SYNTH 9001:2019", system: "SYNTH", number: "9001",
  part: null, edition: "2019", form: null,
  dataset_id: "synth-headed-9001", dataset_revision: "2026-11-27.1",
};

function readyState() {
  const state = createLiveState();
  state.familyId = "hex-bolt";
  state.familyAvailability["hex-bolt"] = {
    available: true, heads: ["hex"], drives: ["external_hex"],
    points: [], nutForms: [], washerForms: [], variants: [],
  };
  state.catalogueRequest = { status: "ready", error: null, epoch: 1 };
  state.catalogueEmpty = false;
  state.optionsRequest = { status: "ready", error: null, epoch: 1 };
  state.availableOptions = { ...state.availableOptions, available: true, standards: [A] };
  state.selections = {
    headForm: "hex", drive: "external_hex", diameterMm: "6.0",
    lengthMm: "20.0", pitchMm: "1.0", threadLength: { mode: "full" },
    appearance: "simplified", standard: null,
  };
  state.selectedIdentity = A;
  state.selectedIdentitySource = "auto";
  state.compatibleIdentities = [A];
  state.resolved = {
    category: "headed_fastener",
    standard: A,
    synthetic: true,
    production_supported: false,
    selection: {},
    requested_representation: "simplified",
  };
  state.resolvedKey = liveResolveKey("hex-bolt", state.selections, A, "simplified");
  state.resolveRequest = { status: "ready", error: null, epoch: 1, key: state.resolvedKey };
  return state;
}

function generationBody(overrides = {}) {
  return {
    request_id: "request-1",
    status: "generated",
    mode: "development",
    synthetic: true,
    cache: { hit: false },
    artifact: {
      id: "signed-artifact-id",
      bytes: 1234,
      sha256: "a".repeat(64),
      filename: "fastener.step",
      metadata_url: "/api/v1/artifacts/signed-artifact-id",
      download_url: "/api/v1/artifacts/signed-artifact-id/download",
      preview_url: "/api/v1/artifacts/signed-artifact-id/preview",
    },
    standard: {
      designation: A.designation,
      edition: A.edition,
      dataset_id: A.dataset_id,
      dataset_revision: A.dataset_revision,
    },
    classification: { head: "hex", drive: "external_hex" },
    selection: {
      category: "headed_fastener",
      diameter_um: 6000,
      pitch_um: 1000,
      length_um: 20000,
      head: "hex",
      drive: "external_hex",
      thread_coverage: "full",
      standard_preference: {
        system: "SYNTH", number: "9001", edition: "2019", dataset_id: "synth-headed-9001",
      },
    },
    requested_representation: "simplified",
    actual_representation: "simplified",
    measurements: { volume_mm3: 1, bbox_mm: [-1, 1, -1, 1, -1, 1] },
    timing: { lookup_ms: 1, generation_ms: 2, publication_ms: 1 },
    ...overrides,
  };
}

test("generation eligibility requires a current authoritative resolve", () => {
  const state = readyState();
  assert.equal(canGenerate(state), true);
  assert.deepEqual(generationPayload(state), {
    category: "headed_fastener", head: "hex", drive: "external_hex",
    diameter_mm: "6.0", pitch_mm: "1.0", length_mm: "20.0",
    thread_coverage: "full", representation: "simplified",
    standard: { system: "SYNTH", number: "9001", edition: "2019", dataset_id: "synth-headed-9001" },
  });
  assert.equal(canGenerate({ ...state, resolvedKey: "other" }), false);
  assert.equal(canGenerate({ ...state, resolveRequest: { ...state.resolveRequest, status: "error" } }), false);
  assert.equal(canGenerate({ ...state, catalogueEmpty: true }), false);
});

test("generation state is correlated and a successful artifact disables regeneration", () => {
  let state = readyState();
  const signature = generationSignature(state);
  state = beginGenerationRequest(state, signature);
  assert.equal(state.request.status, "generating");
  assert.equal(canGenerate(state), false);
  const token = state.request.epoch;

  state = applyGenerationSuccess(state, token, signature, generationBody());
  assert.equal(state.request.status, "ready");
  assert.equal(state.artifact.id, "signed-artifact-id");
  assert.equal(state.artifact.datasetId, A.dataset_id);
  assert.equal(state.artifact.cacheHit, false);
  assert.equal(state.artifact.requestId, "request-1");
  assert.equal(canGenerate(state), false);

  const duplicate = applyGenerationSuccess(state, token, signature, generationBody({
    status: "cached", cache: { hit: true }, artifact: { ...generationBody().artifact, sha256: "b".repeat(64) },
  }));
  assert.equal(duplicate, state);
  assert.equal(duplicate.artifact.sha256, "a".repeat(64));

  let cachedState = readyState();
  cachedState = beginGenerationRequest(cachedState, generationSignature(cachedState));
  cachedState = applyGenerationSuccess(
    cachedState, cachedState.request.epoch, cachedState.request.signature,
    generationBody({ status: "cached", cache: { hit: true } }),
  );
  assert.equal(cachedState.artifact.cacheHit, true);
});

test("late generation success and error cannot overwrite a newer selection", () => {
  let state = readyState();
  const oldSignature = generationSignature(state);
  state = beginGenerationRequest(state, oldSignature);
  const oldToken = state.request.epoch;
  state = updateLiveSelection(state, { diameterMm: "8.0" });
  const newSignature = generationSignature(state) ?? oldSignature;
  assert.equal(state.request.status, "idle");
  assert.equal(state.artifact, null);
  const late = applyGenerationSuccess(state, oldToken, oldSignature, generationBody());
  assert.equal(late.artifact, null);
  const lateError = applyGenerationError(state, oldToken, oldSignature, { code: "worker_timeout" });
  assert.equal(lateError.artifact, null);
  assert.equal(lateError.request.status, "idle");
  assert.notEqual(newSignature, oldSignature);
});

test("generation response must match the requested selection and standard", () => {
  const state = readyState();
  const payload = generationPayload(state);
  assert.equal(generationResponseMatches(generationBody(), payload, state.resolved), true);
  assert.equal(generationResponseMatches(generationBody({ requested_representation: "visual" }), payload, state.resolved), false);
  assert.equal(generationResponseMatches(generationBody({ standard: { ...generationBody().standard, dataset_id: "other" } }), payload, state.resolved), false);
  assert.equal(generationResponseMatches(generationBody({
    selection: { ...generationBody().selection, threaded_length_um: 22 },
  }), payload, state.resolved), false);
  assert.equal(generationResponseMatches(generationBody({
    selection: { ...generationBody().selection, diameter_um: 8000 },
  }), payload, state.resolved), false);
});

test("generation errors retain structured codes and request ids", () => {
  let state = readyState();
  const signature = generationSignature(state);
  state = beginGenerationRequest(state, signature);
  const token = state.request.epoch;
  state = applyGenerationError(state, token, signature, {
    code: "worker_timeout", status: 503, requestId: "request-2",
  });
  assert.equal(state.request.status, "error");
  assert.equal(state.request.error.code, "worker_timeout");
  assert.equal(state.request.error.requestId, "request-2");
  assert.equal(state.artifact, null);
  assert.equal(canGenerate(state), true);
});


test("download eligibility follows artifact association and survives preview failure", () => {
  let state = readyState();
  const signature = generationSignature(state);
  state = beginGenerationRequest(state, signature);
  state = applyGenerationSuccess(state, state.request.epoch, signature, generationBody());
  assert.equal(canDownload(state), true);
  assert.equal(canDownload({ ...state, preview: { status: "error" } }), true);
  assert.equal(canDownload({ ...state, request: { ...state.request, status: "generating" } }), false);
  assert.equal(canDownload({ ...state, artifact: { ...state.artifact, signature: "other" } }), false);
  assert.equal(canDownload({ ...state, download: { ...state.download, artifactUnavailable: true } }), false);
});

test("download lifecycle distinguishes started, recoverable error and unavailable artifact", () => {
  let state = readyState();
  const signature = generationSignature(state);
  state = beginGenerationRequest(state, signature);
  state = applyGenerationSuccess(state, state.request.epoch, signature, generationBody());
  const artifact = state.artifact;
  state = beginDownloadRequest(state, artifact);
  const run = state.download.run;
  assert.equal(state.download.status, "downloading");
  assert.equal(canDownload(state), false);

  const started = applyDownloadStarted(state, run, artifact);
  assert.equal(started.download.status, "started");
  assert.equal(canDownload(started), true);

  const network = applyDownloadError(started, run, artifact, { code: "download_network_error" });
  assert.equal(network.download.status, "error");
  assert.equal(network.download.artifactUnavailable, false);
  assert.equal(canDownload(network), true);
  assert.equal(canGenerate(network), false);

  const expired = applyDownloadError(network, run, artifact, { code: "artifact_not_found" });
  assert.equal(expired.download.artifactUnavailable, true);
  assert.equal(canDownload(expired), false);
  assert.equal(canGenerate(expired), true);

  const changed = updateLiveSelection(started, { diameterMm: "8.0" });
  assert.equal(canDownload(changed), false);
});
