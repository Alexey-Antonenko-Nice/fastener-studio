# Dimensional dataset schema (version 1.8)

A dataset is one JSON file describing **one standard edition** and **one component
category**. It contains explicit numbers only: no formulas, no expressions, no
executable code. The authoritative validator is
[`src/fastener_studio/domain/dataset.py`](../src/fastener_studio/domain/dataset.py);
this document explains the format and the modelling policy behind it.

Schema 1.8 adds the explicit `catalogue_scope` access-policy field. Schema 1.7 was the
previous additive extension; 1.4–1.7 added nut chamfers/bore entrances, socket and
countersunk geometry, flanged forms and rounded button-head profile keys. All accepted
1.2–1.8 schemas remain loadable. Versions 1.0 and 1.1 were never used for production
data and are **not accepted** by the loader.

Catalogue scope is an access-policy declaration, not a mechanical dimension. It is
independent of, and can never override, production eligibility, provenance or
publication restrictions. The required separation is documented below.

Production datasets live in the canonical `data/datasets/` directory. M1.8.1 activates
the verified M6/M8/M10 production families there (`iso-4017-2014-hex-full`, `iso-4032-2023-hex`, `iso-7089-2000-flat`).
Synthetic fixtures live in `tests/fixtures/datasets/` and are never discovered by
production mode. The development application may load them only when
their `catalogue_scope` is `development` or `production`; the production application
loads only production-scoped, production-eligible datasets.

## Numeric representation

| Quantity | In JSON | In memory and in the resolved model |
|---|---|---|
| Length | millimetres, as a string (`"8.0"`, `"1.25"`) or number | integer micrometres (`value_um`, 1 mm = 1000 µm) |
| Angle | degrees in a `*_deg` field (`"90.0"`) | integer millidegrees (`value_mdeg`) |

- At most three decimal places; anything finer is rejected instead of rounded.
- `8`, `8.0` and `8.00` parse to the same value, so diameters, pitches and lengths
  match by exact integer equality — no epsilon comparison.
- Non-finite numbers (`NaN`, `Infinity`), booleans and invalid strings are rejected.
- Canonical display strings add at least one decimal place (`8000` µm → `"8.0"`).
- The resolved model never exposes a bare `value` with a separate `unit`: lengths
  use `value_um`/`value_mm`, angles use `value_mdeg`/`value_deg`.

## Top-level object

| Field | Required | Notes |
|---|---|---|
| `schema_version` | yes | `"1.2"`–`"1.8"`; other versions are refused |
| `dataset_id` | yes | lower-case ASCII, 3–64 chars, unique across the catalogue |
| `dataset_revision` | yes | revision of this dataset (`"2026-11-27.1"`) |
| `standard` | yes | standard identity, see below |
| `category` | yes | `headed_fastener`, `set_screw`, `nut`, `washer` |
| `units` | yes | must be `"mm"` |
| `thread` | except washers | `{series, direction, tolerance_class?}`; metric and right-hand only |
| `product_grade` | no | short grade identifier (`"A"`, `"B"`); may be overridden per size |
| `variants` | yes | classification combinations the dataset declares |
| `sizes` | yes | non-empty array of size records |
| `rules` | headed and set screws | length/thread rules |
| `modelling` | no | dataset-wide limit policy, see below |
| `provenance` | yes | source, verification and publication metadata |

Unknown fields anywhere are rejected.

### Standard identity

```json
"standard": {"system": "ISO", "number": "4017", "part": null, "edition": "2022", "form": null}
```

`system` is one of `ISO`, `DIN`, `EN`, `ANSI`, `JIS`, `SYNTH`; `number` is digits
with an optional part suffix (`7380-1`); `edition` is mandatory. The parser adds
`dataset_id`, `schema_version` and `dataset_revision`.

A standard identity never contains fastener classification. A DIN and an ISO
dataset with the same head and diameter are separate records and are not assumed
to be dimensionally identical.

### Variants

Variants declare the exact classification combinations the dataset implements.

```json
"variants": [
  {"head": "cylindrical", "drive": "internal_hex"},
  {"head": "cylindrical", "drive": "hexalobular"}
]
```

