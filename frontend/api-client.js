/**
 * Same-origin API v1 client for catalogue discovery, compatible options and
 * authoritative resolution.
 * No development flags, hostnames, credentials or geometry data are supplied by
 * the browser. Fetch errors are mapped to one structured client error type.
 */

export const PREVIEW_MAX_BYTES = 32 * 1024 * 1024;
export const PREVIEW_CONTENT_TYPE = "application/vnd.fastener.preview-mesh";

export class ApiClientError extends Error {
  constructor(message, { status = 0, code = "api_error", details = null, requestId = null } = {}) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

async function readJson(response) {
  const contentType = response.headers?.get?.("content-type") ?? "";
  if (!contentType.toLowerCase().includes("application/json")) {
    throw new ApiClientError("The server returned a non-JSON response.", {
      status: response.status,
      code: "invalid_response",
    });
  }
  try {
    return await response.json();
  } catch {
    throw new ApiClientError("The server returned malformed JSON.", {
      status: response.status,
      code: "invalid_response",
    });
  }
}

async function requestJson(path, init = {}) {
  let response;
  try {
    response = await fetch(path, {
      credentials: "same-origin",
      headers: { Accept: "application/json", ...(init.headers ?? {}) },
      ...init,
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiClientError("The catalogue service could not be reached.", {
      code: "network_error",
    });
  }
  const body = await readJson(response);
  const requestId = response.headers?.get?.("x-request-id") ?? null;
  if (!response.ok) {
    const detail = body?.error ?? {};
    throw new ApiClientError(
      typeof detail.message === "string" ? detail.message : "The catalogue request failed.",
      {
        status: response.status,
        code: typeof detail.code === "string" ? detail.code : "api_error",
        details: detail.details ?? null,
        requestId,
      },
    );
  }
  return body;
}

function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function validateCatalogue(body) {
  if (!isObject(body) || !Array.isArray(body.families) || !isObject(body.enumerations)) {
    throw new ApiClientError("The catalogue response is incomplete.", {
      code: "invalid_response",
    });
  }
  if (typeof body.empty !== "boolean" || typeof body.mode !== "string") {
    throw new ApiClientError("The catalogue response is incomplete.", {
      code: "invalid_response",
    });
  }
  return body;
}

function validateResolution(body) {
  if (!isObject(body) || !isObject(body.selection) || !isObject(body.standard) ||
      !isObject(body.dimensions) || !isObject(body.nominal) || !isObject(body.thread)) {
    throw new ApiClientError("The resolve response is incomplete.", {
      code: "invalid_response",
    });
  }
  if (typeof body.category !== "string" ||
      typeof body.production_supported !== "boolean" ||
      typeof body.synthetic !== "boolean") {
    throw new ApiClientError("The resolve response is incomplete.", {
      code: "invalid_response",
    });
  }
  return body;
}

function validateOptions(body) {
  if (!isObject(body) || !isObject(body.options) || !Array.isArray(body.standards)) {
    throw new ApiClientError("The compatible-options response is incomplete.", {
      code: "invalid_response",
    });
  }
  for (const key of ["diameters_mm", "pitches_mm", "lengths_mm", "representations"]) {
    if (!Array.isArray(body.options[key])) {
      throw new ApiClientError("The compatible-options response is incomplete.", {
        code: "invalid_response",
      });
    }
  }
  if (!Array.isArray(body.options.thread_length_options)) {
    throw new ApiClientError("The compatible-options response is incomplete.", {
      code: "invalid_response",
    });
  }
  return body;
}

export async function fetchCatalogue({ signal } = {}) {
  return validateCatalogue(await requestJson("/api/v1/catalogue", { signal }));
}

export async function fetchOptions(payload, { signal } = {}) {
  if (!isObject(payload)) {
    throw new ApiClientError("An options payload is required.", {
      code: "invalid_request",
    });
  }
  const body = await requestJson("/api/v1/catalogue/options", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  return validateOptions(body);
}


export async function resolveSelection(payload, { signal } = {}) {
  if (!isObject(payload)) {
    throw new ApiClientError("A resolve payload is required.", {
      code: "invalid_request",
    });
  }
  const body = await requestJson("/api/v1/resolve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  return validateResolution(body);
}


function validateGeneration(body) {
  if (!isObject(body) || !isObject(body.selection) || !isObject(body.standard) ||
      !isObject(body.artifact) || !isObject(body.cache)) {
    throw new ApiClientError("The generation response is incomplete.", {
      code: "invalid_response",
    });
  }
  if (typeof body.status !== "string" ||
      !["generated", "cached"].includes(body.status) ||
      typeof body.requested_representation !== "string" ||
      typeof body.actual_representation !== "string" ||
      typeof body.cache.hit !== "boolean") {
    throw new ApiClientError("The generation response is incomplete.", {
      code: "invalid_response",
    });
  }
  const artifact = body.artifact;
  if (typeof artifact.id !== "string" || !artifact.id ||
      !Number.isInteger(artifact.bytes) || artifact.bytes <= 0 ||
      typeof artifact.sha256 !== "string" || !/^[0-9a-f]{64}$/.test(artifact.sha256) ||
      typeof artifact.filename !== "string" || !artifact.filename ||
      typeof artifact.metadata_url !== "string" ||
      !artifact.metadata_url.startsWith("/api/v1/artifacts/") ||
      typeof artifact.download_url !== "string" ||
      !artifact.download_url.startsWith("/api/v1/artifacts/") ||
      typeof artifact.preview_url !== "string" ||
      !artifact.preview_url.startsWith("/api/v1/artifacts/") ||
      !artifact.preview_url.endsWith("/preview")) {
    throw new ApiClientError("The generation artifact metadata is invalid.", {
      code: "invalid_response",
    });
  }
  if (typeof body.standard.dataset_id !== "string" ||
      typeof body.standard.dataset_revision !== "string") {
    throw new ApiClientError("The generation standard metadata is incomplete.", {
      code: "invalid_response",
    });
  }
  return body;
}

export async function generateModel(payload, { signal } = {}) {
  if (!isObject(payload)) {
    throw new ApiClientError("A generation payload is required.", {
      code: "invalid_request",
    });
  }
  const body = await requestJson("/api/v1/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  return validateGeneration(body);
}

export async function fetchArtifactMetadata(artifactId, { signal } = {}) {
  if (typeof artifactId !== "string" || !artifactId) {
    throw new ApiClientError("An artifact identifier is required.", {
      code: "invalid_request",
    });
  }
  const body = await requestJson(`/api/v1/artifacts/${encodeURIComponent(artifactId)}`, { signal });
  return validateGeneration(body);
}


function previewUrlValid(value) {
  return typeof value === "string" &&
    value.startsWith("/api/v1/artifacts/") &&
    value.endsWith("/preview") &&
    !value.includes("://") &&
    !value.includes("..");
}

async function previewError(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  const detail = body?.error ?? {};
  return new ApiClientError(
    typeof detail.message === "string" ? detail.message : "The preview could not be retrieved.",
    {
      status: response.status,
      code: typeof detail.code === "string" ? detail.code : "preview_retrieval_failed",
      details: detail.details ?? null,
      requestId: response.headers?.get?.("x-request-id") ?? null,
    },
  );
}

export async function fetchPreview(url, { signal, maxBytes = PREVIEW_MAX_BYTES } = {}) {
  if (!previewUrlValid(url)) {
    throw new ApiClientError("The preview URL is not an authorized artifact URL.", {
      code: "preview_invalid_url",
    });
  }
  if (!Number.isInteger(maxBytes) || maxBytes <= 0) {
    throw new ApiClientError("The preview size limit is invalid.", { code: "preview_invalid_limit" });
  }
  let response;
  try {
    response = await fetch(url, {
      credentials: "same-origin",
      headers: { Accept: PREVIEW_CONTENT_TYPE },
      signal,
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiClientError("The preview service could not be reached.", {
      code: "preview_network_error",
    });
  }
  if (!response.ok) throw await previewError(response);
  const contentType = response.headers?.get?.("content-type") ?? "";
  if (!contentType.toLowerCase().startsWith(PREVIEW_CONTENT_TYPE)) {
    throw new ApiClientError("The server returned an unsupported preview type.", {
      status: response.status,
      code: "preview_unsupported_type",
    });
  }
  const declaredLength = response.headers?.get?.("content-length");
  if (declaredLength != null) {
    if (!/^[0-9]+$/.test(declaredLength)) {
      throw new ApiClientError("The preview length header is invalid.", {
        code: "preview_invalid_length",
      });
    }
    const value = Number(declaredLength);
    if (!Number.isSafeInteger(value) || value <= 0 || value > maxBytes) {
      throw new ApiClientError("The preview exceeds the accepted size limit.", {
        code: "preview_too_large",
      });
    }
  }
  let buffer;
  try {
    buffer = await response.arrayBuffer();
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiClientError("The preview response could not be read.", {
      code: "preview_truncated",
    });
  }
  if (!(buffer instanceof ArrayBuffer) || buffer.byteLength <= 0 || buffer.byteLength > maxBytes) {
    throw new ApiClientError("The preview response has an invalid size.", {
      code: "preview_invalid_size",
    });
  }
  if (declaredLength != null && Number(declaredLength) !== buffer.byteLength) {
    throw new ApiClientError("The preview response was truncated or oversized.", {
      code: "preview_truncated",
    });
  }
  return {
    buffer,
    bytes: buffer.byteLength,
    cacheStatus: response.headers?.get?.("x-preview-cache") ?? null,
    identity: response.headers?.get?.("x-preview-identity") ?? null,
    sourceSha256: response.headers?.get?.("x-preview-source-sha256") ?? null,
    contentType,
    requestId: response.headers?.get?.("x-request-id") ?? null,
  };
}
