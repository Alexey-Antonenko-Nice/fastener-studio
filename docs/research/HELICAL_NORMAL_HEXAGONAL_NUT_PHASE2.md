# Detailed normal hexagonal nut — Phase 2

- **Status:** M2.4.3 accepted and complete within the verified isolated normal-nut domain. All
  three Detailed normal nuts passed independent SolidWorks verification (30/30). No thin/flanged
  nut or public Detailed support.
- **Baseline:** `5def2201b6b92ce9fa197969377d3643f53a3021`.
- **Scope:** normal hexagonal nut only. Thin and flanged nuts are not implemented. Detailed
  remains isolated from public dispatch/API/worker/frontend.

## Selected primary reference

- Dataset: `synth-nut-9076`
- Revision: `2026-12-02.1`
- Standard: `SYNTH 9076:2026`
- Family: nut; mechanical variant: normal hex (`hex`)
- D = 6 mm, P = 1 mm
- Width across flats = 10 mm, nut height = 5 mm
- Lower/upper external chamfer radial × axial = 0.3 × 0.3 mm
- Lower/upper bore entrance diameter = 6.8 mm, depth = 0.3 mm
- Simplified bore diameter = mathematical internal minor D1 = 4.9174682453 mm
- Existing mechanical envelope: lower bearing plane Z=0, upper Z=5; hex vertex start 30°.

Additional references use the same dataset: M8/P1.25 (WAF 13, height 6.5, entrances 8.8/0.4)
and M3/P0.5 (WAF 5.5, height 2.4, entrances 3.8/0.3).

## Architecture

`geometry/helical/nut.py`:

`Detailed nut = existing Simplified normal hex nut − accepted internal helical cavity`.

The M2.4.4 refactor shares this helper with the thin variant; normal M6/M8/M3 volumes and face
counts were verified unchanged (30/30 historical acceptance remains valid for materially
unchanged geometry).

- Simplified envelope comes from `build_hex_nut(resolved)` with default Simplified options.
- The internal cavity comes from the accepted M2.4.2 `build_internal_cavity`.
- No mechanical generator duplication, no external Detailed generator call, no strategy fallback.
- Non-normal variants and non-nut categories are rejected explicitly.

The Simplified bore is required to equal the mathematical internal minor diameter within
1e-5 mm. All three selected references satisfy this exactly, so the cavity adds only the
intended helical flank/root removal; it does not need to compensate for a smaller bore.

## Coordinate and phase

- Axis Z, lower bearing plane Z=0, upper Z=nut height.
- Existing hex orientation unchanged.
- Cavity interval is the full mechanical height `[0,m]`.
- Canonical phase: internal root plateau centre on +X at Z=0.
- Default numerical overlength 1.0 mm; no 0.5 mm setting.
- Existing entrance cones remove the physical root plateau at the bearing plane; phase is
  verified on the cavity tool and on surviving interior material at mid-height.

Measured final-nut interior phase:

| Reference | Mid-height z | Measured root centre | Expected `360z/P` | Right-hand shift for +P/2 |
|---|---:|---:|---:|---:|
| M6 | 2.5 | 180.00° | 180.00° | 180.0° |
| M8 | 3.25 | 216.25° | 216.00° | 179.75° |
| M3 | 1.2 | 143.75° | 144.00° | 180.25° |

0.5° angular sampling.

## Entrances and topology

Existing entrance cones are preserved and naturally intersected by the helical cavity:

- no additional chamfer;
- no collar, diaphragm, internal partition or fragment;
- open axis at both ends;
- one solid/one closed shell;
- final face counts 34–35 versus 23 for the Simplified nut;
- external chamfers remain on the original mechanical surfaces; removed portions are inside the
  intended cavity.

## Volume accounting

