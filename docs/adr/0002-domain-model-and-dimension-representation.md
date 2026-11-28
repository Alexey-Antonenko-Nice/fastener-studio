# ADR-0002 — Domain model, numeric representation and dataset-driven dimensions

- **Status:** accepted (M1.2)
- **Date:** 2026-11-27
- **Context:** Fastener Studio domain foundation

## Context

Fastener Studio's defining promise is that a user describes the fastener they need
rather than looking up a standard number. That requires a domain model that can
answer "which standards could satisfy this description, and what exactly would
that part be?" before any CAD geometry exists.

Three forces shaped the design:

1. **Standards are not interchangeable.** A DIN and an ISO counterpart may differ
   in head height, thread length or chamfer. Treating them as one record would
   silently export the wrong part.
2. **CAD dimensions are not always nominal.** Standards specify some features as
   nominal values, some as limits, and CAD modelling often needs an explicit
   choice. Hiding that behind a formula makes exports untraceable.
3. **Floating point is the wrong key.** A configurator matches diameters, pitches
   and lengths constantly; `0.1 + 0.2` style equality bugs would be unacceptable.

## Decision

### 1. Classification is separate from standard identity

The domain has four component categories — headed fasteners, set screws, nuts and
washers — with stable lower-snake-case identifiers independent of UI labels. Head,
drive, point, nut and washer geometries are separate enums.

A `StandardIdentity` (system, number, part, edition, form, dataset id, schema
version, dataset revision) never contains classification fields. A dataset may
implement one classification under one standard edition; two datasets with the
same classification are still independent records.

Head/drive compatibility is a **conservative engineering default** in code
(`HEAD_DRIVE_COMPATIBILITY`). Datasets must still declare the pairs they support,
and an impossible pair is rejected before resolution. The table is a guard rail,
not a claim that a standard exists.

### 2. Dimensions come from data, with an explicit selection policy

Every dimension is a record of `nominal`, `min`, `max` and optional `cad`, all in
the same units. The resolved CAD value follows **cad → nominal → min → max**, and
the resolved definition records which source was used. Contradictory limits or a
nominal outside its limits are rejected at load time. If a required dimension is
absent, resolution fails with `missing_dimension`; it is never defaulted or
derived from a formula.

Thread lengths follow the same rule: partial threading requires an explicit
`threaded_length` per nominal length. There is no global `b = 2d + 6` rule, and
full threading is never inferred from length.

### 3. Integer micrometres and millidegrees

Lengths are stored as integer micrometres and angles as integer millidegrees.
JSON accepts decimal millimetres/degrees with at most three decimals; more
precision is rejected rather than rounded. This makes diameter, pitch and length
matching exact (`8`, `8.0`, `8.00` are the same key), keeps hashes and cache keys
stable, and removes floating-point equality from the resolver entirely.

Selection objects take canonical integers; `parse_length_um` converts user-facing
millimetres at the boundary.

### 4. Resolution is pure, deterministic and never inventive

- Datasets are loaded, validated and ordered deterministically by dataset id.
- Default preference orders ISO first, then remaining systems alphabetically,
  then standard number and dataset id.
- An explicit standard preference is matched exactly (system, number, part). If
  no dataset matches, `standard_not_available` is raised — never a different
  standard. If several editions match, `ambiguous_standard` is raised.
- Default preference chooses the highest-priority dataset that actually supports
  the request; the choice is recorded in `resolution.considered_dataset_ids` so
  it is explicit rather than silent.
- Missing sizes, pitches, lengths or coverages raise `invalid_combination` with
  the available values; unknown classification raises `no_matching_dataset`.
- The resolver never changes a user-selected diameter, pitch or length.
- Resolution performs no I/O, starts no process and does not import CadQuery,
  OCP or Flask.

### 5. Verification and publication are independent gates

A dataset is **production-supported** only when
`verification.status == "verified"` **and** `publication.reuse_status ==
"permitted"`. A verified dimension set is not automatically authorised for
redistribution. Unverified, synthetic or restricted datasets resolve for
development and tests but are flagged `production_supported: false` with the
reasons recorded, and `resolve(..., require_production=True)` refuses them.

Synthetic fixtures live under `tests/fixtures/datasets/`; the production
directory `data/datasets/` is empty and only that directory is loaded by the
application.

### 6. Rules are identifiers, not expressions

Rule values are enumerated (`length_reference`, `thread_coverage`,
`partial_thread_length_source`, `length_availability_source`). The parser rejects
unknown identifiers. No dataset can execute code, reference a Python function or
carry an expression.

## Consequences

- Adding a standard means adding a validated JSON dataset plus fixtures/tests, not
  editing geometry code.
- Real datasets will be rejected until they carry verification and publication
  metadata; this is intentional friction before M1.3.
- The `cad` value gives future geometry code a single, explicit dimension to
  consume, with provenance.
- The resolver output is a stable contract for the future API and geometry
  builder; neither exists yet.
- The conservative compatibility table may reject a real pairing until it is
  corrected with evidence; that is preferred over silently accepting an
  impossible combination.

## Alternatives considered

| Alternative | Why not chosen |
|---|---|
| Float millimetres with epsilon comparison | Unstable keys and equality bugs; violates deterministic matching |
| Decimal (Python `Decimal`) in the domain | Exact, but slower, awkward to serialise and unnecessary at 1 µm resolution |
| One dataset per standard family including ISO/DIN variants | Conflates identities; makes substitution impossible to detect or refuse |
| Nominal-only dimensions with formulas for the rest | Hides modelling choices and cannot represent limit-based standards |
| Resolver inside the CAD worker | Couples resolution to the kernel, prevents fast/cheap enumeration and makes tests slow |
| Production eligibility by convention only | Too easy to expose unverified or restricted data |

## Revision 2026-11-27 (M1.2.1 corrective review)

The following amendments were accepted after review of the M1.2 implementation:

1. **Schema 1.1 replaces 1.0.** (Schema 1.2 later extends 1.1 additively with optional
   hexagonal-generator dimensions; see ADR-0003.) Dimensions compose from common size dimensions,
   per-variant overrides and per-length overrides. Composition is deterministic,
   validated per exact variant, and ambiguous or leaking overrides are rejected.
   Version 1.0 was never used for production data, so it is refused rather than
   migrated.
2. **No automatic limit fallback.** `cad → nominal → min → max` is replaced by
   `cad` → `nominal` → an explicit, documented limit policy (`midpoint`,
   `minimum`, `maximum`) → `missing_modelling_decision`. Resolved dimensions
   record the source and, when a policy is used, the policy name.
3. **Preference identity is complete.** A preference may name system, number,
   part, edition, form and dataset id. Incomplete preferences are accepted only
   when exactly one dataset matches; multiple editions or forms are ambiguous.
   Deterministic ordering is a tie-break and never a claim about currency.
4. **Unambiguous serialization.** Resolved lengths expose `value_um`/`value_mm`,
   angles `value_mdeg`/`value_deg`; no field mixes a bare value with a unit.
5. **Production identity invariant.** A `SYNTH` identity can never be
   production-supported, regardless of metadata. Production catalogue loading
   rejects synthetic datasets structurally. An explicitly requested ineligible
   dataset raises an error instead of falling back to a different standard.
6. **Forward-compatible schema fields.** `product_grade` (dataset and per size),
   `thread.tolerance_class`, thread pitch/minor diameter dimensions and
   `thread_runout` are supported as data without implementing thread geometry or
   tolerance calculations.
7. **Verification is a declaration, not authentication.** Software validation
   cannot prove the authenticity of a source or redistribution permission;
   external evidence must be kept separately.
