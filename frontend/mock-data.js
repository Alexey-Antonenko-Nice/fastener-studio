/**
 * Frontend-only mock catalogue data for the M1.6.1 visual workspace.
 *
 * This data is deliberately illustrative and MUST NOT be treated as DIN/ISO
 * dimensions or production availability. API v1 remains the authority; M1.6.3
 * will replace this module with catalogue responses.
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
  },
  {
    id: "socket-cap",
    asset: "assets/fasteners/socket-cap.png",
    label: "Socket-head cap screws",
    short: "Socket cap",
    category: "headed_fastener",
    head: "cylindrical",
    defaultDrive: "internal_hex",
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

const D = ["3", "4", "5", "6", "8"];
const L = ["12", "16", "20", "25", "30"];

export const MOCK_OPTIONS = {
  illustrative: true,
  source: MOCK_SOURCE,
  note: "Illustrative frontend data only. Not a production catalogue and not normative dimensions.",
  "hex-bolt": {
    drives: ["external_hex"],
    diameters: D,
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"] },
    lengths: L,
    threadLengths: ["12", "16", "20", "25"],
    appearances: ["simplified", "visual"],
  },
  "socket-cap": {
    drives: ["internal_hex"],
    diameters: D,
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"] },
    lengths: L,
    threadLengths: ["12", "16", "20", "25"],
    appearances: ["simplified", "visual"],
  },
  countersunk: {
    drives: ["phillips", "slotted", "pozidriv", "internal_hex", "hexalobular"],
    diameters: D,
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"] },
    lengths: L,
    threadLengths: ["12", "16", "20", "25"],
    appearances: ["simplified", "visual"],
  },
  "set-screw": {
    drives: ["internal_hex", "slotted"],
    points: ["cup", "flat", "cone", "dog"],
    diameters: D,
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"] },
    lengths: ["6", "8", "10", "12"],
    appearances: ["simplified", "visual"],
  },
  "hex-nut": {
    nutForms: ["hex", "thin_hex"],
    diameters: D,
    pitches: { 3: ["0.5"], 4: ["0.7"], 5: ["0.8"], 6: ["1.0"], 8: ["1.25"] },
    appearances: ["simplified", "visual"],
  },
  washer: {
    washerForms: ["flat", "large_flat"],
    diameters: D,
    appearances: ["not_applicable"],
  },
};

export function optionsForFamily(familyId) {
  return MOCK_OPTIONS[familyId] ?? null;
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