| Category | Variant fields |
|---|---|
| `headed_fastener` | `head`, `drive` |
| `set_screw` | `point`, `drive` (slotted, internal hex, hexalobular) |
| `nut` | `geometry` |
| `washer` | `geometry`, optional `form` |

A head/drive pair that is physically impossible is rejected. The variant identity
is the tuple of its fields; it is the key used by overrides and by resolution.

## Size records

```json
{
  "diameter": "8.0",
  "pitch": "1.25",
  "grade": "A",
  "variants": [{"head": "hex", "drive": "external_hex"}],
  "dimensions": { "...": "common dimensions" },
  "variant_dimensions": [
    {"variant": {"head": "cylindrical", "drive": "internal_hex"},
     "dimensions": {"drive_recess_across_flats": {"nominal": "5.0"}}}
  ],
  "lengths": [
    {"length": "20", "thread_coverage": ["full"],
     "dimensions": {"thread_runout": {"nominal": "1.5"}}},
    {"length": "25", "thread_coverage": ["full", "partial"], "threaded_length": "12",
     "variants": [{"head": "cylindrical", "drive": "internal_hex"}]}
  ]
}
```

- `(diameter, pitch)` is unique within a dataset; washers have no pitch.
- `variants` (optional) restricts which variants the size is available for.
- `variant_dimensions` (optional) overrides dimensions for one exact variant.
- `lengths` exist only for headed fasteners and set screws. Each entry lists its
  coverages; `partial` requires an explicit `threaded_length` shorter than the
  nominal length. `variants` (optional) restricts a length to specific variants;
  `dimensions` (optional) overrides dimensions for that length.
- `grade` (optional) overrides the dataset `product_grade` for this size.

### Dimension composition

For a resolved (size, variant, length) the effective dimension set is:

1. the size's common `dimensions`;
2. overlaid with the matching `variant_dimensions` entry;
3. overlaid with the matching length entry's `dimensions`.

Rules, enforced at load time:

- Common dimensions must be valid for **every** variant the size applies to. A
  drive-specific recess dimension must therefore live in `variant_dimensions`,
  not in the common set.
- A variant override must reference a variant declared by the dataset and
  available for that size.
- The same key may not be overridden at both variant and length level for the
  same variant: that is an ambiguous override and is rejected.
- Required dimensions are checked per variant — both without a length override
  and for each length/variant combination.
- Overrides never leak into another variant: a drive or point dimension defined
  for one variant is absent from the resolved set of every other variant.

## Dimensions

Every dimension is an object with one or more of:

| Key | Meaning |
|---|---|
| `nominal` | the standard's nominal value |
| `min` / `max` | the standard's limits |
| `cad` | an explicit CAD modelling value |
| `cad_policy` | a limit policy for this dimension: `midpoint`, `minimum` or `maximum` |

`cad_policy` is only allowed when neither `cad` nor `nominal` is present, and
`midpoint` requires both limits. `min` must not exceed `max`; `nominal` and `cad`
must lie inside the limits.

Field sets are category- and variant-specific; unknown or inapplicable fields are
rejected.

