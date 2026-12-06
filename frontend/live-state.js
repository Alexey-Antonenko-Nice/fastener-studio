/**
 * Authoritative catalogue/options selection state for M1.6.3.2.
 *
 * Static family labels, assets and control ordering remain presentation data.
 * Every engineering option and standard identity comes from the API v1
 * catalogue/options payloads. No dimensional table, mock record or asset
 * dimension is used here.
 */

import { FAMILIES, FAMILY_BY_ID } from "./presentation.js";

const HEADED = new Set(["hex-bolt", "socket-cap", "countersunk"]);
const FAMILY_HEADS = {
  "hex-bolt": ["hex", "flanged_hex"],
  "socket-cap": ["cylindrical", "button", "flanged_button"],
  countersunk: ["countersunk"],
};
const DRIVE_ORDER = ["external_hex", "internal_hex", "phillips", "slotted", "pozidriv", "hexalobular"];
const FAMILY_DRIVES = {
  "hex-bolt": ["external_hex"],
  "socket-cap": ["internal_hex"],
  countersunk: ["phillips", "slotted", "pozidriv", "internal_hex", "hexalobular"],
  "set-screw": ["internal_hex", "slotted"],
};
const POINT_ORDER = ["cup", "flat", "cone", "dog"];
const NUT_ORDER = ["hex", "thin_hex", "flanged"];
const WASHER_ORDER = ["flat", "large_flat"];

function ordered(values, order) {
  const unique = [...new Set(values)];
  return [
    ...order.filter((item) => unique.includes(item)),
    ...unique.filter((item) => !order.includes(item)).sort(),
  ];
}

const DEFAULT_DIAMETER = "6.0";
const DEFAULT_LENGTH = "20.0";
const DEFAULT_SET_LENGTH = "8.0";

function emptyOptions(availability = null) {
  return {
    available: Boolean(availability?.available),
    heads: [...(availability?.heads ?? [])],
    drives: [...(availability?.drives ?? [])],
    points: [...(availability?.points ?? [])],
    nutForms: [...(availability?.nutForms ?? [])],
    washerForms: [...(availability?.washerForms ?? [])],
    diameters: [],
    pitches: {},
    lengths: [],
    threadCoverages: [],
    threadLengthOptions: [],
    representations: [],
    standards: [],
    standardAmbiguous: false,
    requireLengthForThreadOptions: true,
  };
}

function sortMm(values) {
  return [...new Set((values ?? []).map(String))].sort(
    (left, right) => Number(left) - Number(right),
  );
}

function preferred(values, preferredValue) {
  if (!Array.isArray(values) || values.length === 0) return null;
  return values.includes(preferredValue) ? preferredValue : values[0];
}

function availabilityFromCatalogue(catalogue) {
  const availability = Object.fromEntries(
    FAMILIES.map((family) => [
      family.id,
      {
        available: false,
        heads: [],
        drives: [],
        points: [],
        nutForms: [],
        washerForms: [],
        variants: [],
      },
    ]),
  );
  const families = Array.isArray(catalogue?.families) ? catalogue.families : [];
  for (const item of families) {
    for (const family of FAMILIES) {
      if (item.category !== family.category) continue;
      if (family.category === "headed_fastener") {
        const heads = FAMILY_HEADS[family.id] ?? [];
        if (!heads.includes(item.head)) continue;
      }
      if (family.category === "set_screw" && !item.point) continue;
      if (family.category === "nut" && !item.nut_geometry) continue;
      if (family.category === "washer") {
        if (!item.washer_geometry) continue;
        if (family.id === "washer" && !["flat", "large_flat"].includes(item.washer_geometry)) {
          continue;
        }
      }
      const bucket = availability[family.id];
      bucket.available = true;
      bucket.variants.push(item);
      if (item.head && !bucket.heads.includes(item.head)) bucket.heads.push(item.head);
      if (item.drive && !bucket.drives.includes(item.drive)) bucket.drives.push(item.drive);
      if (item.point && !bucket.points.includes(item.point)) bucket.points.push(item.point);
      if (item.nut_geometry && !bucket.nutForms.includes(item.nut_geometry)) {
        bucket.nutForms.push(item.nut_geometry);
      }
      if (item.washer_geometry && !bucket.washerForms.includes(item.washer_geometry)) {
        bucket.washerForms.push(item.washer_geometry);
      }
    }
  }
  for (const family of FAMILIES) {
    const bucket = availability[family.id];
    bucket.heads = ordered(bucket.heads, FAMILY_HEADS[family.id] ?? []);
    bucket.drives = ordered(bucket.drives, FAMILY_DRIVES[family.id] ?? DRIVE_ORDER);
    bucket.points = ordered(bucket.points, POINT_ORDER);
    bucket.nutForms = ordered(bucket.nutForms, NUT_ORDER);
    bucket.washerForms = ordered(bucket.washerForms, WASHER_ORDER);
  }
  return availability;
}

