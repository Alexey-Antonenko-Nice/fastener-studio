# Reusable isolated internal helical-thread generator

- **Status:** M2.4.2 accepted and complete within the isolated research domain. All seven new
  canonical-phase specimens passed independent SolidWorks verification (49/49). No nut geometry
  or public Detailed support.
- **Baseline:** `949384abb11bff4e256e99c76d34b699bc5c6f84`.
- **Scope:** isolated cavity tool and cylindrical specimens only. No nut geometry, public
  Detailed representation or API/worker/frontend change.

## Architecture

New files:

- `src/fastener_studio/geometry/helical/internal_parameters.py` — CAD-free internal profile,
  parameter validation, analytical cavity volume, canonical phase contract.
- `src/fastener_studio/geometry/helical/internal_construction.py` — reusable candidate A
  cavity-tool and cylindrical specimen builders, native validation.
- `src/fastener_studio/geometry/helical/__init__.py` — exports only.

The existing external refined-D/E5 generator and external profile are unchanged. Candidate A
reuses the low-level band/core helper but supplies an independent internal cavity profile; it
does not call a complete external Detailed generator.

## Mathematical profile

For D/P:

- H = √3 P/2
- D2 = D − 3H/4
- D1 = D − 5H/4
- h = (D−D1)/2 = 5H/8
- internal crest width (minor) = P/4
- internal root width (major) = P/8
- each flank = 5P/16
- 60° included flank angle
- theoretical pitch-line thickness = P/2
- right-hand, single-start, lead = pitch

For M6/P1: D2=5.3504809472, D1=4.9174682453, R=3.0, r=2.4587341226,
h=0.5412658774. Widths sum exactly to P.

The internal minor diameter is not the external design minor diameter, and the cavity profile
is not the external design profile.

## Parameter contract

- `InternalThreadParameters(D, P, L, z_ref=0)`:
  - finite inputs; positive D/P/L; L ≥ P;
  - finite positive derived D1;
  - axial reference finite.
- `CylindricalInternalSpecimenParameters(D, P, L, outer_D, z_ref=0)`:
  - all thread validation;
  - outer_D finite and > D;
  - material analytically positive.
- `InternalConstructionParameters`:
  - station_density=12, surface_degree=3;
  - root_overlap_mm=0.002; overlength_mm=1.0;
  - sewing_tolerance=1e-5; internal core offset=0.

Invalid inputs raise `InternalHelicalParameterError`. Mathematically valid inputs that fail
construction raise `InternalHelicalConstructionError`; no silent clamping or fallback.

## Candidate A construction

`build_internal_cavity`:

1. Map the internal material profile to the complementary cavity tool: cavity major plateau
   width = P/8, cavity minor plateau width = P/4, flanks = 5P/16.
2. Build the refined-D band and root core.
3. Trim to exactly L.
4. Rotate about Z by the canonical phase correction.
5. Translate to the requested reference plane.
6. Validate one solid/shell, radial/axial envelope and analytical cavity volume.

`build_threaded_cylinder` reuses the cavity result, subtracts it from a concentric cylinder,
then validates one material solid/shell, outer envelope, open axis, and analytical material
volume.

## Canonical phase

Angular convention: θ=0 on +X, positive toward +Y, right-hand. The centre of the internal root
plateau (maximum cavity radius) is at θ=0 at Z=z_ref.

Historical Candidate A root angle before normalization:

`θ_hist(z_ref) = 2π(e/P) − 3π/4`

Correction applied by the new builder:

`φ_corr = 3π/4 − 2π(e/P)`

Measured new outputs at the reference plane: 0.00° for M6 and M10; +0.25° for M3; +0.10° for
M8 (0.5° angular sampling). Right-hand progression is independently verified: moving +P/2 in Z
advances the root window by about +180° in all seven references.

Overlength experiment M6/P1×5 (phase successful for both; accuracy differs):

| e | root at z_ref | volume | faces |
|---:|---:|---:|---:|
| 1.0 | 0.00° | 277.968883 | 13 |
| 0.5 | 0.00° | 278.037705 | 13 |

The e=1.0 removed cavity deviation is −0.0486% (within target); e=0.5 is −0.1086% (outside
the 0.1% target). e=0.5 is successful construction and phase-invariant but not accepted and not
geometrically equivalent. 1.0 mm remains the verified default.