| Category | Allowed dimensions | Required per variant |
|---|---|---|
| headed | `head_height`, `transition_radius`, `thread_pitch_diameter`, `thread_minor_diameter`, `thread_runout`; `width_across_flats` for hex heads; `head_diameter` for other heads; `countersink_angle_deg` for countersunk heads; drive recess keys: `drive_recess_across_flats` + `drive_recess_depth` (internal hex, hexalobular), `drive_recess_width` + `drive_recess_depth` (slotted), `drive_recess_diameter` + `drive_recess_depth` (Phillips, Pozidriv); **hex heads only (1.2):** `bearing_face_diameter`, `bearing_face_height`, `head_chamfer_angle_deg`; **flanged hex (1.7 additive):** `flange_diameter`, `flange_thickness`; **all headed variants:** `shank_diameter`, `transition_envelope_diameter`, `end_chamfer_length`, `end_chamfer_angle_deg`; **cylindrical/internal-hex (1.3):** `head_top_chamfer_radial` + `head_top_chamfer_axial`, `head_lower_chamfer_radial` + `head_lower_chamfer_axial`, `socket_entrance_chamfer_diameter` + `socket_entrance_chamfer_depth` | `head_height`; `width_across_flats` or `head_diameter`; `flange_diameter` and `flange_thickness` for `flanged_hex`; `countersink_angle_deg` for countersunk; **if any length declares `partial`: `shank_diameter`** |
| set screw | `thread_pitch_diameter`, `thread_minor_diameter`, `thread_runout`; `point_angle_deg` + `point_diameter` (cone); `point_diameter` + `point_length` (dog); `point_diameter` (cup); nothing for flat | none |
| nut | `width_across_flats`, `nut_height`, `thread_pitch_diameter`, `thread_minor_diameter`; `flange_diameter` + `flange_thickness` + `flange_upper_angle_deg` (flanged); `locking_insert_height` (nylon insert) | `width_across_flats`, `nut_height`; flange diameter or locking height as applicable |
| washer | `hole_diameter`, `external_diameter`, `thickness`; `tooth_height` (toothed); `cone_height` (conical spring) | hole, external, thickness; tooth/cone height as applicable |

### Flanged hexagonal bolt dimensions (schema 1.7 additive)

`flanged_hex` is an additional headed-fastener head variant with
`drive: external_hex`. The following resolved dimensions are required:

| Key | Unit | Meaning |
|---|---|---|
| `flange_diameter` | mm | Outside diameter of the integral circular flange. Must exceed the ideal hexagon corner diameter (`2 * width_across_flats / sqrt(3)`) so the flange supports the entire hexagon. |
| `flange_thickness` | mm | Axial thickness of the outer cylindrical flange rim, measured from the bearing plane `Z=0`. Must be positive and smaller than `head_height`. |
| `flange_upper_angle_deg` | deg | Angle of the conical upper flange surface relative to the horizontal bearing plane. `0` denotes the accepted planar flange; positive values produce a conical surface. Must be explicitly declared for `flanged_hex`. |

`head_height` is the **overall head height including the flange**. The hexagon
occupies `flange_thickness <= Z <= head_height`; the flange occupies
`0 <= Z <= flange_thickness`; the nominal length is measured below `Z=0`.
The flange is one integral solid, not a washer. Its lower bearing face is planar.
With a zero upper angle its upper surface is the accepted planar annular shoulder;
with a positive upper angle it is a revolved conical surface that intersects the
hexagonal prism. No serrations or hexagon-to-flange fillet are modelled in this
milestone. `bearing_face_diameter` and `bearing_face_height` must not be used
for `flanged_hex`; the dedicated flange fields replace that feature.

Synthetic overall head heights (M1.4.10.1.2):

| Diameter | `head_height` |
|---|---:|
| M4 | 4.2 mm |
| M6 | 6.5 mm |
| M8 | 8.0 mm |
| M10 | 10.0 mm |
| M12 | 11.5 mm |
| M16 | 15.0 mm |

These are synthetic engineering assumptions, not normative values.

The variant remains synthetic and internal-only until the later public
integration milestone. No DIN/ISO/EN dimensional equivalence is claimed.
The current synthetic dataset revision is `2026-12-05.4` after adding M8; M6 × 16 retains an
explicit zero-angle planar override with its original k=6.0 head height, while
the characteristic specimens use 20°. M8 is present with d=8, p=1.25, s=13, k=8, flange Ø17.5 and rim 1.4 mm. Two additional synthetic comparison datasets,
`synth-flange-hex-wrench-9091` and `-9092` (revision `2026-12-05.2`), provide
M16 widths across flats of 21 mm and 22 mm against the 24 mm M16 entry in 9090.
All three M16 comparison specimens use k=15.0 mm. These are independent
geometry comparisons, not certified standard series.


### Hexagonal generator dimensions (schema 1.2)

These optional dimensions describe physical features; they are modelling inputs,
not derived values. The generator computes derived quantities and refuses
inconsistent combinations.

