import test from "node:test";
import assert from "node:assert/strict";

import { ApiClientError, fetchCatalogue, fetchOptions } from "../api-client.js";

const originalFetch = globalThis.fetch;

function response(body, { status = 200, contentType = "application/json" } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "content-type" ? contentType : null) },
    json: async () => body,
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
