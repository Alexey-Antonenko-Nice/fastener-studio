# Approved-size post-export feature inspection matrix

This is the approved-size extension of the feature checklist introduced in PR #9. It reuses the existing checklist feature IDs; no new checklist IDs were added. The authoritative machine-readable rows, including expected and measured values for every pass and failure, are in `approved-size-report.json`.

## Automated coverage

| Profile | Approved size | Representations | Checklist IDs exercised |
|---|---|---|---|
| ISO 4762 socket head | M6×20 | Simplified, Visual | `socket.thread_tip`, `socket.head_top`, `socket.head_lower`, `socket.entrance` |
| ISO 4762 socket head | M8×30 | Simplified, Visual | same four |
| Normal hex nut | M1.6 (research) | Simplified, Visual | `nut.external_top`, `nut.external_top_depth`, `nut.external_bottom`, `nut.external_bottom_depth`, `nut.bore_upper`, `nut.bore_upper_depth`, `nut.bore_lower`, `nut.bore_lower_depth` |
| Normal hex nut | M6 production | Simplified, Visual | same eight |
| Normal hex nut | M8 production | Simplified, Visual | same eight |
| Normal hex nut | M10 production | Simplified, Visual | same eight |
| Normal hex nut | M64 approved | Simplified, Visual | same eight |

The report contains 248 inspection rows: **180 approved-reference rows with zero failures**, plus 68 rows covering the earlier defective models. The approved socket and nut rows include the body, head/width/height, socket, bore and related envelope checks.

## Approved references

- ISO 4762 M6: tip 0.8 mm × 40°; head top 0.5/0.5 mm; head lower 0.3/0.3 mm; socket entrance 6.2/0.4 mm.
- ISO 4762 M8: tip 1.0 mm × 45°; head top 0.6/0.6 mm; head lower 0.4/0.4 mm; socket entrance 7.5/0.5 mm.
- Nut M1.6: outer 0.2/0.3 mm; bore entrances 2.0/0.3 mm.
- Production M6/M8/M10: outer **0.7/0.3**, **0.8/0.4**, **0.8/0.4** mm; bore entrances **6.4/0.3**, **8.4/0.4**, **10.4/0.4** mm. These accepted production values were not changed.
- Approved M64: outer **6.60 mm radial × 2.73 mm axial on both ends**; bore entrances 64.4/0.8 mm. The approved M64 checks pass in both representations.

The M64 reference is profile-specific and is not asserted as a general proportion rule for other sizes. The general proportion row remains `open`, as in PR #9.

## Earlier defective models

The earlier socket model omitted all four chamfers while preserving one valid solid. Inspection fails exactly the four named checklist IDs, with these measured values (M6 Simplified; the M8 and Visual cases are in the JSON report):

| Checklist ID | Expected | Measured | Status |
|---|---:|---:|---|
| `socket.thread_tip` | 5.329 mm mid-diameter | 6.000 mm | fail |
| `socket.head_top` | 0.500 mm radial | 0.000 mm | fail |
| `socket.head_lower` | 0.300 mm radial | 0.000 mm | fail |
| `socket.entrance` | 6.200 mm opening | 5.000 mm | fail |

The earlier undersized M64 keeps a valid solid, the correct envelope and visible chamfers but has 1.20 mm radial and 0.80 mm axial chamfers. It fails at both ends in both representations; presence alone does not pass:

| Checklist ID | Expected | Measured | Status |
|---|---:|---:|---|
| `nut.external_top` | 6.600 mm | 1.197 mm | fail |
| `nut.external_top_depth` | 2.730 mm | 0.800 mm | fail |
| `nut.external_bottom` | 6.600 mm | 1.197 mm | fail |
| `nut.external_bottom_depth` | 2.730 mm | 0.800 mm | fail |

The M64 body, width, height and bore-related rows still pass in that negative case; the failure is localized to the two approved chamfer dimensions at each end.

## Visual-thread bore measurement

The approved-size matrix exposed a phase dependency in the old `nut.bore_diameter` check: a mid-height horizontal slice can land on the larger visual-thread root instead of the basic-minor crest. The check now uses the smallest internal cylindrical bore/crest diameter for both representations. This makes the approved visual nuts pass independently of groove phase while retaining the same checklist ID and expected basic-minor value.

## Commands

```powershell
$env:PYTHONPATH="D:\work\fasteners-m1.9.5\src"
& D:\work\fv-repair\Scripts\python.exe scripts\inspect_approved_sizes.py
& D:\work\fv-repair\Scripts\python.exe -m pytest -q tests\test_feature_inspection.py
```

The generated report is `docs/inspection/approved-size-report.json`.