| Key | Unit | Meaning | Consistency rules |
|---|---|---|---|
| `bearing_face_diameter` | mm | diameter of the circular bearing face beneath a hexagonal head | must be declared with `bearing_face_height`; larger than the nominal diameter and smaller than `width_across_flats` |
| `bearing_face_height` | mm | axial height of the circular bearing feature, part of the overall head height | positive and smaller than `head_height` |
| `head_chamfer_angle_deg` | deg | angle between the top chamfer cone and the head top plane | strictly between 0 and 90; the derived chamfer depth must fit `head_height` minus the bearing height |
| `shank_diameter` | mm | unthreaded shank diameter when partial threading is modelled | required when any length declares `partial`; positive; must fit inside the bearing face or, without one, the width across flats; may be reduced, equal or enlarged relative to the nominal thread diameter |
| `transition_envelope_diameter` | mm | maximum diameter permitted for the under-head transition | requires `transition_radius`; between the larger of the nominal and shank diameters and the bearing face (or `width_across_flats` when there is no bearing feature); the transition must fit inside it |
| `end_chamfer_length` | mm | axial length of the screw-end chamfer | must be declared with `end_chamfer_angle_deg`; shorter than every nominal length and must leave a positive tip diameter |
| `end_chamfer_angle_deg` | deg | angle between the end chamfer cone and the fastener axis | strictly between 0 and 90 |

The derived ideal corner diameter is `e_ideal = 2s/âˆš3`. It is a geometric quantity,
not a standard minimum across-corners value; a resolved across-corners limit, if
present, is not substituted for it. The head chamfer depth is
`(e_ideal âˆ’ s)/2 Â· tan(angle)`, so the angle and depth are not independent inputs.
The top face of a chamfered head is the inscribed circle of diameter `s`.

### Cylindrical socket-head dimensions (schema 1.3)

These optional dimensions are used by the independent synthetic socket-head
generator. They are explicit modelling inputs; derived values remain the
generator's responsibility.

| Key | Unit | Meaning | Consistency rules |
|---|---|---|---|
| `head_top_chamfer_radial` | mm | radial reduction at the top outer edge of a cylindrical head | declared with `head_top_chamfer_axial`; positive; smaller than the head radius |
| `head_top_chamfer_axial` | mm | axial extent of the top external chamfer | positive; smaller than head height; top and lower axial extents together must not overlap |
| `head_lower_chamfer_radial` | mm | radial reduction at the lower outer edge (bearing side) | declared with `head_lower_chamfer_axial`; positive; smaller than the head radius; leaves a bearing radius larger than the body/shank |
| `head_lower_chamfer_axial` | mm | axial extent of the lower external chamfer | positive; smaller than head height |
| `socket_entrance_chamfer_diameter` | mm | actual opening diameter of the optional socket entrance cone at the head top plane | declared with `socket_entrance_chamfer_depth`; larger than the ideal socket corner diameter and smaller than the top-face diameter |
| `socket_entrance_chamfer_depth` | mm | axial depth of the entrance cone below the head top plane | positive and smaller than the socket depth |

`socket_width_across_flats` in the resolved model is the existing
`drive_recess_across_flats`; `socket_depth` is `drive_recess_depth`. The ideal
socket across-corners diameter is `2 * drive_recess_across_flats / sqrt(3)` and is
**not** a substitute for the across-flats width. The socket bottom is planar in
this synthetic generator.

### Rounded button-head dimensions (additive, schema 1.7)

The rounded button-head variant reuses `head_diameter`, `head_height`,
`drive_recess_across_flats`, `drive_recess_depth`, the optional socket entrance
pair and the common external-body/end-chamfer fields. Two additive profile
inputs are added:

| Key | Unit | Meaning | Constraint |
|---|---|---|---|
| `button_rim_height` | mm | axial height of the short full-diameter outer rim, measured from the bearing plane | positive and smaller than `head_height` |
| `head_top_plateau_diameter` | mm | diameter of the explicit flat top plateau surrounding the socket opening | smaller than `head_diameter`; larger than the socket across-corners diameter and the socket entrance diameter |

