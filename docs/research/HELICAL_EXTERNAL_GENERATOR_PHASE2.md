# Helical external-thread generator — phase 2

- **Status:** reusable isolated generator implemented; Detailed remains unsupported
- **Branch:** `research/helical-threads`
- **Baseline:** `594741e9c560d0be13800799cbf1ef7cdb878464`
- **Evidence:** `D:\work\fastener-research\M2.2-external-thread-generator`

## Architecture

`src/fastener_studio/geometry/helical/`

- `parameters.py` — frozen input, validation, CAD-free profile resolution.
- `construction.py` — refined D and E5 constructions.
- `validation.py` — one-solid/shell, envelope, face-diversity and volume-reference contract.
- `errors.py`, `diagnostics.py`, `__init__.py`.

The package uses `domain.metric_thread`, does not import Flask/API/catalogue/cache/worker
modules, and is not connected to the application API, worker, preview endpoint or the
Detailed representation.

## Contract

`HelicalThreadParameters(nominal_diameter_mm, pitch_mm, length_mm,
axial_reference_mm=0, strategy=refined_d|e5)`.

- right-hand, single-start, lead = pitch;
- Z axis, default `[−L, 0]`, axial reference translation supported;
- canonical phase shared by D/E5; no arbitrary phase exposed;
- synthetic profile: major d, pitch d−3H/4, root d−17H/12, crest P/8, root P/6,
  flanks 17P/48, depth 17H/24, 60° included;
- construction: station density 12/turn, degree 3, overlap 0.002 mm, D overlength 1.0 mm,
  E5 five-pitch blocks with one-pitch overlength, planar trim, sewing 1e-5.

Invalid inputs raise `HelicalParameterError`; construction failures raise
`HelicalConstructionError` with stage. No fallback and no Simplified/Visual substitute.

## Verified results

| Specimen | Strategy | Time | Faces | STEP | Volume error |
|---|---|---:|---:|---:|---:|
| M3×6/P0.5 | D | 3.52 s | 19 | 815,033 B | -0.0998% |
| M4×10/P0.7 | D | 3.96 s | 20 | 849,130 B | -0.0766% |
| M6×20/P1 | D | 5.46 s | 27 | 1,120,433 B | -0.0507% |
| M8×25/P1.25 | D | 5.56 s | 27 | 1,003,169 B | -0.0431% |
| M10×30/P1.5 | D | 6.22 s | 27 | 1,045,488 B | -0.0275% |
| M10×30/P1 | E5 | 6.55 s | 62 | 2,957,095 B | -0.0227% |
| M16×50/P2 | E5 | 8.82 s | 92 | 5,089,438 B | -0.0222% |

E5 M16 uses five five-pitch blocks. All accepted specimens are one valid closed solid and
STEP round-trip pass.

## Fractional and small pitch

- D M6 5.0/5.25/5.5/5.75/20 verified.
- E5 M6 5.25/12.5 and M10 25.25/30.5 verified, using complete blocks plus a bounded D
  terminal segment.
- E5 M16 40.5 and 51: native assembly is corrected by separating complete five-pitch
  blocks from a terminal D segment. Both are externally verified native and STEP specimens;
  preview remains unresolved because STEP tessellation produces non-manifold edges.
- Small diagnostics: D d1/P0.25 valid; E5 d1 valid; E5 d2/P0.4 valid; D d2 fails with
  sewing free edges. No universal small-pitch scaling rule is claimed; M3 reference is
  supported.

## Limitations

- Definitive central eight-angle lead metrology was added as an independent radial-B-rep
  section measurement in M2.2.1. It uses at least eight angular positions and multiple
  central axial regions; it does not derive results solely from construction samples.
- E5 M16 40.5 and 51 are supported by targeted full-block plus D-terminal assembly in
  M2.2.1. The 51 remainder is the established M16 fractional case; exact 40.5 is also
  represented in CAD regression and is subject to final manual engineering review.
- M16 preview via the accepted preview worker failed mesh validation; no preview settings
  were changed.
- No complete-fastener integration, internal threads, runout/chamfer or API exposure.
- E5 long STEP remains over the preferred 2 MiB.
- Detailed remains unsupported.

## Tests

23 new tests (12 CAD-free, 11 CAD). Full backend 938 passed; infrastructure 502 passed;
CadQuery 436; frontend 132 passed (131 standard + optional actual mesh). The existing
Simplified/Visual, fixtures, API, worker, cache, preview, frontend and production
eligibility are unchanged.

## M2.2.1 stabilization

- Independent lead measurement samples actual native B-rep radial sections at eight
  angular positions and fits unwrapped phase in three central axial regions. The method
  validates with analytical lead, phase-offset and handedness deviations.
- M16/P2 fractional E5 assembly now separates complete 10 mm blocks from a D terminal
  segment. M16 51 mm and 40.5 mm are covered by CAD regression. Remainders shorter than
  one pitch remain restricted and are not silently promoted to the public minimum-length
  contract.
- No construction overlap policy changed: 0.002 mm remains the baseline and revision
  M2.2-D1/E5-1 is unchanged unless a separately reviewed experiment is accepted.
- Structural validation remains separate from the 2% volume sanity threshold and from
  extended engineering accuracy metrology. A valid plain cylinder is rejected by topology
  and reference-envelope/volume checks, while profile, lead and junction accuracy require
  independent metrology.

## M2.2.1.1 completion status

- Native and STEP lead matrices use actual radial B-rep sections at eight angular positions
  across three central axial regions. M10 uses an 11.25-degree sector offset to avoid
  exact-axis B-rep plane degeneracy.
- Exact M16/P2 × 50 retains the original five-block construction; 40.5 and 51 use a
  complete-block plus terminal-D remainder assembly.
- M16/P2 preview remains unresolved: native and STEP B-reps are valid, but indexed
  tessellation has non-manifold edges and fails existing mesh validation. No settings or
  validation thresholds are changed.
- Small-pitch experiments do not support a universal overlap rule. Lower overlap improved
  selected cases but introduced or retained D/E5 fusion failures in others.

## M2.2.2 M16 interoperability correction

Stage isolation established that the isolated M16 helical band and root cylinder each
tessellate successfully, while their baseline Boolean fusion introduces raw
over-two incident mesh edges. The same-domain and clean operations did not remove
the defect.

For M16/P2 only, the root cylinder is now constructed 0.002 mm larger than the
mathematical root radius via `root_core_offset_mm`. This bounded correction removes
the residual fused-interface topology and produces valid previews for 10, 20, 40.5,
50 and 51 mm E5 specimens. The correction does not apply to M6/M10 or to other
diameter/pitch pairs. The algorithm revision is `M2.2.2-D1/E5-2`.
