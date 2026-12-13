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

export function washerSeriesLabel(form, variants = []) {
  const label = { flat: "Normal series", large_flat: "Large series" }[form] ?? form;
  const standards = new Set(
    variants
      .filter((variant) => variant.washer_geometry === form)
      .flatMap((variant) => variant.standards ?? [])
      .filter((standard) => standard.system && standard.number)
      .map((standard) => `${standard.system} ${standard.number}${standard.part ? `-${standard.part}` : ""}`),
  );
  return standards.size ? `${label} — ${[...standards].join(", ")}` : label;
}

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

function initialDownload() {
  return {
    status: "idle",
    error: null,
    run: 0,
    artifactId: null,
    artifactUnavailable: false,
  };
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
    compatibleIdentities: [],
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: { status: "idle", error: null, epoch: 0, key: null },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
    artifact: null,
    preview: {
      status: "placeholder", message: "Schematic viewport.", epoch: 0,
      artifactId: null, signature: null, cache: null, bytes: 0,
      vertexCount: 0, triangleCount: 0, error: null, requestId: null,
    },
    request: { status: "idle", error: null, epoch: 0 },
    download: initialDownload(),
  };
}

export function setCatalogueLoading(state) {
  return {
    ...state,
    catalogueRequest: { status: "loading", error: null, epoch: state.catalogueRequest.epoch + 1 },
    optionsRequest: { status: "idle", error: null, epoch: state.optionsRequest.epoch + 1 },
    compatibleIdentities: [],
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: { status: "waiting", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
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
    compatibleIdentities: [],
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: { status: "idle", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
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
    compatibleIdentities: [],
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: { status: "unavailable", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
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
    compatibleIdentities: [],
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: { status: "idle", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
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
  const family = FAMILY_BY_ID[state.familyId];
  const geometryKeys = family?.category === "nut"
    ? ["nutForm"]
    : family?.category === "washer"
      ? ["washerForm"]
      : family?.category === "set_screw"
        ? ["point", "drive"]
        : ["headForm", "drive"];
  const geometryChanged = geometryKeys.some(
    (key) => Object.prototype.hasOwnProperty.call(patch, key) && patch[key] !== state.selections?.[key],
  );
  return {
    ...state,
    selections: merged,
    ...(geometryChanged
      ? { selectedIdentity: null, selectedIdentitySource: null, compatibleIdentities: [] }
      : {}),
    resolveRequest: { status: "idle", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
    artifact: null,
    preview: { status: "placeholder", message: "Selection changed." },
    request: { status: "idle", error: null, epoch: state.request.epoch + 1 },
    optionsRequest: { status: "loading", error: null, epoch: state.optionsRequest.epoch + 1 },
  };
}

export function beginLiveOptionsRequest(state) {
  const epoch = state.optionsRequest.epoch + 1;
  return {
    state: {
      ...state,
      optionsRequest: { status: "loading", error: null, epoch },
      compatibleIdentities: [],
      resolveCandidates: [],
      resolveRequest: { status: "waiting", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
      resolved: null,
      resolvedKey: null,
      artifact: null,
      request: { status: "idle", error: null, epoch: state.request.epoch + 1, signature: null, requestId: null },
    },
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
  const drives = bucket.drives;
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

export function preferredIdentitySelection(candidates, previous = null, previousSource = null) {
  const compatible = previous && candidates.find((candidate) => identityKey(candidate) === identityKey(previous));
  if (previousSource === "explicit" && compatible) {
    return { identity: compatible, source: "explicit" };
  }
  return candidates.length
    ? { identity: candidates[0], source: "auto" }
    : { identity: null, source: null };
}

export function applyLiveOptions(state, token, raw, selections = state.selections, candidatesOverride = null) {
  if (token !== state.optionsRequest.epoch) return state;
  const availability = state.familyAvailability?.[state.familyId];
  const normalized = normalizeOptions(raw, selections);
  const nextSelections = normalizeLiveSelection(state.familyId, selections, normalized, state.familyAvailability);
  const candidates = Array.isArray(candidatesOverride) ? candidatesOverride : normalized.standards;
  const choice = preferredIdentitySelection(candidates, state.selectedIdentity, state.selectedIdentitySource);
  return {
    ...state,
    selections: nextSelections,
    availableOptions: {
      ...normalized,
      heads: [...(availability?.heads ?? [])],
      drives: [...(availability?.drives ?? [])],
      points: [...(availability?.points ?? [])],
      nutForms: [...(availability?.nutForms ?? [])],
      washerForms: [...(availability?.washerForms ?? [])],
    },
    compatibleIdentities: [...candidates],
    selectedIdentity: choice.identity,
    selectedIdentitySource: choice.source,
    resolveRequest: { status: "idle", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
    artifact: null,
    request: { status: "idle", error: null, epoch: state.request.epoch + 1, signature: null, requestId: null },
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
    compatibleIdentities: [],
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: {
      status: "unavailable",
      error: { message: "Compatible options are unavailable.", code: "options_error" },
      epoch: state.resolveRequest.epoch + 1,
      key: null,
    },
    resolveCandidates: [],
    resolved: null,
    resolvedKey: null,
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

export function identityKey(identity) {
  if (!identity) return null;
  return [
    identity.system ?? "",
    identity.number ?? "",
    identity.part ?? "",
    identity.edition ?? "",
    identity.form ?? "",
    identity.dataset_id ?? "",
    identity.dataset_revision ?? "",
  ].join("|");
}

export function identityLabel(identity) {
  return identity?.designation ?? (
    identity?.system && identity?.number ? `${identity.system} ${identity.number}` : "Unknown identity"
  );
}

export function identityPreference(identity) {
  if (!identity) return null;
  const preference = {};
  for (const key of ["system", "number", "part", "edition", "form", "dataset_id"]) {
    if (identity[key] != null) preference[key] = identity[key];
  }
  return preference;
}

export function candidatePreference(candidate) {
  return identityPreference(candidate);
}

export function selectionComplete(familyId, selections) {
  const family = FAMILY_BY_ID[familyId];
  if (!family || !selections) return false;
  if (family.category === "headed_fastener") {
    return Boolean(
      (family.id === "countersunk" || selections.headForm) &&
      selections.drive && selections.diameterMm &&
      selections.lengthMm && selections.pitchMm && selections.threadLength,
    );
  }
  if (family.category === "set_screw") {
    return Boolean(selections.point && selections.drive && selections.diameterMm &&
      selections.lengthMm && selections.pitchMm);
  }
  if (family.category === "nut") {
    return Boolean(selections.nutForm && selections.diameterMm && selections.pitchMm);
  }
  return Boolean(selections.washerForm && selections.diameterMm);
}

export function liveResolvePayload(familyId, selections, identity, appearance = null) {
  if (!selectionComplete(familyId, selections)) return null;
  const family = FAMILY_BY_ID[familyId];
  const payload = liveOptionsPayload(familyId, selections, {
    diameter: true, length: true, thread: true, pitch: true,
  });
  if (!payload) return null;
  if (family.category === "washer") {
    payload.representation = "not_applicable";
  } else {
    payload.representation = appearance ?? selections.appearance ?? "simplified";
  }
  if (identity) payload.standard = identityPreference(identity);
  return payload;
}

export function liveResolveKey(familyId, selections, identity, appearance = null) {
  const payload = liveResolvePayload(familyId, selections, identity, appearance);
  return payload ? JSON.stringify(payload) : null;
}

export function beginResolveRequest(state, identity, key) {
  const epoch = state.resolveRequest.epoch + 1;
  return {
    state: {
      ...state,
      selectedIdentity: identity ?? state.selectedIdentity,
      resolveRequest: { status: "loading", error: null, epoch, key },
      resolved: null,
      resolvedKey: null,
      artifact: null,
      preview: { status: "placeholder", message: "Resolve pending." },
      request: { status: "idle", error: null, epoch: state.request.epoch + 1 },
    },
    token: epoch,
  };
}

export function applyResolveSuccess(state, token, key, raw) {
  if (token !== state.resolveRequest.epoch || key !== state.resolveRequest.key) return state;
  const identity = raw?.standard ?? state.selectedIdentity;
  return {
    ...state,
    selectedIdentity: identity,
    selectedIdentitySource: state.selectedIdentitySource ?? "auto",
    compatibleIdentities: state.compatibleIdentities.length ? state.compatibleIdentities : [identity],
    resolveCandidates: state.resolveCandidates,
    resolveRequest: { status: "ready", error: null, epoch: token, key },
    resolved: raw,
    resolvedKey: key,
    preview: { status: "placeholder", message: "Resolved metadata only; no model generated." },
  };
}

export function applyResolveAmbiguous(state, token, key, error) {
  if (token !== state.resolveRequest.epoch || key !== state.resolveRequest.key) return state;
  const candidates = Array.isArray(error?.details?.candidates) ? error.details.candidates : [];
  return {
    ...state,
    compatibleIdentities: candidates.length ? candidates : state.compatibleIdentities,
    resolveCandidates: candidates,
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: {
      status: "ambiguous",
      error: { message: error?.message ?? "Select a compatible standard or dataset.", code: error?.code ?? "ambiguous_standard" },
      epoch: token,
      key,
    },
    resolved: null,
    resolvedKey: null,
    preview: { status: "placeholder", message: "Identity selection required." },
  };
}

export function markResolveNoIdentity(state) {
  return {
    ...state,
    selectedIdentity: null,
    selectedIdentitySource: null,
    resolveRequest: { status: "no_identity", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolved: null,
    resolvedKey: null,
  };
}

export function applyResolveNoIdentity(state, token, key) {
  if (token !== state.resolveRequest.epoch || key !== state.resolveRequest.key) return state;
  return {
    ...state,
    selectedIdentity: null,
    resolveRequest: { status: "no_identity", error: null, epoch: token, key },
    resolved: null,
    resolvedKey: null,
  };
}

export function applyResolveError(state, token, key, error) {
  if (token !== state.resolveRequest.epoch || key !== state.resolveRequest.key) return state;
  return {
    ...state,
    resolveRequest: {
      status: "error",
      error: { message: error?.message ?? "Resolution failed.", code: error?.code ?? "resolve_error" },
      epoch: token,
      key,
    },
    resolved: null,
    resolvedKey: null,
  };
}

export function selectLiveIdentity(state, identity) {
  return {
    ...state,
    selectedIdentity: identity,
    selectedIdentitySource: "explicit",
    resolveRequest: { status: "idle", error: null, epoch: state.resolveRequest.epoch + 1, key: null },
    resolved: null,
    resolvedKey: null,
    artifact: null,
    preview: { status: "placeholder", message: "Identity selected; resolving." },
    request: { status: "idle", error: null, epoch: state.request.epoch + 1 },
  };
}

export function liveOptionsPayload(familyId, selections, include = {}, standard = null) {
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
  if (standard) payload.standard = identityPreference(standard);
  return payload;
}

export function visibleControls(familyId, availableOptions = null) {
  const controls = [...(FAMILY_CONTROLS[familyId] ?? [])];
  if (!controls.includes("drive") || availableOptions == null) return controls;
  const drives = availableOptions.drives ?? [];
  return drives.length > 1 ? controls : controls.filter((control) => control !== "drive");
}

export function generationPayload(state) {
  if (!state?.familyId || !state.selections || !state.selectedIdentity) return null;
  if (!selectionComplete(state.familyId, state.selections)) return null;
  return liveResolvePayload(
    state.familyId, state.selections, state.selectedIdentity, state.selections.appearance,
  );
}

export function generationSignature(state) {
  const payload = generationPayload(state);
  return payload ? JSON.stringify(payload) : null;
}

export function canGenerate(state) {
  if (!state || state.catalogueRequest?.status !== "ready" || state.catalogueEmpty) return false;
  if (state.optionsRequest?.status !== "ready" || !state.availableOptions?.available) return false;
  if (state.resolveRequest?.status !== "ready" || !state.resolved) return false;
  if (!state.selectedIdentity || !state.familyId || !state.selections) return false;
  const signature = generationSignature(state);
  if (!signature || state.resolvedKey !== signature) return false;
  if (state.request?.status === "generating") return false;
  if (state.artifact?.signature === signature &&
      state.artifact?.sha256 &&
      state.request?.status === "ready" &&
      !state.download?.artifactUnavailable) return false;
  return true;
}

export function beginGenerationRequest(state, signature) {
  const epoch = (state.request?.epoch ?? 0) + 1;
  return {
    ...state,
    artifact: null,
    preview: { status: "idle", message: "Generation in progress.", epoch: state.preview?.epoch ?? 0, artifactId: null, signature: null, cache: null, bytes: 0, vertexCount: 0, triangleCount: 0, error: null, requestId: null },
    request: { status: "generating", error: null, epoch, signature, requestId: null },
    download: initialDownload(),
  };
}

export function applyGenerationSuccess(state, token, signature, body) {
  if (state.request?.status !== "generating") return state;
  if (token !== state.request?.epoch || signature !== state.request?.signature) return state;
  const artifact = body?.artifact ?? {};
  return {
    ...state,
    artifact: {
      id: artifact.id,
      bytes: artifact.bytes,
      sha256: artifact.sha256,
      filename: artifact.filename,
      metadataUrl: artifact.metadata_url,
      downloadUrl: artifact.download_url,
      previewUrl: artifact.preview_url,
      datasetId: body.standard?.dataset_id,
      datasetRevision: body.standard?.dataset_revision,
      requestedRepresentation: body.requested_representation,
      representation: body.actual_representation,
      cacheHit: Boolean(body.cache?.hit),
      requestId: body.request_id ?? null,
      synthetic: Boolean(body.synthetic),
      mode: body.mode ?? null,
      signature,
      epoch: token,
    },
    request: {
      status: "ready",
      error: null,
      epoch: token,
      signature,
      requestId: body.request_id ?? null,
    },
    preview: {
      status: "pending", message: "Retrieving CAD-derived preview.",
      epoch: state.preview?.epoch ?? 0, artifactId: artifact.id,
      signature, cache: null, bytes: 0, vertexCount: 0, triangleCount: 0,
      error: null, requestId: null,
    },
  };
}

export function applyGenerationError(state, token, signature, error) {
  if (state.request?.status !== "generating") return state;
  if (token !== state.request?.epoch || signature !== state.request?.signature) return state;
  return {
    ...state,
    artifact: null,
    preview: { status: "idle", message: "Generation failed.", epoch: state.preview?.epoch ?? 0, artifactId: null, signature: null, cache: null, bytes: 0, vertexCount: 0, triangleCount: 0, error: null, requestId: null },
    request: {
      status: "error",
      error: {
        message: error?.message ?? "Generation failed.",
        code: error?.code ?? "generation_error",
        status: error?.status ?? 0,
        requestId: error?.requestId ?? null,
      },
      epoch: token,
      signature,
      requestId: error?.requestId ?? null,
    },
    preview: { status: "placeholder", message: "Generation failed; schematic preview remains." },
  };
}

function selectionUm(value) {
  if (value == null || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? Math.round(number * 1000) : null;
}

export function generationResponseMatches(body, payload, resolved) {
  if (!body || !payload || !resolved) return false;
  if (body.requested_representation !== payload.representation) return false;
  if (body.standard?.dataset_id !== resolved.standard?.dataset_id) return false;
  if (body.standard?.dataset_revision !== resolved.standard?.dataset_revision) return false;
  const selection = body.selection ?? {};
  if (selection.category !== payload.category) return false;
  if ((selection.diameter_um ?? null) !== selectionUm(payload.diameter_mm)) return false;
  if ((selection.pitch_um ?? null) !== selectionUm(payload.pitch_mm)) return false;
  if ((selection.length_um ?? null) !== selectionUm(payload.length_mm)) return false;
  const expectedStandard = payload.standard ?? null;
  if (expectedStandard) {
    if (selection.standard_preference?.dataset_id !== expectedStandard.dataset_id) return false;
  }
  if (payload.category === "headed_fastener") {
    if (selection.head !== payload.head || selection.drive !== payload.drive) return false;
    if (selection.thread_coverage !== payload.thread_coverage) return false;
    if ((selection.threaded_length_um ?? null) !== selectionUm(payload.threaded_length_mm)) return false;
  } else if (payload.category === "set_screw") {
    if (selection.point !== payload.point || selection.drive !== payload.drive) return false;
  } else if (payload.category === "nut") {
    if (selection.geometry !== payload.nut_geometry) return false;
  } else if (payload.category === "washer") {
    if (selection.geometry !== payload.washer_geometry) return false;
  }
  return Boolean(body.artifact?.id && body.artifact?.sha256 && body.artifact?.bytes > 0);
}

export function beginPreviewRequest(state, artifact, signature) {
  const epoch = (state.preview?.epoch ?? 0) + 1;
  return {
    ...state,
    preview: {
      status: "loading",
      message: "Retrieving CAD-derived preview.",
      epoch,
      artifactId: artifact?.id ?? null,
      signature,
      cache: null,
      bytes: 0,
      vertexCount: 0,
      triangleCount: 0,
      error: null,
      requestId: null,
    },
  };
}

export function applyPreviewReady(state, token, artifact, signature, meta) {
  if (token !== state.preview?.epoch) return state;
  if (!state.artifact || state.artifact.id !== artifact.id || state.artifact.sha256 !== artifact.sha256) return state;
  if (state.artifact.signature !== signature) return state;
  return {
    ...state,
    preview: {
      status: "ready",
      message: "CAD-derived preview ready.",
      epoch: token,
      artifactId: artifact.id,
      signature,
      cache: meta?.cacheStatus ?? "UNKNOWN",
      bytes: meta?.bytes ?? 0,
      vertexCount: meta?.vertexCount ?? 0,
      triangleCount: meta?.triangleCount ?? 0,
      error: null,
      requestId: meta?.requestId ?? null,
    },
  };
}

export function applyPreviewError(state, token, artifact, signature, error) {
  if (token !== state.preview?.epoch) return state;
  if (!state.artifact || state.artifact.id !== artifact.id || state.artifact.sha256 !== artifact.sha256) return state;
  if (state.artifact.signature !== signature) return state;
  return {
    ...state,
    preview: {
      status: "error",
      message: "The CAD-derived preview could not be displayed.",
      epoch: token,
      artifactId: artifact.id,
      signature,
      cache: null,
      bytes: 0,
      vertexCount: 0,
      triangleCount: 0,
      error: {
        message: error?.message ?? "Preview retrieval failed.",
        code: error?.code ?? "preview_error",
        status: error?.status ?? 0,
        requestId: error?.requestId ?? null,
      },
      requestId: error?.requestId ?? null,
    },
  };
}

export function canRetryPreview(state) {
  return Boolean(
    state.artifact && state.artifact.previewUrl &&
    state.request?.status === "ready" &&
    state.artifact.signature === generationSignature(state) &&
    ["error", "unsupported"].includes(state.preview?.status),
  );
}

export function canDownload(state) {
  if (!state?.artifact || !state.artifact.sha256 || !state.artifact.downloadUrl) return false;
  if (state.request?.status !== "ready") return false;
  if (state.artifact.signature !== generationSignature(state)) return false;
  if (state.download?.artifactUnavailable) return false;
  if (state.download?.status === "downloading") return false;
  return Boolean(state.artifact.id && state.artifact.bytes > 0);
}

export function beginDownloadRequest(state, artifact) {
  if (!state || !artifact) return state;
  const run = (state.download?.run ?? 0) + 1;
  return {
    ...state,
    download: {
      status: "downloading",
      error: null,
      run,
      artifactId: artifact.id,
      artifactUnavailable: false,
    },
  };
}

export function applyDownloadStarted(state, run, artifact) {
  if (state.download?.run !== run || state.artifact?.id !== artifact?.id) return state;
  return {
    ...state,
    download: {
      ...state.download,
      status: "started",
      error: null,
      artifactUnavailable: false,
    },
  };
}

const UNAVAILABLE_DOWNLOAD_CODES = new Set([
  "artifact_not_found",
  "artifact_expired",
  "artifact_unavailable",
  "artifact_integrity_failure",
]);

export function applyDownloadError(state, run, artifact, error) {
  if (state.download?.run !== run || state.artifact?.id !== artifact?.id) return state;
  const code = error?.code ?? "download_error";
  return {
    ...state,
    download: {
      ...state.download,
      status: "error",
      error: {
        message: error?.message ?? "The STEP download failed.",
        code,
        status: error?.status ?? 0,
        requestId: error?.requestId ?? null,
      },
      artifactUnavailable: UNAVAILABLE_DOWNLOAD_CODES.has(code),
    },
  };
}

export function resetDownload(state, status = "idle") {
  return {
    ...state,
    download: {
      ...initialDownload(),
      run: (state.download?.run ?? 0) + 1,
      status,
    },
  };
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