The crown between the rim and the plateau is one continuous exact quarter-ellipse
with semi-axes `(head_diameter - head_top_plateau_diameter) / 2` and
`(head_height - button_rim_height)`. It is tangent to the vertical rim at its
lower edge and to the flat plateau at its upper edge. No crown radius or
implicit hemisphere is assumed.

These keys are additive: existing schema 1.2–1.7 datasets and cylindrical
socket-head records are unchanged. Public catalogue/API exposure remains
deferred; the button classification is internal-only in this milestone.

### Flanged rounded button-head dimensions (additive)

`flanged_button` combines the rounded button-head fields with the flanged
headed-fastener fields:

| Key | Unit | Meaning |
|---|---|---|
| `head_diameter` | mm | maximum diameter of the rounded crown above the collar |
| `head_height` | mm | overall head height including the integral collar |
| `flange_diameter` | mm | outside diameter of the flat integral collar |
| `flange_thickness` | mm | axial thickness of the collar above the bearing plane |
| `button_rim_height` | mm | cylindrical crown rim height above the collar top |
| `head_top_plateau_diameter` | mm | flat crown plateau surrounding the socket |

The collar occupies `Z=0 … flange_thickness`; the crown rim starts at
`flange_thickness + button_rim_height`; the plateau is at `head_height`.
Collar diameter must exceed crown diameter and collar thickness must be smaller
than total head height. The collar and crown are one integral solid, so the
socket may extend through the collar top into the collar interior; it must
never reach the nominal bearing plane `Z=0`. Corrected fixture heights are M3
1.65, M4 2.2, M5 2.75, M6 3.3, M8 4.4, M10 5.5 and M12 6.6 mm. The collar has a planar lower bearing face,
cylindrical outside, and planar exposed upper annulus; no upper flange angle or
serrations are defined. Existing `flanged_hex` semantics are unchanged.

### Set-screw dimensions (schema 1.7)

Slotted set screws use `drive_recess_width` and `drive_recess_depth`; internal-hex set screws additionally use the socket/drive fields. Optional set-screw fields include `drive_end_chamfer_length`,
`drive_end_chamfer_angle_deg`, `point_base_diameter`, `cup_opening_diameter`,
`cup_depth` and `cup_angle_deg`, in addition to the established point and
internal-hex drive dimensions. Schema 1.7 is additive; 1.2–1.6 remain valid.

### Countersunk dimensions (schema 1.5)

Countersunk heads add `head_junction_diameter`; slotted drives may use
`drive_slot_width`/`drive_slot_length`; generic cross drives use
`drive_arm_width`. Existing `drive_recess_width`, `drive_recess_diameter`,
`drive_recess_across_flats`, `drive_recess_depth` and socket entrance dimensions
retain their established meanings. Schema 1.6 adds optional drive-profile parameters (`drive_bottom_diameter`, `drive_taper_angle_deg`, `drive_secondary_*`, `drive_lobe_*`); it is additive and 1.2–1.5 remain valid.

### Smooth-flange nut dimensions (schema 1.7 additive)

`flanged` nuts additionally require:

| Key | Unit | Meaning |
|---|---|---|
| `flange_diameter` | mm | Outside diameter of the integral circular flange; must enclose the ideal hexagon corners. |
| `flange_thickness` | mm | Axial thickness of the outer cylindrical flange rim, measured from the lower bearing plane `Z=0`. |
| `flange_upper_angle_deg` | deg | Conical upper-flange angle from the horizontal bearing plane. `0` is planar; positive values are conical. Must be explicitly declared. |

`nut_height` is the overall height including the flange. The internal bore opens
through both bearing planes; upper and lower entrance dimensions are optional
pairs. The ordinary nut lower external chamfer is not compatible with the
flanged geometry and is rejected rather than silently removed. Synthetic
fixture `synth-flange-nut-9094` (revision `2026-12-05.1`) covers M4, M6, M10,
M10×1.25, M12 and M16. The existing M8 flange fixture `synth-nut-9032` now
includes an explicit 20° angle, top chamfer radial/axial 0.4 mm, and upper/lower
bore entrance Ø7.4 × 0.4 mm, revision `2026-11-27.3`. All are
synthetic and production-ineligible.

