# M6/P1 reference pair and engagement-test specification

- **Status:** M2.5.1 review-corrected specification; no engagement execution.
- **Baseline:** `457a676575f490900c91cf8a77d9d40e96943b8f`.

## Pair

| Role | Artifact | SHA-256 | Acceptance |
|---|---|---|---|
| External M6×20 full-thread bolt | `M2.3.1-reference-hexagonal-bolt/step/M6x20-hex-detailed.step` | `0253c483…` | M2.3.1 accepted |
| Normal M6/P1 nut | `M2.4.6.../fresh-step/normal-M6-P1-fresh.step` | `0f50dc1a…` | M2.4.3 + M2.4.6 renewed 1/1 |

Bolt `synth-hex-9060` rev2026-11-27.1, usable thread Z=−19.2..−0.25 (18.95 mm). Nut
`synth-nut-9076` rev2026-12-02.1, height5, entrances6.8×0.3, interior Z=0.3..4.7.

## Clearance basis

Basic profiles D=6/P=1/D2=5.3504809472. Major and pitch diameters coincide; nominal pitch-line
flank clearance0. Internal minor4.917468 vs external root4.773131 gives0.072169 mm radial gap.
External crest/internal root widths both0.125. **No intentional radial/flank allowance, fit
specification or ISO class.** `root_overlap_mm=0.002` is construction overlap, not clearance.

## Radial anomaly disposition

Reproduce: `D:\work\fv-repair\Scripts\python.exe -u scripts\envelopes.py`.

72 forward rays at Z=−10, rmax4.0, plus θ130–150° and Z−10.2/−10/−9.8:

- maximum true boundary **r=2.9999999904**; no ray exceeds3.01;
- search bound4.0 **not reached**;
- θ140/Z−10 forward boundary only **r=2.771119**;
- classifier gives IN at3.05–3.07, OUT at3.08–3.20;
- sector counts at r3.05–3.10: IN34, ON0, OUT218, UNKNOWN0.

**Disposition: classifier false-IN band, no measured protrusion.** Cause unresolved; classifier
alone is unsuitable for clearance/interference. Bolt envelope2.386564–2.9999999904; nut inner
2.458734–3.000310.

## Phase and transform

The earlier218° came from a crest-tip-biased r=2.98 centre. At r=2.8/2.9, Z=−10 crest centre is
**209.75°/210.0°**. Five nut planes (local0.8–4.2) give root centres288/180/180/180/72 and bolt
crests138/30/30.25/30/282; with210° residuals are0–0.25°, RMS0.11°, max0.25°. Angular resolution
0.5° bin/0.25° centre; uncertainty±0.5°.

Bolt fixed; nut initial lower plane Z=−10, rotation**210°**.

`p_global = Rz(210° + 360°·s) p_local + (0,0,−10+s)`, **s∈[0,2.5] mm**.

Positive θ +X→+Y; +θ with +Z. At s=2.5 rotation30°, nut−7.5..−2.5, clear of head; interior
engagement−9.7..−5.3 initial and−7.2..−2.8 final.

## Classification for M2.5.2

Sum every valid common solid and retain each region. `V_int=1e−6 mm³`; guard0.5e−6<V≤1e−6 is
indeterminate; `d_c=1e−6`; `d_report=0.010` is the chosen reporting threshold, **not** an
established measurement resolution. Contradictory Boolean/distance evidence takes precedence and
is indeterminate.

| Verdict | Criteria | Required record |
|---|---|---|
| Resolved positive clearance | V≤0.5e−6, d_min≥0.010 | V, d, solid count |
| Positive computed gap below the0.010 mm reporting threshold | V≤0.5e−6, 1e−6<d_min<0.010 | V, d, solid count; no contact claim |
| Contact-compatible within numerical tolerances | V≤0.5e−6, d_min≤1e−6 | raw V including small positive, d, solid count, localization |
| Positive-volume interference | V>1e−6 | sum of all solids, per-region bbox/volume |
| Indeterminate | contradictory Boolean/distance, kernel/invalid/multiple-shell, or 0.5e−6<V≤1e−6 | all raw evidence |

A small positive common volume can be unresolved interference. “Contact-compatible within
numerical tolerances” is not confirmed boundary contact; reserve that for separately corroborated
evidence. The0.010 mm threshold is a reporting choice, not an instrument/algorithm resolution.

Controls (`BRepAlgoAPI_Common` fuzzy1e−7, parallel false; `BRepExtrema_DistShapeShape`) resolved
separated0.1 (V0,d.1), touching (V0,d0), overlap1e−6 (V1e−6,d0), overlap1e−3 (V1e−3), and two
disjoint overlaps (2 solids, sum2.0). Distance alone cannot distinguish touching from overlap;
the Boolean resolves1e−6 in this ideal control. No thread-scale/fit conclusion.

## Sampling

Base grid: **40 intervals, 41 poses**, `s_i=i/16 mm`, i=0…40 (0..2.5). One degree is
1/360=0.002777778 mm; 0.1 mm is coarser than the0.0625 mm base grid and is not refinement.
Suspicious intervals are dyadically halved while enforcing `Δθ=360°Δs/P`, stopping at
`Δs≤1/360 mm`; endpoints and +θ/+Z sign are preserved. A sampled pass is not continuous-clearance
proof; no inter-sample bound is established.

## Readiness

Ready for bounded M2.5.2 with rotation210°. Fit-verdict blockers: no design clearance/tolerance;
classifier false-IN band; incomplete final profile metrology; phase uncertainty±0.5°. **No
engagement executed.**
