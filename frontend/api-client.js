/**
 * Same-origin API v1 client for catalogue discovery, compatible options and
 * authoritative resolution.
 * No development flags, hostnames, credentials or geometry data are supplied by
 * the browser. Fetch errors are mapped to one structured client error type.
 */

export const PREVIEW_MAX_BYTES = 32 * 1024 * 1024;
export const PREVIEW_CONTENT_TYPE = "application/vnd.fastener.preview-mesh";
export const STEP_MAX_BYTES = 16 * 1024 * 1024;
export const STEP_CONTENT_TYPE = "application/step";

export function basePathFromModuleUrl(moduleUrl) {
  const url = new URL(".", moduleUrl);
  return url.protocol === "http:" || url.protocol === "https:"
    ? url.pathname.replace(/\/$/, "")
    : "";
}

const BASE_PATH = basePathFromModuleUrl(import.meta.url);

function artifactUrlValid(value, suffix) {
  if (typeof value !== "string") return false;
  const prefix = `${BASE_PATH}/api/v1/artifacts/`;
  if (!value.startsWith(prefix) || !value.endsWith(suffix)) return false;
  const id = value.slice(prefix.length, suffix ? -suffix.length : undefined);
  return /^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)?$/.test(id);
}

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
    response = await fetch(`${BASE_PATH}${path}`, {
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
      !artifactUrlValid(artifact.metadata_url, "") ||
      !artifactUrlValid(artifact.download_url, "/download") ||
      !artifactUrlValid(artifact.preview_url, "/preview") ||
      artifact.metadata_url !== `${BASE_PATH}/api/v1/artifacts/${artifact.id}` ||
      artifact.download_url !== `${artifact.metadata_url}/download` ||
      artifact.preview_url !== `${artifact.metadata_url}/preview`) {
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
  return artifactUrlValid(value, "/preview");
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
  const startedAt = performance.now();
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


export function downloadUrlValid(value) {
  if (!artifactUrlValid(value, "/download")) return false;
  if (typeof window === "undefined" || !window.location?.origin) return true;
  try {
    return new URL(value, window.location.href).origin === window.location.origin;
  } catch {
    return false;
  }
}

async function downloadError(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  const detail = body?.error ?? {};
  return new ApiClientError(
    typeof detail.message === "string" ? detail.message : "The STEP artifact could not be downloaded.",
    {
      status: response.status,
      code: typeof detail.code === "string" ? detail.code : "download_http_error",
      details: detail.details ?? null,
      requestId: response.headers?.get?.("x-request-id") ?? null,
    },
  );
}

function parseDeclaredLength(value) {
  if (value == null) return null;
  if (!/^[0-9]+$/.test(value)) {
    throw new ApiClientError("The download length header is invalid.", { code: "download_invalid_length" });
  }
  const size = Number(value);
  if (!Number.isSafeInteger(size) || size <= 0) {
    throw new ApiClientError("The download length header is invalid.", { code: "download_invalid_length" });
  }
  return size;
}

function bytesToHex(bytes) {
  let result = "";
  for (const byte of bytes) result += byte.toString(16).padStart(2, "0");
  return result;
}

export async function downloadArtifact(url, {
  signal, expectedBytes, expectedSha256, maxBytes = STEP_MAX_BYTES,
} = {}) {
  if (!downloadUrlValid(url)) {
    throw new ApiClientError("The download URL is not an authorized artifact URL.", {
      code: "download_invalid_url",
    });
  }
  if (!Number.isInteger(maxBytes) || maxBytes <= 0) {
    throw new ApiClientError("The download size limit is invalid.", { code: "download_invalid_limit" });
  }
  if (!Number.isInteger(expectedBytes) || expectedBytes <= 0 || expectedBytes > maxBytes) {
    throw new ApiClientError("The artifact byte count is invalid.", { code: "download_invalid_expected_size" });
  }
  if (typeof expectedSha256 !== "string" || !/^[0-9a-f]{64}$/.test(expectedSha256)) {
    throw new ApiClientError("The artifact checksum is invalid.", { code: "download_invalid_checksum" });
  }
  const startedAt = performance.now();
  let response;
  try {
    response = await fetch(url, {
      credentials: "same-origin",
      headers: { Accept: STEP_CONTENT_TYPE },
      signal,
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiClientError("The download service could not be reached.", { code: "download_network_error" });
  }
  if (!response.ok) throw await downloadError(response);
  const networkMs = performance.now() - startedAt;
  const contentType = response.headers?.get?.("content-type") ?? "";
  if (!contentType.toLowerCase().startsWith(STEP_CONTENT_TYPE)) {
    throw new ApiClientError("The server returned an unsupported STEP type.", {
      status: response.status,
      code: "download_unsupported_type",
    });
  }
  let declaredBytes;
  try {
    declaredBytes = parseDeclaredLength(response.headers?.get?.("content-length"));
  } catch (error) {
    response.body?.cancel?.();
    throw error;
  }
  if (declaredBytes != null && (declaredBytes > maxBytes || declaredBytes !== expectedBytes)) {
    response.body?.cancel?.();
    throw new ApiClientError("The STEP response length does not match the artifact.", {
      status: response.status,
      code: "download_size_mismatch",
    });
  }
  let bytes;
  try {
    if (!response.body?.getReader) {
      const buffer = await response.arrayBuffer();
      bytes = new Uint8Array(buffer);
      if (bytes.byteLength > maxBytes) {
        throw new ApiClientError("The STEP response exceeds the accepted size limit.", { code: "download_too_large" });
      }
    } else {
      const reader = response.body.getReader();
      const chunks = [];
      let total = 0;
      try {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          total += value.byteLength;
          if (total > maxBytes) {
            await reader.cancel();
            throw new ApiClientError("The STEP response exceeds the accepted size limit.", { code: "download_too_large" });
          }
          chunks.push(value);
        }
      } finally {
        reader.releaseLock?.();
      }
      bytes = new Uint8Array(total);
      let offset = 0;
      for (const chunk of chunks) {
        bytes.set(chunk, offset);
        offset += chunk.byteLength;
      }
    }
  } catch (error) {
    if (error instanceof ApiClientError) throw error;
    if (error?.name === "AbortError") throw error;
    throw new ApiClientError("The STEP response could not be read.", { code: "download_truncated" });
  }
  if (!(bytes instanceof Uint8Array) || bytes.byteLength <= 0 || bytes.byteLength > maxBytes) {
    throw new ApiClientError("The STEP response has an invalid size.", { code: "download_invalid_size" });
  }
  if (bytes.byteLength !== expectedBytes || (declaredBytes != null && bytes.byteLength !== declaredBytes)) {
    throw new ApiClientError("The STEP response was truncated or oversized.", { code: "download_size_mismatch" });
  }
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) {
    throw new ApiClientError("This browser cannot verify the STEP checksum.", { code: "download_crypto_unavailable" });
  }
  const verificationStarted = performance.now();
  let digest;
  try {
    digest = bytesToHex(new Uint8Array(await subtle.digest("SHA-256", bytes)));
  } catch {
    throw new ApiClientError("The STEP checksum could not be verified.", { code: "download_crypto_failed" });
  }
  const verificationMs = performance.now() - verificationStarted;
  if (digest !== expectedSha256) {
    throw new ApiClientError("The downloaded STEP checksum does not match the generated artifact.", {
      code: "download_checksum_mismatch",
    });
  }
  return {
    bytes,
    bytesLength: bytes.byteLength,
    declaredBytes,
    contentType,
    sha256: digest,
    networkMs,
    verificationMs,
    filename: response.headers?.get?.("content-disposition") ?? null,
    requestId: response.headers?.get?.("x-request-id") ?? null,
  };
}
