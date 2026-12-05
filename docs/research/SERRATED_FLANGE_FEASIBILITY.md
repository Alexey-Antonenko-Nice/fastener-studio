# Serrated flange feasibility — research closure

- **Status:** closed research; serrated flange production integration deferred
- **Milestones:** M1.4.10.3, M1.4.10.3.1, M1.4.10.3.2
- **Baseline:** `092ba48762bddc4e93f8d78551a937208ac04048`
- **Decision:** additive serrated flange geometry is technically feasible; subtractive
  serrations are unsuitable; the smooth bearing surface remains the nominal assembly
  reference; release integration is deferred.

This is an engineering research record, not a production specification. The experiments
used synthetic inputs and external scripts. No experimental geometry, STEP samples,
fixtures, schema or application code were added to the repository.

## 1. Research objective

Determine whether representative asymmetric radial serrations could be generated on the
bearing surfaces of integral flange bolts and nuts with:

- recognizable manufactured appearance;
- one valid closed solid;
- reasonable generation and STEP-processing cost;
- reliable STEP round-trip;
- preservation of the fastener coordinate system, envelope and thread geometry.

The intended representation requires teeth that **protrude** from the nominal bearing
surface while leaving a smooth planar annular surface available for CAD assembly mating.
Serrations were not to be integrated into the application during this research.

## 2. Technical references and provenance

Publicly accessible technical material reviewed:

- [US 3,078,899 — tooth design for fastener bearing surfaces](https://patentimages.storage.googleapis.com/3d/35/29/3883f6423e1cf1/US3078899.pdf#2#2#2)
- [US 3,605,845 — annularly disposed serrations within a bearing ring](https://patentimages.storage.googleapis.com/e3/14/af/f274b85934c362/US3605845.pdf#1#1#1)
- [DIN 6921 serrated-flange product description](https://www.thomasnet.com/company/aspen-fasteners-30954977/catalog/item/24089-1073-2109#1)
- [Serrated flange bolt overview](https://www.hl-bolt.com/what-is-a-serrated-flange-bolt-and-how-does-it-work#s5)

These references establish only general characteristics: radial/annular teeth, directional
biting, and smooth inner or outer bearing rings. They do not establish a universal tooth
count, height, inner/outer boundary, ramp fraction or profile. The experimental geometry
is independently defined synthetic work.

No proprietary tooth design or normative dimensional table was copied. No result here is
a claim of ISO/DIN/EN conformity or locking effectiveness.

## 3. Experimental coordinate convention (accepted)

```text
Fastener axis             Z
Nominal bearing plane     Z = 0
Flange material           Z > 0
Bolt body                 Z < 0
Nut body                  Z = 0 … m
Material tooth root       Z = 0
Material tooth crest      Z = -h
serration height h        positive
```

The nominal bearing plane is **not** redefined at the tooth crests. Nominal bolt length
and nominal head/nut height remain unchanged. The complete physical envelope may extend
below the nominal bearing plane because of the protruding teeth.

For a serrated nut the physical envelope is `Z=-h … Z=m`. For a bolt the already-existing
shank may dominate the negative envelope, so the bolt envelope can remain `Z=-L … Z=k`.

The smooth inner annular surface at `Z=0` remains the intended CAD mating reference. An
optional smooth outer ring may be retained experimentally.

### 3.1 Tooth terminology

This document distinguishes **material** features from **cutter/tooth-solid** features:

| Term | Additive material meaning |
|---|---|
| material root | nominal bearing plane `Z=0` |
| material crest | protruding tooth tip at `Z=-h` |
| tooth solid root | plane at `Z=0` (plus the controlled 0.03 mm Boolean overlap) |
| tooth solid crest | `Z=-h` |

In the earlier subtractive study the analytical cutter occupied `Z=0 … +h`; its
**cutter crest** was the deepest removed space. Those cutter terms must not be read
as material crests in the accepted additive convention.

### 3.2 Specimen and artifact counts

| Stage | Experimental cases | Successful | Exported serrated individuals | Smooth baselines | Assembly files |
|---|---:|---:|---:|---:|---:|
| Subtractive M1.4.10.3 | 17 (16 grouped + 1 sequential) | 17 | 16 (15 grouped + 1 sequential) | 2 | 0 |
| Additive M1.4.10.3.1 | 6 (5 grouped + 1 sequential) | 6 | 5 grouped | 2 | 1 |

One grouped subtractive research case was not exported separately. The additive
sequential experiment was measured but not exported separately.

## 4. Initial subtractive construction

### 4.1 Construction

A periodic analytical tooth-space cutter was constructed in a radial/angular sector. Each
cutter occupied `Z=0 … +h` and had a short steep face, a long shallow face and a flat root
at the nominal bearing plane. The cutter was rotated by the angular pitch and subtracted
from an accepted smooth flange.

Two variants were measured:

- **A — sequential subtraction:** each cutter applied separately;
- **B — grouped subtraction:** cutters unioned and applied as one tool.

Approach C (direct periodic annular construction) was not pursued because A and B met
the topology and performance targets.

### 4.2 Subtractive dimensional contract

```text
tooth_count             integer
tooth_depth_mm          positive axial cutter depth
inner_radius_mm         inner radial boundary (radius, not diameter)
outer_radius_mm         outer radial boundary (radius, not diameter)
ramp_fraction           fraction of angular pitch allocated to the short steep face
circumferential_direction
```

For `ramp_fraction = 0.25`:

- short/steep face: 25% of the angular pitch;
- long/shallow face: 75% of the angular pitch;
- increasing angle is counter-clockwise when viewed from `+Z` toward the origin;
- the profile was mirrored for the opposite-direction specimen.

### 4.3 Results

17 experimental cases were run: 16 grouped and one sequential. All 17 produced one valid
closed solid. 18 STEP files were exported: 15 grouped specimens, one sequential specimen
and two smooth baselines. One grouped research case was not exported separately.

Representative M6 bolt volumes:

| Teeth | Depth | Smooth | Serrated | Removed |
|---:|---:|---:|---:|---:|
| 12 | 0.4 | 1190.406 | 1178.031 | 12.375 |
| 24 | 0.4 | 1190.406 | 1177.710 | 12.696 |
| 36 | 0.4 | 1190.406 | 1177.651 | 12.755 |
| 24 | 0.7 | 1190.406 | 1168.188 | 22.218 |

M6 nut:

| Teeth | Depth | Smooth | Serrated | Removed |
|---:|---:|---:|---:|---:|
| 12 | 0.4 | 655.688 | 640.298 | 15.390 |
| 24 | 0.4 | 655.688 | 639.900 | 15.788 |
| 36 | 0.4 | 655.688 | 639.827 | 15.861 |
| 24 | 0.7 | 655.688 | 628.059 | 27.629 |

M16 bolt/nut at 24 teeth and 0.6 mm removed 113.641 mm³ from each.

Removed volume matched the sum of cutter volumes exactly (`ratio = 1.00000`). Measured
face counts ranged from 117 at 12 teeth to 309 at 36 teeth. STEP files were 395 KB–1.07 MB.
All round-tripped successfully.

Generation totals (base + cutter + Boolean; validation/export excluded):

```text
M6 bolt 12: 1.005 s
M6 bolt 24: 1.647 s
M6 bolt 36: 2.939 s
M6 nut 24: 1.711 s
M16 nut visual 24: 6.56 s
```

### 4.4 Why subtractive construction was rejected

The kernel did not fail. The construction produced valid, round-trippable geometry.
It was rejected because the material teeth were **recessed into** the nominal bearing
surface. The resulting physical envelope did not protrude below `Z=0`, and the intended
smooth bearing plane/tooth-root relationship was wrong for our CAD representation.

## 5. Corrected additive construction

### 5.1 Construction

The experimental analytical profile was converted into a positive protruding tooth:

1. Build a tooth solid that occupies the ramp/drop profile below `Z=0`, with its crest at
   `Z=-h`.
2. Add a thin sector overlap of **0.03 mm** above `Z=0` for robust Boolean union.
3. Rotate it by the tooth pitch.
4. Fuse all teeth into the accepted smooth flange.

Nominal tooth height is `h`; the 0.03 mm overlap is a Boolean construction allowance and
is not part of the nominal serration height.

Two fusion approaches were tested:

- **Sequential fusion:** one tooth at a time.
- **Grouped fusion:** all teeth unioned first, then fused in one final operation.

For M6 nut 24 teeth × 0.4 mm, sequential fusion was faster:

```text
sequential: 2.435 s complete (base + tooth construction + fusion)
grouped:    2.752 s complete
```

Both methods produced one valid solid. Sequential fusion was slightly faster; grouped
fusion used fewer final Boolean operations. Neither is claimed as a universal optimum.

### 5.2 Bearing-plane preservation

Explicit planar faces at exactly `Z=0` remained present after fusion:

| Specimen | Planar bearing area |
|---|---:|
| Smooth M6 bolt | 99.549 mm² |
| Additive M6 bolt | **42.856 mm²** |
| Smooth M6 nut | 128.813 mm² |
| Additive M6 nut, outer ring | **58.340 mm²** |
| Additive M6 nut, no outer ring | **42.793 mm²** |
| Additive M16 nut visual | **189.356 mm²** |

The inner smooth ring is always present. The no-outer-ring M6 nut extends teeth to the
flange OD, leaving only the inner ring; the optional outer ring leaves a smooth outer band.
The nominal bearing reference remains selectable in SolidWorks.

### 5.3 Added-volume verification

Measured added volume equals tooth sum minus the controlled overlap:

| Specimen | Tooth sum | Overlap | Measured added |
|---|---:|---:|---:|
| M6 bolt | 14.409 | 1.714 | **12.696** |
| M6 nut, outer ring | 17.917 | 2.129 | **15.788** |
| M6 nut, no outer ring | 22.077 | 2.596 | **19.481** |
| M16 nut visual | 97.249 | 8.134 | **89.115** |

All additive specimens had exactly one solid and one closed shell. Representative face
counts: M6 bolt 213, M6 nut 212, M6 nut no-outer 307, M16 visual nut 240.

### 5.4 Opposite-direction verification

The normal and reversed M6 nut both added exactly **15.787788 mm³**, with identical
mass properties and mirrored ramp orientation. The short steep face is on opposite
angular sides in the two specimens. No unrelated dimensions changed.

### 5.5 Assembly positioning

Illustrative M6 assembly:

```text
Bolt bearing plane          Z = 0
Nut rotation                180° about X through the origin
Nut bearing plane           Z = -6 mm
Nut outer end               Z = -14 mm
Bolt distal end             Z = -20 mm
Illustrative plate          Z = -6 … 0
```

Bolt bearing normal is −Z; rotated nut bearing normal is +Z. The smooth bearing planes
face each other and define the nominal clamped positions. Protruding teeth enter the
illustrative plate:

```text
Bolt tooth/plate intersection:  12.696 mm³
Nut tooth/plate intersection:   15.788 mm³
```

These equal the added tooth volumes, confirming that all teeth contact the nominal plate.
Separate simplified thread-envelope interference is **69.038 mm³**. This is a nominal
CAD representation, not a contact-mechanics or material-deformation simulation.

## 6. Experimental dimensional contract (proposed only)

If serrations are later implemented, use explicit independent parameters. Radii are
radii, not diameters.

| Parameter | Unit | Meaning |
|---|---|---|
| `serration_count` | integer | Number of periodic teeth; no diameter mapping |
| `serration_height` | mm | Positive protrusion from Z=0 to crest |
| `serration_inner_radius` | mm | Inner radial boundary |
| `serration_outer_radius` | mm | Outer radial boundary |
| `short_face_fraction` | fraction | Fraction of angular pitch occupied by the steeper short face; the experimental code called this `ramp_fraction = 0.25` |
| `circumferential_direction` | enum | Direction convention; reverse mirrors the profile |
| `boolean_overlap` | mm | Controlled root overlap into flange material; not part of nominal height |

No universal tooth-count-to-diameter or height-to-diameter relationship is proposed.

## 7. Performance and complexity

Additive component measurements for representative specimens:

| Specimen | Base | Tooth construction | Fusion | Total generation |
|---|---:|---:|---:|---:|
| M6 bolt 24 × 0.4 | 0.724 | 0.014 | 2.391 | **3.129 s** |
| M6 nut 24 × 0.4 | 0.540 | 0.012 | 2.200 | **2.752 s** |
| M6 nut sequential | 0.508 | 0.013 | 1.914 | **2.435 s** |
| M6 nut no outer | 0.540 | 0.016 | 2.080 | **2.636 s** |
| M16 nut visual 24 × 0.6 | 5.933 | 0.015 | 2.096 | **8.044 s** |

Subtractive comparison: M6 bolt 1.647 s, M6 nut 1.711 s, M16 visual nut 6.56 s (base +
cutter + Boolean; validation/export excluded).

STEP export: 0.016–0.372 s. STEP import and round-trip validation: 0.12–0.737 s.
Individual STEP files: 72,434–901,981 bytes. Assembly STEP: 1,550,896 bytes.
All are below the 16 MiB limit and below the 2 MiB preferred target.

These are research-level measurements, not worker-level benchmarks. Worker timeout,
concurrency and cache settings were not changed. A separate final validation timing was
not recorded; validation was included only in the import/round-trip measurement.

## 8. Geometric validation and measurements

Independently measured from B-rep:

- one solid, one closed shell, validity, positive volume;
- bounding boxes;
- added volume;
- planar bearing-plane area at Z=0;
- assembly/plate intersection volumes;
- STEP round-trip volume and bbox.

Not independently measured for every tooth:

- angular spacing between individual teeth;
- individual tooth height and radial boundaries;
- exact tooth-count from B-rep topology.

These were construction parameters. Bearing-face illustrations confirm the intended
periodic pattern and face-count scaling supports it, but no numerical angular metrology
was performed. This limitation must be closed before production implementation.

## 9. Manual acceptance

The user manually inspected and accepted the additive geometry:

- protruding asymmetric teeth;
- selectable smooth inner annular bearing surface;
- optional absence of an outer bearing ring;
- opposite tooth directions;
- nominal tooth penetration in the illustrative assembly.

The user rejected subtractive serrations for the intended representation. No locking
performance was claimed or validated.

## 10. Future implementation strategy

Recommended starting point:

- additive analytical tooth fusion;
- preserved smooth inner bearing ring;
- optional outer ring;
- explicit independent tooth parameters;
- sequential fusion as a provisional candidate, not a proven optimum;
- separate smooth and serrated bearing-surface variants.

Possible future selector:

```text
Bearing surface:
  - smooth
  - serrated
```

No schema, API, frontend or generation-dispatch change is implemented in this milestone.
Any future design must source permitted tooth dimensions and close the metrology and
locking-performance gaps before catalogue readiness.

## 11. Remaining limitations

- No verified normative tooth profiles or production tooth-dimensional dataset.
- Synthetic planar-wedge tooth approximation; no rounded/curved teeth.
- Additive tooth-count scaling was not re-tested across 12/24/36; only 24-tooth additive
  specimens were generated.
- No independent angular/tooth metrology.
- No locking-performance validation or contact-mechanics simulation.
- No application-level integration.
- No full worker-level performance benchmark.
- Assembly plate penetration is illustrative nominal geometry, not physical deformation.

## 12. Final decision

Serrated flange geometry is **technically feasible future functionality**, not an
unresolved geometry failure. Production integration is deferred until after the initial
release. Smooth-flange bolt and nut integration is the next product step.

## 13. External artifact preservation

Research artifacts remain outside the repository:

```text
D:\work\fastener-research\M1.4.10.3-serration-feasibility
D:\work\fastener-research\M1.4.10.3.1-additive-serrations
```

They include scripts, STEP specimens, JSON manifests, engineering illustrations,
assembly specimens and reproduction instructions. The application has no runtime
dependency on these paths.

No commit, push or deployment was performed for this research.
