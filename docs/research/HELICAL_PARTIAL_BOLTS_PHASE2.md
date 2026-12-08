# Partially threaded hexagonal-head bolts with genuine helical threads

- **Status:** research phase closed. One partially threaded specimen and the full reference
  are fully verified; other partial specimens are explicitly unsupported. Public Detailed
  remains unsupported.
- **Primary reference:** SYNTH 9060:2026, `synth-hex-9060` rev `2026-11-27.1`,
  M6/P1 ×30 partial, nominal threaded length b = 15 mm, smooth shank 15 mm.
- **Evidence:** `D:\work\fastener-research\M2.3.2-partial-hexagonal-bolts`

## Catalogue selection

The accepted ordinary-hex `synth-hex-9060` dataset has no M6/P1 ×20 partial
configuration. It does contain M6/P1 ×30 (b=15) and ×40 (b=18) partial configurations;
the ×30 case is the primary reference.

Other available ordinary-hex partial cases include M5/P0.8 ×20 and ×25, and M10/P1.5
×50 and ×60. M4/P0.7 partial entries lack resolved bearing-face dimensions and are
rejected without inventing them. No fixture was modified.

## Shared architecture

`geometry/helical/complete_bolt.py` now supports both coverages through one entry point:

- full coverage retains the accepted M2.3.1 construction;
- partial coverage places the refined-D/E5 threaded body at the tip from Z=−L to Z=−L+b;
- a resolved-diameter smooth shank occupies Z=−L+b … 0;
- the existing head, bearing, under-head transition and end chamfer are reused;
- no application API, worker, cache, preview activation or frontend is wired to it.

The strategy is explicit (`refined_d` or `e5`); there is no automatic fallback.

## Coordinates and phase

Z axis, bearing plane Z=0, head +Z, tip Z=−L. For partial coverage:

- nominal threaded region [−L, −L+b];
- thread start Z=−L+b;
- smooth shank [−L+b, 0];
- tip Z=−L.

The isolated helical body is generated for length b with the canonical phase and translated
by −L+b. Fractional b/P is preserved; no rounding to whole turns occurs. The phase is
referenced to the translated thread start, not redefined at the tip.

## Smooth shank and termination

The smooth shank uses the resolved `shank_diameter`. It starts at the nominal thread start;
its nominal length is L−b. A 0.1 mm root-side conical overlap and a 1e-6 mm outer-radius
numerical overlap are used at the geometric termination to avoid a coincident-surface
gap. No full-major-diameter cylinder is carried through the thread turns.

The termination is geometric only. It is not a manufacturing runout, and no functional
thread engagement is claimed.

## Primary verified result

- Volume **1095.560585 mm³**; simplified 1175.759258; visual 1101.319440.
- Head/bearing region **331.9555355 mm³**, exactly equal to Simplified/Visual.
- 42 faces, 108 edges, 70 vertices; one valid solid.
- STEP **1,023,345 bytes**, SHA-256
  `e7ad8ac71d6d6e8990f276841305394dbabee64795036aafcb03cd039283acc7`.
- STEP re-import volume 1095.560438 mm³, compare pass.
- Preview 12,933 vertices / 14,844 triangles / 488,536 bytes / 8.54 s;
  mesh volume deviation 0.204%; zero boundary/non-manifold/inconsistent/degenerate.
- Smooth shank at r=2.99: 72/72 interior; at r=3.01: 0/72 outside.
- Thread at r=2.7: both interior/exterior, phase advances 45° per 0.125 mm.
- Eight-angle lead **0.999945 mm**, RMS 0.000258 mm.
- Construction ~15.7 s; within the approximate 15 s preference closely.

## Full reference regression

The M6/P1 ×20 full reference remains **786.398040 mm³**, 44 faces, accepted dimensions
and preview. The regenerated STEP is 1,198,458 bytes and differs from the accepted
1,198,457-byte file only by serialization; shape comparison against the accepted STEP is
equivalent within 1e-4 mm bbox and 1e-7 relative volume. No new full-thread acceptance
campaign is required.

## Verified limitations

- Only the primary M6×30 partial currently passes preview. M6×40, M10/P1.5×50 E5 and
  M5/P0.8×25 E5 are native/STEP valid but show mesh boundary edges at the shank/thread
  termination; they are not claimed as preview-accepted.
- M5/P0.8×20 D is native-valid but its STEP volume differs beyond the accepted compare
  tolerance; M5/P0.8×25 D fails helical sewing.
- M4 partial entries lack bearing-face dimensions and are unsupported.
- No M6/P1 ×20 partial catalogue entry exists.
- Manufacturing runout, functional engagement, ISO/DIN conformity and universal Detailed
  support are not claimed.

## Tests

Six new partial tests cover metadata/geometry, smooth-shank and thread occupancy,
STEP round-trip, fractional M5, explicit E5 and unsupported M4. Total backend tests are
**961** (old 960); infrastructure 502; CadQuery 459; frontend 132 with actual mesh.

## Proposed M2.3.3

Stabilize the shank/thread termination meshing for the remaining partial configurations,
then add flanged-hex integration. Do not activate Detailed publicly.


## M2.3.2.1 stabilization findings

Bounded investigation established that the remaining failures are not one mechanism:

- M6/P1×40 and M10/P1.5×50 E5 isolated bodies preview cleanly; shank/thread fusion
  introduces a coincident-interface tessellation boundary although the native B-rep is one
  valid closed solid.
- M5/P0.8×25 E5 already has isolated E5 block-seam boundary edges at Z=−8 and −4; this is
  independent of integration.
