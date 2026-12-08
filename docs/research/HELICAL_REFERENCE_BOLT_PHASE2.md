# Reference hexagonal-head bolt with genuine helical threads — phase 2

- **Status:** isolated Detailed reference construction implemented; public Detailed remains unsupported
- **Reference:** `synth-hex-9060` revision `2026-11-27.1`, `SYNTH 9060:2026`, M6×P1×20 full
- **Evidence:** `D:\work\fastener-research\M2.3.1-reference-hexagonal-bolt`

## Reference and coordinate contract

The existing synthetic ordinary hex-head dataset was resolved through the catalogue and
domain resolver. No fixture was modified. Dimensions: across flats 10.0 mm, head height
4.0 mm, bearing face diameter 8.7 mm, bearing height 0.5 mm, head chamfer 25°, under-head
transition radius 0.25 mm, end chamfer 0.8 mm at 40°, nominal body 20.0 mm (overall
24.0 mm).

Z is the mechanical axis, the bearing plane is Z=0, the head is toward +Z and the body
toward −Z. Head vertices start at 30°, giving X across flats and Y across corners.

## Architecture

`src/fastener_studio/geometry/helical/complete_bolt.py` is a narrowly scoped internal
entry point. It reuses:

- the existing upper-head/hex-prism construction from `geometry/hex_head.py`;
- resolved dimensions only;
- the validated refined-D helical generator;
- existing STEP and preview infrastructure.

It is **not** connected to the application API, worker protocol, preview activation,
frontend, cache or the Detailed representation. Simplified and Visual remain unchanged.

## Mechanical regions

| Region | Z range |
|---|---|
| Head | 0.5 .. 4.0 |
| Bearing face/disk | 0.0 .. 0.5 |
| Under-head transition/runout | −0.35 .. 0.0 (resolved blend −0.25 .. 0.0) |
| Nominal thread envelope | −20.0 .. 0.0 |
| Complete helical region | −19.2 .. −0.25 |
| End chamfer | −20.0 .. −19.2 |

Full-coverage semantics are preserved. The complete profile is clipped by the mechanical
transition and chamfer; no exact fully-formed length is invented.

## Integration construction

1. Build the existing head upper solid and intersect it with the accepted hex prism.
2. Build the refined-D helical body for the exact nominal length.
3. Intersect the body with the resolved conical end-chamfer envelope. The envelope is a
   cone extending above the chamfer so no tangent top plane creates an open mesh seam.
4. Build the bearing cylinder and under-head transition, including a small internal
   root-overlap stub below the transition. This prevents a coincident external shoulder.
5. Fuse body, transition/bearing and head; validate one solid/shell.
6. Export STEP and tessellate through the existing infrastructure.

The under-head termination is a geometric transition/runout only. It is not a
manufacturing runout claim and no arbitrary unthreaded shoulder is introduced.

## Accuracy and topology

- Native/STEP volume: 786.398 mm³; one valid solid; 44 faces.
- Overall envelope: 10.000 × 11.547 × 24.000 mm; body exactly 20 mm; bearing plane Z=0.
- Head-region volume exactly equals the existing Simplified and Visual heads at
  331.9555 mm³.
- Simplified total 893.016 mm³; Visual 797.308 mm³; Detailed 786.398 mm³.
- Detailed body 454.443 mm³, consistent with the isolated helical body plus transition
  and chamfer.
- Independent occupancy at **r=2.700 mm**, strictly between root and major radii:
  169 interior and 191 exterior angular samples at Z=−10, identical native and STEP;
  interior arc advances 45° per 0.125 mm. A smooth R3 cylinder negative control has
  zero exterior samples and is rejected as a thread.
- Central lead, original 8-angle sector: **0.999947 mm**, RMS 0.000256; uniformly offset
  8-angle sector: **1.000086 mm**, RMS 0.000058. The 225° anomaly was investigated and
  traced to a slab-boundary-truncated crest sample, not a geometry or classification
  defect; all raw samples are retained.
- Under-head stub Z=−0.35..−0.25, radius root 2.3866 → body 3.0; all r=3.01 samples
  exterior, so no external shoulder below the transition.
- End-chamfer reconciliation: isolated 454.3318 − chamfered 452.5877 =
  **1.744116 mm³ intentional removal**; rejected fragments **0.0 mm³**.

## STEP and preview

- STEP: 1,198,457 bytes; SHA-256
  `0253c483439d3cd3f0899a2c3a6057f96dbec6b1718682652d48081a9e030a81`.
- Re-import: one valid solid, volume 786.3982 mm³, bbox and volume within accepted
  tolerances.
- Preview: 16,471 vertices, 18,640 triangles, 619,000 bytes, 9.69 s; zero boundary,
  non-manifold, inconsistent-winding and degenerate triangles; bbox error 1e-7 mm;
  mesh volume deviation 0.462%; accepted.
- Preferred construction target ≤15 s met at ~10.2–10.4 s. STEP is below 2 MiB.

## Tests

Nine CAD tests in `tests/test_geometry_detailed_bolt.py` cover the reference dataset,
envelope, head/bearing preservation, r=2.7 groove occupancy and phase progression on
native and STEP geometry, the smooth-cylinder negative control, internal under-head
stub, chamfer-volume reconciliation, volume ordering, STEP round-trip and
partial-coverage rejection. Total automated tests are **954** (old 952); Detailed
remains unavailable through the public API.

## Limitations

- Full-coverage only; partially threaded integration is deliberately out of scope.
- Geometric under-head runout only; no manufacturing runout conformity.
- No functional bolt–nut engagement, ISO/DIN conformity, internal threads or other
  families.
- The transition overlap is a construction solution to coincident-face/seam behavior and
  is documented as such.
- Manual SolidWorks acceptance is required.

## Proposed M2.3.2

Partially threaded bolt integration with explicit unthreaded-shank and runout regions,
reusing this head/bearing/chamfer architecture without changing Simplified/Visual.
