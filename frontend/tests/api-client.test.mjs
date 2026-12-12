import test from "node:test";
import assert from "node:assert/strict";

import { ApiClientError, basePathFromModuleUrl, fetchArtifactMetadata, fetchCatalogue, fetchOptions, fetchPreview, generateModel, resolveSelection } from "../api-client.js";

const originalFetch = globalThis.fetch;

test("module URL determines the same-origin deployment base", () => {
  assert.equal(basePathFromModuleUrl("https://example.test/api-client.js"), "");
  assert.equal(basePathFromModuleUrl("https://example.test/fastener-studio/api-client.js"), "/fastener-studio");
  assert.equal(basePathFromModuleUrl("https://example.test/nested/studio/api-client.js"), "/nested/studio");
  assert.equal(basePathFromModuleUrl("file:///C:/project/frontend/api-client.js"), "");
});

function response(body, { status = 200, contentType = "application/json", headers = {} } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: {
      get: (name) => {
        const key = String(name).toLowerCase();
        if (key === "content-type") return contentType;
        return headers[key] ?? null;
      },
    },
    json: async () => body,
  };
}

function binaryResponse(buffer, { status = 200, contentType = "application/vnd.fastener.preview-mesh", headers = {} } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: {
      get: (name) => {
        const key = String(name).toLowerCase();
        if (key === "content-type") return contentType;
        if (key === "content-length") return headers[key] ?? String(buffer.byteLength);
        return headers[key] ?? null;
      },
    },
    json: async () => { throw new Error("binary response"); },
    arrayBuffer: async () => buffer,
  };
}

test.afterEach(() => {
  globalThis.fetch = originalFetch;
});

test("catalogue client uses the same-origin endpoint and validates the response", async () => {
  let seen = null;
  globalThis.fetch = async (path, init) => {
    seen = { path, init };
    return response({ mode: "development", empty: false, families: [], enumerations: {}, standards: [] });
  };
  const body = await fetchCatalogue();
  assert.equal(seen.path, "/api/v1/catalogue");
  assert.equal(seen.init.credentials, "same-origin");
  assert.equal(body.mode, "development");
});

test("options client posts only the selection payload", async () => {
  let seen = null;
  globalThis.fetch = async (path, init) => {
    seen = { path, init };
    return response({
      available: true,
      options: {
        diameters_mm: [], pitches_mm: [], lengths_mm: [], representations: [],
        thread_length_options: [], thread_coverages: [],
      },
      standards: [],
    });
  };
  await fetchOptions({ category: "headed_fastener", head: "hex" });
  assert.equal(seen.path, "/api/v1/catalogue/options");
  assert.equal(seen.init.method, "POST");
  assert.deepEqual(JSON.parse(seen.init.body), { category: "headed_fastener", head: "hex" });
  assert.equal("trusted_development" in JSON.parse(seen.init.body), false);
});

test("structured API errors become ApiClientError", async () => {
  globalThis.fetch = async () => response({ error: { code: "ambiguous_standard", message: "Specify identity" } }, { status: 409 });
  await assert.rejects(fetchOptions({ category: "headed_fastener" }), (error) => {
    assert.equal(error instanceof ApiClientError, true);
    assert.equal(error.status, 409);
    assert.equal(error.code, "ambiguous_standard");
    assert.equal(error.message, "Specify identity");
    return true;
  });
});

test("network and malformed responses are controlled", async () => {
  globalThis.fetch = async () => { throw new TypeError("offline"); };
  await assert.rejects(fetchCatalogue(), (error) => error.code === "network_error");
  globalThis.fetch = async () => response({ mode: "development" });
  await assert.rejects(fetchCatalogue(), (error) => error.code === "invalid_response");
  globalThis.fetch = async () => response({}, { contentType: "text/html" });
  await assert.rejects(fetchCatalogue(), (error) => error.code === "invalid_response");
});