### Hexagonal-nut dimensions (schema 1.4)

Optional nut fields, allowed only for `hex`/`thin_hex` nut geometries:

| Key | Unit | Meaning |
|---|---|---|
| `nut_top_chamfer_radial` | mm | upper external chamfer radial extent |
| `nut_top_chamfer_axial` | mm | upper external chamfer axial extent |
| `nut_bottom_chamfer_radial` | mm | lower external chamfer radial extent |
| `nut_bottom_chamfer_axial` | mm | lower external chamfer axial extent |
| `bore_upper_entrance_diameter` | mm | upper bore entrance opening diameter |
| `bore_upper_entrance_depth` | mm | upper bore entrance axial depth |
| `bore_lower_entrance_diameter` | mm | lower bore entrance opening diameter |
| `bore_lower_entrance_depth` | mm | lower bore entrance axial depth |

The required nut dimensions remain `width_across_flats`, `nut_height`, and the
size diameter/pitch. External and internal chamfer pairs must be declared together
and are validated by the nut generator for positive wall, non-overlap and opening
fit. Schema 1.4 is additive; existing 1.2 and 1.3 datasets remain valid.

### Plain-washer generator (M1.4.5)

The plain-washer generator uses the existing schema fields `external_diameter`,
`hole_diameter` and `thickness`. No schema revision was required. Normal and
large series use the existing `flat` and `large_flat` washer geometries; the
nominal associated fastener diameter is the size key and is not assumed to equal
`hole_diameter`. Plain washers have no thread block. Optional washer edge
chamfers are deferred and are not represented by schema 1.3.

Washer invariants: `hole_diameter < external_diameter` and
`hole_diameter > associated fastener diameter` (the size key). Washers carry no
pitch and no thread object.

### CAD modelling policy

The resolved CAD value is chosen deterministically:

1. an explicit `cad` value, validated against the limits;
2. otherwise a `nominal` value, validated against the limits;
3. otherwise a documented limit policy — the dimension's `cad_policy`, else the
   dataset's `modelling.limit_policy`:
   - `midpoint`: `(min + max) // 2` (floor to the nearest µm);
   - `minimum` or `maximum`: the corresponding limit;
4. otherwise resolution fails with `missing_modelling_decision`.

There is no global assumption that minimum, maximum or midpoint is appropriate.
Every policy-generated value records `source: "policy"` and the policy name in
`modelling`; `cad` and `nominal` record those sources instead.

## Rules

```json
"rules": {
  "length_reference": "from_bearing_face",
  "thread_coverage": ["full", "partial"],
  "partial_thread_length_source": "dataset",
  "length_availability_source": "dataset"
}
```

| Key | Allowed values | Meaning |
|---|---|---|
| `length_reference` | `from_bearing_face`, `including_head`, `overall`, `standard_defined` | measurement convention |
| `thread_coverage` | `full`, `partial` | must equal the union of coverages declared in `lengths` |
| `partial_thread_length_source` | `dataset` only | partial thread lengths must be explicit data |
| `length_availability_source` | `dataset` only | no global length formula |

Nuts and washers have no `rules` object. Rule values are identifiers, never
expressions.

## Provenance and publication

```json
"provenance": {
  "source": {"id": "synthetic-fixture", "description": "Artificial values.", "location": "tests/fixtures/datasets"},
  "verification": {"status": "synthetic"},
  "publication": {"reuse_status": "internal_only", "catalogue_scope": "test_only", "notes": "Never publish."},
  "notes": ["All values are invented."]
}
```

- `verification.status`: `synthetic`, `unverified` or `verified`. A `verified` entry
  must record an ISO `date` and a `verifier`; other statuses must not.
- `publication.reuse_status`: `internal_only`, `restricted` or `permitted`.
- `publication.catalogue_scope`: `test_only`, `development` or `production`.
  - Missing scope defaults to `test_only`.
  - `test_only` is available to internal domain/research tooling and tests, but not
    to the normal development or production application API.
  - `development` is available through the trusted server-side development
    configuration only.
  - `production` is available in development and production only when the dataset
    is independently production-supported. The field never grants production
    eligibility.
  - Unknown or invalid scope values are rejected. A `production` scope on a
    non-production-eligible dataset is rejected.
