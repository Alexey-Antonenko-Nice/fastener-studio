# ADR-0003 â€” Geometry coordinate system, head orientation and thread representation

- **Status:** accepted (M1.4.1); extended (M1.4.2); detailed research closed and deferred (M1.4.3); socket-head extension (M1.4.4.2); washer extension (M1.4.5); nut extension (M1.4.6)
- **Date:** 2026-11-28
- **Context:** First independent generator for external-hexagonal headed fasteners

## Context

The first generator must produce a predictable insertion frame for a preview, a
downstream assembly and a STEP consumer. It must also represent threads without
pretending that a lightweight envelope is a fully formed thread, and without
letting an option silently change standard identity or resolved dimensions.

Three forces shaped the decision:

1. **A single origin for every fastener family.** If each head type invents its
   own origin, callers need per-family transforms and preview placement becomes
   ambiguous.
2. **Thread representation is a rendering/modelling choice.** It must not alter
   the resolved standard, nominal size, pitch or coverage, and an unimplemented
   representation must fail rather than degrade silently.
3. **A hexagonal head has a measurable orientation.** Without a deterministic
   rotation, the width across flats is not an axis-aligned measurement and tests
   cannot assert it.

## Decision

### 1. Coordinate system

- The fastener axis is **Z**.
- The origin is the **centre of the bearing face**.
- The bearing plane is **Z = 0**.
- The head occupies **0 â‰¤ Z â‰¤ k** and the body **âˆ’L â‰¤ Z â‰¤ 0**, with length
  measured from the bearing face.
- All CAD dimensions are millimetres; canonical micrometres and millidegrees are
  converted explicitly at the geometry boundary.
- The finished solid is never centred on its bounding box and never translated
  away from the insertion origin.

### 2. Hexagonal orientation

The hexagonal prism is generated with vertices every 60Â°, starting at 30Â°. Two
opposite wrenching flats are therefore parallel to the **YZ plane**, and the
across-flats width measured along X equals the resolved `width_across_flats`. The
perpendicular bounding-box extent is the **ideal corner diameter**
`e_ideal = 2s/âˆš3`, which is a derived geometric quantity and not a standard
minimum across-corners value.

### 3. Thread representation

`ThreadRepresentation` is a generation option with stable identifiers:
`simplified`, `visual`, `detailed`. `simplified` is the default; `visual` is
implemented in M1.4.2; `detailed` raises `UnsupportedThreadRepresentation`.

Detailed helical generation was investigated through the M1.4.3 research series and is
deferred. No investigated construction met the combined requirements for exact geometry,
physical-volume consistency, STEP round-trip, complete-feature preservation and bounded
resources. The initial public release therefore supports only `simplified` and `visual`.
The research record is in
[docs/research/HELICAL_THREAD_FEASIBILITY.md](../research/HELICAL_THREAD_FEASIBILITY.md).

The simplified external thread is a **cylindrical envelope at the nominal major
diameter**, not the minor diameter, and it creates no helix. It preserves the
nominal length and thread coverage in metadata; full and partial coverage can
produce identical solids when the unthreaded shank diameter equals the nominal
diameter, and that semantic difference is recorded rather than discarded. The
shank may be reduced, equal or enlarged relative to the nominal thread diameter;
the generic generator requires only positive diameter and geometric fit inside the
bearing face/head width (and transition envelope when declared). A standard's
equal-diameter rule, if any, belongs in its verified dataset, not in the generator.

The visual representation adds concentric, non-helical annular grooves derived
only from the resolved pitch: crest P/8, flanks 5P/16, root P/4, a 60-degree
included flank angle and depth 5H/8, with root d1. The shared metric-thread
module owns these relationships. It is a visual convention, not
functional thread geometry; no tolerance or engagement claim is made. Grooves are
placed only in the nominal threaded region, outside the end chamfer and under-head
fillet. A measured 400-groove budget protects the CAD path and fails explicitly;
`thread_runout` is metadata-only for this non-functional representation.

Thread representation is independent of standard identity, nominal size, pitch,
coverage and dataset revision.

### 4. Feature inputs are data, not formulas

The head is constructed from a single rotational profile intersected with a
deterministic hexagonal prism. Optional bearing face, head chamfer, under-head
transition and end chamfer are explicit resolved dimensions. Derived values
(`e_ideal`, chamfer depth, top-face diameter, tip diameter) are computed by the
generator and never demanded as redundant inputs. A missing required dimension is
an error; no standard-specific formula such as `d/10` is embedded.

### 5. Cylindrical socket-head extension

The cylindrical socket-head generator preserves the coordinate convention: Z axis,
bearing-face origin, head `0 <= Z <= k`, body `-L <= Z <= 0`. The internal regular
hexagonal socket uses vertices every 60 degrees starting at 30 degrees, so its
opposing flats are parallel to the YZ plane and `drive_recess_across_flats` is
measured along X. The ideal socket across-corners diameter is
`2 · across_flats / sqrt(3)`. The socket bottom is a **planar synthetic
approximation**, not a drilling-cone or broaching model.

