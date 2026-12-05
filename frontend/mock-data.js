/**
 * Frontend-only mock catalogue data for the M1.6.1 visual workspace.
 *
 * This data is deliberately illustrative and MUST NOT be treated as DIN/ISO
 * dimensions or production availability. Every selectable record is derived
 * from the accepted synthetic fixture coverage; no dimensional value is
 * inferred from nominal thread diameter. API v1 remains the authority.
 */

export const MOCK_SOURCE = "frontend-illustrative-m1.6.1";

export const FAMILIES = [
  {
    id: "hex-bolt",
    asset: "assets/fasteners/hex-bolt.png",
    label: "Hexagonal bolts",
    short: "Hex bolts",
    category: "headed_fastener",
    head: "hex",
    defaultDrive: "external_hex",
    defaultHeadForm: "hex",
  },
  {
    id: "socket-cap",
    asset: "assets/fasteners/socket-cap.png",
    label: "Hex socket screws",
    short: "Hex socket",
    category: "headed_fastener",
    head: "cylindrical",
    defaultDrive: "internal_hex",
    defaultHeadForm: "cylindrical",
  },
  {
    id: "countersunk",
    asset: "assets/fasteners/countersunk.png",
    label: "Countersunk screws",
    short: "Countersunk",
    category: "headed_fastener",
    head: "countersunk",
    defaultDrive: "phillips",
  },
  {
    id: "set-screw",
    asset: "assets/fasteners/set-screw.png",
    label: "Set screws",
    short: "Set screws",
    category: "set_screw",
    defaultPoint: "cup",
    defaultDrive: "internal_hex",
  },
  {
    id: "hex-nut",
    asset: "assets/fasteners/hex-nut.png",
    label: "Hexagonal nuts",
    short: "Hex nuts",
    category: "nut",
    defaultNutForm: "hex",
  },
  {
    id: "washer",
    asset: "assets/fasteners/washer.png",
    label: "Plain washers",
    short: "Washers",
    category: "washer",
    defaultWasherForm: "flat",
  },
];

export const FAMILY_BY_ID = Object.fromEntries(FAMILIES.map((family) => [family.id, family]));

/*
 * The following records are transcribed from accepted synthetic fixtures.
 * `dataset` is the explicit source identity, not a display-only guess.
 * `lengths` records the fixture-backed nominal lengths for that diameter.
 */
const HEX_BOLT_RECORDS = {
  4: { s: 7, k: 2.8, lengths: ["12", "16", "20"], dataset: "SYNTH 9060" },
  5: { s: 8, k: 3.5, lengths: ["16", "20", "25"], dataset: "SYNTH 9060" },
  6: { s: 10, k: 4.0, lengths: ["20", "25", "30", "40"], dataset: "SYNTH 9001/9060" },
  8: { s: 13, k: 5.3, lengths: ["25", "30", "40"], dataset: "SYNTH 9001" },
  10: { s: 16, k: 6.4, lengths: ["30", "50", "60"], dataset: "SYNTH 9060" },
};

const FLANGE_BOLT_RECORDS = {
  4: { s: 7, k: 4.2, flangeDiameter: 9.2, flangeThickness: 0.8, flangeAngle: 20, lengths: ["12", "16"], dataset: "SYNTH 9090" },
  6: { s: 10, k: 6.5, flangeDiameter: 13.0, flangeThickness: 1.2, flangeAngle: 20, lengths: ["16", "20", "25"], dataset: "SYNTH 9090" },
  8: { s: 13, k: 8.0, flangeDiameter: 17.5, flangeThickness: 1.4, flangeAngle: 20, lengths: ["16", "20", "25"], dataset: "SYNTH 9090" },
  10: { s: 16, k: 10.0, flangeDiameter: 20.0, flangeThickness: 1.6, flangeAngle: 20, lengths: ["25", "30", "40"], dataset: "SYNTH 9090" },
  12: { s: 18, k: 11.5, flangeDiameter: 23.0, flangeThickness: 2.0, flangeAngle: 20, lengths: ["30", "40"], dataset: "SYNTH 9090" },
  16: { s: 24, k: 15.0, flangeDiameter: 30.0, flangeThickness: 2.4, flangeAngle: 20, lengths: ["40", "50"], dataset: "SYNTH 9090" },
};