function blankSelections(familyId) {
  const family = FAMILY_BY_ID[familyId];
  if (!family) return null;
  return {
    drive: family.defaultDrive ?? null,
    headForm: family.defaultHeadForm ?? null,
    point: family.defaultPoint ?? null,
    nutForm: family.defaultNutForm ?? null,
    washerForm: family.defaultWasherForm ?? null,
    diameterMm: null,
    lengthMm: null,
    pitchMm: null,
    threadLength: null,
    appearance: family.category === "washer" ? "not_applicable" : "simplified",
    standard: null,
  };
}

function initialSelections(familyId, availability) {
  const family = FAMILY_BY_ID[familyId];
  const bucket = availability?.[familyId];
  if (!family || !bucket?.available) return null;
  const selections = blankSelections(familyId);
  if (family.category === "headed_fastener" && family.id !== "countersunk") {
    selections.headForm = preferred(bucket.heads, family.defaultHeadForm);
  }
  selections.drive = preferred(bucket.drives, family.defaultDrive);
  if (family.category === "set_screw") selections.point = preferred(bucket.points, family.defaultPoint);
  if (family.category === "nut") selections.nutForm = preferred(bucket.nutForms, family.defaultNutForm);
  if (family.category === "washer") {
    selections.washerForm = preferred(bucket.washerForms, family.defaultWasherForm);
  }
  return selections;
}

function initialFamily(availability) {
  if (availability?.["hex-bolt"]?.available) return "hex-bolt";
  return FAMILIES.find((family) => availability?.[family.id]?.available)?.id ?? null;
}

export function createLiveState() {
  return {
    familyId: "hex-bolt",
    families: FAMILIES,
    familyAvailability: Object.fromEntries(
      FAMILIES.map((family) => [family.id, { available: false, heads: [], drives: [], points: [], nutForms: [], washerForms: [], variants: [] }]),
    ),
    selections: blankSelections("hex-bolt"),
    availableOptions: emptyOptions(),
    catalogue: null,
    catalogueEmpty: false,
    catalogueRequest: { status: "loading", error: null, epoch: 0 },
    optionsRequest: { status: "idle", error: null, epoch: 0 },
    resolved: null,
    artifact: null,
    preview: { status: "placeholder", message: "Schematic viewport." },
    request: { status: "idle", error: null, epoch: 0 },
  };
}

export function setCatalogueLoading(state) {
  return {
    ...state,
    catalogueRequest: { status: "loading", error: null, epoch: state.catalogueRequest.epoch + 1 },
    optionsRequest: { status: "idle", error: null, epoch: state.optionsRequest.epoch + 1 },
  };
}

export function applyCatalogue(state, catalogue) {
  const availability = availabilityFromCatalogue(catalogue);
  const empty = Boolean(catalogue?.empty) || !FAMILIES.some((family) => availability[family.id]?.available);
  const chosen = !empty && state.familyId
    ? (availability[state.familyId]?.available ? state.familyId : initialFamily(availability))
    : initialFamily(availability);
  const selections = chosen ? initialSelections(chosen, availability) : null;
  return {
    ...state,
    familyId: chosen,
    familyAvailability: availability,
    catalogue,
    catalogueEmpty: empty,
    selections,
    availableOptions: emptyOptions(availability[chosen]),
    catalogueRequest: { status: "ready", error: null, epoch: state.catalogueRequest.epoch },
    optionsRequest: { status: "idle", error: null, epoch: state.optionsRequest.epoch },
    request: { ...state.request, epoch: state.request.epoch + 1 },
  };
}

