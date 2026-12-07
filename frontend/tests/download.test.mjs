import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";

import {
  STEP_CONTENT_TYPE, STEP_MAX_BYTES, downloadArtifact, downloadUrlValid,
} from "../api-client.js";

const originalFetch = globalThis.fetch;

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

function stepResponse(bytes, { status = 200, contentType = STEP_CONTENT_TYPE, length = bytes.byteLength } = {}) {
  const headers = new Headers();
  headers.set("content-type", contentType);
  if (length != null) headers.set("content-length", String(length));
  return new Response(bytes, { status, headers });
}

test.afterEach(() => {
  globalThis.fetch = originalFetch;
});

test("download URL accepts only the signed same-origin artifact route", () => {
  assert.equal(downloadUrlValid("/api/v1/artifacts/token/download"), true);
  assert.equal(downloadUrlValid("https://evil.example/api/v1/artifacts/token/download"), false);
  assert.equal(downloadUrlValid("/api/v1/artifacts/token/preview"), false);
  assert.equal(downloadUrlValid("/api/v1/artifacts/../download"), false);
  assert.equal(downloadUrlValid("/api/v1/artifacts/token/download?x=1"), false);
});

test("download client retrieves and cryptographically verifies exact STEP bytes", async () => {
  const bytes = new TextEncoder().encode("ISO-10303-21;\nHEADER;\nENDSEC;\n");
  let seen = null;
  globalThis.fetch = async (path, init) => {
    seen = { path, init };
    return stepResponse(bytes);
  };
  const result = await downloadArtifact("/api/v1/artifacts/token/download", {
    expectedBytes: bytes.byteLength,
    expectedSha256: sha256(bytes),
  });
  assert.equal(seen.path, "/api/v1/artifacts/token/download");
  assert.equal(seen.init.credentials, "same-origin");
  assert.equal(seen.init.headers.Accept, STEP_CONTENT_TYPE);
  assert.equal(result.bytesLength, bytes.byteLength);
  assert.equal(result.sha256, sha256(bytes));
  assert.deepEqual([...result.bytes], [...bytes]);
});

test("download client rejects checksum, type, length and oversized/truncated responses", async () => {
  const bytes = new TextEncoder().encode("STEP");
  const expectedSha256 = sha256(bytes);
  globalThis.fetch = async () => stepResponse(bytes, { contentType: "text/plain" });
  await assert.rejects(downloadArtifact("/api/v1/artifacts/t/download", {
    expectedBytes: bytes.byteLength, expectedSha256,
  }), (error) => error.code === "download_unsupported_type");

  globalThis.fetch = async () => stepResponse(bytes, { length: bytes.byteLength + 10 });
  await assert.rejects(downloadArtifact("/api/v1/artifacts/t/download", {
    expectedBytes: bytes.byteLength, expectedSha256,
  }), (error) => error.code === "download_size_mismatch");

  globalThis.fetch = async () => stepResponse(bytes);
  await assert.rejects(downloadArtifact("/api/v1/artifacts/t/download", {
    expectedBytes: bytes.byteLength, expectedSha256: "0".repeat(64),
  }), (error) => error.code === "download_checksum_mismatch");

  globalThis.fetch = async () => stepResponse(bytes);
  await assert.rejects(downloadArtifact("/api/v1/artifacts/t/download", {
    expectedBytes: bytes.byteLength + 1, expectedSha256,
  }), (error) => error.code === "download_size_mismatch");

  const tooMany = new Uint8Array(STEP_MAX_BYTES + 1);
  globalThis.fetch = async () => stepResponse(tooMany, { length: tooMany.byteLength });
  await assert.rejects(downloadArtifact("/api/v1/artifacts/t/download", {
    expectedBytes: STEP_MAX_BYTES, expectedSha256: sha256(bytes),
  }), (error) => error.code === "download_size_mismatch");
});

test("download client maps structured artifact errors", async () => {
  const body = new TextEncoder().encode(JSON.stringify({
    error: { code: "artifact_not_found", message: "Artifact is no longer available." },
  }));
  globalThis.fetch = async () => new Response(body, {
    status: 404,
    headers: { "content-type": "application/json", "x-request-id": "req-d" },
  });
  await assert.rejects(downloadArtifact("/api/v1/artifacts/t/download", {
    expectedBytes: 1, expectedSha256: "0".repeat(64),
  }), (error) => {
    assert.equal(error.code, "artifact_not_found");
    assert.equal(error.status, 404);
    assert.equal(error.requestId, "req-d");
    return true;
  });
});
