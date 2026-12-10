# Geometry engine (M1.4.2; detailed research closed in M1.4.3)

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
| Head | 0 <= Z <= k (`head_height`) |
| Body | -L <= Z <= 0 (`length`, measured from the bearing face) |
| Units | millimetres in CAD; canonical integers are converted explicitly |
| Hexagon orientation | vertices every 60 deg starting at 30 deg; two opposite flats parallel to the YZ plane |
| Width across flats | measured along X and equal to `width_across_flats` |
| Corner extent | Y extent equals the ideal `2s/sqrt3` |

The final solid is never centred and never translated away from the insertion
origin. `from_bearing_face` is the only accepted length reference in this
milestone.

## Shared metric-thread mathematics

`domain/metric_thread.py` is independent of CadQuery, OCP, catalogues and
component families. For explicit nominal diameter `d` and pitch `P` it defines:

```text
H  = sqrt(3) P / 2
d2 = D2 = d - 3H/4              basic pitch diameter
D1 = d1 = d - 5H/4             internal / external basic minor
d3 = d - 17H/12                external design-profile minor
```

The internal basic visual profile uses crest `P/4`, root `P/8`, flanks `5P/16`,
depth `5H/8`, crest `D1`, root `d`. The selected external visual profile uses
crest `P/8`, root `P/4`, flanks `5P/16`, depth `5H/8`, crest `d`, root `d1`.
Both axial-width sets sum to one pitch. These are synthetic engineering
relationships, not a production tolerance dataset or conformity claim.

## Thread representations

`ThreadRepresentation` has three stable identifiers:

| Identifier | Status | Geometry |
|---|---|---|
| `simplified` | implemented; default | cylindrical envelope at the nominal major diameter |
| `visual` | implemented (M1.4.2) | cylindrical envelope with concentric, non-helical annular grooves |
| `detailed` | deferred after completed research (M1.4.3) | rejected with `UnsupportedThreadRepresentation` |

Neither implemented representation is a functional or helical thread. The
generator never silently substitutes one representation for another. Detailed helical generation
was investigated through M1.4.3 and is deferred; it is not supported in the initial public release.

### Simplified

The simplified external thread is a cylinder at the **nominal major diameter**,
not the minor diameter. No helix is created. Metadata records the nominal threaded
region and explicitly marks the result as a non-functional envelope.

### Visual

Visual threads are **concentric annular grooves** revolved with the body. They are
a lightweight visual convention, not ISO/DIN thread geometry, and carry no thread
tolerance, fit or engagement semantics.

The selected external profile is the **basic flat-root 60-degree profile**, derived
from the shared metric-thread module. The axial profile repeats once per actual
resolved pitch:

```text
crest P/8 -> flank 5P/16 -> root P/4 -> flank 5P/16
```

The widths sum to one pitch. The radial depth is `5H/8`, where
`H = sqrt(3) P / 2`; the crest diameter is the nominal major diameter `d`, and the
root diameter is the external basic-profile minor diameter `d1 = d - 5H/4`.
There are no independent depth/width knobs.

| Parameter | Value |
|---|---|
| Pitch | resolved `thread.pitch` |
| Included flank angle | 60 deg |
| Crest width | P/8 |
| Root width | P/4 |
| Each flank, axially | 5P/16 |
| Depth | 5H/8 |
| Root diameter | external basic minor `d1` |
| Crest diameter | nominal major diameter `d` |
| External design minor | `d3 = d - 17H/12` (metadata only; Alternative B deferred) |

The flat-root profile is mathematically complementary to the accepted internal
basic profile in axial width and radial endpoints, subject to phase. It was
selected over the rounded design-root alternative because it is lightweight,
single-revolved-profile, and independently measurable without arc tangency
approximation. The rounded-root candidate is retained as a mathematical research
function; it is not the default visual geometry.

## Reusable external body

`geometry/external_body.py` owns the head-agnostic lower body and external-thread
construction:

- nominal threaded and unthreaded regions;
- smooth shank envelope;
- under-head transition profile;
- optional end-chamfer profile;
- optional bearing cylinder;
- simplified cylindrical thread envelope;
- visual annular-groove profile insertion;
- revolved profile construction.

It receives an explicit `radial_envelope_mm` (the permitted radius of the
bearing/head region) rather than reading a width across flats. The hexagonal
generator supplies `width_across_flats / 2`; a future cylindrical head can supply
its own envelope without changing body geometry. The coordinate convention is
unchanged: Z axis, bearing-face origin, body at `-L <= Z <= 0`.

`geometry/validation.py` exposes `validate_external_body`, which checks the
one-solid invariant, body length, simplified/visual thread envelope, shank,
under-head transition and end chamfer from actual B-rep measurements. Hexagonal
head checks remain in `validate_hex_head_geometry`.

## Smooth-flange hexagonal bolts (synthetic, M1.4.10.1)

The flanged variant reuses the existing external-body, metric-thread,
visual-thread and hexagonal-head construction. It is selected by
`head: "flanged_hex"`, `drive: "external_hex"` and remains in the
`headed_fastener` category.

Coordinate system and dimensions:

- axis is Z; bearing plane is `Z=0`; body is `-L <= Z <= 0`;
- `head_height` is the overall head height including the flange;
- flange occupies `0 <= Z <= flange_thickness`;
- hexagon occupies `flange_thickness <= Z <= head_height`;
- nominal length `L` excludes the head and flange;
- `flange_diameter` must exceed the ideal hexagon corner diameter
  `2 * width_across_flats / sqrt(3)`;
- `flange_thickness` must be positive and smaller than `head_height`.

The flange is an integral solid unioned with the body and the hexagonal head.
Its lower bearing surface is planar. `flange_upper_angle_deg` is measured from
the horizontal bearing plane: zero reproduces the planar annular shoulder;
positive values revolve a conical upper surface from the outer cylindrical rim
toward the axis. The profile is `(0,0) → (Df/2,0) → (Df/2,tf) → (0,z_apex)`.

With `α = flange_upper_angle_deg`, `Rf = flange_diameter/2`,
`Rs = width_across_flats/2`, and `Rc = ideal_corner_radius`:

```text
z_apex   = tf + Rf * tan(α)
z_flat   = tf + (Rf - Rs) * tan(α)
z_corner = tf + (Rf - Rc) * tan(α)
```