- M5/P0.8×20 D passes isolated STEP but its integrated STEP loses 0.024638 mm³ (relative
  4.5546e-5) despite matching face/edge counts and bounding box; it remains unsupported.
- M5/P0.8×25 D fails isolated helical sewing with four free edges.

Overlap changes, top-cap removal, re-sewing, fuzzy/no-fuzzy fusion and topology
simplification did not produce a common accepted correction, and some broke the accepted
primary. The supported partial domain remains the manually accepted M6/P1×30 b15 primary;
the other configurations are explicitly unsupported. A dedicated termination/E5-seam
topology task or a formal supported-domain restriction is required.


## M2.3.2.2 continuous-core negative result

A bounded alternative using a continuous revolved core plus the existing helical band was
investigated for M6×30 b15 and M6×40 b18. Direct band fusion absorbed the ridge (core-only)
or produced an invalid fusion; extracting a ridge-only band by cutting the accepted thread
body with the root cylinder did not isolate the ridge (340.7 mm³ retained vs ~72.7 expected)
and was invalid for b18. No candidate reached chamfer/STEP/preview acceptance.

The continuous-core alternative is rejected for now; the completed-body + shank
architecture and accepted M6×30 b15 domain remain. No geometry or tests changed. See
`D:\work\fastener-research\M2.3.2.2-continuous-core-feasibility\report.md`.


## M2.3.2.3 closure — supported-domain definition

The partial-thread integration research phase is closed without claiming universal support.

### Fully verified reference configurations

| Configuration | Evidence | Status |
|---|---|---|
| M6/P1 ×20 full, refined D | volume 786.398040 mm³; 44 faces; STEP 1,198,458 B; preview clean | **fully accepted** |
| M6/P1 ×30 partial b15, refined D | volume 1095.560585 mm³; 42/108/70; STEP 1,023,345 B; preview clean | **fully accepted** |

M6/P1 ×40 b18 D passes native and STEP validation, and the user reports a satisfactory
SolidWorks appearance, but preview validation fails with 17 boundary edges at Z=−22. It is
**not** fully accepted.

### Failure inventory

| Specimen | Strategy | Unresolved result | Evidence |
|---|---|---|---|
| M6/P1 ×40, b18 | D | Native/STEP pass; 17 preview boundary edges at Z=−22 | M2.3.2.1 `boundary-analysis.md`, M2.3.2 `matrix-status.json` |
| M10/P1.5 ×50, b26 | E5 | Native/STEP pass; 5 preview boundary edges at Z=−24 | M2.3.2.1 `boundary-analysis.md` |
| M5/P0.8 ×20, b10 | D | Native valid; STEP volume 540.927593 vs 540.952231 mm³, relative −4.5546e-5 vs 1e-5 tolerance | M2.3.2.1 `m5-step.json` |
| M5/P0.8 ×25, b12 | E5 | Isolated E5 preview has 32 boundary edges at Z=−8,−4; integrated 38 at −21,−17,−13 | M2.3.2.1 `boundary-analysis.md`, `isolated.json` |
| M5/P0.8 ×25, b12 | D | Isolated helical sewing failure, four free edges | M2.3.2.1 `isolated.json` |

Reproduction starts from dataset `synth-hex-9060`, revision `2026-11-27.1`, standard
`SYNTH 9060:2026`, and the exact b/P/L in the table. Original STEP artifacts remain in
`D:\work\fastener-research\M2.3.2-partial-hexagonal-bolts\step`; failure analysis is in
`M2.3.2.1-partial-bolt-stabilization`.

### Continuous-core research closure

Continuous-core candidates B and C were tested in M2.3.2.2 and were unsuccessful. Candidate
B M6b15 fused a 72.708 mm³ helical band to a 693.0176 mm³ core but produced 693.0188 mm³ —
only 0.0012 mm³ was added. Candidate C's root subtraction retained approximately the entire
completed threaded-body volume (340.74 mm³ rather than the ~72.7 mm³ ridge). The precise
Boolean orientation, containment or classification mechanism remains unproven. This is a
negative bounded result, not a claim that continuous-core construction is mathematically
impossible.

### Supported-domain contract

- **Fully verified:** M6/P1 ×20 full D; M6/P1 ×30 partial b15 D.
- **Native/STEP-valid but preview-unsupported:** M6/P1 ×40 b18 D; M10/P1.5 ×50 b26 E5.
- **Native/STEP-valid but unsupported because the isolated body already fails preview:**
  M5/P0.8 ×25 b12 E5.
- **STEP verification failure:** M5/P0.8 ×20 b10 D.
- **Unsupported isolated construction:** M5/P0.8 ×25 b12 D (sewing free edges).
- **Untested:** remaining catalogue partial combinations, including M10×60 and the other
  strategy/diameter combinations not listed above.

The implementation API accepts any resolved full/partial hex configuration with the
required dimensions; the public product catalogue is not hard-coded to M6×30. This does not
imply verification of untested configurations. Detailed remains unavailable through the
application API, worker, cache, preview endpoint and frontend.

### Future research backlog

Two separate investigations remain, neither implemented in this closure:

A. **Robust B-rep termination and E5 seam construction** — establish a geometrically
   justified termination that avoids coincident-interface tessellation boundaries, and a
   block-seam topology that previews cleanly for short E5 bodies.
B. **Independent direct parametric helical mesh generation** — generate a mesh from the
   mathematical profile, with strict consistency verification against the actual STEP
   artifact. The independent mesh must not conceal or replace a failed STEP.

Do not proceed to flanged-bolt integration until the supported-domain decision is accepted.
