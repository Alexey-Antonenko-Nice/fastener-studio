# Detailed thin hexagonal nut — Phase 2

- **Status:** M2.4.4 accepted and complete within the verified isolated thin-nut domain. M6/P1
  and M3/P0.5 passed independent SolidWorks verification (20/20). M8/P1.25 remains a documented
  final volume-accounting failure. No smooth-flanged nut or public Detailed support.
- **Baseline:** `f622cd1eb7fd1715dbbafbb5e0607337c6293f64`.

## Selected references

Dataset `synth-nut-9076`, revision `2026-12-02.1`, standard `SYNTH 9076:2026`, variant `thin_hex`.

| Reference | D/P | WAF | Height | Entrance (both) |
|---|---|---:|---:|---|
| M6 | 6/1.0 | 10 | 3.0 | 6.8 dia × 0.3 deep |
| M3 | 3/0.5 | 5.5 | 1.8 | 3.8 dia × 0.3 deep |
| M8 (failed) | 8/1.25 | 13 | 4.0 | 8.8 dia × 0.4 deep |

External chamfers equal the entrance axial depth for these synthetic references (0.3/0.3/0.4).
The Simplified bore equals D1 exactly for all three. The hexagon's circumradius is `WAF/sqrt(3)`;
its diameter across corners is `2*WAF/sqrt(3)`. For M6 these are 5.773503/11.547005 mm, and for
M3 3.175426/6.350853 mm.

## Reduced-height geometry

| Ref | N_total=m/P | L_interior=m−a_lower−a_upper | N_interior | Entrance/height |
|---|---:|---:|---:|---:|
| M6 | 3.00 | 2.40 | 2.40 | 20.0% |
| M3 | 3.60 | 1.20 | 2.40 | 33.3% |
| M8 | 3.20 | 3.20 | 2.56 | 20.0% |

These are nominal regions, not fully formed/load-bearing thread length. The cavity is not
shortened to L_interior.

## Architecture

`geometry/helical/nut.py` now shares one helper for normal and thin:

`Detailed = existing Simplified variant − accepted internal cavity`.

- `build_detailed_normal_hex_nut` unchanged interface.
- New `build_detailed_thin_hex_nut`.
- Explicit `build_detailed_hex_nut` dispatch for normal/thin only.
- Thin rejects normal/flanged/non-nut; normal rejects thin.
- No mechanical generator duplication, no fallback.
- Normal construction behavior verified unchanged.

## Cavity, phase, entrances

Full [0,m] cavity, default 1.0 mm overlength, canonical root on +X at Z=0. Entrance cones remove
the physical root at the bearing plane; phase is verified on the cavity tool and surviving
interior material.

| Ref | Mid z | Measured root | Expected |
|---|---:|---:|---:|
| M6 | 1.5 | 180.00° | 180.00° |
| M3 | 0.9 | 287.75° | 288.00° |

0.5° sampling. Both openings are open; no collar/diaphragm/partition/fragment; external
envelope/chamfers preserved; removed material remains inside the cavity envelope.

## Volumes

| Ref | Simplified | Detailed | Removed | Overlap | Residual | Cavity dev. |
|---|---:|---:|---:|---:|---:|---:|
| M6 | 197.716699 | 187.686325 | 10.030374 | 10.030767 | +0.000393 | −0.0507% |
| M3 | 36.566796 | 35.289122 | 1.277674 | 1.277661 | −0.000014 | −0.0777% |

Residual/Simplified: +0.000199% (M6), −0.000037% (M3).  
Residual/removed: +0.003921% (M6), −0.001062% (M3).

M8 additional attempt: Simplified 436.208857; candidate 413.611254; expected 413.606642;
residual +0.004612 (0.001057% Simplified; 0.020409% removed). It failed the builder's final
volume-accounting tolerance after native validity/envelope checks. It is not accepted and is
not classified as a topology failure.

## Metrology and lead

Final inner diameter sampling: M6 4.925–5.975; M3 2.463–2.988 mm (coarse ~0.05 mm).

- M6 lead: 0.999844 mean (0.9975–1.00125), corroborated by phase progression 1.000000.
- M3 fixed-angle axial-period method is unreliable at this short height; it is not used.
  Phase progression over z=0.45–1.2 gives lead **0.499868**, RMS0.198°, max0.293°.
- Mid-height phase: M6 180.00°, M3 287.75°.
- Handedness right. Full lead uncertainty not established; 0.00625 mm axial/0.5° angular sampling.

Full final crest/root/flank/pitch-line metrology remains incomplete; accepted M2.4.2 cavity-tool
values are not presented as final thin-nut measurements.

## Envelope, topology, STEP, preview

- Material subset of Simplified; added material 0; removal outside cavity 0.
- One valid solid/one closed shell; open axis; faces 31 (M6), 32 (M3) vs 23 Simplified.
- STEP 628,068/564,908 bytes.
- Surface types: M6 14 cone/8 plane/6 cylinder/3 B-spline; M3 14/8/7/3.
- Max edge tolerance 4.24e−6/4.42e−6.
- Preview: M6 2,825 vertices/2,982 triangles/103,600 bytes; M3 2,747/2,924/101,032.
- Exact `16+24V+12T`; zero preview topology defects.

## Normal regression

Shared helper regenerated M6/M8/M3 normal volumes 314.996679/676.144534/47.566969 and faces
35/35/34, matching historical values; STEP compare passes. No historical normal artifact
overwritten. No acceptance transfer; no material change.

## Performance

M6 build7.40 s, M3 7.04 s; export0.05–0.07 s; import0.28–1.07 s; preview0.62–0.70 s.
Limits satisfied; peak memory not captured.

## Tests

New 6 CAD tests. Full 1078 passed; infrastructure 523 (555 deselected); CAD 555; frontend
131+1 skip; actual mesh132/132. Repaired same-version environment due `.venv` OCP CRC error.

## Supported domain

Only SYNTH 9076 thin M6/P1 h3 and M3/P0.5 h1.8 are independently accepted. M8/P1.25 h4 is a
documented final-accounting failure. No universal thin/normal/flanged support.

## Limitations

- M6/M3 thin independent acceptance complete (20/20).
- M8 additional failure; no correction attempted.
- Full final profile metrology incomplete.
- M3 lead only phase-progression; uncertainty not fully established.
- No global minimum-wall/strength/fit/engagement/ISO-DIN.
- No smooth flanged nut, app activation, M2.4.5 or M2.5.

## Next

M2.4.5 smooth flanged nut architecture, reusing the isolated shared helper and accepted cavity.
Not started.
