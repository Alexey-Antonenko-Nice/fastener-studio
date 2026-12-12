# M6/P1 clearance and interference controls

- **Status:** M2.5.4 corrected at i1 only. Clearance control valid; overlap revision has intended
  geometry but Boolean contradicts independent section evidence.
- **Baseline:** `f040fd3c9d1ac68e112e52dfae0551b394a7ae04`.
- **Placement:** bolt fixed; nut origin `(0,0,−9.9375)`, rotation232.5° about +Z.

## Controls and predictions

Research-only complete nuts use a **radial cavity-profile translation Δr=0.030 mm** from the
Simplified normal M6 stock; pitch, widths, flank construction, phase and entrances preserved.

The corrected **straight-flank axial-section estimate** is `0.030·sin30° = 0.015 mm`. It is not a
normal-to-flank 3D prediction. The measured 3D clearance distance is reported separately.

| Control | Cavity shift | Predicted |
|---|---|---|
| `clearance-nut.step` | +0.030 mm | positive clearance; straight-flank axial estimate0.015 mm |
| `overlap-nut-rev2.step` | −0.030 mm | positive interference; intended minor radius2.428734 mm |

The failed plain-bore `overlap-nut.step` is retained and is not the final control.

## Independent geometry

| Artifact | Hash | Volume | Verified geometry |
|---|---|---:|---|
| Clearance | `a193364f…` | 312.659635 | inner radius +0.030 at Z0.5/2.5/4.5; helix present |
| Overlap rev2 | `2da3690e…` | 317.298274 | inner2.428734–2.970307; root centres 288→18→108.25→198→288° over0.8→1.8 mm; RH90°/0.25 mm |

Independent posed section of overlap rev2 at i1/local Z=2.5: **573 grid points classified inside
both posed solids, estimated section area0.558 mm²** (raw0.557675); bbox x−2.933..2.864,
y−2.993..2.934.

## Final two-body results

Fresh processes, input hashes recorded (bolt `0253c483…`, nominal `0f50dc1a…`):

| Artifact | Runs | Observed verdict | Distance | Signed common |
|---|---|---|---:|---:|
| Nominal | 5,6 | Positive-volume interference | 0 | 3.67553476100584e−4 |
| Clearance | 5,6 | Resolved positive clearance | 0.014154021 | 0 |
| Overlap rev2 | 5,6 | Contact-compatible; both Boolean runs empty | 0 | 0 |

Nominal signed components are all positive. Clearance minimum witness is nut-local
`(0.208136,2.480015,0.863151)`, an interior crest/flank transition; measured3D distance
0.014154 mm versus the straight-flank axial estimate0.015 mm.

## Explicit disagreement

Overlap rev2’s independent section classifies **573 grid points inside both posed solids at
nut-local Z=2.5 mm, estimated section area0.558 mm²**. Alongside that estimate, **both Boolean runs
returned an empty common and distance0**. The disagreement between section occupancy and the
Boolean remains open, and the **positive-control verdict remains unresolved**.

## Twelve historical rows

**No runs1–4 records contain input hashes**; their artifact attribution is path-based. Only runs5–6
recorded execution hashes. The nominal rows1–4 stored `0.000367553476100584 mm³`; only the four
empty clearance/old-overlap rows in runs1–2 stored null (historical evaluator bug). Runs3–4 store
zero for those empties. All existing common solids were positive; no negative component occurred.
Full 12-row table is in the external correction report.

## Disposition

The clearance control and nominal pair establish repeatable resolved-clearance versus
positive-volume-interference behavior. The overlap revision has the intended finished geometry and
section-level overlap, but the Boolean does not corroborate it. No manufacturing tolerance,
clearance specification or design-fit verdict is established.
