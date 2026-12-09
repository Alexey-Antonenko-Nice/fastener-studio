# Internal-hex flat-point set screws with genuine helical threads

- **Status:** corrected M6/P1×8 internal-hex flat-point set screw is fully accepted in
  independent SolidWorks, all ten corrective manual checks. This is a bounded synthetic
  reference domain, not universal set-screw support. Public Detailed remains unsupported.
- **Reference:** SYNTH 9080:2026, `synth-set-screw-9080` rev `2026-12-07.1`,
  M6/P1×8, internal hex, flat point, refined D.
- **Evidence:** `D:\work\fastener-research\M2.3.6.1-flat-point-set-screws`

## Dimensions

| Property | Value |
|---|---:|
| Diameter / pitch | 6.0 / 1.0 mm |
| Nominal overall length including point | 8.0 mm |
| Drive-end plane | Z=0 |
| Working face | Z=−8.0 |
| Socket WAF / depth | 3.0 / 3.5 mm |
| Socket entrance diameter / depth | 4.8 / 0.3 mm |
| Drive-end chamfer | 0.35 mm / 45° |
| Flat-face diameter | 4.8 mm |
| Point axial extent | 0.6 mm |
| Point start | Z=−7.4 |
| Nominal helical interval | −7.4 .. −0.35, length 7.05 mm |

Synthetic, non-normative.

## Architecture

New isolated `geometry/helical/set_screw.py`. It builds the exact accepted Simplified
mechanical set screw (point, drive-end chamfer and socket preserved), then subtracts a
full-length groove tool: cylinder over Z=−8..0 minus the complete 8 mm helical body. The
existing point taper and drive-end chamfer naturally truncate the grooves. No fused end
pieces, no point/drive redesign, no socket re-cut, no terminal discs.

## Material separation

Socket WAF 3.0, ideal corner radius 1.732. At the socket/corner region material remains
between the recess and the thread root. Occupancy: socket axis empty; Z=−4.0 material;
corner wall at r=1.8 material; flat/root region at r=2.0–2.2 material; threaded core material;
groove at r=2.7 empty; flat face material; outside empty. No breakthrough or through-hole.
No strength claim.

## Primary result

- Volume **151.741812 mm³**; Simplified 193.313938; Visual 156.094029.
- 159 faces; STEP **5,456,178 bytes**; SHA-256
  `b8c0a9719ed5261695f93973e466abcd79d3cc396f9c14cac827cdba47861ddc`.
- STEP re-import 151.741870 mm³; compare pass.
- Preview 6,282 vertices / 6,338 triangles / 226,840 bytes; 0.523% volume deviation;
  zero boundary/non-manifold/winding/degenerate.
- Eight-angle lead **0.999956 mm**, RMS 4.22e-5, right-hand.
- Construction ~49.9 s, above the 15 s preferred target but below the 120 s limit.

Stages: A mechanical 193.313938 mm³; B full helix 181.723917; C groove tool 44.466154;
H corrected 151.741812. No pre-socket stage exists because the accepted mechanical reference
already contains the socket; the groove cut preserves it.

The original M2.3.6.1 restricted-tool result (154.075947 mm³, 178 faces) is retained as a
**rejected mechanical termination reference**. Its terminal surfaces lay outside the groove
interval and appeared as separate chamfered discs. It is not accepted. The corrected full-length tool intersects both terminals naturally.

## Additional specimen

M6/P1×12 flat/hex was attempted but the existing isolated helical generator rejects its
11.05 mm band with `Helical band sewing left 4 free edges`. No integration artifact was
produced and the generator was not modified. This is a bounded isolated-helical limitation;
no additional specimen was generated.

## Cross-kernel status

**Fully accepted for the tested M6/P1×8 reference.** All ten corrective manual checks passed:
natural drive/point terminations, no terminal discs/shoulders, preserved socket and material,
no breakthrough, planar working face, correct dimensions, genuine thread, one solid and
representation equivalence. No universal set-screw support, strength/ISO/DIN or locking claim.

## Limitations

- Internal-hex flat point only; slotted, cone, dog and cup points out of scope.
- Only M6/P1×8; M6×12 is blocked by the current isolated-helical band limit.
- STEP 5.46 MB and 159 faces exceed preferred targets, though within limits.
- The groove tool itself is a valid diagnostic solid but its preview is not a product
  deliverable; the corrected set screw preview passes.
- Cross-kernel acceptance is limited to the tested M6/P1×8 reference; Detailed remains
  unavailable through the application.

## Tests

Ten new set-screw tests. Backend **1022 passed**; infrastructure **502**; CadQuery **520**;
frontend **132** with actual mesh.

## Tests

Ten set-screw tests, updated for the full-length interval and angular groove sampling.
Backend **1022 passed**; infrastructure **502**; CadQuery **520**; frontend **132** with actual
mesh.

## M2.3.6 completion

M2.3.6 is complete: the seven remaining M6/P1×8 point/drive variants are independently
accepted (42/42 manual checks), so all eight set-screw combinations now have accepted
Detailed references alongside this internal-hex flat reference. The accepted flat artifact
remains SHA b8c0a971…; regenerated serialization differs only by hash.
