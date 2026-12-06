/** Static presentation metadata only. Engineering availability comes from API v1. */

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
