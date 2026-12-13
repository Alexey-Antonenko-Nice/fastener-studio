# Standards and dimensional data policy

This is a candidate catalogue, not a verified claim of compliance or availability. Each standard, edition, size range, form and permitted pitch/length combination must be checked before activation. The same catalogue is stored in machine-readable form at [`data/catalogue/candidate_standards.json`](../data/catalogue/candidate_standards.json) with `status: planning` and no dimensional values.

M1.9.2 activates three production families under `data/datasets/`: ISO 4017:2014 fully threaded hex bolts (M6/M8/M10), ISO 4032:2023 hex nuts (M6/M8/M10) and ISO 7089:2000 plain washers (M6/M8/M10). Other families remain synthetic-only. Source and attribution are recorded in `data/datasets/README.md`. Editions below are recorded only where an official reference was consulted; a null edition means "not confirmed in this milestone".

| Family | Candidate standards |
|---|---|
| Hexagon head screws | ISO 4017, 4014, 8676, 8765; DIN 931, 933, 960, 961, 6921 |
| Socket screws | DIN 912, 7984, 7991; ISO 4762, 10642, 7380-1, 7380-2 |
| Slotted | DIN 84, 963, 964; ISO 1207, 2009, 2010 |
| Cross recessed | DIN 965, 966, 7985; ISO 7045, 7046 series, 7047 |
| Hexalobular | ISO 14579–14584 (individual head forms to verify) |
| Set screws | DIN 913–916; ISO 4026–4029 |
| Nuts | DIN 934, 439, 985, 6923, 1587, 6334, 315, 929, 980; ISO counterparts to verify |
| Washers | DIN 125, 9021, 433, 127, 6796, 6797; ISO 7089, 7090, 7093-1, 7092 |

## Hexagon head screw families (planned)

The four ISO families are distinct and must not be collapsed into one dataset:

| Standard | Thread coverage | Pitch series | Edition status |
|---|---|---|---|
| ISO 4017 | fully threaded | coarse | **2022**, confirmed via <https://www.iso.org/standard/72585.html>; supersedes ISO 4017:2014 |
| ISO 4014 | partially threaded | coarse | edition not confirmed |
| ISO 8676 | fully threaded | fine | edition not confirmed |
| ISO 8765 | partially threaded | fine | edition not confirmed |

The M1.8.1 production dataset uses **ISO 4017:2014**, following the versioned source-file edition; the publisher webpage displays 2022, so edition/DOI remains open for legal review. No partial-thread ISO 4017
configuration is planned: partially threaded hexagon head screws belong to ISO 4014 (coarse) or
ISO 8765 (fine). Candidate DIN mappings (DIN 933 ↔ ISO 4017; DIN 931 ↔ ISO 4014; DIN 960 ↔
ISO 8676; DIN 961 ↔ ISO 8765) remain candidate mappings requiring verification; they are not
evidence of dimensional identity.

Other candidate editions are unverified. Do not infer an edition, currency or equivalence from
sorting, filename ordering or another standard's publication date.

Legacy DIN forms are valuable for existing machinery. Withdrawn standards should be identified as legacy; spring lock washers are not endorsed as reliable locking solutions. ISO and DIN counterparts are not automatically identical.

## Data governance
- Record exact edition/form and provenance for every activated record.
- Verify standard-specific geometry, ranges, thread rules and tolerances using authoritative or independently corroborated sources.
- Distinguish nominal CAD dimensions from manufacturing limits, and record which one the CAD model uses.
- Document legal permission for redistribution; do not copy proprietary standards tables into a public repository without permission. Review source terms and dataset licensing separately from code.
- Keep unverified or restricted data out of public releases. No fabricated or extrapolated dimensions.
- Record corrections and dataset versions; retain reproducibility of exported parts.

## Provenance and publication status (implemented in schema 1.2)

Every dataset records two independent gates:

| Gate | Field | Values |
|---|---|---|
| Dimensional verification | `provenance.verification.status` (plus `date` and `verifier` when verified) | `synthetic`, `unverified`, `verified` |
| Redistribution permission | `provenance.publication.reuse_status` | `internal_only`, `restricted`, `permitted` |

A dataset is **production-supported only when it is both** `verified` and `permitted` **and its identity is not synthetic**. A `SYNTH` identity can never become production-supported, even if its metadata is accidentally changed; the production catalogue loader also rejects synthetic datasets structurally. A dimensionally
verified dataset that may not be redistributed stays unusable publicly; a permitted but unverified
dataset is equally unusable. Synthetic fixtures are always `synthetic` + `internal_only` and can
never become production-supported.

## Declarations versus evidence

`verification.status`, `verification.date`, `verifier` and `publication.reuse_status` are
**declarations by the dataset author**. The validator checks their structure, not their truth.
Software validation cannot prove that a dimensional source is authentic, that an edition matches
the cited document or that redistribution is legally permitted. External evidence — the consulted
document, its edition, who checked which values, and the permission record — must be retained
outside the repository and reviewed before a dataset is marked `verified`/`permitted`.

## Synthetic data policy

- Synthetic datasets use the `SYNTH` system and artificial numbers; they must never be mistaken for
  DIN or ISO standards.
- They live only under `tests/fixtures/datasets/` and are loaded only by tests.
- They may be unrealistic; they exist to prove validation and resolution behaviour.
- They are never copied into `data/datasets/`, never exposed by an API and never presented as
  engineering data.
