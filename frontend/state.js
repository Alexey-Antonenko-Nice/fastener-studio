/**
 * Typed-by-convention configurator state for M1.6.1.
 *
 * The state is intentionally split into independent slices: selections,
 * available options, resolved selection, artifact identity, preview and request
 * state. Any selection mutation invalidates downstream state and the artifact.
 * API integration and async option fetching arrive in M1.6.3.
 */

import { FAMILIES, FAMILY_BY_ID, optionsForFamily, pitchesFor, threadLengthOptionsFor } from "./mock-data.js";

const HEADED = new Set(["hex-bolt", "socket-cap", "countersunk"]);

const DEFAULT_DIAMETER = "6";
const DEFAULT_LENGTH = "20";
const DEFAULT_SET_LENGTH = "10";

const FAMILY_CONTROLS = {
  "hex-bolt": ["drive", "diameter", "length", "pitch", "threadLength", "appearance"],
  "socket-cap": ["drive", "diameter", "length", "pitch", "threadLength", "appearance"],
  countersunk: ["drive", "diameter", "length", "pitch", "threadLength", "appearance"],
  "set-screw": ["point", "drive", "diameter", "length", "pitch", "appearance"],
  "hex-nut": ["nutForm", "diameter", "pitch", "appearance"],
  washer: ["washerForm", "diameter"],
};

export function visibleControls(familyId) {
  return [...(FAMILY_CONTROLS[familyId] ?? [])];
}

function firstPitch(familyId, diameterMm) {
  return pitchesFor(familyId, diameterMm)[0] ?? null;
}

function defaultsFor(familyId) {
  const family = FAMILY_BY_ID[familyId];
  const length = familyId === "set-screw" ? DEFAULT_SET_LENGTH : DEFAULT_LENGTH;
  return {
    familyId,
    drive: family.defaultDrive ?? null,
    point: family.defaultPoint ?? null,
    nutForm: family.defaultNutForm ?? null,
    washerForm: family.defaultWasherForm ?? null,
    diameterMm: DEFAULT_DIAMETER,
    lengthMm: familyId === "hex-nut" || familyId === "washer" ? null : length,
    pitchMm: familyId === "washer" ? null : firstPitch(familyId, DEFAULT_DIAMETER),
    threadLength: familyId === "washer" || familyId === "hex-nut" || familyId === "set-screw" ? null : { mode: "full" },
    appearance: familyId === "washer" ? "not_applicable" : "simplified",
    standard: null,
  };
}

function normalizeSelections(familyId, selections) {
  const next = { ...selections };
  const options = optionsForFamily(familyId);
  if (next.diameterMm != null && !options.diameters.includes(String(next.diameterMm))) {
    next.diameterMm = options.diameters[0];
  }
  if (next.drive != null && options.drives && !options.drives.includes(next.drive)) {
    next.drive = options.drives[0];
  }
  if (next.pitchMm != null && !pitchesFor(familyId, next.diameterMm).includes(String(next.pitchMm))) {
    next.pitchMm = firstPitch(familyId, next.diameterMm);
  }
  if (next.lengthMm != null && options.lengths && !options.lengths.includes(String(next.lengthMm))) {
    next.lengthMm = options.lengths[0];
  }
  if (familyId === "set-screw") {
    next.threadLength = null;
  } else if (next.threadLength?.mode === "specific") {
    const supported = threadLengthOptionsFor(familyId, next.lengthMm).map((item) => item.value);
    if (!supported.includes(`specific:${next.threadLength.mm}`)) {
      next.threadLength = { mode: "full" };
    }
  }
  return next;
}

export function createInitialState(familyId = "hex-bolt") {
  const selections = normalizeSelections(familyId, defaultsFor(familyId));
  return {
    familyId,
    selections,
    availableOptions: optionsForFamily(familyId),
    resolved: null,
    artifact: null,
    preview: { status: "placeholder", message: "Schematic viewport — generated CAD preview is not connected yet." },
    request: { status: "idle", error: null, epoch: 0 },
    optionsRequest: { status: "idle", epoch: 0 },
  };
}

export function selectFamily(state, familyId) {
  if (!FAMILY_BY_ID[familyId]) return state;
  return {
    ...createInitialState(familyId),
    request: { status: "idle", error: null, epoch: state.request.epoch + 1 },
    optionsRequest: { status: "idle", epoch: state.optionsRequest.epoch + 1 },
  };
}

export function updateSelection(state, patch) {
  const selections = normalizeSelections(state.familyId, { ...state.selections, ...patch });
  return {
    ...state,
    selections,
    resolved: null,
    artifact: null,
    preview: { status: "placeholder", message: "Selection changed. Generate a model to update the preview." },
    request: { status: "idle", error: null, epoch: state.request.epoch + 1 },
    optionsRequest: { status: "loading", epoch: state.optionsRequest.epoch + 1 },
  };
}

export function threadLengthOptions(state) {
  if (state.familyId === "washer" || state.familyId === "hex-nut" || state.familyId === "set-screw") return [];
  return [
    { value: "full", label: "Full length" },
    ...threadLengthOptionsFor(state.familyId, state.selections.lengthMm),
  ];
}

export function threadLengthValue(state) {
  const value = state.selections.threadLength;
  if (!value || value.mode === "full") return "full";
  return `specific:${value.mm}`;
}

export function parseThreadLengthValue(value) {
  if (value === "full") return { mode: "full" };
  const match = /^specific:(\d+(?:\.\d{1,3})?)$/.exec(String(value));
  if (!match) return { mode: "full" };
  return { mode: "specific", mm: match[1] };
}

/**
 * Internal mapping only. API v1 currently accepts thread_coverage, not a
 * specific threaded length; M1.6.3 must extend the API before sending this.
 */
export function mapThreadLengthToApi(selection) {
  const value = selection.threadLength;
  if (!value || value.mode === "full") return { thread_coverage: "full" };
  return { thread_coverage: "partial", threaded_length_mm: Number(value.mm) };
}

export function beginOptionsRequest(state) {
  const epoch = state.optionsRequest.epoch + 1;
  return {
    state: { ...state, optionsRequest: { status: "loading", epoch } },
    token: epoch,
  };
}

export function applyOptionsResponse(state, token, options) {
  if (token !== state.optionsRequest.epoch) {
    return state;
  }
  return {
    ...state,
    availableOptions: options,
    optionsRequest: { status: "ready", epoch: token },
  };
}

export function canDownload(state) {
  return Boolean(
    state.artifact &&
      state.artifact.sha256 &&
      state.request.status === "artifact-ready" &&
      state.request.epoch === state.artifact.epoch,
  );
}

export function selectionDescription(state) {
  const family = FAMILY_BY_ID[state.familyId];
  const s = state.selections;
  const diameter = s.diameterMm ? `M${s.diameterMm}` : "";
  const length = HEADED.has(state.familyId) && s.lengthMm ? ` × ${s.lengthMm} mm` : "";
  return `${family.label}${diameter ? ` ${diameter}${length}` : ""}`;
}

export function headLabel(familyId) {
  const family = FAMILY_BY_ID[familyId];
  if (!family.head) return null;
  return { hex: "Hexagonal", cylindrical: "Cylindrical", countersunk: "Countersunk" }[family.head] ?? family.head;
}

export function isHeaded(familyId) {
  return HEADED.has(familyId);
}

export { FAMILIES, FAMILY_BY_ID };
