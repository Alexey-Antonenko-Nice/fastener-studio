/** Declarative authoritative summary and identity-discriminator presentation.
 *
 * Property positions are defined by a family-specific schema and are used for
 * pending, ambiguous, failed and resolved states alike. All resolved values come
 * from /api/v1/resolve; no dimensional table or nominal formula is used.
 */

import { FAMILY_BY_ID } from "./presentation.js";

export const DASH = "—";
export const PENDING = "Pending resolution";
export const NOT_ESTABLISHED = "Not established";

const DIMENSION_LABELS = {
  width_across_flats: "Wrench size (s)",
  drive_recess_across_flats: "Allen key (SW)",
  drive_recess_depth: "Drive recess depth",
  drive_recess_diameter: "Recess diameter",
  drive_recess_width: "Drive recess width",
  drive_slot_length: "Slot length",
  drive_slot_width: "Slot width",
  drive_arm_width: "Arm width",
  drive_bottom_diameter: "Recess bottom diameter",
  drive_taper_angle_deg: "Recess taper angle",
  drive_lobe_major_diameter: "Lobe major diameter",
  drive_lobe_minor_diameter: "Lobe minor diameter",
  drive_secondary_depth: "Secondary recess depth",
  drive_secondary_span: "Secondary recess span",
  drive_secondary_width: "Secondary recess width",
  head_diameter: "Head diameter",
  head_height: "Head height",
  socket_entrance_chamfer_depth: "Socket entrance depth",
  socket_entrance_chamfer_diameter: "Socket entrance diameter",
  flange_diameter: "Flange diameter",
  flange_thickness: "Flange thickness",
  flange_upper_angle_deg: "Flange upper angle",
  countersink_angle_deg: "Countersunk angle",
  point_diameter: "Point diameter",
  point_length: "Point length",
  point_base_diameter: "Point base diameter",
  point_angle_deg: "Point angle",
  cup_depth: "Cup depth",
  cup_opening_diameter: "Cup opening diameter",
  cup_angle_deg: "Cup angle",
  nut_height: "Nut height",
  hole_diameter: "Hole diameter",
  external_diameter: "Outside diameter",
  thickness: "Thickness",
};

const LENGTH_REFERENCE_LABELS = {
  from_bearing_face: "From bearing face",
  including_head: "Includes head",
  overall_length: "Overall length",
};
const REPRESENTATION_LABELS = { simplified: "Simplified", visual: "Visual", not_applicable: "Not applicable" };
const DRIVE_LABELS = {
  external_hex: "External hex",
  internal_hex: "Internal hex socket",
  slotted: "Slotted",
  phillips: "Phillips-style cross",
  pozidriv: "Pozidriv-style cross",
  hexalobular: "Hexalobular",
};
const POINT_LABELS = { cup: "Cup point", flat: "Flat point", cone: "Cone point", dog: "Dog point" };
const HEAD_LABELS = {
  hex: "Standard hex", flanged_hex: "Flanged hex", cylindrical: "Cylindrical",
  button: "Button", flanged_button: "Flanged button", countersunk: "Countersunk",
};
const NUT_LABELS = { hex: "Normal", thin_hex: "Thin", flanged: "Flanged" };
const WASHER_LABELS = { flat: "Plain", large_flat: "Large plain" };

function mm(value) {
  const text = String(value ?? "").trim();
  if (!text) return null;
  return text.replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "");
}

function selectionMm(valueUm) {
  if (!Number.isFinite(valueUm)) return null;
  return mm((valueUm / 1000).toFixed(3));
}

export function dimensionText(dimension) {
  if (!dimension) return null;
  if (dimension.kind === "angle") {
    return dimension.value_deg != null ? `${mm(dimension.value_deg)}°` : null;
  }
  return dimension.value_mm != null ? `${mm(dimension.value_mm)} mm` : null;
}

function dim(raw, key) {
  return dimensionText(raw?.dimensions?.[key]);
}

function classification(ctx) {
  return ctx.resolved?.classification ?? {};
}