const SOCKET_RECORDS = {
  3: { headDiameter: 5.5, k: 3, recess: 2.5, lengths: ["8"], dataset: "SYNTH 9070" },
  4: { headDiameter: 7, k: 4, recess: 3, lengths: ["12"], dataset: "SYNTH 9070" },
  5: { headDiameter: 8.5, k: 5, recess: 4, lengths: ["16"], dataset: "SYNTH 9070" },
  6: { headDiameter: 10, k: 6, recess: 5, lengths: ["20", "30"], dataset: "SYNTH 9070" },
  8: { headDiameter: 13, k: 8, recess: 6, lengths: ["40"], dataset: "SYNTH 9070" },
  10: { headDiameter: 16, k: 10, recess: 8, lengths: ["60"], dataset: "SYNTH 9070" },
};

const SOCKET_BUTTON_RECORDS = {
  3: { headDiameter: 5.7, k: 2.0, recess: 2.0, rim: 0.3, plateau: 3.6, lengths: ["8", "12"], dataset: "SYNTH 9095" },
  4: { headDiameter: 7.6, k: 2.5, recess: 2.5, rim: 0.4, plateau: 4.6, lengths: ["10", "16"], dataset: "SYNTH 9095" },
  5: { headDiameter: 9.5, k: 3.0, recess: 3.0, rim: 0.5, plateau: 5.2, lengths: ["12", "20"], dataset: "SYNTH 9095" },
  6: { headDiameter: 10.5, k: 3.5, recess: 4.0, rim: 0.5, plateau: 6.2, lengths: ["16", "20", "25", "30"], dataset: "SYNTH 9095" },
  8: { headDiameter: 14.0, k: 4.5, recess: 5.0, rim: 0.6, plateau: 7.8, lengths: ["20", "25", "30", "35"], dataset: "SYNTH 9095" },
  10: { headDiameter: 17.5, k: 5.5, recess: 6.0, rim: 0.7, plateau: 9.2, lengths: ["25", "30", "40"], dataset: "SYNTH 9095" },
  12: { headDiameter: 21.0, k: 6.5, recess: 8.0, rim: 0.8, plateau: 11.4, lengths: ["30", "40", "50"], dataset: "SYNTH 9095" },
};

const SOCKET_FLANGED_BUTTON_RECORDS = {
  3: { headDiameter: 5.7, k: 1.65, recess: 2.0, rim: 0.3, plateau: 3.6, flangeDiameter: 8.0, flangeThickness: 0.6, lengths: ["8", "12"], dataset: "SYNTH 9096" },
  4: { headDiameter: 7.6, k: 2.2, recess: 2.5, rim: 0.4, plateau: 4.6, flangeDiameter: 10.5, flangeThickness: 0.8, lengths: ["10", "16"], dataset: "SYNTH 9096" },
  5: { headDiameter: 9.5, k: 2.75, recess: 3.0, rim: 0.5, plateau: 5.2, flangeDiameter: 12.8, flangeThickness: 1.0, lengths: ["12", "20"], dataset: "SYNTH 9096" },
  6: { headDiameter: 10.5, k: 3.3, recess: 4.0, rim: 0.5, plateau: 6.2, flangeDiameter: 14.5, flangeThickness: 1.2, lengths: ["16", "20", "30", "35"], dataset: "SYNTH 9096" },
  8: { headDiameter: 14.0, k: 4.4, recess: 5.0, rim: 0.6, plateau: 7.8, flangeDiameter: 18.5, flangeThickness: 1.5, lengths: ["20", "25", "35", "40"], dataset: "SYNTH 9096" },
  10: { headDiameter: 17.5, k: 5.5, recess: 6.0, rim: 0.7, plateau: 9.2, flangeDiameter: 23.0, flangeThickness: 1.8, lengths: ["25", "30", "40"], dataset: "SYNTH 9096" },
  12: { headDiameter: 21.0, k: 6.6, recess: 8.0, rim: 0.8, plateau: 11.4, flangeDiameter: 27.5, flangeThickness: 2.2, lengths: ["30", "40", "50"], dataset: "SYNTH 9096" },
};

