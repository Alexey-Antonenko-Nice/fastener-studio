# Internal helical-thread feasibility — Phase 2

- **Status:** all seven isolated Candidate A specimens passed independent SolidWorks verification
  (49/49 checks). Primary M6/P1×5 profile metrology is complete; final feasibility closure is
  subject to engineering review. M2.4.2 is not started.
- **Evidence:** `D:\work\fastener-research\M2.4.1-internal-helical-feasibility`.
- This is research, not a reusable internal generator, nut integration or application support.

## Mathematical profile

For nominal diameter D and pitch P:

- H = √3 P / 2
- D2 = D − 3H/4
- D1 = D − 5H/4
- radial internal depth h = (D−D1)/2 = 5H/8

Idealized flat-truncated profile:

- 60° included axial flank angle;
- cavity major-radius plateau wr = P/8;
- cavity minor-radius plateau wc = P/4;
- each flank wf = 5P/16;
- widths sum wr + wc + 2wf = P;
- theoretical pitch-line thickness P/2.

For M6/P1: D=6.000000, D2=5.350481, D1=4.917468, R=3.000000, r=2.458734,
h=0.541266, lead=1.000000.

This is an independent idealized cavity profile. It is **not** the external design minor
diameter/profile and makes no ISO/DIN, tolerance, allowance or fit claim.

## Coordinate and phase conventions

Axis Z; lower plane Z=0; upper plane Z=L; outer cylinder radius Ro concentric; right-hand
single-start helix, lead=P. The low-level refined-D band has its canonical root at the
construction origin. The cavity tool is built with the existing 1.0 mm construction overlength,
trimmed to L, then translated to [0,L]. Thus the lower-plane phase offset is exactly
`(1.0/P) mod 1` turn: zero for M6/P1 and M3/P0.5; 0.8 turn for M8/P1.25; 2/3 turn for
M10/P1.5. No public phase parameter is introduced.

## Candidate A — cavity subtraction

1. Build the cavity solid from the independent internal profile using the low-level
   refined-D helical band and root core.
2. Build a plain outer cylinder.
3. Subtract cavity from blank.

This reuses only low-level surface techniques; the external Detailed generator and its design
profile were not used or modified. Candidate B/C were not attempted because A passed all
native, STEP, preview and volume gates.

## Specimen matrix

| Specimen | D/P | L | Outer D | Native volume | Analytical material | Relative deviation | Faces | STEP bytes | Lead |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M6P1-L3 | 6/1 | 3 | 10 | 166.783039 | 166.747837 | 0.0211% | 11 | 435,811 | 0.999375 |
| **M6P1-L5** | 6/1 | 5 | 10 | **277.969527** | **277.913061** | **0.0203%** | **13** | **522,524** | **1.000000** |
| **M6P1-L5.5** | 6/1 | 5.5 | 10 | **305.766411** | **305.704368** | **0.0203%** | **13** | **553,145** | **1.000313** |
| M6P1-L8 | 6/1 | 8 | 10 | 444.741198 | 444.660898 | 0.0181% | 16 | 591,103 | 1.000000 |
| M3P0.5-L3 | 3/0.5 | 3 | 5 | 41.703895 | 41.686959 | 0.0406% | 14 | 493,159 | 0.500625 |
| **M8P1.25-L6.25** | 8/1.25 | 6.25 | 14 | **703.786285** | **703.614892** | **0.0244%** | **13** | **554,562** | **1.250000** |
| M10P1.5-L9 | 10/1.5 | 9 | 16 | 1223.466076 | 1223.283593 | 0.0149% | 14 | 538,972 | 1.500750 |

All relative deviations are below the 0.1% research comparison target.

## Native, STEP and preview

All seven specimens:

- one valid solid, one closed shell;
- positive material volume;
- open axial cavity at both planes;
- continuous annular material;
- no internal closed void or partition;
- STEP export/re-import/compare pass;
- preview zero boundary/non-manifold/winding/degenerate defects.

Face counts 11–16; STEP 435,811–591,103 bytes.

## Independent metrology

Primary M6/P1×5, eight angular sections, native and preserved STEP:

| Property | Theoretical | Measured | Deviation | Uncertainty |
|---|---:|---:|---:|---:|
| Major diameter | 6.000000 | 6.000000 | 0 | ±0.001 |
| Effective pitch diameter | 5.350481 | 5.348101 | −0.002380 | ±0.002 |
| Minor diameter | 4.917468 | 4.917468 | 0 | ±0.001 |
| Crest width (minor) | 0.250000 | 0.252285 | +0.002285 | ±0.002 |
| Root width (major) | 0.125000 | 0.125000 | 0 | ±0.002 |
| Flank width | 0.312500 | 0.311350 | −0.001150 | ±0.002 |
| Pitch-line thickness | 0.500000 | 0.501250 | +0.001250 | ±0.002 |
| Included flank angle | 60.000000° | 59.817164° | −0.182836° | ±0.05° |
| Lead | 1.000000 | 1.000000 | 0 | ±0.001 |

Flank fit RMS ≤1e−13 mm. Native/STEP profiles agree at displayed precision. The lead result is
resolution-limited by 0.00625 mm axial sampling.

Radial sampling with boundary refinement:

- M6: inner diameter 4.917358–6.001587 mm (theoretical 4.917468–6.000000);
- M3: 2.458679–3.000061 mm (theoretical 2.458734–3.000000);
- M8: 6.646753–8.001978 mm (theoretical 6.646752–8.000000);
- M10: 8.376367–10.002539 mm (theoretical 8.376367–10.000000).

At fixed angles, axial cavity periods give lead:

- M6 L3/L5/L8: 0.9994–1.0000 mm;
- M6 L5.5: 1.0003 mm (fractional length, no rounding);
- M3: 0.5006 mm;
- M8: 1.2500 mm;
- M10: 1.5008 mm.

Handedness measured right-hand. Lower/upper faces are open; axial axis samples are empty.

Crest/root widths, flank angle and pitch-line thickness were measured on the primary and are
reported above. Effective pitch diameter is independently defined by material thickness P/2.
No global minimum-wall or tolerance-class metrology exists.

## Analytical volume

For periodic cavity radius r(z), the circumferential mean square is independent of phase:

`mean_r2 = [wr R² + wc r² + (2wf/3)(R² + Rr + r²)] / P`

`Vcavity = π L mean_r2`, `Vmaterial = π Ro² L − Vcavity`.

This holds for fractional pitch counts because the cavity is periodic and radially
single-valued. Actual native volumes match within 0.0149–0.0406%; residual is B-spline/band
approximation, not phase dependence.

## Fractional pitch

M6/P1×5.5: actual length 5.5, one solid/one shell, open bore, no annular seam, volume
305.766411 vs analytical 305.704368 (0.0203%), lead 1.000313 mm. No half-turn was added or
length rounded.

## External controls

External M6/P1 and M8/P1.25 artifacts were used only as mathematical/topology context.
External geometry was not modified. No bolt/nut engagement or interference claim is made.

## Performance

Construction ~0.98–2.03 s (builder only); STEP export/import ~0.04–1.15 s each; preview
~0.88–1.67 s. These are research measurements, not worker-operation guarantees.

## Limitations

- No independent crest/root width, flank-angle or pitch-line metrology.
- Major/minor radii are sampled/boundary-refined with finite resolution.
- Only seven specimens; no exhaustive diameter/pitch/length matrix.
- No nut, entrance chamfer, runout, tolerance, fit, strength or ISO/DIN work.
- Independent SolidWorks verification pending.
- Candidate B/C untested; A succeeded.
- No reusable internal generator implemented.

## Historical versus canonical output phase

The M2.4.1 specimens below are historical research artifacts with the phase offsets recorded in
this document. M2.4.2 introduced a new canonical output phase placing the internal root plateau
centre on +X at the reference plane. Historical artifacts were **not** rotated; newly generated
M2.4.2 STEP files are distinct and must be independently verified.

## Historical output phase

The historical M2.4.1 root-plateau centre at Z=0 was `2π(e/P)−3π/4` with e=1.0 mm. Those
artifacts were not rotated and remain accepted as historical references.

## Canonical M2.4.2 outcome

The reusable M2.4.2 generator normalizes phase so the internal root plateau centre is on +X at
the reference plane. Measured residual at the reference is 0.00–0.25° (0.5° sampling). See
`HELICAL_INTERNAL_GENERATOR_PHASE2.md`.

## Next

M2.4.2 implemented the reusable generator (see `HELICAL_INTERNAL_GENERATOR_PHASE2.md`).
M2.4.3 nut integration remains not started.