function formValue(family, ctx) {
  const c = classification(ctx);
  const s = ctx.selections ?? {};
  if (family.category === "headed_fastener") {
    const value = c.head ?? (family.id === "countersunk" ? family.head : s.headForm);
    return HEAD_LABELS[value] ?? value ?? DASH;
  }
  if (family.category === "set_screw") {
    const value = c.point ?? s.point;
    return POINT_LABELS[value] ?? value ?? DASH;
  }
  if (family.category === "nut") {
    const value = c.nut_geometry ?? s.nutForm;
    return NUT_LABELS[value] ?? value ?? DASH;
  }
  const value = c.washer_geometry ?? s.washerForm;
  return WASHER_LABELS[value] ?? value ?? DASH;
}

function driveValue(ctx) {
  const c = classification(ctx);
  const value = c.drive ?? ctx.selections?.drive;
  return DRIVE_LABELS[value] ?? value ?? DASH;
}

function selectedDiameter(ctx) {
  const rawValue = ctx.resolved?.nominal?.diameter_mm;
  if (rawValue != null) return `M${mm(rawValue)}`;
  if (ctx.selections?.diameterMm != null) return `M${mm(ctx.selections.diameterMm)}`;
  const um = ctx.resolved?.selection?.diameter_um;
  if (um != null) return `M${selectionMm(um)}`;
  return null;
}

function selectedLength(ctx) {
  const rawValue = ctx.resolved?.nominal?.length_mm;
  if (rawValue != null) return `${mm(rawValue)} mm`;
  if (ctx.selections?.lengthMm != null) return `${mm(ctx.selections.lengthMm)} mm`;
  return null;
}

function selectedPitch(ctx) {
  const rawValue = ctx.resolved?.nominal?.pitch_mm;
  if (rawValue != null) return `${mm(rawValue)} mm`;
  if (ctx.selections?.pitchMm != null) return `${mm(ctx.selections.pitchMm)} mm`;
  return null;
}

function threadLengthValue(ctx, family) {
  if (family.category === "set_screw") return "Full length (fixed)";
  const thread = ctx.resolved?.thread;
  if (thread) {
    if (thread.threaded_length_status === "exact_nominal" && thread.nominal_threaded_length_mm != null) {
      return `${mm(thread.nominal_threaded_length_mm)} mm (exact nominal)`;
    }
    if (thread.threaded_length_status === "full_length") return "Full length";
    if (thread.threaded_length_status === "not_established") {
      return `Not established (${thread.coverage ?? "full"} coverage)`;
    }
    if (thread.threaded_length_status === "not_applicable") return DASH;
  }
  const selected = ctx.selections?.threadLength;
  if (selected?.mode === "specific") return `${mm(selected.mm)} mm (selected exact)`;
  if (selected?.mode === "full") return "Full length";
  return PENDING;
}

function appearanceValue(ctx, family) {
  if (family.category === "washer") return null;
  const value = ctx.resolved?.requested_representation ?? ctx.selections?.appearance;
  return REPRESENTATION_LABELS[value] ?? value ?? DASH;
}

function selectionSchema(family) {
  const props = [{ id: "family", label: "Family", kind: "family" }];
  if (family.category === "headed_fastener") {
    props.push({ id: "geometry", label: "Head form", kind: "form" });
    props.push({ id: "drive", label: "Drive", kind: "drive" });
  } else if (family.category === "set_screw") {
    props.push({ id: "geometry", label: "Point", kind: "form" });
    props.push({ id: "drive", label: "Drive", kind: "drive" });
  } else if (family.category === "nut") {
    props.push({ id: "geometry", label: "Nut form", kind: "form" });
  } else {
    props.push({ id: "geometry", label: "Washer form", kind: "form" });
  }
  props.push({ id: "diameter", label: "Nominal diameter", kind: "diameter" });
  if (family.category === "headed_fastener" || family.category === "set_screw") {
    props.push({ id: "length", label: "Nominal length", kind: "length" });
  }
  if (family.category === "headed_fastener" || family.category === "set_screw") {
    props.push({ id: "thread_length", label: "Thread length", kind: "thread_length" });
  }
  if (family.category !== "washer") {
    props.push({ id: "pitch", label: "Thread pitch", kind: "pitch" });
    props.push({ id: "appearance", label: "Thread appearance", kind: "appearance" });
  }
  return props;
}

const FLANGE_LABEL_HELP = "Flange properties apply to flanged forms; an em dash marks a non-applicable property.";

