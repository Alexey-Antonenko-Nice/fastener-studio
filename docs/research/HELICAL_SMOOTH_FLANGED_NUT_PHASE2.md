# Detailed smooth flanged nut — Phase 2

- **Status:** M2.4.5 accepted and complete within the verified smooth flanged nut domain.
  M6/P1 and M4/P0.7 passed independent SolidWorks verification (22/22). M8/P1.25 remains a
  documented additional-reference failure. Smooth flanged Detailed is not public.
- **Baseline:** `e2da171da9ee63a89a8554aa831243ac0b4b90e7`.

## Selected references

| Ref | Dataset / revision | Standard | D/P | WAF | Height | Flange D×h | Transition | Entrance | D1 |
|---|---|---|---|---:|---:|---|---:|---|---:|
| M6 | `synth-flange-nut-9094` / `2026-12-05.1` | SYNTH 9094:2026 | 6/1.0 | 10 | 8.0 | 14.5×1.2 | 20° cone | 6.8×0.4 | 4.9174682453 |
| M4 | same | same | 4/0.7 | 7 | 6.0 | 10.5×1.0 | 20° cone | 4.4×0.3 | 3.2422277717 |
| M8 (failed) | `synth-nut-9032` / `2026-11-27.3` | SYNTH 9032:2021 | 8/1.25 | 13 | 8.0 | 17×1.6 | 20° cone | 7.4×0.4 | 6.6468353066 |

M6 flange-transition cone: apex z=3.838784, flat intersection2.018933, corner intersection1.737401.
M4: 2.910844/1.636948/1.439876. Lower bearing plane Z=0, upper Z=m.

## Architecture

Shared `geometry/helical/nut.py` helper extended to `FLANGED`:

Detailed = existing Simplified smooth flanged nut − accepted internal cavity.

- Existing flange and hex body remain one pre-integrated solid.
- No flange reconstruction/fusion.
- Full [0,m] cavity, default 1.0 mm overlength, canonical phase.
- Explicit normal/thin/flanged dispatch; no fallback.
- Thin/normal reject flanged; flanged rejects normal/thin/non-nut.
- Normal/thin behavior regression-checked unchanged.

## Axial geometry

| Ref | N_total | L_interior | N_interior | Flange/P | Above flange/P | Entrance/height |
|---|---:|---:|---:|---:|---:|---:|
| M6 | 8.00 | 7.20 | 7.20 | 1.20 | 6.80 | 10% |
| M4 | 8.571 | 5.40 | 7.714 | 1.429 | 7.143 | 10% |
| M8 | 6.40 | 7.20 | 5.76 | 1.28 | 5.12 | 10% |

Nominal geometry only; no functional/load-bearing length claim. Cavity not shortened.

## Volume accounting

| Ref | Simplified | Detailed | Actual removed | Overlap | Expected | Residual | Threshold | Utilization |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M6 | 655.688224 | 626.496305 | 29.191920 | 29.192081 | 626.496143 | +0.000162 | 0.006265 | 2.58% |
| M4 | 259.167332 | 248.989340 | 10.177992 | 10.178098 | 248.989234 | +0.000105 | 0.002490 | 4.24% |

Runtime criterion unchanged: `abs(residual) <= max(1e-6 mm³, 1e-5 × expected Detailed volume)`.
Cavity deviations: M6 −0.0441%, M4 −0.0676%, both under 0.1%.

Flange slab diagnostic (0..flange height): M6 simplified172.086053/detailed168.563039/removed3.523014/overlap3.523190/residual+0.000176. M4 77.344273/75.919482/1.424791/1.424704/−0.000087. Diagnostic only.

## M8 additional failure

M8/P1.25 SYNTH 9032 failed at final cavity-subtraction validity:
`InvalidGeometry: Detailed nut is not a valid B-rep.` No STEP/preview or accepted artifact.
Cavity deviation −0.0190%, so not a cavity-accuracy failure. Cause not demonstrated; no reattempt.

## Flange/envelope preservation

- Detailed is a material subset; added=0; removal outside cavity=0.
- WAF, height, flange D/height, 20° transition, bearing plane and exterior preserved.
- Bbox M6 ±7.25×8, M4 ±5.25×6, matching flange diameter.
- Lower/upper entrances open and natural; no collar/diaphragm/partition/fragment/breakthrough.
- No separate flange solid or new transition.

## Metrology/lead

Final inner diameter sampled: M6 4.925–5.975, M4 3.25–3.983 mm (coarse ~0.05 mm).

- M6 mid residual phase0.00°, lead1.000000 fixed-angle axial mean; right-hand shift180°.
- M4 mid residual phase+0.14°, but fixed-angle axial-period results are unreliable (0.6–0.7007,
  mean0.687455) at this short/entrance-interrupted height. M2.4.6 boundary tracking establishes
  lead **0.699985–0.700025 mm** (outcome A, ±0.0001 mm), superseding the unreliable mean.
- Right-hand confirmed for both.
- Full crest/root/flank/pitch-line/effective pitch and global wall remain unestablished on final
  flanged material. M2.4.2 cavity metrology is not final-nut metrology.

## Envelope, topology, STEP, preview

- M6: faces37/edges102/verts67; STEP873,983 B; surfaces17 cyl/9 cone/8 plane/3 B-spline;
  max edge tol4.24e−5; preview6115/6606/226,048 B.
- M4: faces38/106/70; STEP921,269 B; surfaces18/9/8/3; max edge tol3.72e−5;
  preview6675/7200/246,616 B.
- One solid/shell; STEP compare pass; preview zero defects; payload exact16+24V+12T.

## Representation comparison, M6

Simplified655.688224/19 faces; Visual627.932502/47; Detailed626.496305/37. Same flange/envelope.
No fixed Visual/Detailed ordering. Simplified/Visual unchanged.

## Normal/thin regression

All five accepted internal nut configurations regenerate exact historical volumes/faces:
normal M6 314.996679/35, M8 676.144534/35, M3 47.566969/34; thin M6 187.686325/31,
M3 35.289122/32. No historical artifact overwritten. Matching volume/face does not prove full
geometric equivalence; acceptance remains historical and is not transferred.

## Performance

M6 build23.084 s/export0.108/import0.496/preview1.722. M4 25.084/0.916/0.406/2.041.
Limits satisfied; peak memory not captured.

## Tests

New 7 CAD tests. Full1085; infrastructure523 (562 deselected); CAD562; frontend131+1; mesh132.
Repaired same-version environment due `.venv` OCP CRC.

## Supported domain

Only SYNTH 9094 M6/P1 and M4/P0.7 automated-successful. M8 SYNTH9032 failed. No universal
flanged/normal/thin support.

## Limitations

- M6/M4 flanged independent acceptance complete (22/22).
- M8 additional failure; not corrected.
- M4 lead established by M2.4.6 at0.699985–0.700025 mm (outcome A); full final profile metrology
  remains incomplete.
- No global wall/strength/fit/engagement/ISO-DIN.
- No serrated flange; no app activation.
- Peak memory unavailable.
- Reference-level threaded variant coverage is now **21/21** after independent flanged acceptance.
- M2.4.6/M2.5 not started.

## Next

M2.4.6 consolidated internal integration regression/audit. Not started.