export function applyCatalogueError(state, error) {
  return {
    ...state,
    catalogueEmpty: false,
    catalogueRequest: {
      status: "error",
      error: { message: error?.message ?? "Catalogue request failed.", code: error?.code ?? "error" },
      epoch: state.catalogueRequest.epoch,
    },
    optionsRequest: { status: "idle", error: null, epoch: state.optionsRequest.epoch + 1 },
  };
}

export function selectLiveFamily(state, familyId) {
  if (!state.familyAvailability?.[familyId]?.available) return state;
  const selections = initialSelections(familyId, state.familyAvailability);
  return {
    ...state,
    familyId,
    selections,
    availableOptions: emptyOptions(state.familyAvailability[familyId]),
    resolved: null,
    artifact: null,
    preview: { status: "placeholder", message: "Selection changed." },
    request: { status: "idle", error: null, epoch: state.request.epoch + 1 },
    optionsRequest: { status: "idle", error: null, epoch: state.optionsRequest.epoch + 1 },
  };
}

function variantValues(state, selection) {
  const bucket = state.familyAvailability?.[state.familyId];
  const family = FAMILY_BY_ID[state.familyId];
  const next = { ...selection };
  if (!family || !bucket) return next;
  if (family.category === "headed_fastener" && family.id !== "countersunk") {
    if (!bucket.heads.includes(next.headForm)) next.headForm = preferred(bucket.heads, family.defaultHeadForm);
  }
  const drives = state.availableOptions?.drives?.length ? state.availableOptions.drives : bucket.drives;
  if (!drives.includes(next.drive)) next.drive = preferred(drives, family.defaultDrive);
  if (family.category === "set_screw" && !bucket.points.includes(next.point)) {
    next.point = preferred(bucket.points, family.defaultPoint);
  }
  if (family.category === "nut" && !bucket.nutForms.includes(next.nutForm)) {
    next.nutForm = preferred(bucket.nutForms, family.defaultNutForm);
  }
  if (family.category === "washer" && !bucket.washerForms.includes(next.washerForm)) {
    next.washerForm = preferred(bucket.washerForms, family.defaultWasherForm);
  }
  return next;
}

export function updateLiveSelection(state, patch) {
  const merged = variantValues(state, { ...state.selections, ...patch });
  return {
    ...state,
    selections: merged,
    resolved: null,
    artifact: null,
    preview: { status: "placeholder", message: "Selection changed." },
    request: { status: "idle", error: null, epoch: state.request.epoch + 1 },
    optionsRequest: { status: "loading", error: null, epoch: state.optionsRequest.epoch + 1 },
  };
}

export function beginLiveOptionsRequest(state) {
  const epoch = state.optionsRequest.epoch + 1;
  return {
    state: { ...state, optionsRequest: { status: "loading", error: null, epoch } },
    token: epoch,
  };
}

export function normalizeOptions(raw, selections) {
  const options = raw?.options ?? {};
  const diameter = selections?.diameterMm ?? null;
  const pitches = sortMm(options.pitches_mm ?? []);
  return {
    available: raw?.available !== false,
    heads: [],
    drives: [],
    points: [],
    nutForms: [],
    washerForms: [],
    diameters: sortMm(options.diameters_mm ?? []),
    pitches: diameter && pitches.length ? { [diameter]: pitches } : {},
    lengths: sortMm(options.lengths_mm ?? []),
    threadCoverages: [...(options.thread_coverages ?? [])],
    threadLengthOptions: Array.isArray(options.thread_length_options) ? options.thread_length_options : [],
    representations: [...(options.representations ?? [])],
    standards: Array.isArray(raw?.standards) ? raw.standards : [],
    standardAmbiguous: Boolean(raw?.standard_ambiguous),
    requireLengthForThreadOptions: Boolean(options.thread_length_options_require_length),
  };
}

