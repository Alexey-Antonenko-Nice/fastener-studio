# Geometry engine (M1.4.1)

## Strategy

Fastener Studio generates geometry **independently**. The investigation of
cq_warehouse, FreeCAD Fasteners Workbench and BOSL2 (M1.3.1) is an engineering
reference only: there is no third-party fastener runtime dependency, no copied
implementation code and no copied dimensional table. Production geometry will be
driven by independently verified, legally reusable data; until that exists all
development uses `SYNTH` fixtures that can never become production-supported.

The generator consumes a typed
[`ResolvedFastener`](../src/fastener_studio/domain/resolved.py) and explicit
[`GeometryOptions`](../src/fastener_studio/geometry/options.py). It never loads a
dataset, resolves or substitutes a standard, or infers a missing dimension.

## Coordinate system and angular orientation

| Property | Value |
|---|---|
| Axis | Z |
| Origin | centre of the bearing face |
| Bearing plane | Z = 0 |
| Head | 0 â‰¤ Z â‰¤ k (`head_height`) |
| Body | âˆ’L â‰¤ Z â‰¤ 0 (`length`, measured from the bearing face) |
| Units | millimetres in CAD; canonical integers are converted explicitly |
| Hexagon orientation | vertices every 60Â° starting at 30Â°; two opposite flats parallel to the YZ plane |
| Width across flats | measured along X and equal to `width_across_flats` |
| Corner extent | Y extent equals the ideal `2s/âˆš3` |

The final solid is never centred and never translated away from the insertion
origin. `from_bearing_face` is the only accepted length reference in this
milestone.

## Thread representation

`ThreadRepresentation` has three stable identifiers: `simplified`, `visual` and
`detailed`. Only `simplified` is implemented; the other two raise
`UnsupportedThreadRepresentation` and are never silently replaced.

Simplified external threads are a cylindrical envelope at the **nominal major
diameter**, not the minor diameter. No helix is created. The envelope is a
representation of the maximum body envelope, not a claim that the whole length is
fully formed thread.

| Coverage | Simplified geometry | Metadata |
|---|---|---|
| `full` | cylinder at the nominal major diameter over the nominal length | `thread_coverage = full`, `threaded_length_mm = L` |
| `partial` | cylinder at the nominal major diameter over the dataset threaded length, then the resolved unthreaded shank diameter | coverage, nominal threaded-region length, threaded and unthreaded lengths, unthreaded diameter |

If the resolved shank diameter equals the nominal diameter, the simplified solids
for full and partial coverage are identical; the semantic difference is preserved
in metadata. The generator never derives a partial thread length from a formula
and never invents a missing shank diameter.

### Shank diameter

The unthreaded shank may be **reduced, equal or enlarged** relative to the nominal
thread major diameter. The generic algorithm requires only that it is positive and
fits inside the bearing face (when one is declared) or the width across flats.
A transition radius, when present, must also fit inside that envelope and the
declared transition envelope. Enlarged shanks create an outward step at the end of
the nominal threaded region; reduced shanks create an inward step. Restrictions
such as "shank equals the nominal diameter" belong to a verified standard dataset,
not to the generic generator.

### Thread metadata semantics

`threaded_length_mm` (and its alias `threaded_region_length_mm`) is the **nominal
threaded region**, not the length of usable fully formed thread. The generator does
not calculate fully formed thread length or incomplete-thread/runout lengths
because the resolved input does not provide enough data; those metadata fields are
`null` and documented as deferred. When a dataset declares a `thread_runout`
dimension it is carried through as `thread_runout_mm`, without converting it into
a fully formed thread length. Visual and detailed thread representations remain
deferred.

## Feature contracts

All numeric inputs are resolved dimensions in micrometres/millidegrees or explicit
options. There are no hidden defaults and no standard-specific formulas.