test("AbortError is propagated rather than converted", async () => {
  globalThis.fetch = async () => {
    const error = new Error("aborted");
    error.name = "AbortError";
    throw error;
  };
  await assert.rejects(fetchCatalogue(), (error) => error.name === "AbortError");
});


test("resolve client posts the committed selection and validates resolution metadata", async () => {
  let seen = null;
  globalThis.fetch = async (path, init) => {
    seen = { path, init };
    return response({
      mode: "development",
      category: "headed_fastener",
      selection: { category: "headed_fastener", diameter_um: 5000 },
      standard: { designation: "SYNTH 9060:2026", dataset_id: "synth-hex-9060" },
      dimensions: { width_across_flats: { value_mm: "8.0", kind: "length" } },
      nominal: { diameter_mm: "5.0", pitch_mm: "0.8", length_mm: "20.0" },
      thread: { coverage: "full", threaded_length_status: "full_length" },
      production_supported: false,
      synthetic: true,
    });
  };
  const payload = {
    category: "headed_fastener", head: "hex", drive: "external_hex",
    diameter_mm: "5.0", pitch_mm: "0.8", length_mm: "20.0",
    thread_coverage: "full", representation: "simplified",
  };
  const body = await resolveSelection(payload);
  assert.equal(seen.path, "/api/v1/resolve");
  assert.equal(seen.init.method, "POST");
  assert.deepEqual(JSON.parse(seen.init.body), payload);
  assert.equal(body.standard.designation, "SYNTH 9060:2026");
  assert.equal(body.production_supported, false);
});

test("ambiguous resolve errors preserve structured candidate details", async () => {
  globalThis.fetch = async () => response({
    error: {
      code: "ambiguous_standard",
      message: "Multiple identities",
      details: { candidates: [{ designation: "SYNTH 9090:2026", dataset_id: "a" }] },
    },
  }, { status: 409 });
  await assert.rejects(resolveSelection({ category: "headed_fastener" }), (error) => {
    assert.equal(error instanceof ApiClientError, true);
    assert.equal(error.status, 409);
    assert.equal(error.code, "ambiguous_standard");
    assert.equal(error.details.candidates[0].dataset_id, "a");
    return true;
  });
});

test("malformed resolve responses are rejected", async () => {
  globalThis.fetch = async () => response({ standard: {} });
  await assert.rejects(resolveSelection({ category: "headed_fastener" }), (error) => {
    assert.equal(error.code, "invalid_response");
    return true;
  });
});


function generationBody(overrides = {}) {
  return {
    request_id: "req-1",
    status: "generated",
    mode: "development",
    synthetic: true,
    cache: { hit: false },
    artifact: {
      id: "signed", bytes: 10, sha256: "a".repeat(64), filename: "part.step",
      metadata_url: "/api/v1/artifacts/signed", download_url: "/api/v1/artifacts/signed/download",
      preview_url: "/api/v1/artifacts/signed/preview",
    },
    standard: { designation: "SYNTH 9001:2019", edition: "2019", dataset_id: "synth-headed-9001", dataset_revision: "r1" },
    classification: { head: "hex", drive: "external_hex" },
    selection: { category: "headed_fastener" },
    requested_representation: "simplified",
    actual_representation: "simplified",
    measurements: { volume_mm3: 1, bbox_mm: [-1, 1, -1, 1, -1, 1] },
    timing: { lookup_ms: 1, generation_ms: 2, publication_ms: 1 },
    ...overrides,
  };
}

test("generate client posts the canonical payload and validates the artifact envelope", async () => {
  let seen = null;
  globalThis.fetch = async (path, init) => {
    seen = { path, init };
    return response(generationBody());
  };
  const body = await generateModel({ category: "headed_fastener", diameter_mm: "6.0" });
  assert.equal(seen.path, "/api/v1/generate");
  assert.equal(seen.init.method, "POST");
  assert.deepEqual(JSON.parse(seen.init.body), { category: "headed_fastener", diameter_mm: "6.0" });
  assert.equal(body.artifact.id, "signed");
  assert.equal("path" in body.artifact, false);
});