function mechanicalSchema(family) {
  if (family.category === "headed_fastener") {
    if (family.id === "hex-bolt") {
      return [
        { id: "wrench", label: "Wrench size (s)", kind: "dim", dimension: "width_across_flats" },
        { id: "head_height", label: "Head height", kind: "dim", dimension: "head_height" },
        { id: "flange_diameter", label: "Flange diameter", kind: "dim", dimension: "flange_diameter", applies: (ctx) => ctx.selections?.headForm === "flanged_hex", help: FLANGE_LABEL_HELP },
        { id: "flange_thickness", label: "Flange thickness", kind: "dim", dimension: "flange_thickness", applies: (ctx) => ctx.selections?.headForm === "flanged_hex", help: FLANGE_LABEL_HELP },
        { id: "flange_angle", label: "Flange upper angle", kind: "dim", dimension: "flange_upper_angle_deg", applies: (ctx) => ctx.selections?.headForm === "flanged_hex", help: FLANGE_LABEL_HELP },
        { id: "overall_length", label: "Overall length", kind: "overall" },
        { id: "length_reference", label: "Length reference", kind: "length_reference" },
      ];
    }
    if (family.id === "socket-cap") {
      return [
        { id: "head_diameter", label: "Head diameter", kind: "dim", dimension: "head_diameter", help: "For flanged button heads this is the crown diameter above the integral collar." },
        { id: "head_height", label: "Head height", kind: "dim", dimension: "head_height", help: "For flanged button heads overall head height includes the integral collar." },
        { id: "allen", label: "Allen key (SW)", kind: "dim", dimension: "drive_recess_across_flats" },
        { id: "socket_depth", label: "Socket depth", kind: "dim", dimension: "drive_recess_depth" },
        { id: "flange_diameter", label: "Flange diameter", kind: "dim", dimension: "flange_diameter", applies: (ctx) => ctx.selections?.headForm === "flanged_button", help: "Collar outside diameter for flanged button heads." },
        { id: "flange_thickness", label: "Flange thickness", kind: "dim", dimension: "flange_thickness", applies: (ctx) => ctx.selections?.headForm === "flanged_button", help: "Collar thickness for flanged button heads." },
        { id: "overall_length", label: "Overall length", kind: "overall" },
        { id: "length_reference", label: "Length reference", kind: "length_reference" },
      ];
    }
    return [
      { id: "head_diameter", label: "Head diameter", kind: "dim", dimension: "head_diameter" },
      { id: "head_height", label: "Head height", kind: "dim", dimension: "head_height" },
      { id: "countersink", label: "Countersunk angle", kind: "dim", dimension: "countersink_angle_deg" },
      { id: "allen", label: "Allen key (SW)", kind: "dim", dimension: "drive_recess_across_flats", applies: (ctx) => ctx.selections?.drive === "internal_hex", help: "Only applicable to internal-hex drives." },
      { id: "recess_depth", label: "Drive recess depth", kind: "dim", dimension: "drive_recess_depth" },
      { id: "overall_length", label: "Overall length", kind: "overall" },
      { id: "length_reference", label: "Length reference", kind: "length_reference" },
      { id: "drive_details", label: "Drive details", kind: "drive_details" },
    ];
  }
  if (family.category === "set_screw") {
    return [
      { id: "allen", label: "Allen key (SW)", kind: "dim", dimension: "drive_recess_across_flats", applies: (ctx) => ctx.selections?.drive === "internal_hex", help: "Not applicable to slotted drives." },
      { id: "recess_depth", label: "Drive recess depth", kind: "dim", dimension: "drive_recess_depth" },
      { id: "drive_details", label: "Drive details", kind: "drive_details" },
      { id: "point_details", label: "Point details", kind: "point_details" },
    ];
  }
  if (family.category === "nut") {
    return [
      { id: "wrench", label: "Wrench size (s)", kind: "dim", dimension: "width_across_flats" },
      { id: "nut_height", label: "Nut height", kind: "dim", dimension: "nut_height" },
      { id: "flange_diameter", label: "Flange diameter", kind: "dim", dimension: "flange_diameter", applies: (ctx) => ctx.selections?.nutForm === "flanged", help: FLANGE_LABEL_HELP },
      { id: "flange_thickness", label: "Flange thickness", kind: "dim", dimension: "flange_thickness", applies: (ctx) => ctx.selections?.nutForm === "flanged", help: FLANGE_LABEL_HELP },
      { id: "flange_angle", label: "Flange upper angle", kind: "dim", dimension: "flange_upper_angle_deg", applies: (ctx) => ctx.selections?.nutForm === "flanged", help: FLANGE_LABEL_HELP },
    ];
  }
  return [
    { id: "hole", label: "Hole diameter", kind: "dim", dimension: "hole_diameter" },
    { id: "outside", label: "Outside diameter", kind: "dim", dimension: "external_diameter" },
    { id: "thickness", label: "Thickness", kind: "dim", dimension: "thickness" },
  ];
}

