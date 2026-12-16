# Bulk corrected-size feature and volume validation

Worktree: `D:\work\fasteners-m1.9.6`  
Branch: `m1.9.6-bulk-feature-volumes`  
Base: latest `origin/main` at `4dd551b` (PR #10 merged).

The complete machine-readable result is `volume-matrix-report.json`. It contains every main and defect run, every individual feature row, signed volume differences, reference identities, reference availability and repeat-export tolerance evidence.

## Run-list reconciliation

Source: `bulk-engine-validation/manifest.json` (the existing 136-configuration manifest). Target scope is every corrected ISO 4762 socket screw and ISO 4032 nut in that manifest.

| Set | Count |
|---|---:|
| Bulk-validation manifest total | 136 |
| Target configurations | 35 |
| ISO 4762 socket screws | 6 |
| ISO 4032 nuts | 29 |
| Excluded non-target configurations | 101 (53 bolts, 16 set screws, 32 washers) |
| Target research nuts | 26 |
| Target production nuts (M6/M8/M10) | 3 |
| Missing target cases | **0** |

The corrected research catalogue contributes 6 socket configurations and 26 research nut configurations. The accepted production catalogue contributes M6, M8 and M10 nuts. All 35 target identities are present; no target run is missing. The production M8/M10 rows are supplied by the production catalogue rather than the research catalogue, and are not missing cases.

The bulk-validation manifest is a pre-correction snapshot. All 35 target manifest rows lack one or more resolved chamfer/bore-entrance fields that the corrected catalogues now provide. The production M6/M8/M10 manifest snapshots also differ in nut height from the production catalogue values. These are documented manifest field differences, not missing runs; the run uses the corrected research data or accepted production data.

## Run and check counts

| Set | Unique configurations | Representation runs | Individual checks |
|---|---:|---:|---:|
| Corrected socket + nut matrix | **35** | **70** | **959** |
| Earlier defective regressions | **2** | **4** | **48** |

All 70 corrected representation runs passed their PR #10 checks. There were **zero unexpected failures**. The 48 defect-check rows contain the intended M64 and socket failures; they are reported separately from the corrected matrix.

## Volume tolerance

Seven approved size profiles (socket M6x20, socket M8x30, nut M1.6, production M6/M8/M10, approved M64) were exported three times in both representations.

- Maximum observed absolute re-import error: **2.37196 × 10⁻⁸ mm³**
- Maximum observed relative error: **1.82321 × 10⁻¹³**
- Maximum pairwise export spread: **0.0 mm³**
- Documented tolerance: **1.0 × 10⁻⁴ mm³ absolute plus 1.0 × 10⁻⁶ relative**
- Acceptance rule: `abs(difference) <= absolute_tolerance + relative_tolerance × max(measured_volumes)`

The absolute and relative floors are conservative guards; the relative floor matches the engine's existing STEP volume round-trip tolerance. All 70 corrected generated-to-reimport comparisons pass.

Every available independently approved STEP (19 runs) was reproduced within tolerance: all reference volume differences are zero at the reported precision. Reference availability:

- Available: 19 runs — all six socket configurations both representations, M1.6 both, M6 both, M8/M10 Simplified, M64 Simplified.
- Unavailable: 51 runs — the other 24 research nut sizes in both representations, M8/M10 Visual, and M64 Visual. These are explicitly marked `unavailable` in the JSON; the 24 research nut sizes have no independently approved Step reference, and the original approved production/ M64 review packages do not include Visual versions. The M64 Visual run still has an approved-model volume from the corrected reference profile for defect-difference comparison.

## Earlier defective models

Both defects were run through the same generate/export/re-import/volume and PR #10 feature checks.

### Earlier undersized M64

- Generated volume: **260670.744775 mm³**
- Re-imported STEP volume: **260670.744775 mm³** (export-volume comparison passes)
- Approved M64 model volume: **259738.778934 mm³**
- Signed defect-minus-approved difference: **+931.965841 mm³** — clearly detectable
- Independent approved M64 Simplified reference volume: same; difference **+931.965841 mm³**
- Independent approved M64 Visual reference: **unavailable**
- Failing checks, both representations and both ends: `nut.external_top`, `nut.external_top_depth`, `nut.external_bottom`, `nut.external_bottom_depth`
- Measured radial/axial: **1.197 mm / 0.800 mm** versus approved **6.600 mm / 2.730 mm**

The valid-solid, width-across-flats, height, bore and other envelope rows pass. Chamfer presence alone does not pass because the radial and axial dimensions are checked independently.

### Earlier socket with four missing chamfers

Configuration: M6x20 full thread; all four chamfer pairs omitted while a valid solid remains.

- Simplified: generated/reimported **949.940218 mm³**, export comparison passes; approved model **938.749754 mm³**; difference **+11.190464 mm³** — detectable.
- Visual: generated/reimported **843.597621 mm³**, export comparison passes; approved model **837.724287 mm³**; difference **+5.873334 mm³** — detectable.
- Independent approved socket references: available for both representations; differences match the approved-model differences.
- Failing checks in both representations: `socket.thread_tip`, `socket.head_top`, `socket.head_lower`, `socket.entrance`
- M6 Simplified expected/measured: tip mid-diameter 5.329/6.000 mm; head top radial 0.500/0.000 mm; head lower radial 0.300/0.000 mm; socket entrance 6.200/5.000 mm.

The body/head envelope rows pass; the four chamfer checks identify the defect.

## Unexpected failures and references

No unexpected failures were found in the corrected matrix. The only failures are the intended defect-regression rows above. All 19 independently approved Step references present in the prior review packages pass their reference-volume comparisons; the remaining 51 are explicitly marked unavailable rather than fabricated.

## Commands

```powershell
$env:PYTHONPATH="D:\work\fasteners-m1.9.6\src"
& D:\work\fv-repair\Scripts\python.exe scripts\validate_feature_volume_matrix.py
& D:\work\fv-repair\Scripts\python.exe -m pytest -q
```