test("generate client rejects malformed artifact metadata and retains request ids on errors", async () => {
  globalThis.fetch = async () => response(generationBody({ artifact: { ...generationBody().artifact, sha256: "bad" } }));
  await assert.rejects(generateModel({ category: "headed_fastener" }), (error) => error.code === "invalid_response");

  globalThis.fetch = async () => response(generationBody({
    artifact: { ...generationBody().artifact, download_url: "/api/v1/artifacts/other/download" },
  }));
  await assert.rejects(generateModel({ category: "headed_fastener" }), (error) => error.code === "invalid_response");

  globalThis.fetch = async () => response(
    { error: { code: "worker_timeout", message: "Timed out" } },
    { status: 503, headers: { "x-request-id": "req-9" } },
  );
  await assert.rejects(generateModel({ category: "headed_fastener" }), (error) => {
    assert.equal(error instanceof ApiClientError, true);
    assert.equal(error.code, "worker_timeout");
    assert.equal(error.requestId, "req-9");
    return true;
  });
});

test("artifact metadata uses the signed identifier without constructing it", async () => {
  let path = null;
  globalThis.fetch = async (seenPath) => {
    path = seenPath;
    return response(generationBody({ status: "cached", cache: { hit: true } }));
  };
  const body = await fetchArtifactMetadata("signed/id");
  assert.equal(path, "/api/v1/artifacts/signed%2Fid");
  assert.equal(body.cache.hit, true);
  await assert.rejects(fetchArtifactMetadata(""), (error) => error.code === "invalid_request");
});

test("preview client retrieves a bounded same-origin mesh and preserves cache diagnostics", async () => {
  const buffer = new Uint8Array([1, 2, 3, 4]).buffer;
  let seen = null;
  globalThis.fetch = async (path, init) => {
    seen = { path, init };
    return binaryResponse(buffer, { headers: { "x-preview-cache": "HIT", "x-request-id": "req-preview" } });
  };
  const body = await fetchPreview("/api/v1/artifacts/signed/preview");
  assert.equal(seen.path, "/api/v1/artifacts/signed/preview");
  assert.equal(seen.init.credentials, "same-origin");
  assert.equal(body.cacheStatus, "HIT");
  assert.equal(body.bytes, 4);
  assert.deepEqual([...new Uint8Array(body.buffer)], [1, 2, 3, 4]);
});

test("preview client rejects external, oversized, truncated and unsupported responses", async () => {
  await assert.rejects(fetchPreview("https://example.test/preview"), (error) => error.code === "preview_invalid_url");
  const buffer = new Uint8Array([1, 2, 3, 4]).buffer;
  globalThis.fetch = async () => binaryResponse(buffer, { contentType: "application/json" });
  await assert.rejects(fetchPreview("/api/v1/artifacts/signed/preview"), (error) => error.code === "preview_unsupported_type");
  globalThis.fetch = async () => binaryResponse(new Uint8Array(10).buffer, { headers: { "content-length": "999999999" } });
  await assert.rejects(fetchPreview("/api/v1/artifacts/signed/preview"), (error) => error.code === "preview_too_large");
  globalThis.fetch = async () => binaryResponse(buffer, { headers: { "content-length": "9" } });
  await assert.rejects(fetchPreview("/api/v1/artifacts/signed/preview"), (error) => error.code === "preview_truncated");
  globalThis.fetch = async () => ({ ...binaryResponse(buffer), ok: false, status: 404, json: async () => ({ error: { code: "artifact_not_found", message: "Gone" } }) });
  await assert.rejects(fetchPreview("/api/v1/artifacts/signed/preview"), (error) => error.code === "artifact_not_found" && error.status === 404);
});
