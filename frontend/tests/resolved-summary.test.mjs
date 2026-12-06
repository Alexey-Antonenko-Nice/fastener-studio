import test from "node:test";
import assert from "node:assert/strict";

import {
  buildSummaryGroups,
  candidateDiscriminators,
  dimensionText,
  resolvedSummaryGroups,
  summarySchema,
} from "../resolved-summary.js";

function raw(overrides = {}) {
  return {
    category: "headed_fastener",
    classification: { head: "hex", drive: "external_hex" },
    selection: { category: "headed_fastener", diameter_um: 5000 },
    standard: {
      designation: "SYNTH 9060:2026", system: "SYNTH", number: "9060",
      part: null, edition: "2026", form: null, dataset_id: "synth-hex-9060",
      dataset_revision: "2026-11-27.1",
    },
    dimensions: {
      width_across_flats: { kind: "length", value_mm: "8.0" },
      head_height: { kind: "length", value_mm: "3.5" },
    },
    nominal: {
      diameter_mm: "5.0", pitch_mm: "0.8", length_mm: "20.0",
      length_reference: "from_bearing_face", overall_length_mm: "23.5",
      overall_length_source: "derived_bearing_face_plus_head_height",
    },
    thread: { coverage: "full", nominal_threaded_length_mm: "20.0", threaded_length_status: "full_length" },
    requested_representation: "simplified",
    production_supported: false,
    production_blockers: ["synthetic identity"],
    synthetic: true,
    ...overrides,
  };
}

function groups(rawData, familyId = "hex-bolt") {
  return resolvedSummaryGroups(rawData, familyId);
}

function rows(rawData, familyId = "hex-bolt") {
  return new Map(groups(rawData, familyId).flatMap((group) => group.rows).map((row) => [row.label, row.value]));
}

function row(rawData, label, familyId = "hex-bolt") {
  return groups(rawData, familyId).flatMap((group) => group.rows).find((item) => item.label === label);
}

function labels(rawData, familyId = "hex-bolt") {
  return groups(rawData, familyId).flatMap((group) => group.rows).map((item) => item.label);
}

test("permanent section names and stable schema order", () => {
  assert.deepEqual(summarySchema("hex-bolt").map((section) => section.title), [
    "Selection and thread", "Mechanical dimensions", "Standard and dataset",
  ]);
  assert.deepEqual(summarySchema("washer").map((section) => section.title), [
    "Selection", "Mechanical dimensions", "Standard and dataset",
  ]);
  assert.deepEqual(summarySchema("socket-cap")[1].properties.map((item) => item.id), [
    "head_diameter", "head_height", "allen", "socket_depth",
    "flange_diameter", "flange_thickness", "overall_length", "length_reference",
  ]);
  assert.deepEqual(summarySchema("hex-nut")[1].properties.map((item) => item.id), [
    "wrench", "nut_height", "flange_diameter", "flange_thickness", "flange_angle",
  ]);
  assert.deepEqual(summarySchema("hex-bolt")[1].properties.map((item) => item.id), [
    "wrench", "head_height", "flange_diameter", "flange_thickness", "flange_angle",
    "overall_length", "length_reference",
  ]);
});

test("standard hex summary uses authoritative resolved dimensions and compact standard", () => {
  const r = rows(raw());
  assert.equal(r.get("Nominal diameter"), "M5");
  assert.equal(r.get("Nominal length"), "20 mm");
  assert.equal(r.get("Thread length"), "Full length");
  assert.equal(r.get("Thread pitch"), "0.8 mm");
  assert.equal(r.get("Thread appearance"), "Simplified");
  assert.equal(r.get("Wrench size (s)"), "8 mm");
  assert.equal(r.get("Head height"), "3.5 mm");
  assert.equal(r.get("Flange diameter"), "—");
  assert.equal(r.get("Flange thickness"), "—");
  assert.equal(r.get("Flange upper angle"), "—");
  assert.equal(r.get("Overall length"), "23.5 mm");
  assert.equal(r.get("Length reference"), "From bearing face");
  assert.equal(r.get("Standard"), "SYNTH 9060:2026");
  assert.equal(r.get("Dataset"), "synth-hex-9060 · 2026-11-27.1");
  assert.equal(r.get("Dataset status"), "Synthetic development dataset");
  assert.equal(r.get("Production eligible"), "No");
  assert.equal(labels(raw()).includes("Standard identity"), false);
  assert.equal(labels(raw()).includes("Standards available"), false);
  assert.match(row(raw(), "Standard").help, /System: SYNTH/);
  assert.match(row(raw(), "Standard").help, /Dataset: synth-hex-9060/);
});

