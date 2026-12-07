# Helical shared-boundary construction — phase 2 research

- **Status:** research complete; Method F not validated; Detailed remains unsupported
- **Branch:** `research/helical-threads`
- **Combined research baseline:** `206d46d0128f07258f7bafc3bfe36ac6644b5aeb`
- **Stable prototype:** dereferenced `v0.1.0-prototype` =
  `cccd94c5d24dd0ac383df9cb9eea2bf18589ac0c`
- **Evidence:** `D:\work\fastener-research\M2.1.3-shared-boundary-construction`

## Objective

Investigate mathematically compatible shared-boundary helical surfaces to remove the
long-surface root/flank free-edge failure without relying on block subdivision, and to
decide whether a complete-envelope construction can replace refined D/E5.

## Reconciled earlier findings

- M16/P2×50 E5 uses **five 5-pitch blocks**, not ten. The 92-face/5,089,438-byte
  specimen remains the same.
- For symmetric flank slope 1.737698, the included angle is
  `2 atan(1/m) = 59.8386°`, not 59.96°. The 0.25° target is still met.
- The 253.75 s high-density M10 run was a historical extended diagnostic, not repeated in
  M2.1.3.
- Station-density results are condition-specific: M2.1.1 M6/0.010 mm overlap allowed
  8/12/16/48 and failed 24/32; refined M6/0.002 mm allowed 8/12/16 and failed 24/32;
  M10/P1 failed 12/24 and passed 48 only in the extended diagnostic; M16/P2 failed 12 and
  passed 24 at 41.98 s. Validity is non-monotonic.

## Implemented Method F experiments

- **F1:** four ruled faces between common helix edges (root, crest start, crest end,
  root). One-pitch, five-pitch and twenty-pitch M6 specimens all reported **8 free
  edges**; no valid solid. Sewing tolerances 1e-5–1e-2 did not fix them; actual-edge caps
  raised `StdFail_NotDone`.
- **F2:** explicit shared 3D edge and `BRepBuilderAPI_MakeFace(surface, wire)` produced an
  **invalid face**, consistent with missing/incorrect p-curves and SameParameter
  consistency.
- **F3:** complete envelope not achieved because F1/F2 did not yield a closed lateral
  shell. No zero-overlap or core-free result exists.

Sharing the generating helix edge is not sufficient. The face boundary curves after
ruled-surface construction are independently parameterized and do not match topologically.

## Accuracy, volume, topology

No F B-rep was valid, so no F accuracy, volume, topology, STEP or preview result is claimed.
The accepted refined-D/E5 results remain: refined D M6×20 5.60 s, 1,120,433 B, 27 faces,
−0.0507%; E5 M10/P1×30 5.07 s, 2,957,095 B, 62 faces, −0.0227%; E5 M16/P2×50 5.90 s,
5,089,438 B, 92 faces, −0.0222%. E5 M10/M16 remain above the preferred 2 MiB STEP target.

## Recommended direction

Retain the bounded hybrid:

- refined D for M3–M10/P1.5 and fractional lengths;
- E5 for M10/P1×30 and M16/P2×50;
- no automatic routing.

Method F requires a genuine p-curve/SameParameter shared-edge implementation and a
validated complete envelope before reconsideration. Do not describe F as successful.
Small-pitch F, F fractional construction and an F STEP specimen index are explicitly
incomplete because the one-pitch diagnostic failed.

Detailed remains unsupported. No production-facing source, fixture, API, worker, cache,
preview, frontend or resource-limit change was made. Manual SolidWorks inspection of the
retained D/E5 specimens remains required.