| Feature | Inputs | Construction | Refusals |
|---|---|---|---|
| Hexagonal head | `width_across_flats`, `head_height` | revolved profile intersected with a deterministic hexagonal prism | missing dimensions |
| Head chamfer | `head_chamfer_angle_deg` (from the top plane; the complementary angle from the axis is `90Â° âˆ’ angle`) | conical segment in the revolved profile; depth derived as `(2s/âˆš3 âˆ’ s)/2 Â· tan(angle)`; top face is the inscribed circle of diameter `s` | angle outside 5â€“80Â°, depth not fitting the available head height |
| Bearing feature | `bearing_face_diameter`, `bearing_face_height` | circular cylinder below the hexagon, part of the overall head height | declared alone, not circular (`diameter â‰¥ s`), not larger than the body, height not below `k` |
| Under-head transition | `transition_radius`, optional `transition_envelope_diameter` | arc in the revolved profile joining the body to the bearing plane | radius that exceeds the bearing face/head or the declared envelope; partial threading without room for the transition |
| End chamfer | `end_chamfer_length`, `end_chamfer_angle_deg` (from the axis) | conical tip in the revolved profile; tip diameter derived | length not shorter than `L`, non-positive tip diameter |
| Body | thread diameter, pitch, coverage, length, shank diameter | cylinder(s) in the same revolved profile | envelope inconsistencies |

The head is built from one rotational profile plus a hexagonal prism, so no fragile
edge-selection fillet is required. Chamfer and transition are part of the profile,
not post-hoc edge operations.

## Validation policy

`geometry/validation.py` measures the finished solid:

- exactly one valid solid and positive volume;
- Z minimum `âˆ’L`, Z maximum `+k`, overall length `L + k`;
- bounding-box width along X equals `s`; Y extent equals `e_ideal`; no X/Y translation;
- threaded body diameter away from chamfers and transition;
- unthreaded shank diameter for partial coverage;
- bearing face diameter at the bearing feature, or the hexagonal bearing plane when absent;
- chamfer surface, top-face diameter, transition diameter and end-chamfer diameter at
  sampled slices;
- STEP export/re-import: one valid solid, preserved bounding box, coordinate system and
  volume within `1e-6` relative tolerance.

Tolerances are explicitly geometric (`1e-6 mm` for bounding boxes, `5e-3 mm` for
sliced surfaces to absorb kernel boolean noise). They are never used to relax exact
domain-level parameter matching.

## Performance observations (M1.4.1)

Measured on the development Windows machine with CadQuery 2.8.0 / OCP 7.9.3.1.1,
median of three runs, tracing enabled for the build step only. These are
observations, not guarantees; CI deliberately contains no hard timing assertions.

| Configuration | Build (s) | Validation (s) | STEP export (s) | STEP size (bytes) | Faces | Peak traced Python memory (MB) |
|---|---|---|---|---|---|---|
| M5x16, full | 0.201 | 0.180 | 0.011 | 62,056 | 20 | 0.07 |
| M6x30, partial | 0.190 | 0.190 | 0.011 | 63,399 | 20 | 0.05 |
| M6x40, partial | 0.191 | 0.197 | 0.011 | 63,340 | 20 | 0.05 |
| M10x60, full | 0.196 | 0.177 | 0.011 | 62,084 | 20 | 0.05 |
| M10x60, partial | 0.193 | 0.193 | 0.011 | 62,084 | 20 | 0.05 |

Simplified construction is well below the one-second development target. Memory
tracing covers Python allocations only; kernel memory is not included.

## Failure model

`geometry/errors.py` defines **seven concrete error classes plus the
`GeometryError` base**, sharing the domain envelope: unsupported component
geometry, unsupported thread representation, missing dimension, inconsistent
dimension, CAD kernel failure, invalid geometry and STEP validation failure. Kernel exception text is not exposed as a public message; the
structured error records only a safe reason class.

## Development and production

Development geometry tests use synthetic `SYNTH` resolved definitions. Synthetic
datasets remain production-ineligible; `require_production=True` refuses them
before geometry. No public geometry endpoint is introduced in M1.4.1. The future
production path must add a verified, permitted dataset and an API/worker entry
point without weakening the eligibility gate.