The revolved cone is unioned with the hexagonal head and intersected by the
hexagonal prism, producing the characteristic curved cone-to-hex edges. The
head starts at Z=0 internally, so the cone terminates inside the hexagon
without exposing a central shoulder. The usable full-width wrenching height excluding the top chamfer is
`head_height - z_flat - head_chamfer_depth`; it must remain positive. The lower
bound `head_height - z_flat` must clear the chamfer start. The accepted synthetic
head heights after M1.4.10.1.2 are M4 4.2, M6 6.5, M10 10.0, M12 11.5 and
M16 15.0 mm. M8 has no synthetic flange fixture. All M16 wrench-size comparison
specimens use k=15.0 mm. The historical planar regression is M6 × 16 with
k=6.0 mm and a 0° upper angle, preserving the original dimensions and geometry.
The flange must extend beyond the ideal hexagon corners. There is no hidden
fillet, serration or separate washer. An explicit `transition_radius` may still
be used below the bearing plane. The flange fields are not aliases for
`bearing_face_diameter`/`bearing_face_height`.

The standard-family research targets are DIN 6921, ISO 4162, ISO 15071,
ISO 15072 and EN 1665. Their scopes and dimensions are not assumed
interchangeable, no normative tables or drawings are reproduced, and the
fixture is synthetic, internal-only and not production eligible. Serrations
and flange nuts are deferred; M1.4.10.2 added smooth-flange nuts. M1.4.10.2.1 supplies the missing M8 nut top/bore entrance chamfers, adds M8 flange bolts, and corrects assembly orientation: the nut is rotated 180° about X and its bearing plane placed at Z=-g, so bolt and nut bearing faces oppose each other.

M8 flange-nut correction: the previous fixture simply omitted the optional
top chamfer and bore-entrance dimensions; the generator was not at fault. The
corrected M8 fixture declares top chamfer 0.4 mm radial × 0.4 mm axial and
upper/lower bore entrances Ø7.4 × 0.4 mm. Actual B-rep sections confirm both the
external top cone and open entrance cones. All representative flange-nut
fixtures now declare both features; absence remains supported for deliberately
plain regression cases.

Ordinary nut series are not interchanged with flange nuts: traditional DIN 934
uses M10=17/M12=19 mm, while ISO 4032 uses M10=16/M12=18 mm; DIN 6923 and EN 1661
flange-nut references differ as well. The synthetic flange-nut fixture keeps its
explicit M6=10, M8=13, M10=16, M12=18 and M16=24 mm series without deriving them
from diameter.

Wrench sizes remain explicit: M6 10, M8 13, M10 16, M12 18 and M16 24 mm. These
are synthetic series values, not a nominal-diameter mapping and not normative
claims. Ordinary ISO/DIN nut series are documented separately and are not
interchanged with flange-nut dimensions.

Assembly orientation: for a clamped thickness `g`, rotate the nut 180° about X
through the origin, then translate `-g` in Z. The bolt bearing plane remains
Z=0 and faces −Z; the rotated nut bearing plane is Z=−g and faces +Z. The nut
outer end is at `-g-m`; the bolt distal end remains `-L`.

Corrected assembly placement in M1.4.10.2.1: M6 and M8 use g=6 mm; M16 uses
g=12 mm. Nut bboxes are Z=-14…-6 (M6/M8) and -28…-12 (M16); distal protrusions
are 6 mm, 6 mm and 12 mm respectively. Bolt bearing normals are −Z; rotated nut
bearing normals are +Z.

The maximum observed flange-nut generation time (5.64 s) was the M4 visual-thread
specimen; no material performance issue is demonstrated.

Standard-series research note: DIN 6921, EN 1665, ISO 4162, ISO 15071,
ISO 15072 and JIS B 1189 identify related families but are not interchangeable.
Published/retail references accessible during this task show M16 across-flats
values around 24 mm for DIN 6921/EN 1665 and ISO 15071, while the asserted 21 mm
and 22 mm values for those particular series could not be confirmed. The 21/22/24
specimens are therefore explicitly synthetic geometry comparisons, not normative
claims. References consulted: Fabory DIN 6921 product data
<https://www.fabory.com/fr_BE/p/69211160055/generatePdf>; SANS/ISO 15071 gauging
extract <https://libraries.tut.ac.za/tutsabs/auth/documents/SANS1700-7-11(looseleaf).pdf>;
EN 1665 extract <https://bolt.msk.ru/standards/DIN%20EN%201665.pdf>; JIS B 1189
reference <https://boltport.com/standards/jis-b-1189/>. These external sources are
context only, not copied dimensional tables.

Cache compatibility: the implementation is additive. Existing `hex` selections
resolve through the unchanged branch and retain their canonical cache identity;
no generator compatibility revision was incremented. The new synthetic dataset
has its own dataset identity and revision (`synth-flange-hex-9090`,
`2026-12-05.2`; comparison datasets `-wrench-9091`/`-9092`), so no old
artifact can satisfy a flanged selection. The
synthetic fixture is not production eligible and is absent from the production
catalogue/API; public exposure is deferred to M1.4.10.4.

## Cylindrical socket-head cap screws (synthetic)

`geometry/socket_head.py` adds an independent synthetic cylindrical socket-head
generator. It reuses `build_external_body` and `validate_external_body`; it does not
duplicate the external-thread, shank, transition or end-chamfer construction.

The head is a revolved cylinder of resolved `head_diameter` and `head_height`.
Optional top and lower external chamfers are defined by explicit radial and axial
extents (`head_top_chamfer_*`, `head_lower_chamfer_*`), not by an angle alone. The
lower chamfer reduces the bearing-region radius passed to the body builder.

The internal regular-hexagonal socket uses the existing resolved
`drive_recess_across_flats` and `drive_recess_depth`. Its orientation matches the
hex-head convention: vertices at 30 degrees plus 60-degree increments, so opposing
flats are parallel to the YZ plane and the across-flats width is measured along X.
The ideal socket across-corners diameter is `2 · s_socket / sqrt(3)`. The socket
opens at `Z = k` and has a **planar synthetic bottom** at `Z = k − depth`; no
drilling cone, broach detail or manufacturing runout is modelled.