function standardSchema() {
  return [
    { id: "compatible_count", label: "Compatible identities" },
    { id: "standard", label: "Standard" },
    { id: "part_form", label: "Part / form" },
    { id: "dataset", label: "Dataset" },
    { id: "dataset_status", label: "Dataset status" },
    { id: "production", label: "Production eligible" },
  ];
}

export function summarySchema(familyId) {
  const family = FAMILY_BY_ID[familyId];
  if (!family) return [];
  return [
    { title: family.category === "washer" ? "Selection" : "Selection and thread", properties: selectionSchema(family) },
    { title: "Mechanical dimensions", properties: mechanicalSchema(family) },
    { title: "Standard and dataset", properties: standardSchema() },
  ];
}

function pendingOr(value, ctx) {
  if (value != null) return value;
  return ctx.resolved ? NOT_ESTABLISHED : PENDING;
}

function driveDetails(raw, drive) {
  if (!raw) return PENDING;
  const d = raw.dimensions ?? {};
  let keys = [];
  if (drive === "slotted") keys = ["drive_slot_length", "drive_slot_width", "drive_recess_width"];
  else if (drive === "phillips") keys = ["drive_recess_diameter", "drive_arm_width", "drive_bottom_diameter", "drive_taper_angle_deg"];
  else if (drive === "pozidriv") keys = ["drive_recess_diameter", "drive_arm_width", "drive_bottom_diameter", "drive_taper_angle_deg", "drive_secondary_depth", "drive_secondary_span", "drive_secondary_width"];
  else if (drive === "internal_hex") keys = ["socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth"];
  else if (drive === "hexalobular") keys = ["drive_lobe_major_diameter", "drive_lobe_minor_diameter", "drive_recess_across_flats"];
  const parts = keys.map((key) => {
    const value = dimensionText(d[key]);
    return value == null ? null : `${DIMENSION_LABELS[key] ?? key}: ${value}`;
  }).filter(Boolean);
  return parts.length ? parts.join(" · ") : DASH;
}

function pointDetails(raw, point) {
  if (!raw) return PENDING;
  const d = raw.dimensions ?? {};
  let keys = ["point_diameter"];
  if (point === "cup") keys = ["point_diameter", "point_length", "point_angle_deg", "cup_depth", "cup_opening_diameter", "cup_angle_deg"];
  else if (point === "dog") keys = ["point_diameter", "point_length"];
  else if (point === "cone") keys = ["point_diameter", "point_angle_deg", "point_base_diameter"];
  else if (point === "flat") keys = ["point_diameter"];
  const parts = keys.map((key) => {
    const value = dimensionText(d[key]);
    return value == null ? null : `${DIMENSION_LABELS[key] ?? key}: ${value}`;
  }).filter(Boolean);
  return parts.length ? parts.join(" · ") : DASH;
}

