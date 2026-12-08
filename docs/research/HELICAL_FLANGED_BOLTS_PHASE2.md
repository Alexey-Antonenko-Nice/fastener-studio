# Smooth flanged hexagonal-head bolts with genuine helical threads

- **Status:** research closed. M6/P1×20 full flanged is fully accepted. M8/P1.25×20 is
  rejected despite passing native/STEP/preview; no fillet-preserving correction was found.
  F3 is an interoperability control only. Public Detailed remains unsupported.
- **Primary reference:** SYNTH 9090:2026, `synth-flange-hex-9090` rev `2026-12-05.4`,
  M6/P1 ×20 full, smooth integral flange, refined D.
- **Evidence:** `D:\work\fastener-research\M2.3.3-flanged-hexagonal-bolts`

## Reference dimensions

| Property | Value |
|---|---:|
| Nominal diameter / pitch / length | 6.0 / 1.0 / 20.0 mm |
| Thread coverage | full |
| Width across flats | 10.0 mm |
| Total head/flange height | 6.5 mm |
| Flange diameter | 13.0 mm |
| Flange thickness | 1.2 mm |
| Flange upper angle | 20° |
| Hex height above flange | 5.3 mm |
| Under-head transition radius | 0.25 mm |
| Head chamfer | 25° |
| End chamfer | 0.6 mm at 45° |
| Overall length | 26.5 mm |

Synthetic, non-normative dataset dimensions.

## Architecture

New isolated entry point:
`geometry/helical/flanged_bolt.py`.

It shares:

- the accepted isolated helical generator;
- `_chamfer_body` from the ordinary complete-bolt integration;
- the under-head transition helper `_make_connector`;
- existing flanged upper-head/hex-prism and flange cone construction;
- existing STEP and preview infrastructure.

The ordinary complete-bolt module and head-specific construction are unchanged. No separate
duplicated thread generator was created. No API, worker, cache, preview endpoint or frontend
is wired to the flanged entry point.

## Coordinates and mechanical regions

Axis Z; bearing plane Z=0; flange/head +Z; body −Z; tip Z=−L.

| Region | Z range |
|---|---|
| Integral flange | 0.0 .. 1.2 |
| Hexagonal head | 0.0 .. 6.5 (intersected with flange cone) |
| Under-head transition | −0.25 .. 0.0 |
| Nominal threaded region | −20.0 .. 0.0 |
| End chamfer | −20.0 .. −19.4 |

The flange supplies the bearing-side material and bearing face; no bearing thickness is
added twice. The total head/flange height is 6.5 mm, not 1.2 + 6.5.

## Flange/head preservation

Detailed head/flange region volume is **627.8280568 mm³**, exactly equal to the existing
Simplified and Visual representations. Flange diameter 13.0 mm, thickness 1.2 mm, conical
upper surface 20°, width across flats 10.0 mm, total height 6.5 mm and bearing plane Z=0 are
preserved. No serrations and no flange geometry change for thread fusion.

## Helical body and termination

The accepted refined-D thread body is built for L=20 with canonical phase and the accepted
0.002 mm root overlap. The existing 0.6 mm / 45° conical end-chamfer envelope is applied;
intentional removal is **1.090429 mm³**, rejected fragments **0.0 mm³**.

The flange/body connection uses the established under-head transition (body radius 3.0 to
3.25 over 0.25 mm) plus the flange disk at Z=0. No full-major cylinder is carried through
thread turns and no arbitrary smooth shoulder is introduced. The termination remains
geometric only; no manufacturing runout is claimed.

## Verified primary result

- Volume **1082.937350 mm³**; Simplified 1190.405537; Visual 1089.380069.
- Head/flange 627.828057 mm³; body remainder 455.109293 mm³.
- 46 faces, 121 edges, 78 vertices; one valid solid/closed shell.
- STEP **1,262,626 bytes**, SHA-256
  `e1a9c888133f6c9d831406efb7d057206cee89a0b9e8cd14c07e180d58170fff`.
- STEP re-import 1082.937495 mm³; compare pass.
- Preview 16,261 vertices / 18,456 triangles / 611,752 bytes / 8.80 s;
  bbox error 0.0081 mm; mesh volume deviation 0.387%; zero
  boundary/non-manifold/inconsistent/degenerate.
- Eight-angle lead **0.999947 mm**, RMS 0.000256; canonical phase preserved.
- Construction approximately 10.2 s, below the preferred 15 s target.

## Additional specimen

M8/P1.25 ×20 full, smooth flange, refined D:

- Volume 2153.932104 mm³; 44 faces.
- STEP 1,058,098 bytes, SHA-256
  `eac870f84766e937e46e65958d01f64ab938e063cfe16a66a053b8b9534a1ba9`.
- Preview accepted with zero boundary/non-manifold/winding/degenerate defects.
- Flange 17.5 mm, total head/flange height 8.0 mm, overall 28.0 mm.

## Ordinary reference regression

M6/P1 ×20 full ordinary and M6/P1 ×30 partial b15 remain accepted and unchanged. Their
tests and geometry are preserved. No flanged change affects the ordinary entry point.

## Tests

Eight new CAD tests cover flanged dataset dimensions, envelope, head/flange preservation,
occupancy/grooves, STEP round-trip, preview boundary absence, the additional M8 specimen and
partial-flange rejection. Total backend tests are **969** (old 961); infrastructure 502;
CadQuery 467; frontend 132 with actual mesh.

## Limitations