An optional socket entrance chamfer is a conical cut defined by an explicit opening
diameter and axial depth. The cone terminates just inside the socket inscribed
radius (`s_socket/2 - 1 µm`), not at the circumscribed corner radius; this avoids a
circular shoulder at the bottom of the entrance chamfer and lets the cone intersect
the six hexagonal walls without a secondary recess. Its opening must remain inside
the top face rim and must not break the external head wall. Optional external head chamfers must not overlap
axially and must retain positive bearing-region and top-face material.

The generator rejects missing socket dimensions, oversized socket widths, depths
that reach or cross the bearing plane, insufficient radial walls/rims, overlapping
head chamfers and invalid entrance dimensions with structured geometry errors.
Synthetic socket-head definitions use schema 1.3; schema 1.2 remains accepted for
existing datasets.

## Plain washers (synthetic)

`geometry/washer.py` implements one independent generator for plain circular
washers with an open concentric clearance hole. Existing classification
`flat` is the normal series and `large_flat` is the large series; no second
generator or duplicate classification is introduced. Spring, split, toothed,
spherical and other specialized washer forms are rejected.

The washer coordinate convention is:

- Z is the washer axis;
- the origin is the centre of the lower bearing plane;
- the lower bearing plane is `Z = 0`;
- the upper bearing plane is `Z = thickness`;
- the washer occupies positive Z.

The solid is constructed as a revolved rectangular annular profile and is never
translated after construction. Required dimensions are `external_diameter`,
`hole_diameter` and `thickness`; the nominal associated fastener diameter is
selection metadata and is not assumed to equal the hole diameter.

For the unchamfered washer the independent volume reference is:

`V = π · thickness · (outer_diameter² − inner_diameter²) / 4`

The validator checks one valid solid, the outer/inner diameters from actual
cylindrical faces, the open concentric bore, exact thickness and bearing faces,
the insertion coordinate frame and analytical volume agreement. A filled,
eccentric or translated bore fails validation.

Plain washers have no thread. `GeometryOptions` with the default `simplified`
value is accepted for compatibility, but metadata records the thread
representation as `not_applicable`; explicit `visual` or `detailed` requests are
rejected. Optional washer edge chamfers are **deferred**; explicitly supplied
unsupported washer dimensions are rejected rather than ignored.

## Hexagonal nuts (synthetic)

`geometry/hex_nut.py` implements one generator for normal (`hex`) and thin
(`thin_hex`) nuts. Coordinates are: Z axis, origin at the centre of the lower
bearing plane, lower plane `Z = 0`, upper plane `Z = nut_height`, positive Z.
The hexagon uses vertices at 30° + 60° steps; width across flats is measured
along X and the ideal corner extent along Y.

The external blank is the intersection of a regular-hexagonal prism with a
revolved envelope. Optional upper/lower external chamfers use explicit radial
and axial extents. For nominal major diameter `D` and resolved pitch `P`, the
basic internal minor diameter is:

`H = sqrt(3) P / 2`, `D1 = D - 5H/4 = D - 5 sqrt(3) P / 8`.

The simplified internal thread is a concentric through-bore at this basic minor
diameter `D1`. It is a CAD representation policy, not a tap-drill or tolerance
dimension. The visual internal thread uses the same basic profile, non-helically:
crest width `P/4`, root width `P/8`, each flank axial width `5P/16`, radial depth
`5H/8`, internal crest diameter `D1`, internal root diameter `D`. The widths sum
to one pitch. Its phase starts with a crest flat at the visual-region start, so
it meets the minor-diameter tail and unthreaded entrance region without a radial
step. After the last complete period, the residual region is a minor-diameter
cylindrical tail; no partial grooves are generated. The visual region is reduced
by explicitly declared bore entrance chamfers; if a complete period cannot fit,
the structured short-region error is raised.

Optional upper/lower bore entrance chamfers are conical cuts based on the basic
minor bore radius and explicit opening diameter/depth. External and internal
feature intersections are checked for positive remaining wall and positive
bearing areas. No hidden defaults or normative data are used. Synthetic schema
1.4 dimensions are documented in DATASET_SCHEMA.md.

### Smooth-flange hexagonal nuts (synthetic, M1.4.10.2)

The existing `flanged` nut classification is now generative. The nut remains
one solid with the lower bearing plane at `Z=0`, overall height `m`, coaxial
bore, and hexagon orientation matching normal/thin nuts.

The accepted analytical flange profile is reused in the nut builder:
`(0,0) → (Rf,0) → (Rf,tf) → (0,z_apex)`, where
`z_apex = tf + Rf tan(alpha)`, `z_flat = tf + (Rf - s/2) tan(alpha)`, and
`z_corner = tf + (Rf - e/2) tan(alpha)`. It is unioned with the hexagonal blank
and the bore is subtracted afterwards, so the cone-to-hex intersection is
formed by the same analytical construction used by the accepted flange bolt.

`flange_diameter`, `flange_thickness` and `flange_upper_angle_deg` are
explicit. Zero angle gives a planar flange; 20° is the characteristic synthetic
value. Overall `nut_height` includes the flange. The effective full-width
wrenching height excluding the top chamfer is
`nut_height - z_flat - nut_top_chamfer_axial`. The flange must enclose the ideal
hexagon corners, leave positive wrenching height, and remain below the top
chamfer.

The ordinary nut lower external chamfer is rejected when `flanged` is selected,
because a flange has its own lower bearing rim; requested geometry is not
silently removed. The frontend/API remain deferred to M1.4.10.4. No shared
helper was extracted during this milestone: the bolt flange path is
already accepted and unchanged, and duplicating the small analytical profile
inside the nut builder avoided any regression risk. The shared contract and
formula are documented here so a later refactor can be verified against both
bolt and nut B-reps.

Internal threads retain the existing simplified basic-minor bore and the
accepted visual non-helical internal profile. Lower and upper bore entrance
cones open through the bearing planes and are checked against available wall
thickness. Serrations and detail helical threads are outside this milestone.

Standard-family context: DIN 6923, ISO 4161, ISO 10663 and EN 1661 identify
smooth and serrated flange-nut families; they are not assumed dimensionally
equivalent. Only smooth synthetic geometry is implemented. No normative tables
or drawings are reproduced.