test("flanged hex and flanged button retain common labels and positions", () => {
  const flanged = groups(raw({
    classification: { head: "flanged_hex", drive: "external_hex" },
    dimensions: {
      width_across_flats: { kind: "length", value_mm: "24.0" },
      head_height: { kind: "length", value_mm: "15.0" },
      flange_diameter: { kind: "length", value_mm: "30.0" },
      flange_thickness: { kind: "length", value_mm: "2.4" },
      flange_upper_angle_deg: { kind: "angle", value_deg: "20.0" },
    },
  }));
  assert.deepEqual(flanged[0].rows.map((item) => item.label), [
    "Family", "Head form", "Drive", "Nominal diameter", "Nominal length",
    "Thread length", "Thread pitch", "Thread appearance",
  ]);
  const rf = new Map(flanged.flatMap((group) => group.rows).map((item) => [item.label, item.value]));
  assert.equal(rf.get("Flange diameter"), "30 mm");
  assert.equal(rf.get("Flange thickness"), "2.4 mm");
  assert.equal(rf.get("Flange upper angle"), "20°");

  const button = groups(raw({
    classification: { head: "flanged_button", drive: "internal_hex" },
    dimensions: {
      drive_recess_across_flats: { kind: "length", value_mm: "4.0" },
      drive_recess_depth: { kind: "length", value_mm: "2.4" },
      head_diameter: { kind: "length", value_mm: "10.5" },
      head_height: { kind: "length", value_mm: "3.5" },
      flange_diameter: { kind: "length", value_mm: "12.0" },
      flange_thickness: { kind: "length", value_mm: "1.2" },
    },
  }), "socket-cap");
  const buttonLabels = button[1].rows.map((item) => item.label);
  assert.deepEqual(buttonLabels, [
    "Head diameter", "Head height", "Allen key (SW)", "Socket depth",
    "Flange diameter", "Flange thickness", "Overall length", "Length reference",
  ]);
  assert.equal(button[1].rows.find((item) => item.label === "Head diameter").help.includes("crown"), true);
  assert.equal(button[1].rows.find((item) => item.label === "Head height").help.includes("collar"), true);
  assert.equal(new Map(button.flatMap((group) => group.rows).map((item) => [item.label, item.value])).get("Flange diameter"), "12 mm");
});

test("countersunk keeps Alan position and drive details at a fixed tail position", () => {
  const base = {
    classification: { head: "countersunk", drive: "phillips" },
    dimensions: {
      head_diameter: { kind: "length", value_mm: "12.0" },
      head_height: { kind: "length", value_mm: "4.2" },
      countersink_angle_deg: { kind: "angle", value_deg: "90.0" },
      drive_recess_depth: { kind: "length", value_mm: "2.2" },
      drive_recess_diameter: { kind: "length", value_mm: "6.2" },
      drive_arm_width: { kind: "length", value_mm: "1.2" },
    },
  };
  let r = rows(raw(base), "countersunk");
  assert.equal(r.get("Countersunk angle"), "90°");
  assert.equal(r.get("Allen key (SW)"), "—");
  assert.match(r.get("Drive details"), /Recess diameter: 6.2 mm/);
  r = rows(raw({ ...base, classification: { head: "countersunk", drive: "internal_hex" },
    dimensions: { ...base.dimensions, drive_recess_across_flats: { kind: "length", value_mm: "4.0" } } }), "countersunk");
  assert.equal(r.get("Allen key (SW)"), "4 mm");
});

