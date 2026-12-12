# Production dimensional datasets

This directory is the canonical production catalogue location used by
`Settings.catalogue_dir` and by production startup. Synthetic fixtures are not
copied here and are never discovered by production mode.

## M1.8.1 dataset

`iso-4017-2014-m6-full-hex.json` is the first production-scoped dataset:

- Standard: **ISO 4017:2014**, fully threaded hexagon head screw.
- Configuration: M6 × 1.0 mm coarse, external hex, full thread, lengths **16 mm** and **20 mm**.
- Production eligibility: non-SYNTH, `verification.status=verified`,
  `publication.reuse_status=permitted`, `catalogue_scope=production`.
- Runtime rule: production exposure requires all three eligibility conditions;
  `Dataset.production_supported` is the authority. A `SYNTH` identity is blocked structurally.

### Source and permission

Versioned source file: **Longze Engineering `fastener-standards.json`**, release **v1.1.0**,
SHA-256 `86418081ec1e44b4ca4b951a6562944919c9d02e6983c35c5839f68296f8f182`;
`LICENSE` SHA-256 `9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411`.
The file contains seven ISO 4017 M6 rows, one per catalogued grade/finish; the relevant fields are
`standard="ISO 4017"`, `size="M6"`, `width_across_flats_mm=10.0`, `head_height_mm=4.0`.
The dataset row's own `source` field points to `https://www.fasteners.eu/standards/iso/4017/`.

Reuse notice: the release `LICENSE` is **Creative Commons Attribution 4.0 International
(CC BY 4.0)**. Attribution: “Fastener standards data from Longze Engineering
(https://lz-engineering.com)”. No standard text is redistributed.

The versioned file metadata says **ISO 4017:2014** (with a verify-against-purchased-text caveat); the
publisher webpage displays ISO 4017:2022. The 2014 identity from the versioned file is used here.
The publisher webpage was consulted only for supplemental context. The **publisher-cited** DOI
`10.5281/zenodo.24716249` remains **independently unverified** in this review and is open.
The versioned file does not contain min/max limits, `dw`, `r`, `e`, `da`, `c`, or length ranges.

| Published limit | Versioned-file provenance |
|---|---|
| `s` nominal 10.0 | present, `width_across_flats_mm` in all seven ISO 4017 M6 rows |
| `k` nominal 4.0 | present, `head_height_mm` in all seven ISO 4017 M6 rows |
| `s` min 9.78 / max 10.0 | **absent** from versioned file; not published |
| `k` min 3.85 / max 4.15 | **absent** from versioned file; not published |
| `dw` 8.88 | **absent**; used only as CAD modelling value |
| `r` 0.25 | **absent**; used only as CAD modelling value |
| `e` 11.05, `da` 6.8, `c` 0.5 | **absent**; documented but not encoded |
| length range / M6×16 / M6×20 | **absent**; lengths corroborated from Böllhoff catalogue |


The publisher's ISO 4017 page supplies those values as supplemental table facts; they are not
claimed as versioned-file values here.

M6×16 and M6×20 length availability was corroborated from the Böllhoff ISO 4017 stock catalogue:
<https://eshop-tr.boellhoff.com/out/media/pdf/ISO_4017_Stahl_8.8_zdpb1___en.pdf>.

### Dimension inventory

| Resolved key | Value | Basis / provenance |
|---|---|---|
| diameter / pitch | 6.0 / 1.0 mm | ISO 4017 M6 size; thread pitch |
| width_across_flats | nominal 10.0 mm | versioned JSON `width_across_flats_mm` |
| head_height | nominal 4.0 mm | versioned JSON `head_height_mm` |
| bearing_face_diameter | 8.88 mm CAD | **modelling value**, supplemental webpage `dw` min; absent from versioned file |
| transition_radius | 0.25 mm CAD | **modelling value**, supplemental webpage `r` min; absent from versioned file |
| shank_diameter | 6.0 mm | nominal thread diameter |
| bearing_face_height | 0.5 mm CAD | Fastener Studio modelling assumption |
| head_chamfer_angle_deg | 25° CAD | Fastener Studio modelling assumption |
| transition_envelope_diameter | 8.88 mm CAD | Fastener Studio modelling value |
| end_chamfer_length / angle | 0.8 mm / 40° CAD | Fastener Studio modelling assumption |

The webpage values `s min 9.78`, `s max 10.0`, `k min 3.85`, `k max 4.15`, `e min 11.05`,
`da max 6.8` and `c max 0.5` are **not encoded** because they are absent from the versioned source
file. The dataset therefore publishes only the versioned nominal `s` and `k`, and marks optional
geometry as CAD modelling values.

No fit, tolerance class, property class, strength, or manufacturing claim is made.