## Set screws (synthetic)
### Synthetic flat-point correction (M1.4.8.3)

The synthetic `SYNTH 9080` / `SYNTH 9081` flat-point variants use a broad
distal contact face (0.8 × nominal diameter) with a 45° peripheral chamfer
(0.1 × nominal diameter axial extent). This is an explicitly synthetic
illustration of the intended flat family, not a DIN/ISO dimensional claim.
Flat construction is unchanged.

M1.7.2 corrects only the synthetic cone-point tip. The generator already used
the correct truncated-cone formula `h=(Db-dt)/(2·tan(α/2))`; the fixture tip was
too large (~0.67d), producing a chamfer-like point. Cone points now use a finite
tip at **0.10d**, base `Db=d`, and a **90° included angle**, giving
`h=0.45d`. M6×12 therefore changes from a 3.2 mm tip / 1.4 mm height to a
0.6 mm tip / 2.70 mm height. Overall nominal length still includes the point.
Dataset revisions are `2026-12-07.1` (9080) and `2026-12-07.2` (9081), changing
cache identities. No ISO/DIN conformity is claimed.


`geometry/set_screw.py` builds headless set screws with flat, cone, dog or cup
points and either an internal-hex or a slotted drive. Coordinates: Z axis, drive entrance at `Z=0`,
tip at `Z=-L`, body in negative Z.

The external blank is a continuous revolved profile with an explicit drive-end
chamfer, simplified or basic flat-root visual thread region, and point-specific
termination. Four points are supported on one construction path:

- flat: flat distal face with a short radial transition;
- cone: truncated or sharp conical point from the resolved angle/tip diameter;
- dog: intentional reduced-diameter cylindrical extension with a shoulder;
- cup: external conical termination plus a concentric conical cup cavity and a
  narrow positive annular contact face at `Z=-L`; cup depth is consistent with
  opening and included angle, and socket/cup axial web must remain positive.

Slotted drives use one flat-bottom cutter wider than the head diameter with a numerical overshoot at both open ends; the slot intentionally intersects the external visual thread surface. The socket uses six planar walls, deterministic orientation, optional entrance
cone terminating inside the inscribed radius, and a flat bottom. The socket is
checked against the actual threaded envelope; the cup and socket must not form a
communicating cavity. Visual grooves now start immediately below the drive-end chamfer and cover the
socket region wherever positive wall material remains; socket depth alone is not
an exclusion. Grooves stop before the point transition. All models are synthetic; no ISO/DIN conformity or locking claim.

## Rounded button-head socket screws (synthetic, M1.4.11.1)

`geometry/button_head.py` implements a synthetic rounded button-head fastener
for `head=button`, `drive=internal_hex`. The lower body and external thread reuse
`geometry.external_body`; the socket and entrance geometry reuse the validated
cylindrical socket-head conventions.

The rotationally symmetric head profile is:

1. a short full-diameter cylindrical rim from `Z=0` to `Z=button_rim_height`;
2. one **exact quarter-ellipse arc** crown tangent to the rim vertically and to
   the plateau horizontally;
3. a compact flat top plateau of `head_top_plateau_diameter` at
   `Z=head_height`.

The crown is constructed with an OCP exact elliptical edge
(`Edge.makeEllipse`) and revolved as one continuous `REVOLUTION` face. It is not
a polyline, a sequence of conical faces, or a hemisphere. The complete corrected
M6 B-rep has one crown face, 16 faces and 33 edges; the earlier 48-station
sampled profile had 50 cone faces, 63 faces and 127 edges. The plateau is only as
large as the socket entrance plus a positive material margin.

The internal regular-hexagonal socket starts at the plateau and has a planar
bottom. Its optional entrance cone terminates inside the inscribed socket radius,
preventing a circular shoulder. The socket must fit inside the plateau, leave
positive material below the bottom and retain positive crown/socket wall.

Coordinate convention is unchanged: axis Z, bearing plane Z=0, head positive Z,
body negative Z, nominal length excludes the head. The synthetic fixture is
`synth-button-9095`, revision `2026-12-05.6` (development-only, production-ineligible). It is intentionally
registered in the development catalogue/API support maps and unified worker path;
production catalogue exposure remains unavailable. Public graphical integration
uses the existing Hex socket screws family.