test("set, nut and washer schemas are stable and family-specific", () => {
  const set = groups(raw({
    category: "set_screw", classification: { point: "cup", drive: "internal_hex" },
    selection: { category: "set_screw", diameter_um: 6000 },
    dimensions: {
      drive_recess_across_flats: { kind: "length", value_mm: "3.0" },
      drive_recess_depth: { kind: "length", value_mm: "3.5" },
      point_diameter: { kind: "length", value_mm: "4.2" },
      cup_depth: { kind: "length", value_mm: "1.05" },
    },
    nominal: { diameter_mm: "6.0", pitch_mm: "1.0", length_mm: "12.0", length_reference: "including_head", overall_length_mm: "12.0" },
    thread: { coverage: "full", threaded_length_status: "not_established" },
  }), "set-screw");
  assert.deepEqual(set[1].rows.map((item) => item.label), [
    "Allen key (SW)", "Drive recess depth", "Drive details", "Point details",
  ]);
  const setRows = new Map(set.flatMap((group) => group.rows).map((item) => [item.label, item.value]));
  assert.equal(setRows.get("Thread length"), "Full length (fixed)");
  assert.equal(setRows.get("Allen key (SW)"), "3 mm");
  assert.match(setRows.get("Point details"), /Point diameter: 4.2 mm/);

  const nut = groups(raw({
    category: "nut", classification: { nut_geometry: "flanged" },
    selection: { category: "nut", diameter_um: 10000 },
    dimensions: {
      width_across_flats: { kind: "length", value_mm: "16.0" },
      nut_height: { kind: "length", value_mm: "10.0" },
      flange_diameter: { kind: "length", value_mm: "20.0" },
    },
    nominal: { diameter_mm: null, pitch_mm: "1.25", length_mm: null, length_reference: null, overall_length_mm: null },
    thread: { coverage: "full", threaded_length_status: "not_applicable" },
  }), "hex-nut");
  assert.deepEqual(nut[1].rows.map((item) => item.label), [
    "Wrench size (s)", "Nut height", "Flange diameter", "Flange thickness", "Flange upper angle",
  ]);
  const nutRows = new Map(nut.flatMap((group) => group.rows).map((item) => [item.label, item.value]));
  assert.equal(nutRows.get("Nominal diameter"), "M10");
  assert.equal(nutRows.get("Thread appearance"), "Simplified");
  assert.equal(nutRows.get("Wrench size (s)"), "16 mm");
  assert.equal(nutRows.has("Nominal length"), false);
  assert.equal(nutRows.has("Thread length"), false);

  const washer = groups(raw({
    category: "washer", classification: { washer_geometry: "large_flat", form: "A" },
    selection: { category: "washer", diameter_um: 10000 },
    dimensions: {
      hole_diameter: { kind: "length", value_mm: "11.0" },
      external_diameter: { kind: "length", value_mm: "30.0" },
      thickness: { kind: "length", value_mm: "2.5" },
    },
    nominal: { diameter_mm: null, pitch_mm: null, length_mm: null, length_reference: null, overall_length_mm: null },
    thread: { coverage: null, threaded_length_status: "not_applicable" },
  }), "washer");
  assert.equal(washer[0].title, "Selection");
  const washRows = new Map(washer.flatMap((group) => group.rows).map((item) => [item.label, item.value]));
  assert.equal(washRows.get("Nominal diameter"), "M10");
  assert.equal(washRows.get("Hole diameter"), "11 mm");
  assert.equal(washRows.get("Outside diameter"), "30 mm");
  assert.equal(washRows.has("Thread pitch"), false);
});

test("pending, non-applicable and not-established remain distinct", () => {
  const pending = buildSummaryGroups({
    familyId: "socket-cap",
    selections: { headForm: "cylindrical", drive: "internal_hex", diameterMm: "6.0", lengthMm: "20.0", pitchMm: "1.0", threadLength: { mode: "full" }, appearance: "simplified" },
    resolved: null,
    resolveStatus: "loading",
    selectedIdentity: null,
    compatibleIdentities: [],
  });
  const pendingRows = new Map(pending.flatMap((group) => group.rows).map((item) => [item.label, item]));
  assert.equal(pendingRows.get("Head diameter").value, "—");
  assert.equal(pendingRows.get("Head diameter").state, "pending");
  assert.match(pendingRows.get("Head diameter").help, /Awaiting authoritative resolution/);
  assert.equal(pendingRows.get("Flange diameter").value, "—");
  assert.equal(pendingRows.get("Flange diameter").state, "not_applicable");
  assert.equal(pendingRows.get("Standard").value, "—");
  assert.equal(pendingRows.get("Standard").state, "pending");
  assert.equal(pendingRows.get("Thread length").value, "Full length");

  const missing = rows(raw({
    classification: { head: "flanged_hex", drive: "external_hex" },
    dimensions: {},
    thread: { coverage: "full", threaded_length_status: "not_established" },
  }));
  assert.equal(missing.get("Thread length"), "Not established (full coverage)");
  assert.equal(missing.get("Wrench size (s)"), "Not established");
  assert.equal(missing.get("Flange diameter"), "Not established");
  assert.equal(missing.get("Flange thickness"), "Not established");
});