External cylindrical-head chamfers use explicit radial and axial extents rather
than a hex-head angle formula. The optional socket entrance chamfer uses an
explicit opening diameter and depth; its conical cutter terminates just inside the
socket inscribed radius, not at the across-corners radius, so it cannot create a
circular shoulder outside the hexagonal flats. These dimensions are schema 1.3 optional
additions; schema 1.2 remains accepted. All socket-head data is synthetic and no
ISO 4762/DIN 912 conformity or manufacturing claim is made.

### 6. Plain-washer extension

Plain washers use the washer axis Z, origin at the centre of the lower bearing
plane, lower plane `Z = 0`, upper plane `Z = thickness`, and occupy positive Z.
The solid is not centred around Z = 0 and is not translated after construction.
This is a washer-specific application of the single insertion-frame principle,
not a change to the headed-fastener body convention.

Normal and large series use the existing `flat` and `large_flat` classification
values with one generator. Washers have no thread; the thread representation is
recorded as not applicable. Optional washer edge chamfers are deferred.

### 7. Hexagonal-nut extension

Hexagonal nuts use the lower bearing-plane origin, `Z = 0..nut_height`, axis Z,
and the same 30° hexagon vertex convention as hex heads: flats parallel to YZ,
width across flats along X, ideal corner extent along Y. Simplified internal
threads are a cylindrical bore at the basic internal minor diameter
`D1 = D - 5 sqrt(3) P / 8`; visual internal threads are non-helical annular
profiles using crest width `P/4`, root width `P/8`, flanks `5P/16`, radial depth
`5H/8`, internal crest `D1` and root `D`. Optional external nut chamfers and bore entrance
chamfers are explicit schema-1.4 dimensions. No functional engagement,
manufacturing tolerance or ISO/DIN conformity is claimed.

### 8. Shared metric-thread mathematics

A domain-only module defines the fundamental triangle and the basic pitch,
internal minor, external basic minor and external design minor diameters. It
does not access catalogues or construct geometry. The selected external visual
profile is the basic flat-root 60-degree profile with crest `P/8`, root `P/4`,
flanks `5P/16` and depth `5H/8`; the internal profile remains crest `P/4`, root
`P/8`, flanks `5P/16` and depth `5H/8`. The rounded external design-root
candidate is retained as a mathematical research option but is not the default.

### 9. Countersunk extension

Flat countersunk screws use the upper mounting plane as origin, `Z=0`; the tip is
at `Z=-L`, the head extends to `Z=-k`, and nominal length includes the head. The
below-head body length is `L-k`, so the shared body is built in its local frame
and translated to the junction. Slotted, tapered Phillips-style, Pozidriv-style, internal-hex and
hexalobular drives are separate drive features on the same head generator. The
Pozidriv and hexalobular constructions are documented synthetic approximations.
Countersunk heads use a sharp cone/body junction; generic under-head transition
arcs are rejected because they create an annular bead on the conical envelope. No certified
Phillips/Pozidriv geometry or ISO/DIN conformity is claimed.

### 10. Set-screw extension

Set screws are headless, use the drive entrance plane at `Z=0` and tip at
`Z=-L`, and occupy negative Z. Flat, cone, dog and cup point finishes share one
continuous external-profile path and one internal-hex drive. The dog-point
shoulder and cup cavity are intentional geometry. Individual manifold solid export is mandatory. Visual grooves are not excluded merely
because of socket depth; they are excluded only where the actual wall cannot
support them. Cup points use a separate external cone and internal cup cavity
with a positive annular contact face.

### 11. Dimensional range and scalability

The geometry engine is not restricted to a hardcoded fastener-size table. Synthetic
verification covers the target M1–M36 range at representative small, reference and
large diameters. Availability remains dataset-driven; synthetic scalability does not
imply production catalogue coverage. Existing absolute kernel/measurement safeguards
and the 400-period visual limit are retained.

## Consequences

- Callers get one insertion frame for every future family; countersunk heads will
  need an explicit convention decision before implementation.
- Geometry tests can assert axis-aligned across-flats and corner extents.
- Simplified and visual geometry are both honest about being non-functional; the
  visual representation is non-helical and does not claim thread engagement.
- Detailed helical threading remains deferred after completed research and cannot be requested accidentally. Deferring it does not change the standard identity, dimensions or supported public workflow.
- Synthetic definitions remain development-only: the production eligibility gate
  is unchanged and no public geometry endpoint is introduced.
- Schema 1.2 adds optional external-body/hex-head dimensions; schema 1.3 adds
  optional socket-head chamfer and entrance dimensions. Both are accepted; 1.0
  and 1.1 remain unaccepted because they were never used for production data.
