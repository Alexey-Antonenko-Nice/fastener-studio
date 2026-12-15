# Fastener feature inspection requirements

This package answers: “Which features must this configuration contain?” and
“Which features survive STEP export/re-import?” It is separate from SolidWorks
approval and does not certify manufacturing conformity.

## 57-variant inventory

`variant-coverage.csv` contains exactly 57 unique inventory IDs. The inventory
is derived from the existing candidate-standard catalogue: 45 candidate
identities followed by 12 representative ISO/DIN counterpart identities.
Entries with no edition or dimensional profile remain `unresolved`; they are
checklisted but have no executable dimensional target.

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

The M6×35, M6×40 and M6×60 resolved thread starts are 8.5, 13.5 and
33.5 mm from the bearing-face datum `Z=0`. The selected start is input evidence.
The first visual groove is a separate landmark. In Simplified there is no
diameter transition, so the check reports `unobservable`.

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

## Status meanings

- `pass`: independent measurement is within tolerance.
- `fail`: required input or measured location is absent/wrong.
- `unobservable`: the representation cannot expose the physical landmark.
- `open`: no approved dimensional target exists; excluded from passed total.

## Commands

```powershell
$env:PYTHONPATH="D:\work\fasteners-feature-inspection\src"
& D:\work\fv-repair\Scripts\python.exe scripts\inspect_feature_regression.py
& D:\work\fv-repair\Scripts\python.exe -m pytest -q tests\test_feature_inspection.py
& D:\work\fv-repair\Scripts\python.exe scripts\build_feature_checklists.py
```

The generated machine-readable report is
`docs/inspection/sample-report.json`.
