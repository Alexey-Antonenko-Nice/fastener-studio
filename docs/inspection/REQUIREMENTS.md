# Fastener feature inspection requirements

This package answers: “Which features must this configuration contain?” and
“Which features survive STEP export/re-import?” It is separate from SolidWorks
approval and does not certify manufacturing conformity.

## 57-variant inventory

`variant-inventory.csv` is the assignment inventory snapshot from
`standard-data-inventory/engine-forms.csv`; its `form_id` is the exact variant
identity. `checklists.json` registers every inventory `form_id` once, and
`variant-coverage.csv` plus `variant-coverage-audit.json` record the exact-ID
comparison: 57 inventory IDs, 57 registry entries, zero missing IDs, zero extra
IDs and zero duplicates in the inventory, registry or coverage CSV. Do not
substitute standard designations or generated sequence IDs for these form IDs.

All 57 variants have a documented checklist-module mapping. Executable STEP
feature inspections currently exist for two profiles only:
`head:cylindrical:internal_hex` (reviewed ISO 4762 socket-head screw profile)
and `nut:hex` (reviewed normal hex nut profile). The other 55 mappings are
documentation coverage, not executable STEP inspection claims.

Shared modules are:

- `body`: validity, one solid, positive volume and bearing datum.
- `head`: head diameter, head height and upper/lower rim features.
- `drive`: socket across-flats, usable depth and entrance.
- `point`: point applicability and dimensions.
- `flange`: flange diameter, thickness and upper angle.
- `thread`: full/partial coverage and thread-transition landmark.
- `nut`: normal nut width, height, bore, entrances and external chamfers.

## Reviewed profiles

### ISO 4762 socket-head screws

Executable inputs and STEP locations:

- threaded tip: end-chamfer length/angle, independent distal-tip datum;
- upper head rim: radial/axial top-chamfer values;
- lower bearing rim: radial/axial lower-chamfer values;
- socket entrance: opening diameter and entrance depth;
- head diameter and height, bearing-face-to-tip length;
- socket across-flats at mid-depth and usable depth.

Portable regression fixtures cover M6×35, M6×40 and M6×60, each with a
26.5 mm resolved threaded extent. The selected thread starts are respectively
8.5, 13.5 and 33.5 mm from the bearing-face datum `Z=0` (nominal length minus
threaded extent).

For Visual STEP, the inspected landmark is the **root-cylinder centre of the
groove nearest the bearing face**, not the first groove from the distal tip.
The model's visual-groove convention places that landmark 1.1375 mm beyond
the selected start for these controls; the measurement subtracts this offset
to check the selected transition and infer the 26.5 mm extent. For Simplified
STEP, the resolved start and extent remain recorded as input evidence, while
both physical locations are `unobservable` because shank and thread-envelope
diameters are equal.

### Normal hex nuts

Independent sections are used for upper/lower external chamfers and bore
entrances. External measurements use a section through opposite hex corners.
The bore and bearing-land measurements use horizontal sections at named datums.
M1.6 and M6 are accepted positive references.

The M64×6 normal hex profile (95 mm across flats; source edition not stated)
has a profile-specific approved reference: **6.60 mm radial cut and 2.73 mm
axial depth at both outer ends**, approved by Alexey from SolidWorks review.
The upper and lower radial cuts and axial depths are measured independently on
the re-imported Simplified and Visual STEP files. These values apply only to
this M64 profile; they are not a general nut proportion rule.

The prior M64 model with 1.20 mm radial cuts and 0.80 mm axial depths at both
ends is retained as a negative regression. Its STEP must remain one valid solid
with the expected envelope, while both ends fail the approved profile-specific
chamfer checks. The absence of a general proportion limit for other sizes
remains an open engineering decision.

## Approved-size matrix

The executable post-export coverage is extended beyond the original fixture
pair to the approved per-size references:

- ISO 4762 M6×20 and M8×30, both Simplified and Visual, exercising the four
  existing socket chamfer IDs independently;
- ISO 4032 normal hex nuts M1.6, M6, M8, M10 and M64, both representations,
  exercising both outer chamfers and both bore entrances (opening and axial
  depth) independently;
- the accepted production M8/M10 values (0.80 mm radial × 0.40 mm axial, with
  8.40/0.40 and 10.40/0.40 mm bore entrances) are preserved as references and
  are not replaced by a general rule;
- the M64 6.60 mm radial × 2.73 mm axial approved dimensions are checked at
  both ends in both representations;
- the earlier undersized M64 (1.20 mm radial × 0.80 mm axial) remains a
  negative regression so that the presence of a chamfer alone cannot pass;
- the earlier socket profile with all four chamfers omitted fails exactly the
  four named socket IDs while the valid solid and envelope checks pass.

The approved-size report is `approved-size-report.json`; the generated
expected/measured rows use the existing checklist IDs. A visual-thread bore
measurement now uses the smallest internal cylindrical crest diameter rather
than a phase-dependent mid-height slice. See
[APPROVED_SIZE_MATRIX.md](APPROVED_SIZE_MATRIX.md).

## Bulk corrected-size volume matrix

`scripts/validate_feature_volume_matrix.py` applies the PR #10 post-export
checks to all 35 corrected socket/nut configurations from the existing
bulk-validation manifest: 6 ISO 4762 socket screws and 29 ISO 4032 nuts,
including the accepted production M6/M8/M10 rows. The 70 Simplified/Visual
runs produce 959 individual feature checks and all pass. The bulk manifest
contains 136 rows; the 101 bolt, set-screw and washer rows are outside this
matrix, and no target configuration is missing.

The same script records generated volume, re-imported STEP volume and signed
difference for every run. Repeated exports of seven approved size profiles in
both representations established a maximum observed absolute error of
2.37e-08 mm3 and relative error of 1.82e-13; the documented tolerance is
1.0e-04 mm3 absolute plus 1.0e-06 relative. All 70 corrected export-volume
comparisons pass. Independent approved STEP references are available for 19
runs and all pass at the reported precision; the remaining 51 runs are explicitly
marked unavailable (the 24 research nut sizes without an approved STEP,
M8/M10 Visual and M64 Visual).

The earlier undersized M64 and the earlier socket with all four chamfers
omitted are run through the same volume and feature checks. The M64 legacy
volume is 931.97 mm3 larger than the approved model (clearly detectable) and
fails the two radial and two axial outer-chamfer IDs at both ends. The missing
socket chamfers are 11.19 mm3 (Simplified) and 5.87 mm3 (Visual) larger and
fail exactly the four named socket IDs. Both defects pass the generated-to-
reimported export-volume comparison. The 2 defect configurations give 4 runs
and 48 checks. The full suite passes: 998 tests. See
[VOLUME_MATRIX_REPORT.md](VOLUME_MATRIX_REPORT.md).

## Status meanings

- `pass`: independent measurement is within tolerance.
- `fail`: required input or measured location is absent/wrong.
- `unobservable`: the representation cannot expose the physical landmark.
- `open`: no approved dimensional target exists; excluded from passed total.

## Commands

```powershell
$env:PYTHONPATH="D:\work\fasteners-feature-inspection\src"
& D:\work\fv-repair\Scripts\python.exe scripts\inspect_feature_regression.py
& D:\work\fv-repair\Scripts\python.exe scripts\inspect_approved_sizes.py
& D:\work\fv-repair\Scripts\python.exe scripts\validate_feature_volume_matrix.py
& D:\work\fv-repair\Scripts\python.exe -m pytest -q tests\test_feature_inspection.py
& D:\work\fv-repair\Scripts\python.exe scripts\build_feature_checklists.py
```

The generated machine-readable report is
`docs/inspection/sample-report.json`.