- Full thread coverage only; partially threaded flange integration is out of scope.
- Smooth integral flange only; serrated flanges and flanged nuts are out of scope.
- Geometric termination only; no manufacturing runout, functional engagement or ISO/DIN
  conformity.
- Detailed remains unavailable through the application API, worker, cache, preview endpoint
  and frontend.
- Manual SolidWorks acceptance is required for the new specimens.

## Proposed M2.3.4

Partially threaded flanged integration or a second flanged head form, preserving the
accepted full-thread reference and the documented partial-thread supported-domain limits.


## M8 STEP interoperability failure (M2.3.3.1)

The M8/P1.25×20 original STEP is preserved with SHA-256
`eac870f84766e937e46e65958d01f64ab938e063cfe16a66a053b8b9534a1ba9`. It is a valid closed
solid in OpenCASCADE, with material occupancy throughout core/head/flange, and STEP encodes
one `MANIFOLD_SOLID_BREP` and one `CLOSED_SHELL`. SolidWorks nonetheless reports it hollow
and without mass.

No automated difference from the accepted M6 specimen was established. Ordered diagnostic
stages (isolated thread, chamfered thread, mechanical flange/head/connector, thread with
under-head connector, final) and sequential-fusion candidates are in
`D:\work\fastener-research\M2.3.3.1-M8-STEP-interoperability\stage`. The investigation
is not closed until the user tests them and reports the first hollow stage. No geometry
correction or global STEP export change is claimed.


## Under-head connector M8 diagnosis (M2.3.3.2)

SolidWorks stage isolation found F (chamfered thread + under-head connector) as the first
hollow import; A/C/D/E are solid. The current F connector starts its outer profile at body
radius 4.0 exactly at Z=−0.3, coincident with the thread major crest. A root-side cone
candidate F3 (starts at root radius at Z=−0.3 and cones to the bearing radius at 0) passes
native/STEP/preview but changes the under-head transition and reduces the complete M8 volume
to 2152.140553 mm³. It is a diagnostic candidate, **not accepted**, pending SolidWorks
verification. Final fusion-order changes did not help. M6 remains accepted and unchanged.


## User verification and F5 neck result (M2.3.3.2)

Independent SolidWorks results: F3 connector, F3 thread+connector and complete H-F3 import
**solid**; F0 control imports **hollow**. F3 is therefore a successful cross-kernel
interoperability candidate, but it replaces the R0.3 circular under-head fillet with a
root-to-bearing cone and is not selected as the final mechanical construction.

F5 attempted to preserve the fillet and insert a cylindrical radius-4 neck of 0.25P, 0.5P or
1.0P between fillet and thread. All candidates (including a 1e-6 neck overlap) pass native
and STEP checks but **fail preview** at the remaining cylindrical-to-helical boundary. F5
does not eliminate the interface defect. No F5 specimen is submitted for SolidWorks
acceptance; no correction is adopted. M8 remains rejected; M6 remains accepted.


## Fillet-preserving runout candidate F6 (M2.3.3.3)

F6 adds a short root-to-body conical runout (0.25P = 0.3125 mm) below the unchanged R0.3
under-head fillet. Stage F and complete H-F6 pass native, STEP and preview:
821.574223 mm³ and 2154.670232 mm³ respectively, zero mesh defects, lead 1.249854 mm.
The junction is G0, not G1; the runout is an experimental geometric termination, not a
manufacturing-runout or catalogue dimension. F6 preserves the specified fillet and is
pending independent SolidWorks acceptance. F3 remains an interoperability control but
replaces the fillet; F5 is rejected. No code or accepted geometry changed.


## M2.3.3.4 closure — supported domain

The flanged-bolt research phase is closed without universal support.

**Fully accepted:** M6/P1×20 full smooth flanged, refined D: 1082.937350 mm³, head/flange
627.8280568 mm³, 46 faces, accepted native/STEP/preview and independent SolidWorks.

**Rejected:** M8/P1.25×20 full smooth flanged with the original R0.3 fillet. Original
STEP 2153.932104 mm³; SolidWorks reports hollow/no-mass despite OCCT validity and preview.

### Final candidate inventory

| Candidate | Mechanical change | Automated | SolidWorks | Decision |
|---|---|---|---|---|
| F0 | original R0.3 fillet | pass | hollow | reject |
| F3 | cone replaces fillet | pass | solid | interop control, not adopted |
| F5 0.25P/0.5P/1.0P | cylindrical neck preserves fillet | preview fail | not submitted | reject |
| F6-A 0.25P | conical runout preserves fillet | pass | cone solid; F/H hollow | reject |

Established: isolated M8 thread and chamfered thread import solid; mechanical flange/head/
connector imports solid; stage F is the earliest failure; fusion reordering does not help.
Native validity, STEP self-round-trip and watertight preview are insufficient for universal
cross-kernel interoperability. The precise topological mechanism remains unproven; a
fillet-preserving solution is not claimed impossible.

### Deferred research

Backlog A now includes cylindrical/connector-to-helical cross-kernel interoperability,
Boolean-generated trimming and pcurve consistency, and STEP interoperability detection
beyond native validity/mesh topology. Potential reuse of F3 construction principles while
preserving mechanical dimensions remains research. Independent parametric mesh generation
remains separate; a different preview mesh cannot correct a defective STEP.

### Product boundary

M6 is accepted; M8 is rejected. Untested flanged configurations remain unverified. The
public catalogue is not hard-coded to M6 and Detailed remains unavailable through the
application API, worker, cache, preview endpoint and frontend. The next integration milestone
is M2.3.4 hex socket screws; it is not started here.