const COUNTERSUNK_RECORDS = {
  3: { k: 2.2, recess: 2.5, lengths: ["12", "20"], dataset: "SYNTH 9077" },
  4: { k: 2.8, recess: 3, lengths: ["12", "20"], dataset: "SYNTH 9077" },
  5: { k: 3.4, recess: 3.5, lengths: ["12", "20"], dataset: "SYNTH 9077" },
  6: { k: 4.2, recess: 4, lengths: ["12", "20"], dataset: "SYNTH 9077" },
  8: { k: 5.2, recess: 5, lengths: ["30", "40"], dataset: "SYNTH 9077" },
  10: { k: 6.5, recess: 6, lengths: ["30", "40"], dataset: "SYNTH 9077" },
};

const SET_RECORDS = {
  3: { recess: 1.5, lengths: ["8", "12"], dataset: "SYNTH 9080" },
  4: { recess: 2, lengths: ["8", "12"], dataset: "SYNTH 9080" },
  5: { recess: 2.5, lengths: ["8", "12"], dataset: "SYNTH 9080" },
  6: { recess: 3, lengths: ["8", "12"], dataset: "SYNTH 9080" },
  8: { recess: 4, lengths: ["16", "25"], dataset: "SYNTH 9080" },
  10: { recess: 5, lengths: ["16", "25"], dataset: "SYNTH 9080" },
  12: { recess: 6, lengths: ["16", "25"], dataset: "SYNTH 9080" },
};

const NUT_RECORDS = {
  hex: {
    3: { s: 5.5, m: 2.4, dataset: "SYNTH 9076" },
    4: { s: 7, m: 3.2, dataset: "SYNTH 9076" },
    5: { s: 8, m: 4.0, dataset: "SYNTH 9076" },
    6: { s: 10, m: 5.0, dataset: "SYNTH 9076" },
    8: { s: 13, m: 6.5, dataset: "SYNTH 9076" },
    10: { s: 16, m: 8.0, dataset: "SYNTH 9076" },
    12: { s: 18, m: 10.0, dataset: "SYNTH 9076" },
  },
  thin_hex: {
    3: { s: 5.5, m: 1.8, dataset: "SYNTH 9076" },
    4: { s: 7, m: 2.2, dataset: "SYNTH 9076" },
    5: { s: 8, m: 2.7, dataset: "SYNTH 9076" },
    6: { s: 10, m: 3.0, dataset: "SYNTH 9076" },
    8: { s: 13, m: 4.0, dataset: "SYNTH 9076" },
    10: { s: 16, m: 5.0, dataset: "SYNTH 9076" },
    12: { s: 18, m: 6.0, dataset: "SYNTH 9076" },
  },
  flanged: {
    4: { s: 7, m: 6.0, flangeDiameter: 10.5, flangeThickness: 1.0, flangeAngle: 20, dataset: "SYNTH 9094" },
    6: { s: 10, m: 8.0, flangeDiameter: 14.5, flangeThickness: 1.2, flangeAngle: 20, dataset: "SYNTH 9094" },
    8: { s: 13, m: 8.0, flangeDiameter: 17.0, flangeThickness: 1.6, flangeAngle: 20, dataset: "SYNTH 9032" },
    10: { s: 16, m: 10.0, flangeDiameter: 20.0, flangeThickness: 1.6, flangeAngle: 20, dataset: "SYNTH 9094" },
    12: { s: 18, m: 12.0, flangeDiameter: 24.0, flangeThickness: 2.0, flangeAngle: 20, dataset: "SYNTH 9094" },
    16: { s: 24, m: 16.0, flangeDiameter: 30.0, flangeThickness: 2.4, flangeAngle: 20, dataset: "SYNTH 9094" },
  },
};

const WASHER_RECORDS = {
  3: { dataset: "SYNTH 9075" },
  4: { dataset: "SYNTH 9075" },
  5: { dataset: "SYNTH 9075" },
  6: { dataset: "SYNTH 9075" },
  8: { dataset: "SYNTH 9075" },
  10: { dataset: "SYNTH 9075" },
  12: { dataset: "SYNTH 9075" },
};