test("thread metadata statuses are preserved", () => {
  const exact = rows(raw({ thread: { coverage: "partial", nominal_threaded_length_mm: "22.0", threaded_length_status: "exact_nominal" } }));
  assert.equal(exact.get("Thread length"), "22 mm (exact nominal)");
  const full = rows(raw({ thread: { coverage: "full", threaded_length_status: "full_length" } }));
  assert.equal(full.get("Thread length"), "Full length");
  const notEstablished = rows(raw({ thread: { coverage: "full", threaded_length_status: "not_established" } }));
  assert.equal(notEstablished.get("Thread length"), "Not established (full coverage)");
});

test("socket head forms use identical mechanical identifiers and positions", () => {
  const forms = [
    { c: { head: "cylindrical", drive: "internal_hex" }, f: [] },
    { c: { head: "button", drive: "internal_hex" }, f: [] },
    { c: { head: "flanged_button", drive: "internal_hex" }, f: ["flange_diameter", "flange_thickness"] },
  ];
  const baseline = summarySchema("socket-cap")[1].properties.map((item) => item.id);
  for (const form of forms) {
    const values = {
      drive_recess_across_flats: { kind: "length", value_mm: "4.0" },
      drive_recess_depth: { kind: "length", value_mm: "2.4" },
      head_diameter: { kind: "length", value_mm: "10.5" },
      head_height: { kind: "length", value_mm: "3.5" },
    };
    for (const key of form.f) values[key] = { kind: "length", value_mm: "12.0" };
    const g = resolvedSummaryGroups(raw({ classification: form.c, dimensions: values }), "socket-cap");
    assert.deepEqual(g[1].rows.map((item) => item.id), baseline);
  }
});

test("nut forms use identical mechanical identifiers and positions", () => {
  const baseline = summarySchema("hex-nut")[1].properties.map((item) => item.id);
  for (const form of ["hex", "thin_hex", "flanged"]) {
    const dimensions = {
      width_across_flats: { kind: "length", value_mm: "10.0" },
      nut_height: { kind: "length", value_mm: "5.0" },
    };
    if (form === "flanged") {
      dimensions.flange_diameter = { kind: "length", value_mm: "14.5" };
      dimensions.flange_thickness = { kind: "length", value_mm: "1.2" };
      dimensions.flange_upper_angle_deg = { kind: "angle", value_deg: "20.0" };
    }
    const g = resolvedSummaryGroups(raw({ category: "nut", classification: { nut_geometry: form }, dimensions }), "hex-nut");
    assert.deepEqual(g[1].rows.map((item) => item.id), baseline);
  }
});

test("candidate discriminators are authoritative and compact", () => {
  const candidate = {
    designation: "SYNTH 9090:2026",
    dimensions: { width_across_flats: "24.0", head_height: "15.0", flange_diameter: "30.0" },
  };
  assert.deepEqual(candidateDiscriminators(candidate), [
    ["Wrench size (s)", "24 mm"],
    ["Head height", "15 mm"],
    ["Flange diameter", "30 mm"],
  ]);
  assert.equal(dimensionText({ kind: "length", value_mm: "4.20" }), "4.2 mm");
  assert.equal(dimensionText({ kind: "angle", value_deg: "90.0" }), "90°");
});


test("ordinary and flanged hex bolts reserve identical mechanical positions", () => {
  const baseline = summarySchema("hex-bolt")[1].properties.map((item) => item.id);
  for (const head of ["hex", "flanged_hex"]) {
    const dimensions = {
      width_across_flats: { kind: "length", value_mm: "10.0" },
      head_height: { kind: "length", value_mm: "6.4" },
    };
    if (head === "flanged_hex") {
      dimensions.flange_diameter = { kind: "length", value_mm: "20.0" };
      dimensions.flange_thickness = { kind: "length", value_mm: "1.6" };
      dimensions.flange_upper_angle_deg = { kind: "angle", value_deg: "20.0" };
    }
    const g = resolvedSummaryGroups(raw({ classification: { head, drive: "external_hex" }, dimensions }), "hex-bolt");
    assert.deepEqual(g[1].rows.map((item) => item.id), baseline);
  }
});

test("all countersunk drives reserve identical common mechanical positions", () => {
  const baseline = summarySchema("countersunk")[1].properties.map((item) => item.id);
  for (const drive of ["phillips", "slotted", "pozidriv", "internal_hex", "hexalobular"]) {
    const g = buildSummaryGroups({
      familyId: "countersunk",
      selections: { headForm: null, drive, diameterMm: "6.0", lengthMm: "20.0", pitchMm: "1.0", threadLength: { mode: "full" }, appearance: "simplified" },
      resolved: null,
      resolveStatus: "idle",
      selectedIdentity: null,
      compatibleIdentities: [],
    });
    assert.deepEqual(g[1].rows.map((item) => item.id), baseline);
  }
});

