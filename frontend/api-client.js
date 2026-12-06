/**
 * Same-origin API v1 client for catalogue discovery, compatible options and
 * authoritative resolution.
 * No development flags, hostnames, credentials or geometry data are supplied by
 * the browser. Fetch errors are mapped to one structured client error type.
 */

export class ApiClientError extends Error {
  constructor(message, { status = 0, code = "api_error", details = null } = {}) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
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
  if (!response.ok) {
    const detail = body?.error ?? {};
    throw new ApiClientError(
      typeof detail.message === "string" ? detail.message : "The catalogue request failed.",
      {
        status: response.status,
        code: typeof detail.code === "string" ? detail.code : "api_error",
        details: detail.details ?? null,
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
