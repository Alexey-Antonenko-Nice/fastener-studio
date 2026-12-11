# M6/P1 three-pose SolidWorks inspection

- **Status:** M2.5.3 inspection complete, 11 December 2026, inspector Alexey.
- **Baseline:** `aa5e40761b0b6c884be1f491f3050d3f47e1d82a`.
- **Macro:** successful placement and readback used **M253_Pose_v4**.
- **Assemblies:** `M253-i0.SLDASM`, `M253-i1.SLDASM`, `M253-r05a.SLDASM`.

## Inspection record

Both components were selected at each pose. **Treat coincidence as interference was unchecked.**
Read-only `Transform2` checks confirmed both components fixed, the bolt at identity, and these nut
placements:

| Pose | Nut origin Z (mm) | Rotation about +Z | Fixed | Target match |
|---|---:|---:|---|---|
| i0 | −10.00000 | 210.00° | yes | yes |
| i1 | −9.93750 | 232.50° | yes | yes |
| r05a | −9.03125 | 198.75° | yes | yes |

Each pose displayed exactly one result entry:

**“Possible Interference1 - Coincident Interference.”**

SolidWorks volume was **not reported** for any pose. No region localization or numerical volume is
claimed. This is a qualitative coincidence entry, not an empty result and not a measured positive
clearance.

## Comparison with OpenCASCADE

| Pose | M2.5.2 OpenCASCADE | M2.5.3 SolidWorks |
|---|---|---|
| i0 | Contact-compatible within numerical tolerances | Coincident Interference entry |
| i1 | 3.67553476100584e−4 mm³ interference, validated | Coincident Interference entry |
| r05a | Conflicting/non-reproducible | Coincident Interference entry |

The same qualitative label appears at all three poses. The i1 volume remains an **OpenCASCADE
measurement only**; SolidWorks reported no volume. The r05a discrepancy and the design-fit
question remain open.

## Outcome

M2.5.3 confirms that SolidWorks independently reports a coincident-interference entry for the
three saved placements, including i0 and r05a. It does not provide a SolidWorks volume, clearance,
or fit verdict. Accepted STEP artifacts and saved assemblies are preserved.
