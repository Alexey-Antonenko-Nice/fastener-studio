# Helical thread feasibility — research closure

- **Status:** closed research; detailed helical threads deferred
- **Milestones:** M1.4.3.1, M1.4.3.1.1, M1.4.3.1.2, M1.4.3.1.3, M1.4.3.1.4
- **Baseline:** `23233da64e984123260b6684c6fba87924155df6`
- **Decision:** the initial public release supports `simplified` and `visual`; `detailed` remains reserved and rejected.

This document records the completed experimental research. It is an engineering record, not a
production specification. The experiments used synthetic inputs and external scripts; no experimental
geometry code, STEP samples or generated datasets were added to the repository.

## 1. Scope and status

Fastener Studio has three stable thread-representation identifiers:

| Identifier | Status in initial release | Geometry |
|---|---|---|
| `simplified` | implemented; default | cylindrical envelope at nominal major diameter |
| `visual` | implemented; optional | non-helical concentric annular grooves |
| `detailed` | **deferred; rejected** | no production geometry |

The research asked whether genuine single-start right-hand helical geometry could be generated
reliably enough for production. It was not accepted. `detailed` requests continue to raise
`UnsupportedThreadRepresentation`; they never degrade silently to `simplified` or `visual`.

No result in this document is a claim of ISO/DIN conformity, thread tolerance, fit, engagement or
manufacturing readiness.

## 2. Experimental milestones

| Milestone | Focus | Outcome |
|---|---|---|
| M1.4.3.1 | Initial construction survey | subtractive sweep failed; additive sweep failed one-solid; global smooth loft produced valid topology but physically inconsistent volume |
| M1.4.3.1.1 | Verification and optimization | established B-rep volume inconsistency and independent mesh/analytical discrepancy; station density did not fix it |
| M1.4.3.1.2 | Direct helical surfaces and controlled sweep | direct B-spline surface patches showed a viable construction; controlled sweep orientation was not solved |
| M1.4.3.1.3 | Overlength construction and trimming | overlength direct-surface specimens plus planar trimming produced exact nominal lengths and a working conical end chamfer on M6 |
| M1.4.3.1.4 | Periodic geometry and final decision | one-/three-/five-pitch blocks validated; periodic assembly fixed some M10 volume anomalies, but did not establish a production-ready complete fastener |

## 3. Construction methods investigated

### 3.1 Method A — subtractive helical sweep

A nominal-diameter cylinder was cut by a swept groove-cutter profile following a helix.

- Sweep orientation and cutter intersection were unstable.
- M6 failed with a construction error.
- M10 produced a valid solid but the measured quarter-turn phase did not correspond to a correct
  right-hand helix.

Method A was rejected.

### 3.2 Method B — additive helical sweep

A positive ridge profile was swept along a helix and fused to a root-diameter core.

- The swept band itself was often valid.
- Core fusion produced multiple disconnected solids; overlap/trim variants did not yield one
  physically consistent solid.
- The sweep frame was normal to the helical path rather than preserving the axial thread profile.

Method B was rejected.

### 3.3 Method C — global smooth helical loft

A one-pitch axial ridge profile was repeated at angular stations and lofted through the complete
thread length; a cylindrical core was fused.

- It produced valid-looking one-solid specimens and correct nominal pitch/crest/root dimensions.
- `Shape.Volume()` and Boolean intersection results were physically inconsistent for some specimens:
  for example, fused volume exceeded band + core, and a band/core intersection volume was negative.
- Independent mesh volume and analytical references disagreed strongly with the B-rep volume.
- Increasing the station density did not remove the inconsistency.
- A ruled loft produced more consistent B-rep volume but far higher face counts and an under-volume
  profile.

Method C was not accepted. The exact sole cause of every volume anomaly was **not conclusively
established**; self-intersection of the lofted B-rep is a strong hypothesis supported by the
negative intersection and inconsistent volume identities, but other kernel integration and
trimming effects were not excluded.

### 3.4 Method D — direct independent helical surface patches

The profile was split into independent surfaces:

- ascending flank;
- crest;
- descending flank;
- root/base.

Each surface was fitted to a point grid generated from the analytical screw transform:

```text
r(u) = r1 + u (r2 - r1)
z(u) = z1 + u (z2 - z1)
X = r(u) cos(theta)
Y = r(u) sin(theta)
Z = zbase + z(u) + P theta / (2 pi)
```

The two boundaries used the **same theta samples**, so corresponding parameters represented the same
angular position. This avoided the parameter mismatch of a generic ruled surface between two
independently built helix edges.