| Reference | Simplified | Cavity tool | Cavity analytic | Overlap | Removed | Detailed | Residual |
|---|---:|---:|---:|---:|---:|---:|---:|
| M6 | 332.937578 | 114.729721 | 114.786020 | 17.940899 | 17.942774 | 314.996679 | +0.001875 |
| M8 | 715.356539 | 268.668011 | 268.837772 | 39.212005 | 39.214117 | 676.144534 | +0.002112 |
| M3 | 49.436342 | 13.762285 | 13.774322 | 1.869372 | 1.869241 | 47.566969 | −0.000131 |

Cavity-tool deviations: **−0.0490% / −0.0631% / −0.0874%**, all below 0.1%. Removed material is
less than the complete cavity because the Simplified bore and entrance cones already occupy
part of the cavity envelope. Overlap is evaluated independently as Simplified ∩ cavity; residuals
reflect independent Boolean evaluation, not missing material.

## Envelope preservation

- Detailed is a material subset of Simplified: added material volume = 0.
- Removed material outside the cavity envelope = 0.
- Width across flats, corner diameter and height unchanged.
- External chamfers preserved; no external breakthrough.
- Theoretical radial wall at flats outside the major cavity: M6 2.0, M8 2.5, M3 1.25 mm.
  These are not global minimum-wall or strength claims.

## Representation comparison, M6

| Representation | Volume | Faces | Notes |
|---|---:|---:|---|
| Simplified | 332.937578 | 23 | cylindrical D1 bore + entrance cones |
| Visual | 317.077165 | 23 | non-helical annular grooves |
| Detailed | 314.996679 | 35 | genuine right-hand helical cavity |

External envelope/dimensions identical. No volume ordering requirement is claimed beyond the
actual mathematical profiles.

## Final-nut metrology

| Reference | Inner diameter range sampled | Lead mean/min/max | Handedness |
|---|---|---|---|
| M6 | 4.925–5.975 | 1.000000 / 1.000000 / 1.000000 | right |
| M8 | 6.633–7.967 | 1.250319 / 1.248542 / 1.251250 | right |
| M3 | 2.463–2.988 | 0.500063 / 0.499500 / 0.501000 | right |

Radial sampling is coarse (~0.05 mm step); values are not a substitute for full profile
metrology. Full crest/root/flank/pitch-line measurements remain from the accepted M2.4.2 cavity
tool; final-nut values are limited because the hex exterior and short chamfer-interrupted bore
make the full profile less accessible. No inherited M2.4.2 value is presented as a final-nut
measurement.

## STEP and preview

- Detailed STEP 670,153–841,940 bytes.
- STEP round-trip/compare pass; one solid/shell.
- Preview zero boundary/non-manifold/winding/degenerate defects.
- Preview payload 136,312–157,480 bytes; 3,703–4,276 vertices; 3,952–4,570 triangles.

## Tests

New tests: 6 CAD-dependent cases. Full suite expected 1072 passed; infra 523; CAD 549.
No existing test or geometry behavior changed.

## Performance

Detailed build 8.9–12.4 s; export ~0.07 s; import 0.24–0.28 s; preview 0.72–0.90 s.
Within limits; peak memory not captured. No optimization.

## Supported domain

Only the three actual SYNTH 9076 normal nut references above are evidenced. No thin/flanged
nut, other catalogue, universal, fit, strength or ISO/DIN support.

## Limitations

- SolidWorks acceptance of the three Detailed specimens is complete (30/30).
- Full final-nut profile metrology incomplete; only major/minor ranges, lead, phase and
  occupancy are measured on final material.
- Radial sampling coarse; no global minimum-wall or strength claim.
- Volume accounting residual ~0.002 mm³ from independent Booleans.
- Existing project `.venv` OCP CRC issue; tests use repaired same-version environment.
- No thin/flanged nut; no application activation; no M2.4.4/M2.5.

## Recommended M2.4.4

Thin hexagonal nut integration using the same mechanical Simplified envelope replacement and
accepted cavity tool. Do not start yet.
