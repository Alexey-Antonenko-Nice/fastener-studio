# Production dimensional datasets

This directory is the canonical production catalogue location used by
`Settings.catalogue_dir` and by production startup. Synthetic fixtures are not
copied here and are never discovered by production mode.

## M1.8.1 / M1.9.2 bolt dataset provenance

`iso-4017-2014-hex-full.json` is the first production-scoped dataset:

- Standard: **ISO 4017:2014**, fully threaded hexagon head screw.
- Initial M1.8.1 configuration: M6 × 1.0 mm coarse, external hex, full thread, lengths **16 mm** and **20 mm**. See M1.9.3 below for the expanded catalogue.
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

## M1.9.1 / M1.9.2 nut and washer

The production catalogue also includes M6 normal hex nuts and plain washers.
Their dimensional source is Longze Engineering's tagged v1.1.0 data, licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribution:
Fastener standards data from Longze Engineering (https://lz-engineering.com).
The tagged [flat JSON](https://github.com/w1372068887-pixel/longze-fastener-data/blob/v1.1.0/fastener-standards.json)
has SHA-256 `86418081ec1e44b4ca4b951a6562944919c9d02e6983c35c5839f68296f8f182`;
the tagged license has SHA-256 `9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411`.
No ISO standard text is redistributed.

| Candidate | Source fields and edition | Model |
|---|---|---|
| ISO 4032:2023 M6 × 1 | Flat M6 rows: `width_across_flats_mm=10.0`, `head_height_mm=5.0`, `inner_dia_mm=null`; no pitch or edition. Tagged [nut table](https://github.com/w1372068887-pixel/longze-fastener-data/blob/v1.1.0/standards/iso-4032.json) (SHA-256 `ddada2d951eaa55a081f22fcec844e21d7fb51a5c4b7e8c4134a8a7021766891`): `p_pitch=1.0`, `s_nominal_max=10.0`, `m_min=4.9`, `m_max=5.2`. [Publisher page](https://lz-engineering.com/engineering-center/iso-4032/) identifies the edition as 2023; neither tagged JSON file does. | Flats 10.0 mm; height **5.2 mm CAD**, selected from the table's maximum, not claimed as a verified nominal. Simplified bore is the derived basic minor diameter `6 − 5√3/8 ≈ 4.91747 mm`; visual grooves are non-helical and non-functional. Entrance diameter 6.4 mm, entrance depth 0.3 mm and external chamfers 0.7 mm radial × 0.3 mm axial are CAD choices, not sourced standard dimensions. |
| ISO 7089:2000 M6 | Flat M6 rows: `inner_dia_mm=6.4`, `outer_dia_mm=12.0`, `thickness_mm=1.6`. Tagged [washer table](https://github.com/w1372068887-pixel/longze-fastener-data/blob/v1.1.0/standards/iso-7089.json) (SHA-256 `8746488df1eef8c0dc7c481cfb0bd6682fff8fd082238e560a847beeb5c2e719`) gives d1 6.4–6.62, d2 11.57–12.0 and h 1.4–1.8 mm. [Publisher page](https://lz-engineering.com/engineering-center/iso-7089/) identifies the edition as 2000; neither tagged JSON file does. | Actual bore 6.4 mm; outside diameter 12.0 mm; thickness 1.6 mm. Unchamfered annulus, no thread. |

The flat nut height and per-standard upper limit are different values, not evidence
that 5.2 is the flat file's nominal. The publisher's compiled tables are not the
standard text; tolerances, material, fit and manufacturing conformity are not
asserted. The ISO catalogue identifies [ISO 4032:2023](https://www.iso.org/standard/75016.html)
and [ISO 7089:2000](https://www.iso.org/obp/ui/es/#!iso:std:13666:en); the edition
association with the tagged data relies on the publisher pages, not an edition
field in the files.

## M1.9.2 M8/M10 expansion

The three production datasets now contain M6, M8 and M10 sizes:

- `iso-4017-2014-hex-full.json`: full-thread hex bolts; M6 17 lengths (8–65); M8 18 lengths (10–80); M10 18 lengths (16–90); pitches 1.0/1.25/1.5. See the M1.9.3 source table for the exact lists.
- `iso-4032-2023-hex.json`: hex nuts, M6/M8/M10; pitches 1.0/1.25/1.5; CAD heights 5.2/6.8/8.4 (source maximum limits for M8/M10).
- `iso-7089-2000-flat.json`: plain washers, M6/M8/M10; actual bores 6.4/8.4/10.5; outside diameters 12/16/20; thicknesses 1.6/1.6/2.0.

The full M8/M10 field-by-field source table, with file hashes, limits and CAD choices, is
[`docs/research/M1.9.2_M8_M10_SOURCE_TABLE.md`](../../docs/research/M1.9.2_M8_M10_SOURCE_TABLE.md).
M8/M10 values are independent source rows; no M6 geometry was scaled. M8×40 and M10×20 are
now supported by the M1.9.3 Böllhoff matrix.

## ISO 7093-1:2000 large-series washers

The project owner authorized the following verified dimensions as design
inputs, based on ISO and AFNOR correspondence received by the owner:

| Associated screw size | Actual bore | Outside diameter | Thickness |
|---|---:|---:|---:|
| M6 | 6.4 mm | 18.0 mm | 1.6 mm |
| M8 | 8.4 mm | 24.0 mm | 2.0 mm |
| M10 | 10.5 mm | 30.0 mm | 2.5 mm |

The designation is ISO 7093-1:2000. The correspondence was not independently
inspected or redistributed, and no standard text is reproduced. The plain
annular edge is a CAD simplification, not a chamfer or tolerance claim.
The project owner approved the three generated STEP files in SolidWorks.

## M1.9.3 bolt-length expansion

The Böllhoff ISO 4017 page 2 matrix was read column by column. Exact additional coverage is
recorded in [`docs/research/M1.9.3_BOLT_LENGTH_SOURCE_TABLE.md`](../../docs/research/M1.9.3_BOLT_LENGTH_SOURCE_TABLE.md):
M6 8–65 (17 lengths), M8 10–80 (18) and M10 16–90 (18). M8×40 and M10×20 are enabled.
All lengths are explicit catalogue positions, not inferred intermediates.