The patches were sewn, closed with endpoint caps built from the actual boundary edges, and converted
to a solid. A cylindrical core was fused only after the ridge band had been independently validated.

Method D was the only construction that produced physically useful results, but it was **not**
accepted for production because exact termination, complete-fastener integration and all validation
requirements were not met.

### 3.5 Method E — controlled helical sweep

Fixed-binormal/fixed-coordinate and auxiliary-spine hypotheses were investigated. They either
produced an extrusion-like result rather than the screw transform, or failed in
`BRepOffsetAPI_MakePipeShell`. No controlled sweep mode preserved the axial-plane profile. Method E
was rejected.

## 4. Verified mathematical and verification principles

These principles are retained for future research.

### 4.1 Analytical screw-motion geometry

The independent reference is the continuous transform above. An axial-plane profile is **not** the
same as a profile in the plane normal to the helical path. A normal-plane sweep does not preserve the
intended axial flank geometry.

### 4.2 Analytical volume reference

For the synthetic periodic profile:

```text
A_mean = pi * [0.15 R^2 + 0.15 r^2 + (0.70/3)(R^2 + Rr + r^2)]
V_ideal = L * A_mean
```

where `R` is the nominal major radius, `r` the experimental root radius and `L` the retained length.
This reference applies only when the full periodic screw geometry occupies the retained region.
Endpoint features and intentional unthreaded regions must be accounted for separately.

### 4.3 Boolean volume identities

For valid solids A and B:

```text
V_union = V_A + V_B - V_intersection
```

The intersection volume must not be negative, and a union must not exceed the sum of its operands
beyond a documented numerical tolerance. These identities exposed the global-loft failure; they were
also used to validate direct band/core fusion.

### 4.4 Mesh volume and manifoldness

B-rep volume alone is insufficient. Independent tessellated mesh volume was used only after:

- controlled seam-vertex merging;
- edge-incidence checking;
- checking for non-manifold and boundary edges;
- checking volume convergence under tessellation refinement.

A matching B-rep and mesh volume is supporting evidence, not proof of valid geometry. Mesh
tessellation can hide or create seams depending on the tessellator.

### 4.5 Separation of construction and termination

The useful construction sequence was:

1. build an intentionally overlength helical solid;
2. validate the interior periodic geometry;
3. trim it to the intended axial boundaries with a planar Boolean;
4. apply an end-chamfer envelope where required.

This avoided trying to close B-spline surfaces at an exact non-integer final phase. It produced exact
nominal lengths and closed planar ends for the accepted M6 family.

### 4.6 Overlength plus planar trimming

M6/P1.0 trimmed specimens of 3.0, 3.4, 5.0, 10.0 and 20.0 mm all produced one valid solid, exact
`[-L, 0]` bounds, and B-rep volumes within approximately 0.3% of the analytical reference. Trim time
was approximately 0.1–1.1 s.

### 4.7 Conical end-chamfer clipping

An M6/P1.0 40° × 0.8 mm end chamfer was produced by cutting a conical envelope around the tip. The
tip radius was 2.32872 mm; the measured tip diameter was approximately 4.662 mm. The result was one
valid solid with exact length and retained incomplete thread at the chamfer intersection. This was
verified only for M6.

### 4.8 Periodic block construction

One-pitch blocks had identical opposing end faces (area 22.9489 mm², five edges/vertices). Integer
blocks were translated by pitch multiples and batch-fused. For M6×20, the result was one solid with
exact bbox, zero non-manifold/boundary mesh edges, and volume within about 0.2% of B-rep.

Periodic construction fixed the previously inconsistent M10 volumes:

| Specimen | Analytical | B-rep | Mesh |
|---|---:|---:|---:|
| M10×60/P1.5 periodic | 3915.12 | 3907.71 | 3905.56 |
| M10×60/P1.0 periodic | 4167.60 | 4163.39 | 4157.99 |

However, face counts rose to 242 and 362, assembly took 12.7–19.1 s, and STEP export showed bbox
expansion of about 0.008–0.012 mm. Periodic assembly is a useful reliability fallback, not a
production-ready design.

## 5. Results and observations

### 5.1 Accepted cylindrical trimming results

The following M6/M5/M6×30 results were accepted as experimental specimens with the stated
tolerances:

| Specimen | Analytical | B-rep | Mesh | B-rep error |
|---|---:|---:|---:|---:|
| M6×3/P1 | 69.01 | 68.90 | 68.76 | -0.16% |
| M6×3.4/P1 | 78.21 | 78.07 | 77.93 | -0.18% |
| M6×5/P1 | 115.02 | 114.73 | 114.61 | -0.25% |
| M6×10/P1 | 230.03 | 229.47 | 229.21 | -0.25% |
| M6×20/P1 | 460.07 | 458.91 | 457.45 | -0.25% |
| M5×16/P0.8 | 257.75 | 257.00 | 256.17 | -0.29% |
| M6×30/P1 | 690.10 | 688.43 | 687.37 | -0.24% |