function propertyValue(prop, ctx, family) {
  if (prop.applies && !prop.applies(ctx)) return DASH;
  if (prop.kind === "family") return family.label;
  if (prop.kind === "form") return formValue(family, ctx);
  if (prop.kind === "drive") return driveValue(ctx);
  if (prop.kind === "diameter") return pendingOr(selectedDiameter(ctx), ctx);
  if (prop.kind === "length") return pendingOr(selectedLength(ctx), ctx);
  if (prop.kind === "pitch") return pendingOr(selectedPitch(ctx), ctx);
  if (prop.kind === "thread_length") return threadLengthValue(ctx, family);
  if (prop.kind === "appearance") return appearanceValue(ctx, family) ?? DASH;
  if (prop.kind === "dim") {
    if (!ctx.resolved) return PENDING;
    return dim(ctx.resolved, prop.dimension) ?? NOT_ESTABLISHED;
  }
  if (prop.kind === "overall") {
    if (!ctx.resolved) return PENDING;
    return ctx.resolved.nominal?.overall_length_mm != null
      ? `${mm(ctx.resolved.nominal.overall_length_mm)} mm`
      : NOT_ESTABLISHED;
  }
  if (prop.kind === "length_reference") {
    if (!ctx.resolved) return PENDING;
    const value = ctx.resolved.nominal?.length_reference;
    return value ? LENGTH_REFERENCE_LABELS[value] ?? value : NOT_ESTABLISHED;
  }
  if (prop.kind === "drive_details") return driveDetails(ctx.resolved, ctx.resolved?.classification?.drive ?? ctx.selections?.drive);
  if (prop.kind === "point_details") {
    if (!ctx.resolved) return PENDING;
    return pointDetails(ctx.resolved, ctx.resolved?.classification?.point ?? ctx.selections?.point);
  }
  return DASH;
}

function identityOf(ctx) {
  return ctx.resolved?.standard ?? ctx.selectedIdentity ?? null;
}

function standardDetails(ctx, family) {
  const identity = identityOf(ctx);
  const candidates = ctx.compatibleIdentities ?? [];
  const count = candidates.length || (identity ? 1 : 0);
  const status = ctx.resolveStatus ?? "idle";
  const pending = !ctx.resolved;
  const designation = identity?.designation ?? null;
  const pendingHelp = "Awaiting authoritative resolution.";
  let standardValue = DASH;
  let standardState = pending ? "pending" : "not_applicable";
  let standardHelp = "Standard and dataset provenance, including synthetic status and production eligibility.";
  if (designation) {
    standardValue = designation;
    standardState = "resolved";
    standardHelp = [
      `System: ${identity.system ?? DASH}`,
      `Number: ${identity.number ?? DASH}`,
      `Part: ${identity.part ?? DASH}`,
      `Edition: ${identity.edition ?? DASH}`,
      `Form: ${identity.form ?? DASH}`,
      `Dataset: ${identity.dataset_id ?? DASH}`,
      `Revision: ${identity.dataset_revision ?? DASH}`,
    ].join(" · ");
  } else if (status === "ambiguous") {
    standardValue = "Selection required";
    standardState = "selection_required";
    standardHelp = "Multiple compatible identities. Select one explicitly in Parameters.";
  } else if (status === "no_identity") {
    standardValue = "No compatible identity";
    standardState = "no_identity";
    standardHelp = "No catalogue identity matches the current selection.";
  } else if (status === "unavailable") {
    standardValue = "Unavailable";
    standardState = "unavailable";
    standardHelp = "Identity resolution is unavailable for the current selection.";
  }
  if (standardState === "pending") standardHelp = `${standardHelp} ${pendingHelp}`;

  const identityPartForm = identity
    ? [identity.part, identity.form].filter(Boolean).join(" · ") || DASH
    : null;
  const identityDataset = identity
    ? [identity.dataset_id, identity.dataset_revision].filter(Boolean).join(" · ")
    : null;
  const datasetStatus = ctx.resolved
    ? ctx.resolved.synthetic ? "Synthetic development dataset" : "Resolved dataset"
    : null;
  const production = ctx.resolved
    ? ctx.resolved.production_supported ? "Yes" : "No"
    : null;
  const row = (id, label, value, state, help = null) => ({ id, label, value, state, help });
  return [
    row(
      "compatible_count", "Compatible identities",
      count || (status === "ambiguous" ? candidates.length : DASH),
      count ? "resolved" : status === "ambiguous" ? "selection_required" : "pending",
      "Number of catalogue identities compatible with the current selection.",
    ),
    row("standard", "Standard", standardValue, standardState, standardHelp),
    row(
      "part_form", "Part / form",
      identityPartForm ?? DASH,
      identityPartForm ? "resolved" : pending ? "pending" : "not_applicable",
      identityPartForm ? null : pending ? pendingHelp : "Part or form is not defined for this identity.",
    ),
    row(
      "dataset", "Dataset",
      identityDataset ?? DASH,
      identityDataset ? "resolved" : pending ? "pending" : "not_applicable",
      identityDataset ? null : pending ? pendingHelp : "Dataset provenance is unavailable.",
    ),
    row(
      "dataset_status", "Dataset status",
      datasetStatus ?? DASH,
      datasetStatus ? "resolved" : "pending",
      datasetStatus ? null : pendingHelp,
    ),
    row(
      "production", "Production eligible",
      production ?? DASH,
      production ? "resolved" : "pending",
      production ? null : pendingHelp,
    ),
  ];
}