Standard-family context: ISO 7380-1 covers hexagon socket button head screws
without a collar. ISO 7380-2 covers button head screws **with a collar**, product
grade A, with reduced loadability due to the head design; ISO 7380-2:2022 is the
current ISO edition, while older national adoptions/editions exist. The two parts
are distinct and are not assumed dimensionally equivalent. The standard family
uses a bearing-face length reference, a maximum head diameter and overall head
height, an internal hexagon socket width/depth, and M3–M16 thread context. These
are qualitative family facts only; no ISO table or drawing is reproduced and all
fixture dimensions are synthetic. Relevant public references include
[ISO 7380-2](https://www.iso.org/ru/standard/78700.html) and the
[ISO 7380 supplier summary](https://www.norelem.hu/en/Product-overview/Flexible-standard-component-system/07000/Nuts-screws-washers-securing-elements/Button-head-screws-EN-ISO-7380/Hexagon-socket-button-head-screws-EN-ISO-7380-1-Form-A/p/agid.18464).
Secondary supplier pages were used only for family context and are not treated
as normative dimensional sources.

## Integral flanged button-head socket screws (synthetic, M1.4.11.2)

`head=flanged_button`, `drive=internal_hex` extends the rounded button-head
generator with an integral circular collar. The complete head is one revolved
profile:

- collar from `Z=0` to `Z=flange_thickness`, with planar bearing face,
  cylindrical outer boundary and planar upper annulus;
- cylindrical crown rim from collar top to
  `Z=flange_thickness + button_rim_height`;
- the same exact quarter-ellipse crown used by the standard button head;
- compact flat top plateau at `Z=head_height`.

`head_height` is the overall height including the collar. The nominal bolt
length still excludes the whole head. The collar and crown are one integral
solid: the socket may descend through the collar top into the collar interior,
provided its planar bottom remains strictly above the bearing plane. The
remaining material is validated across the complete envelope. Collar diameter
must exceed crown diameter.

The fixture is `synth-flanged-button-9096`, revision `2026-12-05.2`, synthetic
and production-ineligible. It is not exposed through the public catalogue, API,
worker endpoint and mock frontend; production catalogue exposure remains
unavailable. The existing Hex socket screws family exposes cylindrical, button
and flanged button forms through one graphical head-form selector.
ISO 7380-2 is the standard-family context (integral collar, product grade A,
reduced loadability); no ISO table or drawing is reproduced. The corrected
overall head heights are M3 1.65, M4 2.2, M5 2.75, M6 3.3, M8 4.4, M10 5.5 and
M12 6.6 mm. The flanged simplified topology is 18 faces / 36 edges, exactly two
faces more than the standard button head (16 / 33): the collar contribution.

## Serrated flange research (closed, deferred)

Experimental serrated flange geometry is recorded separately in
[`docs/research/SERRATED_FLANGE_FEASIBILITY.md`](research/SERRATED_FLANGE_FEASIBILITY.md).
The accepted research convention is additive protruding teeth: nominal bearing plane
Z=0, material roots at Z=0, crests at Z=-h, with a smooth inner annular mating surface
preserved. Subtractive recessed teeth were rejected. No serrated geometry, schema,
dispatch or application code is implemented. Smooth-flange bolts/nuts are integrated in the development catalogue, unified generator, worker/API and mock configurator; serrated production integration remains deferred.

## Countersunk screws (synthetic)

`geometry/countersunk_head.py` builds flat countersunk screws with slotted,
generic cross-recessed and internal-hex drives. Coordinates: Z axis, origin at
the centre of the upper mounting plane, `Z=0`; the tip is at `Z=-L`; the head
extends to `Z=-k`; the below-head body length is `L-k`. Length is explicitly
including-head.

For head diameter `Dk`, junction diameter `dj`, included countersink angle
`alpha` and head height `k`:

```text
h_cone = (Dk - dj) / (2 tan(alpha/2))
h_rim  = k - h_cone
```

A zero rim is allowed; negative rim is rejected. The head is one revolved
profile, not a separate generator per drive. The external body is built in its
normal below-head frame and translated to `Z=-k`.

Drive approximations:

- slotted: a full-width slot whose declared length reaches the head diameter and
  whose cutter has only a numerical end overshoot;
- Phillips: tapered cross with four primary arms and a reduced bottom span;
- Pozidriv: tapered primary cross plus distinct diagonal secondary features;
- internal hex: reusable six-wall socket with optional conical entrance;
- hexalobular: 72-point smooth polar six-lobe approximation.

Representative fixtures require a finite rim and a junction diameter equal to the
adjacent body diameter. The countersunk generator uses a sharp cone-to-body
junction and rejects an under-head transition radius, whose cylindrical-head arc
would create an annular bead. The complete blank is exported as one manifold
solid, not a Compound wrapper. Tip chamfers are explicit, never hidden defaults.

Simplified external threads remain nominal major-diameter cylinders. Visual
threads reuse the basic flat-root external profile and existing planner. Drive
depths are checked against the actual tapering head envelope and positive
remaining material. Synthetic only; no ISO/DIN conformity.

## Scalability range (synthetic verification)

The geometry engine is dimension-driven with no minimum or maximum nominal-diameter
table. Synthetic resolved-model probes cover M1, M1.2, M2.5, M16 and M36 for all six
families, with fractional diameters preserved in integer micrometres. M24 was an
exploratory standalone probe and one supplementary simplified sample; it is not in
the automated CAD matrix. This is an
engine-range verification, not evidence that any standard dataset covers those sizes.
Actual CAD stress specimens completed 100, 200 and 400 visual periods with one closed manifold solid each; 401 remains structurally rejected. The 400-period visual limit, 0.1 µm union overlap, 1 µm socket-cone inset, 2 µm
section slab and absolute validation tolerances were preserved; no tolerance was
inflated for small sizes. M1.5 (STEP generation service) remains future work.

## Construction algorithm

One continuous revolved profile contains the entire body, including all visual
grooves. The head is a separate revolved profile intersected with a deterministic
hexagonal prism. The two solids are unioned.

- The lower profile is built as a single `cq.Wire` from line and arc edges and
  revolved once. Straight runs (including hundreds of groove vertices) are not a
  deep chain of workplane operations; this keeps construction O(grooves) and avoids
  CadQuery parent-chain recursion.
- The upper head profile is also a single wire, intersected with the hex prism.
- A tiny axial overlap (0.1 um) inside the head volume makes the lower/upper union
  robust without changing the visible envelope.
- There is one Boolean union of lower and upper geometry; visual grooves are
  profile segments, not one Boolean cut per groove.

The head, bearing feature, under-head transition, shank, end chamfer, coordinate
conventions, errors and STEP validation are shared with the simplified generator.

## Groove placement and termination

Visual grooves occupy only the nominal threaded region:

- start at the end of the requested end chamfer (`-L + end_chamfer_length`);
- end at the nominal threaded-region top (`-L + threaded_length`), capped at the
  start of the under-head fillet (`-transition_radius`) when one exists;
- full coverage uses the nominal body length; partial coverage uses the
  dataset-provided threaded length;
- no groove is placed in the nominal unthreaded region, in the end chamfer, or
  through the under-head fillet.

The first groove begins after a crest flat at the region start. Groove centers are
`P/2`-independent: the first root center is
`region_start + P/8 + 5P/16 + P/8 = region_start + 0.5625P` and subsequent roots are one pitch apart.
Any remaining region length is a final crest flat. If that tail would be shorter
than 2% of a pitch and at least two grooves exist, one period is merged into the
tail so a sliver crest is not created. The adjustment is deterministic and
recorded as `visual_tail_adjusted = true` plus
`visual_tail_policy = "merge_one_period_when_tail_below_2_percent_pitch"`; the
resulting tail length and groove count are also recorded.

`thread_runout` is **not applied** to visual groove placement. The visual profile
is non-functional, and the resolved runout dimension does not define a complete
visual termination policy. The value is carried in metadata, and
`visual_runout_policy` records that it is metadata-only. This is not an assumption
that runout is zero; it is an explicit visual modelling decision.

### Short regions

A visual region shorter than one pitch cannot contain a complete recognizable
groove and raises `VisualThreadRegionTooShort`; it does not fall back to
simplified. Exactly one pitch, non-integer pitch counts, a large end chamfer, a
short unthreaded shank and a large transition radius are all handled
deterministically; the generator never removes a requested feature to obtain a
solid.

## Shank diameter

The unthreaded shank may be **reduced, equal or enlarged** relative to the nominal
thread major diameter. The generic algorithm requires only a positive diameter
that fits inside the bearing face (when declared) or the width across flats, plus a
compatible transition radius/envelope. Reduced and enlarged shanks create inward
and outward steps at the end of the nominal threaded region. A standard-specific
equal-diameter rule belongs to the verified dataset, not the generator.

## Thread metadata

`threaded_length_mm` (alias `threaded_region_length_mm`) is the **nominal threaded
region**, not the length of usable fully formed thread. The generator does not
calculate fully formed thread length or incomplete-thread/runout length because
the resolved input is insufficient; those fields are `null`. A declared
`thread_runout` is carried as `thread_runout_mm`.

Visual metadata additionally records:

`visual_groove_count`, `visual_groove_pitch_mm`, `visual_groove_depth_mm`,
`visual_root_diameter_mm`, `visual_crest_diameter_mm`, `visual_crest_width_mm`,
`visual_root_width_mm`, `visual_flank_axial_mm`,
`visual_included_flank_angle_deg`, `visual_region_start_mm`,
`visual_region_end_mm`, `visual_region_length_mm`,
`visual_first_groove_center_mm`, `visual_last_groove_center_mm`,
`visual_tail_length_mm`, `visual_tail_adjusted`, `visual_tail_policy`,
`visual_max_grooves`, `visual_profile_policy`, `visual_runout_policy`,
`non_helical = true`, `functional_thread = false`.

Simplified metadata has the same keys with `null` visual values, plus
`thread_envelope = "nominal_major_diameter"`.

## Feature contracts

All numeric inputs are resolved dimensions in micrometres/millidegrees or explicit
options. There are no hidden defaults and no standard-specific formulas.

| Feature | Inputs | Construction | Refusals |
|---|---|---|---|
| Hexagonal head | `width_across_flats`, `head_height` | revolved profile intersected with a deterministic hexagonal prism | missing dimensions |
| Head chamfer | `head_chamfer_angle_deg` (from the top plane; complement from the axis is `90 deg - angle`) | conical segment in the revolved profile; depth derived as `(2s/sqrt3 - s)/2 · tan(angle)`; top face is the inscribed circle of diameter `s` | angle outside 5-80 deg, depth not fitting the available head height |
| Bearing feature | `bearing_face_diameter`, `bearing_face_height` | circular cylinder below the hexagon, part of the overall head height | declared alone, not circular (`diameter >= s`), not larger than the body, height not below `k` |
| Under-head transition | `transition_radius`, optional `transition_envelope_diameter` | arc in the revolved profile joining the body to the bearing plane | radius that exceeds the bearing face/head or the declared envelope; partial threading without room for the transition |
| End chamfer | `end_chamfer_length`, `end_chamfer_angle_deg` (from the axis) | conical tip in the revolved profile; tip diameter derived | length not shorter than the nominal threaded region, non-positive tip diameter |
| Body | thread diameter, pitch, coverage, length, shank diameter | cylinder(s) and visual grooves in the same revolved profile | envelope inconsistencies |

The ideal corner diameter `e_ideal = 2s/sqrt3` is a derived geometric quantity for an
ideal regular hexagon, **not** a standard-defined minimum width across corners.
Schema 1.2 does not accept a standard corner-limit dimension; retaining and
validating one is deferred until a verified dataset needs it. Metadata records
`ideal_corner_diameter_basis` and `standard_minimum_corner_limit_mm: null`.

## Validation policy

`geometry/validation.py` measures the finished solid:

- exactly one valid solid and positive volume;
- Z minimum `-L`, Z maximum `+k`, overall length `L + k`;
- bounding-box width along X equals `s`; Y extent equals `e_ideal`; no X/Y translation;
- simplified: threaded body diameter away from chamfers and transition;
- washer: outer/inner diameters from cylindrical faces, open concentric bore,
  thickness, bearing faces, insertion frame and analytical volume;
- socket-head: cylindrical head diameter/height, internal socket across flats
  and across corners, socket depth and closed bottom, external head chamfers,
  socket entrance opening, and positive wall/rim material;
- visual: crest diameter, root diameter, B-rep root-band count, adjacent-root pitch,
  and absence of root bands outside the permitted visual region;
- unthreaded shank diameter for partial coverage;
- bearing face diameter, or the hexagonal bearing plane when absent;
- chamfer surface, top-face diameter, transition diameter and end-chamfer diameter at
  sampled slices;
- STEP export/re-import: one valid solid, preserved bounding box, coordinate system and
  volume within `1e-6` relative tolerance.

Tolerances are explicitly geometric (`1e-6 mm` for bounding boxes, `5e-3 mm` for
sliced surfaces to absorb kernel boolean noise). They never relax exact domain-level
parameter matching. Visual validation reads actual cylindrical B-rep faces, not
only generator metadata.

## Complexity limit

The number of visual grooves scales with the available visual region divided by
pitch. Measured on the development machine:

| Configuration | Grooves | Build time | Faces |
|---|---:|---:|---:|
| M10x60 full | 39 | 0.26 s | 176 |
| M10x300 full | 199 | 0.85 s | 816 |
| M10x600 full | 399 | 2.06 s | 1,616 |
| M10x1,200 full | 799 | rejected by the budget | - |

`MAX_VISUAL_GROOVES = 400` is therefore an explicit, measured budget: ordinary
fasteners stay well below it, 399 grooves remain around two seconds, and larger
synthetic requests raise `VisualThreadComplexityExceeded` rather than consuming
unbounded kernel time. The limit is never applied by silently truncating grooves.

## Performance observations (M1.4.2)

Median of three runs, Windows development machine, CadQuery 2.8.0 / OCP 7.9.3.1.1;
memory tracing covers Python allocations only. These are observations, not
guarantees; CI contains no hard timing assertions.

| Configuration | Build (s) | Validation (s) | STEP export (s) | STEP bytes | Faces | Grooves | Peak traced Python memory (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4x12 full simplified | 0.093 | 0.169 | 0.010 | 55,533 | 17 | - | 0.19 |
| M4x12 full visual | 0.132 | 0.230 | 0.034 | 217,581 | 81 | 16 | 0.05 |
| M6x30 partial simplified | 0.116 | 0.178 | 0.010 | 62,227 | 20 | - | 0.04 |
| M6x30 partial visual | 0.166 | 0.271 | 0.032 | 203,997 | 76 | 14 | 0.04 |
| M10x60 full simplified | 0.134 | 0.184 | 0.010 | 62,087 | 20 | - | 0.03 |
| M10x60 full visual | 0.257 | 0.341 | 0.075 | 457,442 | 176 | 39 | 0.07 |
| M10x60 partial simplified | 0.127 | 0.191 | 0.011 | 62,081 | 20 | - | 0.03 |
| M10x60 partial visual | 0.201 | 0.304 | 0.044 | 254,745 | 96 | 19 | 0.04 |

Visual STEP files are larger because each groove adds B-rep faces; ordinary visual
construction remains well below one second.

## Failure model

`geometry/errors.py` defines **nine concrete error classes plus the
`GeometryError` base**, sharing the domain envelope: unsupported component
geometry, unsupported thread representation, missing dimension, inconsistent
dimension, visual thread region too short, visual thread complexity exceeded, CAD
kernel failure, invalid geometry and STEP validation failure.

## Development and production

Development geometry tests use synthetic `SYNTH` resolved definitions. Synthetic
datasets remain production-ineligible; `require_production=True` refuses them
before geometry. No public geometry endpoint is introduced. The future production
path must add a verified, permitted dataset and an API/worker entry point without
weakening the eligibility gate. Detailed helical representation remains deferred. The completed
research and its verification principles are recorded in
[research/HELICAL_THREAD_FEASIBILITY.md](research/HELICAL_THREAD_FEASIBILITY.md).
The socket-head generator is synthetic-development-only; `data/datasets` remains
empty and no public socket-head endpoint exists.

## External helical generator (research-only, M2.2)

The isolated package `geometry/helical/` implements the accepted refined-D and E5
external-thread constructions for synthetic research specimens. It is not connected to the
catalogue/API, not exposed as Detailed, and does not alter Simplified or Visual behavior.
See `docs/research/HELICAL_EXTERNAL_GENERATOR_PHASE2.md` for the contract, validated region,
fractional/small-pitch limitations and tests.

M2.2.2 applies a narrowly scoped +0.002 mm root-core offset only to M16/P2 E5
construction to eliminate defective root-cylinder fusion topology. It does not alter
Simplified or Visual geometry or the application API.

## Complete reference bolt (research-only, M2.3.1)

An isolated M6 ordinary hex-head reference bolt combines the accepted head/bearing/transition
construction with a refined-D helical body, under-head geometric runout and the resolved
40-degree end chamfer. It is not connected to the catalogue/API and is not exposed as
Detailed. See `docs/research/HELICAL_REFERENCE_BOLT_PHASE2.md`.

## Partially threaded reference bolts (research-only, M2.3.2)

The isolated complete-bolt entry point now supports full and partial ordinary hex-head
coverage. Partial threads use a resolved smooth shank and a geometric shank/thread
termination. Only the primary M6/P1×30 partial specimen currently has accepted STEP and
preview evidence; Detailed remains unavailable through the application. See
`docs/research/HELICAL_PARTIAL_BOLTS_PHASE2.md`.

### Partial-thread stabilization (M2.3.2.1)

Bounded interface investigation found no common correction for the non-primary partial
specimens: M6×40 and M10×50 E5 develop preview interface boundaries; M5×25 E5 already has
isolated E5 seam boundaries; M5×20 D has a STEP volume discrepancy; M5×25 D fails isolated
sewing. The accepted partial domain remains M6/P1×30 b15. See
`docs/research/HELICAL_PARTIAL_BOLTS_PHASE2.md`.

### Continuous-core feasibility (M2.3.2.2, rejected)

A bounded continuous revolved-core + helical-band alternative did not produce a valid
thread/core fusion for M6×30/M6×40 and is rejected. The accepted partial-thread domain
remains M6/P1×30 b15. See `docs/research/HELICAL_PARTIAL_BOLTS_PHASE2.md`.

### Partial-thread supported-domain closure (M2.3.2.3)

The partial-thread research phase is closed. Only the M6/P1×20 full reference and the
M6/P1×30 b15 primary partial are fully verified. M6/P1×40 b18 is native/STEP valid but
preview-unsupported; M5/P0.8×25 E5 has isolated seam defects; M5/P0.8×20 D fails STEP
volume comparison; M5/P0.8×25 D fails isolated sewing. Continuous-core band/core fusion
was unsuccessful in bounded testing. The public catalogue is not hard-coded to M6×30, but
Detailed remains unavailable through the application. Future work is split between robust
B-rep termination/E5 seams and independent parametric mesh generation with STEP
consistency checks.

### Smooth flanged full-thread integration (M2.3.3)

An isolated flanged entry point combines the existing smooth integral-flange/hex-head
construction with the validated refined-D external thread. The M6/P1×20 full reference and
M8/P1.25×20 additional specimen pass native, STEP and preview. The flange/head region is
exactly shared with Simplified/Visual. Partially threaded flange integration, serrated
flanges and flanged nuts are not implemented, and Detailed remains unavailable through the
application.

### Flanged research closure (M2.3.3.4)

M6/P1×20 full smooth flanged is fully accepted. M8/P1.25×20 is rejected: SolidWorks imports
it hollow despite valid OCCT geometry, STEP and preview. F3 imports solid but replaces the
R0.3 fillet; F5 and F6 do not provide a satisfactory fillet-preserving alternative. The M8
issue is deferred to dedicated cross-kernel termination/topology research. Detailed remains
unavailable through the application.

### Cylindrical socket-screw full-thread integration (M2.3.4.1)

An isolated cylindrical-head/internal-hex socket entry point combines the accepted simplified
socket head/recess with the validated refined-D thread. M6/P1×20 full passes native, STEP and
preview; independent SolidWorks acceptance is pending. The socket head region is exactly
shared with Simplified/Visual. Partially threaded, button-head, flanged-button and
countersunk socket screws are out of scope; Detailed remains unavailable through the
application.

### Standard button-head socket full-thread integration (M2.3.4.2)

The isolated socket-screw entry point also supports the standard non-flanged button head,
reusing the accepted exact elliptical crown and internal hex recess. M6/P1×20 and M6/P1×16
full are independently accepted in SolidWorks after all thirteen manual checks. The
cylindrical socket reference is unchanged. Flanged button, countersunk and partial socket
screws remain out of scope; this is not universal button-head support. Detailed remains
unavailable through the application.

### Flanged button-head socket full-thread integration (M2.3.4.3)

The isolated socket-screw entry point supports the standard flanged button head, reusing
the accepted integral 14.5×1.2 mm collar, exact elliptical crown and internal hex recess.
M6/P1×20 and M6/P1×16 full are independently accepted. The total head height already
includes the collar. Serrated collars and partial socket screws remain out of scope; this
is not universal support. Detailed remains unavailable through the application.

### Countersunk internal-hex socket full-thread integration (M2.3.5.1)

A dedicated isolated countersunk entry point combines the accepted countersunk head/recess
with the validated thread over the actual body-only interval. M6/P1×20 and M6/P1×12 full are
independently accepted. Countersunk coordinates use top plane Z=0 and negative-Z head;
nominal length includes the head; body-only helical length is 15.8/7.8 respectively.
Partial countersunk remains out of scope. Detailed remains unavailable through the
application.

### Countersunk remaining drive forms (M2.3.5.2)

The isolated countersunk entry point dispatches slotted, Phillips-style, Pozidriv-style,
internal-hex and hexalobular drives to the existing accepted mechanical head/recess
construction. M6/P1×20 full is independently accepted for all four remaining forms, with
24/24 manual checks. Head diameter 12, axial height 4.2, 90° cone, top plane Z=0, nominal
length includes head, body-only helical length 15.8. Approximations are not normative.
Partial countersunk remains out of scope; Detailed remains unavailable. M2.3.5 is complete
for all five existing countersunk drive forms within the tested synthetic domain.

### Internal-hex flat-point set-screw full-thread integration (M2.3.6.1)

An isolated set-screw entry point preserves the accepted flat point, drive-end chamfer and
internal hex socket, and subtracts a full-length helical groove tool so both terminals
naturally truncate the thread. Corrected M6/P1×8 is fully accepted in independent SolidWorks
after all ten corrective checks. The original restricted-interval specimen is retained only
as a rejected termination reference. Overall length
includes the point; top plane Z=0; working face Z=−L. Only internal-hex flat point is
supported; M6×12 is blocked by the current isolated-helical band limit. Detailed remains
unavailable through the application.

### Remaining set-screw point/drive variants (M2.3.6.2)

The isolated set-screw entry point dispatches internal-hex and slotted drives with flat, cone,
dog and cup points. Flat/cone/cup use full-length groove subtraction truncated by the
mechanical terminal envelope; dog points are excluded at their accepted shoulder; slotted
perimeter openings are retained. All seven new M6/P1×8 variants are independently accepted;
M2.3.6 is complete for all eight set-screw point/drive combinations. M6×12 remains
isolated-helical blocked. Detailed remains unavailable through the application.

### External helical integration audit (M2.3.7)

Twenty-two complete accepted Detailed references were regenerated from the committed baseline:
all pass native/STEP/preview; face counts match historical acceptance and volume differences
are ≤0.00135 mm³. The catalogue contains 270 resolved external configurations across 18
mechanical variants; 22 are accepted reference configurations. Geometry equivalence is
consistent but not byte-identical and lacks full bidirectional deviation. Eight representative
regenerated specimens were renewed-accepted; fourteen retain historical acceptance. No universal
catalogue support is claimed. Detailed remains unavailable through the application.

### Reusable isolated internal helical generator (M2.4.2)

`geometry/helical/internal_parameters.py` defines an independent CAD-free internal profile
(H=√3P/2, D2=D−3H/4, D1=D−5H/4, crest P/4, root P/8, flanks 5P/16).
`internal_construction.py` builds a reusable cavity tool and a plain cylindrical specimen by
Candidate A subtraction. Output phase is canonical: the maximum-radius internal root plateau
centre lies on +X at the reference plane; right-hand lead equals pitch. Seven references
(M6/P1 L3/5/5.5/8, M3/P0.5 L3, M8/P1.25 L6.25, M10/P1.5 L9) pass native/STEP/preview and 0.031–0.099%
cavity-volume comparison; all seven new canonical-phase specimens are independently accepted
(49/49). This is isolated research infrastructure, not a nut generator or public Detailed
representation.

### Detailed normal hexagonal nut (M2.4.3)

`geometry/helical/nut.py` builds an isolated Detailed normal hex nut as the existing Simplified
nut minus the accepted internal helical cavity. It preserves the mechanical envelope, existing
entrance cones and chamfers, uses canonical tool phase and subtracts over the full nut height.
SYNTH 9076 M6/P1, M8/P1.25 and M3/P0.5 are evidenced and independently accepted (30/30);
cavity-tool deviations are −0.049% to −0.087%. Thin/flanged nuts are rejected. This is not
public Detailed support.

### Detailed thin hexagonal nut (M2.4.4)

The shared `geometry/helical/nut.py` helper builds thin nuts as the existing Simplified thin
envelope minus the accepted cavity. SYNTH 9076 M6/P1 (height 3) and M3/P0.5 (height 1.8) are independently accepted (20/20);
M8/P1.25 is a documented final-volume-accounting failure. Full-height
cavity, canonical phase, entrance preservation and normal-nut regression are retained. This is
not public Detailed support.

### Detailed smooth flanged nut (M2.4.5)

The shared `geometry/helical/nut.py` helper now also supports `FLANGED`: the existing Simplified
smooth flanged nut minus the accepted cavity over the full mechanical height. The integral flange,
20° flange-to-hex transition, bearing plane and entrances are preserved. SYNTH 9094 M6/P1 and
M4/P0.7 are independently accepted (22/22); M8/P1.25 SYNTH 9032 failed final subtraction validity.
All 21 threaded mechanical variants now have reference-level Detailed coverage. No serrated
flange or public Detailed support.