M6×20/P1 profile measurements: approximately 10.4–11.5 µm maximum radial deviation and 3.9–4.3 µm
RMS, pitch 1.0000 mm, right-hand quarter-turn phase +0.25 mm. Measurement uncertainty was about
±10 µm.

### 5.2 Failed or provisional configurations

- **M4×12/P0.7:** one-pitch block was valid, but exact full-length assembly was not completed; direct
  full-length cap construction failed with free edges. Rejected as a complete specimen.
- **M10×60/P1.5 direct trimmed:** B-rep 4192.07, mesh 3899.68, analytical 3915.12; the B-rep result
  was inconsistent. Rejected in that form; periodic assembly later gave consistent values.
- **M10×60/P1.0 direct trimmed:** B-rep/mesh discrepancy about 0.67%, above the 0.5% criterion.
  Rejected in that form; periodic assembly gave 0.13%.
- **M6×30 periodic:** bbox expanded by ~0.008 mm after STEP; provisional/rejected.
- **Complete fasteners:** no corrected complete fastener with all head, bearing, transition, shank,
  head chamfer and end chamfer features was produced. This remains unvalidated.

### 5.3 Performance and B-rep complexity

- Direct trimmed M6 builds: 0.5 s (3 mm) to 3.9 s (20 mm), 10–27 faces.
- M10×60/P1.0 direct trimmed: ~52 s, 67 faces.
- Periodic M6×20: 7.9 s, 122 faces; M10×60/P1.0: 19.1 s, 362 faces.
- Periodic face counts are 4–5× the direct-trimmed equivalents.
- Native working-set memory was observed in the broad research at roughly 0.4–0.7 GiB; it was not
  re-measured for every later configuration.
- STEP sizes: M6×20 trimmed ~1.09 MB; periodic M10×60 files ~10.8–15.5 MB.

These are environment-specific observations, not performance guarantees.

## 6. STEP and complete-fastener limitations

- Direct trimmed M6 samples passed STEP round-trip at 1e-3 mm bbox and 1e-5 relative volume.
- Periodic assemblies preserved volume but expanded bbox by ~0.008–0.012 mm after export.
- The M10 full STEP re-import apparent loss was traced to inconsistent B-rep volume, not loss of
  physical mesh material; it does not make the B-rep acceptable.
- Complete fastener integration failed or was not completed. No claim is made that the under-head
  transition, bearing, shank and end chamfer can all be preserved in one detailed solid.

## 7. Final decision

**Detailed helical thread generation is deferred.**

The initial public release will support:

- `simplified` — default;
- `visual` — optional, non-helical visual convention;
- `detailed` — reserved identifier, rejected for generation.

Justification:

1. No construction met the combined bar of exact geometry, physically consistent volume, robust
   STEP, complete feature preservation and acceptable resource use.
2. Periodic assembly fixed volume consistency for the M10 cases but was slower and produced many
   more faces and non-exact STEP bounds.
3. M4 full-length and complete-fastener integration remained unresolved.
4. The useful principles (analytical geometry, volume identities, mesh checks, overlength trimming,
   periodic blocks) are preserved for a future focused effort.

This is a deliberate scope decision, not a claim that helical threads are impossible.

## 8. External research artifacts

The experimental scripts, reports, manifests and STEP samples remain outside the repository:

- `D:\work\fastener-research\M1.4.3.1-helical-experiments\`
- `D:\work\fastener-research\M1.4.3.1.1-helical-optimization\`
- `D:\work\fastener-research\M1.4.3.1.2-helical-surfaces\`
- `D:\work\fastener-research\M1.4.3.1.3-helical-trimming\`
- `D:\work\fastener-research\M1.4.3.1.4-periodic-threads\`

Large STEP files and generated datasets are intentionally not copied into Git. The experimental
samples are not production data and must not be published as supported output.

## 9. What would justify reopening the research

A future effort should start only with a specific proposal addressing:

- exact overlength termination without bbox expansion;
- complete head/bearing/transition/shank/chamfer integration;
- one physically consistent solid with no internal interface faces;
- robust STEP round-trip at the production tolerance;
- bounded construction time and native memory;
- independent profile and self-interference validation.

Until then, `simplified` and `visual` remain the supported representations.