Phase is invariant; the 0.0688 mm³ (0.0248%) volume difference is a trimming/band approximation
effect, not geometric identity. The 0.5 mm setting is accuracy-sensitive and outside the cavity
target. Translation to z_ref=10 preserves bbox length, volume and canonical phase.

## Seven-reference regression

| Reference | New material | Historical | Δ | Cavity dev. | Faces | Lead |
|---|---:|---:|---:|---:|---:|---:|
| M6×3 | 166.781973 | 166.783039 | −0.001066 | −0.0507% | 11 | 0.999844 |
| M6×5 | 277.968883 | 277.969527 | −0.000644 | −0.0490% | 13 | 1.000000 |
| M6×5.5 | 305.764762 | 305.766411 | −0.001649 | −0.0488% | 13 | 1.000055 |
| M6×8 | 444.743731 | 444.741198 | +0.002533 | −0.0441% | 16 | 1.000000 |
| M3×3 | 41.703907 | 41.703895 | +0.000012 | −0.0983% | 14 | 0.500156 |
| M8×6.25 | 703.777463 | 703.786285 | −0.008822 | −0.0653% | 13 | 1.250000 |
| M10×9 | 1223.463423 | 1223.466076 | −0.002653 | −0.0311% | 14 | 1.499625 |

All cavity deviations are below the 0.1% research target. M3 is closest at −0.0983%; no target
relaxation. Volume/face changes reflect phase-normalized trimming, not topology failure.

All seven: one valid solid/one closed shell, open axis, STEP round-trip/compare pass, preview
zero defects. STEP 436,106–591,274 bytes; preview 102,400–215,728 bytes.

## Profile metrology

Native and STEP primary M6/P1×5, eight sections:

| Property | Theoretical | Measured | Deviation |
|---|---:|---:|---:|
| Major diameter | 6.000000 | 6.000000 | 0 |
| Effective pitch diameter | 5.350481 | 5.348101 | −0.002380 |
| Minor diameter | 4.917468 | 4.917468 | 0 |
| Crest width | 0.250000 | 0.252285 | +0.002285 |
| Root width | 0.125000 | 0.125000 | 0 |
| Flank width | 0.312500 | 0.311350 | −0.001150 |
| Pitch-line thickness | 0.500000 | 0.501250 | +0.001250 |
| Included angle | 60° | 59.817164° | −0.182836° |

No profile regression versus M2.4.1.1. Lead is resolution-limited (0.00625 mm sampling,
±0.001 mm estimated); individual M6 leads 0.9975–1.00125. M3/M8 show 0.49875–0.501 and 1.25.
Right-hand verified independently of input parameters.

## Tests

New tests: 21 CAD-free, 15 CAD. Full suite **1066 passed**; infrastructure **523 passed,
543 deselected**; CAD-dependent **543**; frontend **131 + 1 skip**, actual mesh **132/132**.

Existing external references are unchanged; the full suite exercises them.

## Performance

Max build 3.46 s (M10), max export 0.95 s, max import 1.00 s, max preview 1.28 s. Max STEP
591 KB, preview 216 KB, vertices 5,829, triangles 6,318. Peak memory not captured. Well within
120 s / 16 MiB / 32 MiB / 500k / 750k limits.

## Supported domain

Mathematically valid inputs are broader than the seven constructed/evaluated references.
Only M6/P1, M3/P0.5, M8/P1.25 and M10/P1.5 at the listed lengths are evidenced here. No
universal diameter/pitch/length, complete nut or application support is claimed.

## Limitations

- Independent SolidWorks verification of the seven new specimens is complete (49/49).
- Numerical overlength 0.5 mm is outside the cavity accuracy target; 1.0 mm is the verified default.
- The project `.venv` OCP CRC error required a repaired same-version test environment; normal
  environment restoration remains operational maintenance.
- Canonical phase is verified within 0.25° sampling; not infinite precision.
- Overlength invariance is phase-only, not full geometric equivalence.
- Full profile metrology only on primary; M3/M8 have lead/volume evidence, not full widths.
- No global minimum-wall, tolerance class, fit, engagement, strength or ISO/DIN claim.
- No nut entrance chamfer/runout; no reusable nut interface yet.
- Peak memory unavailable.

## Proposed M2.4.3 interface

Expose the cavity tool independently of any nut exterior; require caller-provided final
interval and outer mechanical envelope; subtract at canonical phase; validate one solid/shell,
open bore, cavity volume and phase; keep nut exterior outside the internal module. Do not start
M2.4.3 yet.