export function normalizeLiveSelection(familyId, selections, options, availability, { initial = false } = {}) {
  const family = FAMILY_BY_ID[familyId];
  const bucket = availability?.[familyId];
  if (!family || !selections || !bucket) return selections;
  const next = { ...selections };
  if (family.category === "headed_fastener" && family.id !== "countersunk") {
    if (!bucket.heads.includes(next.headForm)) next.headForm = preferred(bucket.heads, family.defaultHeadForm);
  }
  const drives = options?.drives?.length ? options.drives : bucket.drives;
  if (!drives.includes(next.drive)) next.drive = preferred(drives, family.defaultDrive);
  if (family.category === "set_screw" && !bucket.points.includes(next.point)) {
    next.point = preferred(bucket.points, family.defaultPoint);
  }
  if (family.category === "nut" && !bucket.nutForms.includes(next.nutForm)) {
    next.nutForm = preferred(bucket.nutForms, family.defaultNutForm);
  }
  if (family.category === "washer" && !bucket.washerForms.includes(next.washerForm)) {
    next.washerForm = preferred(bucket.washerForms, family.defaultWasherForm);
  }

  if (options?.diameters?.length) {
    if (!options.diameters.includes(next.diameterMm)) {
      next.diameterMm = preferred(options.diameters, initial ? DEFAULT_DIAMETER : next.diameterMm);
    }
  }
  if (family.category === "headed_fastener" || family.category === "set_screw") {
    if (options?.lengths?.length) {
      const preferredLength = family.category === "set_screw" ? DEFAULT_SET_LENGTH : DEFAULT_LENGTH;
      if (!options.lengths.includes(next.lengthMm)) {
        next.lengthMm = preferred(options.lengths, initial ? preferredLength : next.lengthMm);
      }
    }
  } else {
    next.lengthMm = null;
  }

  if (family.category === "washer" || family.category === "nut" || family.category === "set_screw") {
    next.threadLength = null;
  } else if (options?.threadLengthOptions?.length) {
    const full = options.threadLengthOptions.find((item) => item.thread_coverage === "full");
    const partial = options.threadLengthOptions
      .filter((item) => item.thread_coverage === "partial" && item.threaded_length_mm != null)
      .map((item) => ({ mode: "specific", mm: String(item.threaded_length_mm) }));
    if (next.threadLength?.mode === "specific") {
      const found = partial.find((item) => item.mm === next.threadLength.mm);
      next.threadLength = found ?? (full ? { mode: "full" } : partial[0] ?? null);
    } else {
      next.threadLength = full ? { mode: "full" } : partial[0] ?? null;
    }
  } else if (!options?.requireLengthForThreadOptions) {
    next.threadLength = null;
  }

  const pitches = next.diameterMm ? options?.pitches?.[next.diameterMm] ?? [] : [];
  if (pitches.length && !pitches.includes(next.pitchMm)) {
    next.pitchMm = preferred(pitches, next.pitchMm ?? "1.0");
  } else if (!pitches.length && next.pitchMm == null && options?.diameters?.length && family.category !== "washer") {
    next.pitchMm = null;
  }

  const representations = options?.representations?.length
    ? options.representations.filter((item) => item !== "not_applicable")
    : [];
  if (family.category === "washer") {
    next.appearance = "not_applicable";
  } else if (representations.length && !representations.includes(next.appearance)) {
    next.appearance = representations[0];
  }
  return next;
}

export function applyLiveOptions(state, token, raw, selections = state.selections) {
  if (token !== state.optionsRequest.epoch) return state;
  const availability = state.familyAvailability?.[state.familyId];
  const normalized = normalizeOptions(raw, selections);
  const nextSelections = normalizeLiveSelection(state.familyId, selections, normalized, state.familyAvailability);
  return {
    ...state,
    selections: nextSelections,
    availableOptions: {
      ...normalized,
      heads: [...(availability?.heads ?? [])],
      drives: normalized.drives.length ? normalized.drives : [...(availability?.drives ?? [])],
      points: [...(availability?.points ?? [])],
      nutForms: [...(availability?.nutForms ?? [])],
      washerForms: [...(availability?.washerForms ?? [])],
    },
    optionsRequest: { status: "ready", error: null, epoch: token },
  };
}

export function applyLiveOptionsError(state, token, error) {
  if (token !== state.optionsRequest.epoch) return state;
  return {
    ...state,
    availableOptions: {
      ...state.availableOptions,
      available: false,
      diameters: [],
      pitches: {},
      lengths: [],
      threadCoverages: [],
      threadLengthOptions: [],
      representations: [],
      standards: [],
      standardAmbiguous: false,
    },
    optionsRequest: {
      status: "error",
      error: { message: error?.message ?? "Compatible options could not be loaded.", code: error?.code ?? "error" },
      epoch: token,
    },
  };
}

