import test from "node:test";
import assert from "node:assert/strict";

import {
  applyPreviewError,
  applyPreviewReady,
  beginPreviewRequest,
  createLiveState,
} from "../live-state.js";
import { previewResponseIsCurrent } from "../preview-state.js";

const ARTIFACT = {
  id: "artifact-1",
  sha256: "a".repeat(64),
  signature: "signature-1",
};

function baseState() {
  const state = createLiveState();
  state.artifact = ARTIFACT;
  state.request = { status: "ready", error: null, epoch: 7, signature: "signature-1", requestId: "req-1" };
  return state;
}

test("preview request transitions through loading, ready and error", () => {
  let state = baseState();
  state = beginPreviewRequest(state, ARTIFACT, ARTIFACT.signature);
  assert.equal(state.preview.status, "loading");
  assert.equal(state.preview.epoch, 1);
  const token = state.preview.epoch;

  const stale = applyPreviewReady(state, token + 1, ARTIFACT, ARTIFACT.signature, { bytes: 100 });
  assert.equal(stale.preview.status, "loading");

  state = applyPreviewReady(state, token, ARTIFACT, ARTIFACT.signature, {
    bytes: 100, cacheStatus: "HIT", vertexCount: 3, triangleCount: 1,
  });
  assert.equal(state.preview.status, "ready");
  assert.equal(state.preview.cache, "HIT");
  assert.equal(state.preview.bytes, 100);

  const retry = applyPreviewError(state, state.preview.epoch, ARTIFACT, ARTIFACT.signature, {
    code: "preview_bad_mesh", message: "Bad mesh",
  });
  assert.equal(retry.artifact.id, "artifact-1");
  assert.equal(retry.preview.status, "error");
});

test("late preview responses and errors are rejected by artifact/signature correlation", () => {
  const state = baseState();
  const token = state.preview.epoch;
  const mismatch = applyPreviewReady(state, token, { ...ARTIFACT, sha256: "b".repeat(64) }, "signature-1", {});
  assert.equal(mismatch.preview.status, "placeholder");

  assert.equal(previewResponseIsCurrent({
    run: 3, currentRun: 3, requestEpoch: 7, currentRequestEpoch: 7,
    previewToken: 2, currentPreviewToken: 2,
    artifactId: "artifact-1", currentArtifactId: "artifact-1",
    artifactSha256: ARTIFACT.sha256, currentArtifactSha256: ARTIFACT.sha256,
    signature: "signature-1", currentSignature: "signature-1", status: "loading",
  }), true);
  for (const field of ["currentRun", "currentRequestEpoch", "currentPreviewToken", "currentArtifactId", "currentArtifactSha256", "currentSignature"]) {
    const input = {
      run: 3, currentRun: 3, requestEpoch: 7, currentRequestEpoch: 7,
      previewToken: 2, currentPreviewToken: 2,
      artifactId: "artifact-1", currentArtifactId: "artifact-1",
      artifactSha256: ARTIFACT.sha256, currentArtifactSha256: ARTIFACT.sha256,
      signature: "signature-1", currentSignature: "signature-1", status: "loading",
    };
    input[field] = field === "currentSignature" ? "new-signature" : "different";
    assert.equal(previewResponseIsCurrent(input), false);
  }
  const error = applyPreviewError(state, token, ARTIFACT, "new-signature", { message: "late" });
  assert.equal(error.preview.status, "placeholder");
});