export function buildSummaryGroups(context) {
  const family = FAMILY_BY_ID[context.familyId];
  if (!family) return [];
  const ctx = { ...context, resolved: context.resolved ?? null };
  const schema = summarySchema(context.familyId);
  const groups = [];
  for (const section of schema.slice(0, 2)) {
    const rows = section.properties.map((prop) => {
      const applies = !prop.applies || prop.applies(ctx);
      const internalValue = propertyValue(prop, ctx, family);
      const state = !applies
        ? "not_applicable"
        : internalValue === PENDING
          ? "pending"
          : internalValue === NOT_ESTABLISHED
            ? "not_established"
            : "resolved";
      const help = [
        prop.help,
        state === "pending" ? "Awaiting authoritative resolution." : null,
        state === "not_established" ? "Applicable property is absent from the resolved dataset." : null,
      ].filter(Boolean).join(" ") || null;
      return {
        id: prop.id,
        label: prop.label,
        value: state === "pending" ? DASH : internalValue,
        state,
        help,
      };
    });
    groups.push({ title: section.title, rows });
  }
  groups.push({ title: "Standard and dataset", rows: standardDetails(ctx, family) });
  return groups;
}

export function selectionsFromResolved(raw, familyId) {
  if (!raw) return null;
  const category = raw.category;
  const c = raw.classification ?? {};
  const selection = raw.selection ?? {};
  const diameter = raw.nominal?.diameter_mm ?? (selection.diameter_um != null ? selectionMm(selection.diameter_um) : null);
  const thread = raw.thread ?? {};
  let threadLength = null;
  if (thread.threaded_length_status === "exact_nominal" && thread.nominal_threaded_length_mm != null) {
    threadLength = { mode: "specific", mm: String(thread.nominal_threaded_length_mm) };
  } else if (thread.coverage === "full") {
    threadLength = { mode: "full" };
  }
  return {
    familyId,
    headForm: category === "headed_fastener" ? c.head : null,
    drive: c.drive ?? null,
    point: category === "set_screw" ? c.point : null,
    nutForm: category === "nut" ? c.nut_geometry : null,
    washerForm: category === "washer" ? c.washer_geometry : null,
    diameterMm: diameter,
    lengthMm: raw.nominal?.length_mm ?? null,
    pitchMm: raw.nominal?.pitch_mm ?? null,
    threadLength,
    appearance: raw.requested_representation ?? "simplified",
  };
}

export function resolvedSummaryGroups(raw, familyId) {
  return buildSummaryGroups({
    familyId,
    resolved: raw,
    selections: selectionsFromResolved(raw, familyId),
    resolveStatus: "ready",
    compatibleIdentities: raw?.standard ? [raw.standard] : [],
  });
}

export function candidateDiscriminators(candidate, familyId = null, headForm = null) {
  const dimensions = candidate?.dimensions ?? {};
  const keys = [
    "width_across_flats", "drive_recess_across_flats", "head_height", "head_diameter",
    "flange_diameter", "nut_height", "external_diameter", "hole_diameter", "thickness",
  ];
  return keys
    .filter((key) => dimensions[key] != null)
    .map((key) => {
      const label = key === "head_diameter" && familyId === "socket-cap" && headForm === "flanged_button"
        ? "Crown diameter"
        : key === "flange_diameter" && familyId === "socket-cap"
          ? "Collar diameter"
          : DIMENSION_LABELS[key] ?? key;
      return [label, `${mm(dimensions[key])} mm`];
    })
    .slice(0, 4);
}

export function candidateDimensionText(candidate) {
  return candidateDiscriminators(candidate).map(([label, value]) => `${label}: ${value}`).join(" · ");
}

export { DIMENSION_LABELS, LENGTH_REFERENCE_LABELS, REPRESENTATION_LABELS };
