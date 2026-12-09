# External helical integration regression — Phase 2 audit

- **Status:** M2.3.7 and M2.3.7.1 accepted and complete. Eight representative regenerated
  specimens passed independent SolidWorks review (32/32 checks); fourteen regenerated specimens
  retain historical acceptance and partial geometric-equivalence status. M2.4.1 is not started.
- **HEAD:** `a28102efe8997ac255c3d2d97c9ec210ef3d2382`.
- **Evidence:** `D:\work\fastener-research\M2.3.7-external-integration-regression`.

## Accepted scope

Twenty-two complete Detailed external-thread references:

- 2 ordinary hexagonal (M6×20 full, M6×30 partial b15);
- 1 smooth flanged M6×20;
- 5 socket-headed (cylindrical M6×20; standard button M6×20/M6×16; flanged button
  M6×20/M6×16);
- 6 countersunk (internal-hex M6×20/M6×12; slotted/Phillips/Pozidriv/hexalobular M6×20);
- 8 set screws (internal-hex/slotted × flat/cone/dog/cup, M6×8).

This is **22 of 270** actual resolved external mechanical configurations, spanning all
**18 external mechanical variants**. It is not universal Detailed support.

## Catalogue reconciliation

- External mechanical variants: **18**.
- Resolved external configurations: **270** (210 full, 60 partial).
- Distinct diameter/pitch pairs: **9** (M3–M16).
- Complete accepted references: **22**.
- Isolated helical evidence exists for selected M6, M8 and M16 constructions; isolated bodies
  are not counted as complete fasteners.
- No exhaustive generation across the catalogue was attempted.

## Regeneration

All 22 references regenerated from the committed baseline into a fresh directory. Zero
construction/STEP/preview failures.

- All 22: one valid solid/one closed shell.
- Face counts match historical acceptance.
- Volume differences ≤0.00135 mm³.
- STEP re-import/compare pass.
- Preview passes with zero topology defects.
- All historical artifacts preserved; **zero byte-identical** regenerated STEP files.
- Geometry equivalence classified **consistent but partially verified**; no full bidirectional
  deviation.

## Metrology

Representative developed leads:

- ordinary/socket M6 ~0.999947 mm;
- countersunk ~0.999961 mm;
- corrected flat set ~0.999956 mm;
- set variants inherit shared full-length phase; dog phase truncated at shoulder.

Per-reference lead/flank/pitch-line measurements are incomplete. Global/local minimum-wall
metrology remains incomplete. No strength or locking claim.

## Performance

Fresh audit measurements (not universal):

- build min 3.43 s, median 12.10 s, max 19.51 s;
- STEP 671,573–5,623,001 B;
- preview 165,168–627,184 B;
- max 16,678 vertices / 18,908 triangles.

All within 120 s / 16 MiB / 32 MiB / 500k / 750k limits. Historical set-screw times were higher
(~49.9 s); timing variability is acknowledged. Boolean/groove construction is the principal
cost; no optimization performed.

## Cross-kernel and failures

M16 root defect was fixed; M8 smooth flanged remains rejected by SolidWorks despite
OCCT/STEP/preview validity. F3 is a positive diagnostic control, not a product. F5/F6 remain
rejected. Corrected flat set is accepted; original terminal-disc specimen rejected. The exact
cross-kernel mechanism remains hypothetical. Consolidated register: 20 entries in
`docs/research/HELICAL_EXTERNAL_FAILURE_REGISTER_PHASE2.md`.

## Historical hash and performance clarification

All 22 historical accepted hashes were available and matched preserved files; no missing or
unexpected hashes. Fresh build timings are Detailed-builder-only and are not directly
comparable to historical wall-clock observations; no optimization claim is made. See
`inventory/hash-comparison.md` and `performance/clarification.md`.

## Application isolation

Detailed remains absent from public catalogue, API, service, worker, cache, preview endpoint
and frontend. Public generation uses mechanical `build_set_screw`, not the Detailed research
module. No production eligibility change.

## Architecture

- Ordinary/flanged/socket: additive body + connector + accepted head.
- Countersunk: accepted conical head + body at sharp junction.
- Set screws: subtractive full-length groove tool; dog point excluded.
- Shared helical/chamfer/STEP/preview infrastructure.
- No refactor or consolidation performed.

## Verification

Freshly executed from HEAD `a28102e…`:

- backend full + CAD: **1030 passed** (1347.25 s);
- infrastructure: **502 passed**, 528 deselected (55.04 s);
- frontend: **131 passed + 1 skip** (2.5 s);
- frontend actual mesh: **132/132** (1.9 s).

No product code or tests changed. All 22 historical hashes matched; regenerated STEP files are
not byte-identical. Geometry equivalence remains partial. Eight representative regenerated
specimens were independently accepted (32/32); the other fourteen retain historical acceptance
and partial equivalence evidence. This does not renew all 22.

## Final representative acceptance

Accepted: ordinary M6×20 full, ordinary M6×30 partial b15, smooth flanged M6×20, cylindrical
socket M6×20, countersunk Pozidriv M6×20, internal-hex flat set M6×8, internal-hex dog set
M6×8, slotted cup set M6×8. Each 4/4 checks; 32/32 total. No universal support or mathematical
identity claim.

## Research priorities

1. Cross-kernel B-rep/STEP interoperability (product-critical).
2. Helical robustness across diameter/pitch/length.
3. Termination/E5 seam construction.
4. Set-screw Boolean performance/B-rep complexity.
5. Quantitative metrology.
6. Independent preview mesh (low/deferred).

## Internal-thread readiness

External profile and 22 accepted references provide a usable foundation for **bounded M2.4.1
isolated internal-thread feasibility**, with external M6/M8 controls and no public integration.
Cross-kernel and termination/E5 remain separate research risks. General Detailed integration is
not ready.