- A dataset is **production-supported** only when it is both `verified` and
  `permitted` **and** its identity is not synthetic (`system != "SYNTH"`).
- Development visibility of a synthetic dataset is not a production claim.
  Mechanically representative synthetic data is still not normative production data.
- These fields are declarations by the dataset author. Software validation proves
  structural consistency, not the authenticity of a source or the legality of
  redistribution. External evidence must be retained separately.

## Synthetic examples

### Headed fastener with variant and length overrides

```json
{
  "schema_version": "1.2",
  "dataset_id": "synth-headed-9050",
  "dataset_revision": "2026-11-27.1",
  "standard": {"system": "SYNTH", "number": "9050", "part": null, "edition": "2022", "form": null},
  "category": "headed_fastener",
  "units": "mm",
  "thread": {"series": "metric", "direction": "right", "tolerance_class": "6g"},
  "product_grade": "A",
  "modelling": {"limit_policy": "midpoint"},
  "variants": [
    {"head": "cylindrical", "drive": "internal_hex"},
    {"head": "cylindrical", "drive": "hexalobular"}
  ],
  "sizes": [
    {
      "diameter": "6.0",
      "pitch": "1.0",
      "dimensions": {
        "head_height": {"nominal": "6.0"},
        "head_diameter": {"nominal": "10.0"},
        "transition_radius": {"nominal": "0.3"}
      },
      "variant_dimensions": [
        {"variant": {"head": "cylindrical", "drive": "internal_hex"},
         "dimensions": {"drive_recess_across_flats": {"nominal": "5.0"}, "drive_recess_depth": {"nominal": "3.0"}}},
        {"variant": {"head": "cylindrical", "drive": "hexalobular"},
         "dimensions": {"drive_recess_across_flats": {"nominal": "6.0"}, "drive_recess_depth": {"nominal": "3.5"}}}
      ],
      "lengths": [
        {"length": "20", "thread_coverage": ["full"], "dimensions": {"thread_runout": {"nominal": "1.5"}}},
        {"length": "25", "thread_coverage": ["full", "partial"], "threaded_length": "12",
         "variants": [{"head": "cylindrical", "drive": "internal_hex"}]},
        {"length": "30", "thread_coverage": ["full"],
         "variants": [{"head": "cylindrical", "drive": "hexalobular"}]}
      ]
    },
    {
      "diameter": "8.0",
      "pitch": "1.25",
      "variants": [{"head": "cylindrical", "drive": "internal_hex"}],
      "dimensions": {"head_height": {"min": "5.0", "max": "5.6"}, "head_diameter": {"nominal": "13.0"}},
      "lengths": [{"length": "30", "thread_coverage": ["full"]},
                  {"length": "35", "thread_coverage": ["full", "partial"], "threaded_length": "20"}]
    }
  ],
  "rules": {"length_reference": "from_bearing_face", "thread_coverage": ["full", "partial"],
            "partial_thread_length_source": "dataset", "length_availability_source": "dataset"},
  "provenance": {"source": {"id": "synthetic-fixture", "description": "Artificial values."},
                 "verification": {"status": "synthetic"},
                 "publication": {"reuse_status": "internal_only"}}
}
```

### Set screw with point-specific dimensions