const WASHER_FORM_RECORDS = {
  flat: {
    3: { holeDiameter: 3.4, externalDiameter: 7, thickness: 0.5, dataset: "SYNTH 9075" },
    4: { holeDiameter: 4.5, externalDiameter: 9, thickness: 0.8, dataset: "SYNTH 9075" },
    5: { holeDiameter: 5.5, externalDiameter: 10, thickness: 1.0, dataset: "SYNTH 9075" },
    6: { holeDiameter: 6.6, externalDiameter: 12, thickness: 1.6, dataset: "SYNTH 9075" },
    8: { holeDiameter: 8.8, externalDiameter: 16, thickness: 1.6, dataset: "SYNTH 9075" },
    10: { holeDiameter: 11.0, externalDiameter: 20, thickness: 2.0, dataset: "SYNTH 9075" },
    12: { holeDiameter: 13.5, externalDiameter: 24, thickness: 2.5, dataset: "SYNTH 9075" },
  },
  large_flat: {
    3: { holeDiameter: 3.4, externalDiameter: 9, thickness: 0.8, dataset: "SYNTH 9075" },
    4: { holeDiameter: 4.5, externalDiameter: 12, thickness: 1.0, dataset: "SYNTH 9075" },
    5: { holeDiameter: 5.5, externalDiameter: 14, thickness: 1.2, dataset: "SYNTH 9075" },
    6: { holeDiameter: 6.6, externalDiameter: 18, thickness: 1.8, dataset: "SYNTH 9075" },
    8: { holeDiameter: 8.8, externalDiameter: 24, thickness: 2.0, dataset: "SYNTH 9075" },
    10: { holeDiameter: 11.0, externalDiameter: 30, thickness: 2.5, dataset: "SYNTH 9075" },
    12: { holeDiameter: 13.5, externalDiameter: 36, thickness: 3.0, dataset: "SYNTH 9075" },
  },
};

function lengthsByDiameter(records) {
  return Object.fromEntries(Object.entries(records).map(([diameter, record]) => [diameter, record.lengths]));
}

function allLengths(records) {
  return [...new Set(Object.values(records).flatMap((record) => record.lengths))].sort((a, b) => Number(a) - Number(b));
}

