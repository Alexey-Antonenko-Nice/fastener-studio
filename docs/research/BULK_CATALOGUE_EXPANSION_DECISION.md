# Bulk catalogue expansion decision

## Decision and scope

Reconciled the 136 configurations in `bulk-engine-validation/manifest.json`
against the production catalogue loaded by the application from the fresh
`origin/main` worktree at `a6c2237505c9223ea2018a85f665fcc071e5885d`.
[PR #11](https://github.com/Alexey-Antonenko-Nice/fastener-studio/pull/11)
was merged before this work began.

| Disposition | Physical configurations |
|---|---:|
| Already in production | 62 |
| Ready to add | 0 |
| Held | 74 |
| **Total** | **136** |

No catalogue-data change is appropriate in this batch: the 47 bolt rows
previously marked research in the input manifest already match the current
production dataset, and every other non-production row retains a restricted
publication status and/or an edition-unlinked research identity. Those
statuses were not changed or promoted. The exact row-by-row key, disposition,
dataset revision and reason are in
[`bulk-catalogue-reconciliation.csv`](./bulk-catalogue-reconciliation.csv).

## Production catalogue before and after

Counts are physical configurations loaded and exposed by the production API,
not representation runs. The PR adds no configurations, so before and after
counts are identical.

| Family | Current production configurations | Rows in the 136 already present | Ready to add | Held from the 136 | After PR |
|---|---:|---:|---:|---:|---:|
| Hex bolts | 53 | 53 | 0 | 0 | 53 |
| Socket/other headed screws | 0 | 0 | 0 | 6 | 0 |
| Countersunk screws | 0 | 0 | 0 | 0 | 0 |
| Set screws | 0 | 0 | 0 | 16 | 0 |
| Nuts | 3 | 3 | 0 | 26 | 3 |
| Washers | 6 | 6 | 0 | 26 | 6 |
| **Total** | **62** | **62** | **0** | **74** | **62** |

The current application catalogue contains four production datasets:

| Dataset ID | Revision | Physical configurations |
|---|---|---:|
| `iso-4017-2014-hex-full` | `2026-12-13.3` | 53 |
| `iso-4032-2023-hex` | `2026-12-13.2` | 3 |
| `iso-7089-2000-flat` | `2026-12-13.2` | 3 |
| `iso-7093-1-2000-large-flat` | `2026-12-13.1` | 3 |

The 47 additional ISO 4017 lengths from commit `44720a0` were checked by
standard, edition, form, diameter, pitch, length and full-thread coverage:
**47/47 are exact matches** in `iso-4017-2014-hex-full` revision
`2026-12-13.3` (M6: 15, M8: 16, M10: 16); none needs importing. The manifest's
`production=false` flag for those 47 reflects its older base snapshot, not
current production state. These remain supplier-listed Böllhoff catalogue
length positions, not a claim of a complete ISO 4017 length range.

## Nut-height reconciliation and accepted geometry

The manifest recorded pre-correction midpoint inputs. The production resolver
and PR #11 validator use the current dataset `iso-4032-2023-hex`, revision
`2026-12-13.2`:

| Production nut | Manifest height (mm) | Current dataset height (mm) | Validator expected `nut.height` (mm) | Re-imported measurement (mm) |
|---|---:|---:|---:|---:|
| M6 × 1.0 | 5.05 | 5.2 | 5.2 | 5.200000000000551 |
| M8 × 1.25 | 6.62 | 6.8 | 6.8 | 6.800000000000814 |
| M10 × 1.5 | 8.22 | 8.4 | 8.4 | 8.400000000000539 |

Both representations measured the same values within the validator's
0.001 mm feature tolerance. The approved production outer chamfers remain
M6 0.7 radial × 0.3 axial, M8/M10 0.8 × 0.4; approved bore entrances remain
M6 6.4 × 0.3, M8 8.4 × 0.4 and M10 10.4 × 0.4 mm.

For the edition-unlinked research M64 nut, the corrected dataset retains its
research identity and approved outer chamfers of **6.60 mm radial × 2.73 mm
axial at both ends**. The previously undersized 1.20 × 0.80 mm geometry fails
the four outer-chamfer feature checks; the corrected geometry passes. No
SolidWorks re-inspection is requested: the approved SolidWorks decisions carry
forward, and the corrected automated measurements settle the known discrepancy.

## Validation evidence and representation runs

The original bulk manifest contains 136 physical configurations and 240
representation runs: 104 Simplified, 104 Visual and 32 washer
not-applicable runs. Its socket/nut inputs predate the corrected data, so its
socket/nut measurements are superseded by the merged PR #11 implementation.
That corrected matrix covers 35 physical configurations (6 ISO 4762 sockets
and 29 ISO 4032 nuts) in 70 representation runs, with 959 feature checks:

- all 70 generated-to-re-imported STEP volume comparisons passed;
- maximum observed absolute volume difference was
  `2.37196e-08 mm3` (maximum relative difference `1.82321e-13`);
- all 959 applicable feature checks passed for the corrected configurations;
- the fresh corrected-matrix rerun also passed all 70 volume comparisons,
  959 feature checks and 48 expected-defect regression checks, with zero
  unexpected failures;
- 19 independently approved STEP reference comparisons were available and
  passed; 51 runs had no independent reference and remain marked unavailable;
- no unexpected failures were reported.

The full backend test suite passed: **998 passed**. Frontend validation passed
with **134 tests passed, 1 skipped**, and the frontend production build passed.

The PR #11 volume tolerance is `1.0e-04 mm3` absolute plus `1.0e-06` relative.
The corrected research inputs used by that implementation are
`research-iso-4762-2004` revision `bulk-2026-12-14.2`
(SHA-256 `6ac95f326ac9e25d960b7440bbe6daf3cf653c5338c068f0ca3e1821a39e8619`)
and `research-iso-4032-untagged` revision `bulk-2026-12-15.1`
(SHA-256 `cdb958873f3fb2ec27793587d26aad117b45131516cd84c0aa701623df89e6c9`).
Both retain `reuse_status=restricted` and `catalogue_scope=development`;
neither is promoted by this report.

There are no new production additions or newly exposed families/forms in this
PR. Accordingly, no new browser selection, preview or download journey is
claimed; the PR does not change application behaviour. Existing M1.9.3
production browser acceptance covers the bolt length selection, preview and
STEP download path.

## Exceptions and unlock criteria

This is the single exception list for the 74 held manifest rows and the
relevant zero-eligible inventory groups outside the 136-row denominator.

| Affected rows | Exact finding | What unlocks the first production group |
|---|---|---|
| 6 ISO 4762:2004 socket screws | Corrected geometry and exact full/partial thread coverage are validated, but the research dataset is `restricted`/`development`. | Owner's explicit source-use/publication approval for the dataset; retain ISO 4762:2004 identity and existing geometry. |
| 26 research nuts | The recorded standard edition is `not-stated`; corrected research geometry remains `restricted`/`development`. | Edition-specific source evidence and the owner's source-use/publication audit. Keep the existing unlinked identity unless evidence supports a link. |
| 26 research washers | The recorded standard edition is `not-stated`; the research source remains `restricted`/`development`. | Edition-specific dimensional evidence and the owner's source-use/publication audit; do not infer an edition from a dimensional match. |
| 16 M6 flat-point set screws | Supplier designation is `ISO 4026 / DIN 913`, edition not stated, with equivalence not established; source reuse/publication terms are unresolved. | Exact standard/edition evidence and owner's permission for the supplier-derived content. The recorded 16 geometries already have successful bulk generation results. |
| 3 short M6 flat-point set screws outside the 136 | The reported 120-degree short-point feature is unsupported by the current generator's fixed 45-degree frustum. | Add and validate a 120-degree point capability, or obtain evidence that the supplier's reported feature does not apply to the exact pairs. |
| Countersunk inventory (outside the 136) | No retained pair has a complete CAD input join. The exact gaps include pitch, head/slot profile, `drive_recess_depth`, drive width/span/depth and `thread_coverage`; the sample model does not establish a standard-valid pair. | An edition-linked pair with complete dimensions and thread coverage, plus demonstrated support for its exact drive form. |
| Other ISO 4762 pairs outside the 136 | `thread_coverage` is unresolved for 255 source-listed pairs. Partial-thread cases additionally need the applicable Table 1 cell and `b`, `l_s,min`, `l_g,max` treatment; do not infer coverage from adjacent lengths. | Exact Table 1 cell classification and the edition-specific thread-start/extent rule for each pair. |
| ISO 4017 source identity note | The retained publisher sources conflict between 2014 and 2022; the current dataset intentionally preserves ISO 4017:2014. Böllhoff positions are supplier stock availability, not a standard-wide length matrix. | No change needed for this batch. Revisit only if authoritative edition evidence changes the dataset identity or documented stock positions. |
| Earlier M64 defect regression (not a current failure) | Old outer chamfers measured about 1.197 mm radial × 0.800 mm axial against the approved 6.600 × 2.730 mm at both ends; it fails `nut.external_top`, `nut.external_top_depth`, `nut.external_bottom`, `nut.external_bottom_depth`. | Already settled by the corrected M64 data; both representations pass. |
| Earlier M6×20 socket defect regression (not a current failure) | The deliberately chamferless solid fails `socket.thread_tip` (5.329 expected / 6.000 measured), `socket.head_top` (0.500 / 0.000 radial), `socket.head_lower` (0.300 / 0.000 radial), and `socket.entrance` (6.200 / 5.000 opening), Simplified and Visual. | Already settled by the approved socket geometry; both representations pass. |

### Separate owner publication-rights audit

The 74 held rows retain the research datasets' existing `restricted` reuse
status and `development` scope. The required owner review is source-use and
publication permission for the six socket, 26 nut, 26 washer and 16 set-screw
groups. Permission is not assumed from successful CAD generation or from a
supplier listing. No publication status or catalogue eligibility flag was
changed.

## Reproducibility

- Production catalogue was loaded through the application's catalogue loader
  and production exposure filter at the recorded base commit.
- Bulk manifest SHA-256:
  `4c9c835dd792d9c906ed83214d09e07b3c5159592260e968b545c8d07f5662a1`.
- The row-level ledger records exact production matches, held-source dataset
  revisions, historical manifest flags, supplier availability basis and
  per-row reasons.
- PR #11 implementation: [`scripts/validate_feature_volume_matrix.py`](../../scripts/validate_feature_volume_matrix.py);
  corrected result and measurement tables:
  [`docs/inspection/VOLUME_MATRIX_REPORT.md`](../inspection/VOLUME_MATRIX_REPORT.md)
  and [`docs/inspection/volume-matrix-report.json`](../inspection/volume-matrix-report.json).