```json
{
  "schema_version": "1.2",
  "dataset_id": "synth-set-screw-9020",
  "dataset_revision": "2026-11-27.1",
  "standard": {"system": "SYNTH", "number": "9020", "part": null, "edition": "2018", "form": null},
  "category": "set_screw",
  "units": "mm",
  "thread": {"series": "metric", "direction": "right", "tolerance_class": "6g"},
  "variants": [
    {"point": "flat", "drive": "internal_hex"},
    {"point": "cone", "drive": "internal_hex"},
    {"point": "dog", "drive": "slotted"},
    {"point": "cup", "drive": "internal_hex"}
  ],
  "sizes": [
    {"diameter": "5.0", "pitch": "0.8", "dimensions": {},
     "variant_dimensions": [
       {"variant": {"point": "cone", "drive": "internal_hex"},
        "dimensions": {"point_angle_deg": {"nominal": "90.0"}, "point_diameter": {"nominal": "2.2"}}},
       {"variant": {"point": "dog", "drive": "slotted"},
        "dimensions": {"point_diameter": {"nominal": "2.5"}, "point_length": {"nominal": "1.25"}}},
       {"variant": {"point": "cup", "drive": "internal_hex"},
        "dimensions": {"point_diameter": {"nominal": "2.0"}}}
     ],
     "lengths": [{"length": "8", "thread_coverage": ["full"]},
                 {"length": "10", "thread_coverage": ["full"]}]}
  ],
  "rules": {"length_reference": "overall", "thread_coverage": ["full"],
            "partial_thread_length_source": "dataset", "length_availability_source": "dataset"},
  "provenance": {"source": {"id": "synthetic-fixture", "description": "Artificial values."},
                 "verification": {"status": "synthetic"},
                 "publication": {"reuse_status": "internal_only"}}
}
```

### Nut

```json
{
  "schema_version": "1.2",
  "dataset_id": "synth-nut-9032",
  "dataset_revision": "2026-11-27.1",
  "standard": {"system": "SYNTH", "number": "9032", "part": null, "edition": "2021", "form": null},
  "category": "nut",
  "units": "mm",
  "thread": {"series": "metric", "direction": "right", "tolerance_class": "6H"},
  "variants": [{"geometry": "flanged"}],
  "sizes": [
    {"diameter": "8.0", "pitch": "1.25",
     "dimensions": {
       "width_across_flats": {"nominal": "13.0"},
       "nut_height": {"nominal": "8.0"},
       "flange_diameter": {"nominal": "17.0", "max": "17.0"},
       "flange_thickness": {"nominal": "1.6"}}}
  ],
  "provenance": {"source": {"id": "synthetic-fixture", "description": "Artificial values."},
                 "verification": {"status": "synthetic"},
                 "publication": {"reuse_status": "internal_only"}}
}
```

### Washer

```json
{
  "schema_version": "1.2",
  "dataset_id": "synth-washer-9040",
  "dataset_revision": "2026-11-27.1",
  "standard": {"system": "SYNTH", "number": "9040", "part": null, "edition": "2019", "form": null},
  "category": "washer",
  "units": "mm",
  "variants": [{"geometry": "flat", "form": "A"}],
  "sizes": [
    {"diameter": "8.0",
     "dimensions": {
       "hole_diameter": {"nominal": "8.4", "min": "8.4", "max": "8.62"},
       "external_diameter": {"nominal": "16.0", "max": "16.0"},
       "thickness": {"nominal": "1.6", "min": "1.4", "max": "1.8"}}}
  ],
  "provenance": {"source": {"id": "synthetic-fixture", "description": "Artificial values."},
                 "verification": {"status": "synthetic"},
                 "publication": {"reuse_status": "internal_only"}}
}
```

## Validation summary

The loader refuses, with the dataset id and the exact field path:

- malformed JSON, unsupported schema versions, unknown fields, wrong units;
- invalid standard identity, product grade or thread tolerance class;
- contradictory/non-finite dimensions, more than three decimal places, invalid
  `cad_policy` usage;
- invalid sizes/pitches, pitch ≥ diameter, duplicate sizes;
- physically impossible head/drive or point/drive combinations;
- duplicate variants, variant references not declared by the dataset;
- common dimensions not applicable to every variant, inapplicable overrides;
- missing required dimensions for any variant or length/variant combination;
- ambiguous overrides defined at both variant and length level;
- duplicate lengths, partial coverage without `threaded_length`, thread length
  not shorter than the length, coverage lists that disagree with `rules`;
- washer hole/external/associated-diameter inconsistencies;
- missing/invalid provenance, verification claims without date and verifier;
- missing/invalid `catalogue_scope`, including `production` without independent eligibility;
- duplicate `dataset_id` across a catalogue;
- synthetic datasets in a production catalogue (`load_catalogue(..., production=True)`).

It never evaluates expressions, imports code from data or repairs a value
silently.