export const MOCK_OPTIONS = {
  illustrative: true,
  source: MOCK_SOURCE,
  note: "Illustrative frontend data transcribed from accepted synthetic fixture coverage. Not a production catalogue and not normative dimensions.",
  "hex-bolt": {
    drives: ["external_hex"],
    headForms: ["hex", "flanged_hex"],
    diameters: Object.keys(HEX_BOLT_RECORDS),
    pitches: { 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5"] },
    lengths: allLengths(HEX_BOLT_RECORDS),
    lengthsByDiameter: lengthsByDiameter(HEX_BOLT_RECORDS),
    threadLengths: ["12", "16", "20", "25", "30"],
    appearances: ["simplified", "visual"],
    headFormOptions: {
      flanged_hex: {
        diameters: Object.keys(FLANGE_BOLT_RECORDS),
        pitches: { 4: ["0.7"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5"], 12: ["1.75"], 16: ["2.0"] },
        lengths: allLengths(FLANGE_BOLT_RECORDS),
        lengthsByDiameter: lengthsByDiameter(FLANGE_BOLT_RECORDS),
      },
    },
  },
  "socket-cap": {
    drives: ["internal_hex"],
    headForms: ["cylindrical", "button", "flanged_button"],
    diameters: Object.keys(SOCKET_RECORDS),
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5"] },
    lengths: allLengths(SOCKET_RECORDS),
    lengthsByDiameter: lengthsByDiameter(SOCKET_RECORDS),
    threadLengths: ["8", "12", "16", "20", "25"],
    appearances: ["simplified", "visual"],
    headFormOptions: {
      button: {
        diameters: Object.keys(SOCKET_BUTTON_RECORDS),
        pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5"], 12: ["1.75"] },
        lengths: allLengths(SOCKET_BUTTON_RECORDS),
        lengthsByDiameter: lengthsByDiameter(SOCKET_BUTTON_RECORDS),
      },
      flanged_button: {
        diameters: Object.keys(SOCKET_FLANGED_BUTTON_RECORDS),
        pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5"], 12: ["1.75"] },
        lengths: allLengths(SOCKET_FLANGED_BUTTON_RECORDS),
        lengthsByDiameter: lengthsByDiameter(SOCKET_FLANGED_BUTTON_RECORDS),
      },
    },
  },
  countersunk: {
    drives: ["phillips", "slotted", "pozidriv", "internal_hex", "hexalobular"],
    diameters: Object.keys(COUNTERSUNK_RECORDS),
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5", "1.25"] },
    lengths: allLengths(COUNTERSUNK_RECORDS),
    lengthsByDiameter: lengthsByDiameter(COUNTERSUNK_RECORDS),
    threadLengths: ["12", "16", "20", "25"],
    appearances: ["simplified", "visual"],
  },
  "set-screw": {
    drives: ["internal_hex", "slotted"],
    points: ["cup", "flat", "cone", "dog"],
    diameters: Object.keys(SET_RECORDS),
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5"], 12: ["1.75"] },
    lengths: allLengths(SET_RECORDS),
    lengthsByDiameter: lengthsByDiameter(SET_RECORDS),
    appearances: ["simplified", "visual"],
    driveOptions: {
      slotted: {
        diameters: ["4", "6", "10"],
        pitches: { 4: ["0.7"], 6: ["1.0"], 10: ["1.5"] },
        lengthsByDiameter: { 4: ["8", "12"], 6: ["8", "12"], 10: ["16", "25"] },
      },
    },
  },
  "hex-nut": {
    nutForms: ["hex", "thin_hex", "flanged"],
    diameters: Object.keys(NUT_RECORDS.hex),
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5"], 12: ["1.75"] },
    appearances: ["simplified", "visual"],
    nutFormOptions: {
      flanged: {
        diameters: Object.keys(NUT_RECORDS.flanged),
        pitches: { 4: ["0.7"], 6: ["1.0"], 8: ["1.25"], 10: ["1.5", "1.25"], 12: ["1.75"], 16: ["2.0"] },
      },
    },
  },
  washer: {
    washerForms: ["flat", "large_flat"],
    diameters: Object.keys(WASHER_RECORDS),
    appearances: ["not_applicable"],
  },
};

export function optionsForFamily(familyId) {
  return MOCK_OPTIONS[familyId] ?? null;
}

export function optionsForSelection(familyId, selections) {
  const options = optionsForFamily(familyId);
  if (!options) return null;
  const override = familyId === "hex-bolt" || familyId === "socket-cap"
    ? options.headFormOptions?.[selections?.headForm]
    : familyId === "hex-nut"
      ? options.nutFormOptions?.[selections?.nutForm]
      : familyId === "set-screw"
        ? options.driveOptions?.[selections?.drive]
        : null;
  const merged = override ? { ...options, ...override } : { ...options };
  const lengthsByDiameter = override?.lengthsByDiameter ?? options.lengthsByDiameter;
  if (lengthsByDiameter && selections?.diameterMm != null) {
    merged.lengths = lengthsByDiameter[String(selections.diameterMm)] ?? merged.lengths;
  }
  return merged;
}

export function mockDimensionsFor(familyId, selections) {
  if (familyId === "hex-bolt") {
    const form = selections.headForm === "flanged_hex" ? FLANGE_BOLT_RECORDS : HEX_BOLT_RECORDS;
    return form[selections.diameterMm] ?? null;
  }
  if (familyId === "hex-nut") {
    return NUT_RECORDS[selections.nutForm]?.[selections.diameterMm] ?? null;
  }
  if (familyId === "socket-cap") {
    if (selections.headForm === "button") return SOCKET_BUTTON_RECORDS[selections.diameterMm] ?? null;
    if (selections.headForm === "flanged_button") return SOCKET_FLANGED_BUTTON_RECORDS[selections.diameterMm] ?? null;
    return SOCKET_RECORDS[selections.diameterMm] ?? null;
  }
  if (familyId === "countersunk") return COUNTERSUNK_RECORDS[selections.diameterMm] ?? null;
  if (familyId === "set-screw") {
    const record = SET_RECORDS[selections.diameterMm];
    if (!record) return null;
    return selections.drive === "slotted" ? { ...record, dataset: "SYNTH 9081" } : record;
  }
  if (familyId === "washer") {
    return WASHER_FORM_RECORDS[selections.washerForm]?.[selections.diameterMm] ?? null;
  }
  return null;
}

export function pitchesFor(familyId, diameterMm) {
  const pitches = optionsForFamily(familyId)?.pitches ?? {};
  return pitches[String(diameterMm)] ?? [];
}

export function threadLengthOptionsFor(familyId, lengthMm) {
  if (familyId === "washer" || familyId === "hex-nut" || familyId === "set-screw") return [];
  const options = optionsForFamily(familyId)?.threadLengths ?? [];
  const length = Number(lengthMm);
  return options
    .map(String)
    .filter((value) => Number(value) < length)
    .map((value) => ({ value: `specific:${value}`, label: `${value} mm` }));
}
