# Remaining internal-hex and slotted set-screw variants

- **Status:** M2.3.6 complete. All seven new M6/P1×8 variants passed independent SolidWorks
  acceptance, each after six consolidated manual checks (42/42 total). Together with the
  internal-hex flat reference, all eight set-screw point/drive combinations are accepted in
  the tested synthetic reference domain. Public Detailed remains unsupported.
- **Datasets:** `synth-set-screw-9080` rev `2026-12-07.1` (internal hex) and
  `synth-set-screw-9081` rev `2026-12-07.2` (slotted), `SYNTH 9080/9081:2026`.
- **Reference:** M6/P1×8, refined D, for all variants.
- **Evidence:** `D:\work\fastener-research\M2.3.6.2-set-screw-variants`

## Common geometry

Overall length **8.0 including point**; drive-end plane Z=0; terminal extremity Z=−8.
Drive-end chamfer 0.35/45°. Internal hex WAF3/depth3.5/entrance4.8×0.3. Slotted width1.6,
depth1.8, intended perimeter openings. Point dimensions are dataset-specific:

| Point | Flat | Cone | Dog | Cup |
|---|---|---|---|---|
| diameter | 4.8 | 0.6 tip | 2.6 hex / 2.1 slot | 4.2 |
| axial extent | 0.6 | 2.7 | 1.2 hex / 1.05 slot | 0.9 |
| special | planar face | 90°, base6 | cylindrical extension | opening2.1, depth1.05, 90° |

Synthetic, non-normative.

## Architecture

`geometry/helical/set_screw.py` now dispatches flat, cone, dog and cup points and internal-hex
or slotted drives through the existing accepted Simplified mechanical generator. The gap
between the accepted flat reference and the remaining variants is closed by one shared
construction:

**Detailed = exact mechanical reference − full-length groove tool.**

- Flat/cone/cup: tool spans Z=−8..0; the mechanical terminal envelope truncates the grooves.
- Dog: functional unthreaded cylinder is excluded; tool starts at the accepted dog shoulder
  (−6.8 internal, −6.95 slotted), preserving the dog and its intentional shoulder.
- Slotted: existing perimeter slot is retained; grooves intersect its opening naturally.
- No point/drive algorithm duplicated; no socket/slot re-cut.

The accepted flat construction is unchanged geometrically; the regenerated STEP serialization
hash differs, so the original accepted artifact remains the reference.

## Results matrix

| Point | Drive | Dataset | Volume | Faces | STEP bytes | Preview | SW |
|---|---|---|---:|---:|---:|---|---|
| Flat | internal hex | 9080 | 151.741812 | 159 | 5,456,178 | pass | **accepted** |
| Flat | slotted | 9081 | 165.220016 | 161 | 5,622,999 | pass | **accepted** |
| Cone | internal hex | 9080 | 118.484801 | 116 | 3,940,324 | pass | **accepted** |
| Cone | slotted | 9081 | 131.962707 | 118 | 4,107,045 | pass | **accepted** |
| Dog | internal hex | 9080 | 131.953165 | 150 | 4,425,519 | pass | **accepted** |
| Dog | slotted | 9081 | 146.091639 | 170 | 5,434,684 | pass | **accepted** |
| Cup | internal hex | 9080 | 148.431816 | 154 | 5,257,545 | pass | **accepted** |
| Cup | slotted | 9081 | 161.909972 | 156 | 5,424,345 | pass | **accepted** |

All are one valid solid/one closed shell, positive volume, 8 mm overall, Z=0 drive plane,
terminal Z=−8. STEP re-import/compare pass. Preview has zero boundary, non-manifold,
inconsistent-winding and degenerate elements.

## Drive and point behavior

- Internal hex: socket axis empty; material below; no radial breakthrough. Socket corner and
  root margins remain positive; no global minimum-wall criterion claimed.
- Slotted: intended lateral openings at x=±; one closed shell; material beneath slot.
- Flat: planar face at Z=−8; natural taper intersection; no terminal disc.
- Cone: corrected base6/tip0.6/90°, axial2.7; natural cone/thread intersection; terminal flat
  preserved.
- Dog: unthreaded cylindrical extension and shoulder preserved; groove tool excluded from dog.
- Cup: cavity opening2.1/depth1.05/90°, rim preserved; grooves do not open or fragment the rim.

## Helical and metrology

All use the shared refined-D full-length helix, canonical phase, 0.002 mm root overlap,
algorithm `M2.2.2-D1/E5-2`. The accepted flat lead is 0.999956 mm; the new variants inherit
the shared full-length phase, and dog variants use the same phase truncated at the shoulder.
No new independent per-variant lead measurement is claimed; this is a documented metrology
limitation.

## Performance

Construction 29.7–41.7 s per variant; STEP 3.94–5.62 MB; all below 120 s/16 MiB. The
intermediate groove tool remains diagnostic-only and is not a product specimen; its preview
failure is retained as a documented limitation.

## Additional specimen

M6/P1×12 remains blocked by the isolated-helical sewing failure; no additional specimen.

## Limitations

- One M6/P1×8 reference per variant; no additional lengths.
- Slotted and cup configurations retain their synthetic mechanical approximations.
- All seven new variants are independently accepted; M2.3.6 is complete for all eight
set-screw point/drive combinations. Acceptance remains bounded to M6/P1×8.
- No universal set-screw, strength, ISO/DIN or locking claim.
- Detailed unavailable through the application.

## Proposed M2.3.7

External integration regression across the expanded Detailed catalogue, preserving all
accepted references and deferred limits.

## Tests

Eight new variant tests plus updated unknown point/drive rejection. Backend **1030 passed**;
infrastructure **502**; CadQuery **528**; frontend **132** with actual mesh.