test("ambiguous standard section instructs selection in Parameters, without duplicate identity rows", () => {
  const g = buildSummaryGroups({
    familyId: "hex-bolt",
    selections: { headForm: "flanged_hex", drive: "external_hex", diameterMm: "16.0", lengthMm: "40.0", pitchMm: "2.0", threadLength: { mode: "full" }, appearance: "simplified" },
    resolved: null,
    resolveStatus: "ambiguous",
    selectedIdentity: null,
    compatibleIdentities: [{ designation: "A" }, { designation: "B" }, { designation: "C" }],
  });
  const standardGroup = g.find((section) => section.title === "Standard and dataset");
  const rowMap = new Map(standardGroup.rows.map((item) => [item.label, item.value]));
  assert.equal(rowMap.get("Compatible identities"), 3);
  assert.equal(rowMap.get("Standard"), "Selection required");
  assert.equal(standardGroup.rows.find((item) => item.id === "standard").state, "selection_required");
  assert.equal(standardGroup.rows.find((item) => item.id === "standard").help.includes("Parameters"), true);
  for (const item of standardGroup.rows) {
    assert.notEqual(item.value, "Pending resolution");
  }
  assert.equal(rowMap.has("Standard identity"), false);
  assert.equal(rowMap.has("Standards available"), false);
});


test("no-identity state keeps the permanent schema and does not fabricate values", () => {
  const g = buildSummaryGroups({
    familyId: "hex-bolt",
    selections: { headForm: "hex", drive: "external_hex", diameterMm: "6.0", lengthMm: "20.0", pitchMm: "1.0", threadLength: { mode: "full" }, appearance: "simplified" },
    resolved: null,
    resolveStatus: "no_identity",
    selectedIdentity: null,
    compatibleIdentities: [],
  });
  assert.deepEqual(g.map((section) => section.title), [
    "Selection and thread", "Mechanical dimensions", "Standard and dataset",
  ]);
  const rows = new Map(g.flatMap((section) => section.rows).map((item) => [item.label, item.value]));
  const noIdentityRows = new Map(g.flatMap((section) => section.rows).map((item) => [item.label, item]));
  assert.equal(noIdentityRows.get("Standard").value, "No compatible identity");
  assert.equal(noIdentityRows.get("Wrench size (s)").value, "—");
  assert.equal(noIdentityRows.get("Wrench size (s)").state, "pending");
  assert.equal(noIdentityRows.get("Flange diameter").value, "—");
  assert.equal(noIdentityRows.get("Flange diameter").state, "not_applicable");
  assert.equal(g.flatMap((section) => section.rows).length, 21);
});


test("pending presentation uses em dashes without moving resolved property positions", () => {
  const selections = {
    headForm: "cylindrical", drive: "internal_hex", diameterMm: "6.0",
    lengthMm: "20.0", pitchMm: "1.0", threadLength: { mode: "full" }, appearance: "simplified",
  };
  const pending = buildSummaryGroups({
    familyId: "socket-cap", selections, resolved: null,
    resolveStatus: "loading", selectedIdentity: null, compatibleIdentities: [],
  });
  const resolved = resolvedSummaryGroups(raw({
    classification: { head: "cylindrical", drive: "internal_hex" },
    dimensions: {
      head_diameter: { kind: "length", value_mm: "10.0" },
      head_height: { kind: "length", value_mm: "6.0" },
      drive_recess_across_flats: { kind: "length", value_mm: "5.0" },
      drive_recess_depth: { kind: "length", value_mm: "3.0" },
    },
  }), "socket-cap");
  for (const index of [0, 1, 2]) {
    assert.deepEqual(
      pending[index].rows.map((item) => [item.id, item.label]),
      resolved[index].rows.map((item) => [item.id, item.label]),
    );
  }
  const pendingMechanical = pending[1].rows.find((item) => item.id === "head_diameter");
  const resolvedMechanical = resolved[1].rows.find((item) => item.id === "head_diameter");
  assert.equal(pendingMechanical.value, "—");
  assert.equal(pendingMechanical.state, "pending");
  assert.equal(resolvedMechanical.value, "10 mm");
  assert.equal(resolvedMechanical.state, "resolved");
  const missing = resolvedSummaryGroups(raw({
    classification: { head: "cylindrical", drive: "internal_hex" },
    dimensions: {},
  }), "socket-cap")[1].rows.find((item) => item.id === "head_diameter");
  assert.equal(missing.value, "Not established");
  assert.equal(missing.state, "not_established");
});