const FAMILY_CONTROLS = {
  "hex-bolt": ["headForm", "drive", "diameter", "length", "threadLength", "pitch", "appearance"],
  "socket-cap": ["headForm", "drive", "diameter", "length", "threadLength", "pitch", "appearance"],
  countersunk: ["drive", "diameter", "length", "threadLength", "pitch", "appearance"],
  "set-screw": ["point", "drive", "diameter", "length", "pitch", "appearance"],
  "hex-nut": ["nutForm", "diameter", "pitch", "appearance"],
  washer: ["washerForm", "diameter"],
};

export function liveOptionsPayload(familyId, selections, include = {}) {
  const family = FAMILY_BY_ID[familyId];
  if (!family || !selections) return null;
  const payload = { category: family.category };
  if (family.category === "headed_fastener") {
    payload.head = family.id === "countersunk" ? family.head : selections.headForm;
    payload.drive = selections.drive;
  } else if (family.category === "set_screw") {
    payload.point = selections.point;
    payload.drive = selections.drive;
  } else if (family.category === "nut") {
    payload.nut_geometry = selections.nutForm;
  } else {
    payload.washer_geometry = selections.washerForm;
  }
  if (include.diameter && selections.diameterMm) payload.diameter_mm = selections.diameterMm;
  if (include.pitch && selections.pitchMm) payload.pitch_mm = selections.pitchMm;
  if (include.length && selections.lengthMm) payload.length_mm = selections.lengthMm;
  if (include.thread && selections.threadLength) {
    if (selections.threadLength.mode === "full") {
      payload.thread_coverage = "full";
    } else {
      payload.thread_coverage = "partial";
      payload.threaded_length_mm = selections.threadLength.mm;
    }
  }
  return payload;
}

export function visibleControls(familyId) {
  return [...(FAMILY_CONTROLS[familyId] ?? [])];
}

export function canDownload(state) {
  return Boolean(
    state.artifact &&
      state.artifact.sha256 &&
      state.request.status === "artifact-ready" &&
      state.request.epoch === state.artifact.epoch,
  );
}

export function liveThreadLengthOptions(state) {
  if (!state.availableOptions?.threadLengthOptions?.length) return [];
  const partials = state.availableOptions.threadLengthOptions
    .filter((item) => item.thread_coverage === "partial" && item.threaded_length_mm != null)
    .map((item) => ({
      value: `specific:${item.threaded_length_mm}`,
      label: `${item.threaded_length_mm} mm`,
      numeric: Number(item.threaded_length_mm),
    }))
    .sort((left, right) => left.numeric - right.numeric);
  const full = state.availableOptions.threadLengthOptions.some(
    (item) => item.thread_coverage === "full",
  );
  const options = partials.map(({ value, label }) => ({ value, label }));
  if (full) options.push({ value: "full", label: "Full length" });
  return options;
}

export function liveThreadLengthValue(state) {
  const value = state.selections?.threadLength;
  if (!value || value.mode === "full") return "full";
  return `specific:${value.mm}`;
}

export function parseLiveThreadLength(value) {
  if (value === "full") return { mode: "full" };
  const match = /^specific:(\d+(?:\.\d{1,3})?)$/.exec(String(value));
  if (!match) return { mode: "full" };
  return { mode: "specific", mm: match[1] };
}

export function liveSelectionDescription(state) {
  const family = FAMILY_BY_ID[state.familyId];
  if (!family || !state.selections) return "Catalogue selection";
  const s = state.selections;
  const diameter = s.diameterMm ? `M${String(s.diameterMm).replace(/\.0$/, "")}` : "";
  const length = (family.category === "headed_fastener" || family.category === "set_screw") && s.lengthMm
    ? ` × ${String(s.lengthMm).replace(/\.0$/, "")} mm`
    : "";
  const form = s.headForm ? ` · ${headFormLabel(s.headForm)}` : "";
  return `${family.label}${form}${diameter ? ` ${diameter}${length}` : ""}`;
}

export function headFormLabel(value) {
  return {
    hex: "Standard hex",
    flanged_hex: "Flanged hex",
    cylindrical: "Cylindrical",
    button: "Button",
    flanged_button: "Flanged button",
  }[value] ?? value;
}

export function nutFormLabel(value) {
  return { hex: "Normal", thin_hex: "Thin", flanged: "Flanged" }[value] ?? value;
}

export { FAMILIES, FAMILY_BY_ID, HEADED };
