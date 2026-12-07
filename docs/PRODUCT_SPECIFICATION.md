# Product specification

## Purpose
Fastener Studio is the second parametric CAD project intended for mrbrico.pro, following Fin Studio. Its primary goal is to minimize the time from engineering intent to a usable STEP model, without requiring knowledge of DIN/ISO identifiers.

## User workflow
1. Select component family and visual geometry.
2. Select compatible drive (where applicable).
3. Select nominal diameter, nominal length, thread length and thread pitch in that order where applicable.
4. Select full/partial threading if supported. Partial thread length comes from verified standard-specific data, never from a formula.
5. Resolve matching standards. A unique compatible identity resolves automatically; multiple identities are presented as geometry-first candidates and require an explicit selection. A selected standard is matched exactly and never substituted.
6. View a rotatable model, key dimensions and exact designation.
7. Download STEP with a deterministic filename. The initial public release offers `simplified` and optional `visual` representations; detailed helical threads are deferred and not offered.

Only verified valid combinations are offered. Invalid or ambiguous requests must never silently resolve to a different part. Standard lookup is an optional secondary navigation mode.

## Component families
| Family | User-facing selections |
|---|---|
| Headed fasteners (bolts and screws) | Head geometry, drive, nominal diameter, nominal length, thread coverage/length, thread pitch, optional standard preference |
| Set screws | Point (flat/cone/dog/cup), drive, nominal diameter, nominal length, thread pitch, optional standard preference |
| Nuts | Nut geometry, nominal diameter, thread pitch, optional standard preference |
| Washers | Washer geometry, associated fastener diameter, optional standard form, optional standard preference |

Dimensional parameters use discrete sliders over the authoritative catalogue choices in the approved order: headed diameter → nominal length → thread length → pitch; set-screw diameter → nominal length → pitch; nut diameter → pitch; washer diameter only. Slider positions are indices into ordered catalogue lists, not continuous millimetres. Each slider has an adjacent editable value field: equivalent decimal spellings and `M`-prefixed diameters are accepted, but unsupported values are rejected without rounding or snapping. Committed diameters display conventional metric notation (`M8`, `M10`, fractional `M2.5`) without redundant trailing zeros while the backend decimal string remains canonical. Thread-length sliders present numeric partial lengths in ascending order and place Full last when available; Full remains a distinct semantic choice. Slider movement updates the draft field; only a completed change or valid typed commit updates the committed selection and requests options. Full thread length and exact partial threaded lengths remain distinct; a numeric value equal to nominal length is not converted to Full.

Unresolved mechanical properties display an em dash; the summary states once whether a standard must be selected, resolution is in progress, resolution failed, or resolution succeeded. Resolved values remain authoritative, and applicable values missing after successful resolution remain `Not established`. Drive selection is shown only when more than one compatible drive is available; single canonical drives remain part of the request payload and are listed in the summary.

CAD generation is an explicit action available only after successful authoritative resolution. It requests a real STEP artifact from the existing CAD service, reports generating/generated/cached/failed states without fabricated percentages, and preserves the configuration on failure so Retry is possible. Any selection, standard or representation change invalidates the artifact. M1.6.5 enables verified same-origin STEP delivery from the exact generated artifact, independently of preview/WebGL state. The viewport remains schematic before generation and displays the authoritative CAD-derived preview after a successful generation and validated mesh retrieval.

A complete geometrical selection automatically resolves the preferred compatible standard identity; users are not required to know an ISO or DIN designation. The standard selector is optional and appears after geometry controls for alternative dimensional series, marking the preferred choice. Standard-scoped diameter, length, exact thread-length and pitch options are authoritative; compatible values are preserved when changing standards and incompatible values are normalized. Explicitly chosen alternatives remain active while compatible. Strict backend ambiguity protection remains in force.

The central summary uses permanent sections **Selection and thread** (or **Selection** for washers), **Mechanical dimensions**, and **Standard and dataset** in every resolution state. Within each family, common properties occupy fixed positions across forms and drives; non-applicable properties use an em dash, pending values remain pending, and missing resolved values are marked not established rather than zero. Standard provenance is compact and no duplicate Standard identity row is shown. Summary and viewport heights stay stable within a family so Download STEP remains available beneath the summary.

After dimensional selection, the configurator obtains authoritative resolved metadata from `/api/v1/resolve`. The central summary shows only dimensions, thread status and standard/dataset identity supplied by that response. Ordinary and flanged forms use family-appropriate properties; washer hole diameter is distinct from nominal fastener diameter. Missing values are marked not established, not zero. Synthetic development datasets are identified and production eligibility is shown. Standard disambiguation is explicit: no first-candidate selection, no ISO-first silent choice, and no client-side dimensional reconstruction. Resolution does not generate CAD or enable STEP download.

Later: pins, retaining rings and other standard mechanical components.

Head types: hexagonal, flanged hexagonal, cylindrical socket, low cylindrical, cheese, countersunk, raised countersunk, pan, button and flanged button. Drives: external hex, internal hex, slot, Phillips (H), Pozidriv (Z), internal hexalobular. Cheese and cylindrical socket heads are distinct geometry families. Drive options depend on standards and size. A head/drive pair that is not physically possible is rejected before any dataset is consulted.

## Catalogue exposure and representative development data

The catalogue has three explicit access scopes: `test_only`, `development` and
`production`. Test-only fixtures remain available to internal domain/research and
automated tests but are absent from the normal application API. Development-scoped
datasets are visible only through the trusted server-side development configuration.
Production-scoped datasets are visible only when independently production-eligible
(verified, permitted and non-synthetic). Scope never grants production eligibility.

For M6 × 20 cylindrical socket-head screws, SYNTH 9070 is the eligible
representative; the legacy SYNTH 9010 fixture is test-only. M8 flanged nuts use the
accepted SYNTH 9032 configuration. Mechanically representative synthetic data is
still not normative production data.

## Classification and dimensional model (M1.2, schema 1.2/1.3)

- **Stable identifiers** (lower snake case) are the contract: `headed_fastener`, `set_screw`, `nut`,
  `washer`; `hex`, `cylindrical`, `cheese`, `low_cylindrical`, `countersunk`,
  `raised_countersunk`, `flanged_hex`, `button`, `flanged_button`, `pan`; `external_hex`,
  `internal_hex`, `slotted`, `phillips`, `pozidriv`, `hexalobular`; `flat`, `cone`, `dog`, `cup`;
  nut and washer geometry identifiers as listed in the dataset schema. UI labels and localization
  are separate from these identifiers.
- **Standard identity is separate from classification.** System, number, part, edition and form
  identify the standard; the dataset carries its own id, schema version and revision.
- **Dimensions are data, composed per variant and length.** A size carries common dimensions,
  optional per-variant overrides and optional per-length overrides. The resolved set is computed for
  the exact selected variant, and a drive or point dimension can never leak into another variant.
  A missing required dimension is an error, never a default.
- **CAD modelling is explicit.** The CAD value is an explicit `cad` value, else a valid `nominal`
  value, else a documented limit policy (`midpoint`, `minimum`, `maximum`) declared by the dataset
  or the dimension. If none applies, resolution fails; no global assumption is made about limits.
- **Product grade and thread tolerance are data.** An optional product grade (dataset or per size)
  and an optional thread tolerance class are carried through resolution; no strength, fit or
  tolerance calculation is performed.
- **Threads.** Pitch is an explicit number; multiple fine pitches per diameter are normal. Thread
  coverage (`full`/`partial`) is separate from thread representation (simplified/visual/detailed CAD), and
  representation never changes standard identity.
- **Lengths.** Nominal length may be measured from the head bearing face, include the head, be an
  overall length, or follow another standard-defined convention. The dataset declares the
  convention; the resolved definition records it and only derives an overall length when the rule
  is unambiguous.
- **Units and matching.** Lengths are integer micrometres internally, angles integer millidegrees.
  Diameter, pitch and length are matched by exact integer equality.
- **Provenance.** A dataset records source, edition, verification status/date/verifier and
  publication permission. Verification and redistribution permission are separate; only a dataset
  that is verified, permitted **and** not synthetic is production-supported. These metadata are
  declarations, not proof of authenticity or permission.

The schema and validation rules are documented in [DATASET_SCHEMA.md](DATASET_SCHEMA.md).

## Planned first dataset

The first production dataset is **ISO 4017:2022** — fully threaded hexagon head screws with coarse
metric thread (edition confirmed at <https://www.iso.org/standard/72585.html>; it supersedes
ISO 4017:2014). Partial threading is not an ISO 4017 configuration: ISO 4014 is partially threaded
coarse, ISO 8676 fully threaded fine and ISO 8765 partially threaded fine. These remain separate
datasets; no dimensional tables are implemented yet.

## Preview foundation (M1.6.4.1)

A narrow backend preview path exists for M1.6.4.2. It derives a bounded indexed
mesh from the exact verified STEP artifact, validates it and exposes it through
the signed artifact lifecycle. M1.6.4.2.1 adds a persistent, integrity-checked
preview sidecar cache with separate quotas and atomic publication; warm previews
require no CAD worker but still require a live source STEP and current signed
authorization. M1.6.4.2.2 renders the validated preview in the central viewport with a locally
vendored Three.js build, deterministic orthographic fitting, explicit preview
loading/error/retry states and stale-response protection. M1.6.4.2.3 adds
mid-drag orbit, Ctrl+middle pan, cursor-centered wheel zoom, toolbar modes, Fit and
Reset, touch navigation and a live orientation triad. M1.6.4.3 makes the generated
model dominant, reclaims short-desktop canvas space, puts Generate and disabled
Download on one compact action row, and provides an application-level expanded
inspection mode. M1.6.4.3.1 corrects viewer lifecycle reuse after disposal so
subsequent previews recover without CAD regeneration. M1.6.5 enables verified STEP
delivery: the current authorized artifact bytes are bounded-retrieved, SHA-256
verified and saved with a descriptive filename. Download is independent of the
preview/WebGL state; it never regenerates CAD. Camera interaction preserves source
coordinates and never regenerates CAD.
A schematic is shown only before a valid generated preview exists; it is never
presented as generated CAD.
Preview meshes are access-scoped exactly like artifact metadata/download and are
not a production geometry claim.

## Geometry and output
- **Implemented for external-hexagonal headed fasteners (M1.4.2), synthetic cylindrical socket-head cap screws (M1.4.4.2), synthetic plain washers (M1.4.5) synthetic normal/thin hexagonal nuts (M1.4.6) and synthetic flat countersunk screws (M1.4.7) with corrected five-drive geometry (M1.4.7.1), solid-integrity/transition correction (M1.4.7.2) synthetic set screws (M1.4.8) with corrected thread coverage and cup-point contact geometry (M1.4.8.1), and verified synthetic scalability M1–M36 (M1.4.9) and final boundary verification (M1.4.9.1).** Millimetres; Z axis along the
  component axis; origin at the centre of the bearing face; bearing plane Z = 0; head 0 <= Z <= k;
  body -L <= Z <= 0. The hexagon is oriented with two opposite flats parallel to the YZ plane, so the
  across-flats width is measured along X. The insertion origin is never re-centred after
  construction. Cylindrical socket heads add an internal regular-hexagonal socket,
  optional explicit top/lower external chamfers and an optional socket entrance
  chamfer; the socket bottom is a planar synthetic approximation. Synthetic
  socket-head data uses schema 1.3; no ISO 4762/DIN 912 data or conformity is
  claimed. Plain washers use the existing `flat`/`large_flat` classifications,
  an open concentric clearance hole, lower-bearing-plane origin and +Z thickness;
  thread representation is not applicable. Optional washer edge chamfers are
  deferred. Normal/thin hex nuts use a simplified basic-minor-diameter bore or a
  non-helical basic internal visual profile; visual threads are not functional
  and detailed threads remain deferred. Simplified external bolts intentionally
  interfere with the nominal minor bore; this is a representation limitation,
  not a fit claim.
- Shared `domain/metric_thread.py` mathematics defines the fundamental triangle, basic pitch diameter, internal minor diameter and external basic/design minor diameters. Visual thread profiles are non-helical synthetic profiles derived from these relationships; no tolerance or conformity claim is made.
- **Configurator workspace:** the permanent three-column desktop layout exposes graphical family selection, a central viewport that shows a clearly marked schematic before generation and the authoritative CAD-derived preview after valid retrieval, family-dependent parameters and one combined Thread length control. Frontend data is illustrative until API integration; the current development catalogue, generated CAD, preview and verified STEP download are functional, while production eligibility remains empty.
- **Generation API:** `/api/v1` provides catalogue discovery, dependent options, resolution, cached generation and leased STEP download. Production is the default; development is server-controlled and restricted to development/test environments. Public callers can submit validated selections only. See `docs/API_V1.md`.
- **Cache deployment scope:** one application process per managed cache root is the supported initial configuration; multiple application threads are coordinated in-process. Cross-process single-flight, cross-process active leases and cross-process eviction coordination are deferred, so atomic publication alone does not make a shared-root multiprocess deployment fully safe.
- **Persistent STEP cache:** deterministic cache identities and integrity-verified manifests allow warm requests to return a validated artifact without a CAD subprocess. Production and development entries are isolated, and cache quotas/retention are bounded. Signed STEP download is implemented for development artifacts; production remains empty and public deployment safeguards are deferred.
- **Worker generation:** the internal CAD worker supports a bounded `generate_fastener` operation and returns STEP artifact metadata; production policy is enforced in the worker, and development generation is available only through a trusted internal request path. The signed artifact API, preview sidecar cache and STEP cache are implemented; public deployment safeguards remain deferred.
- **Internal generation entry point:** the dispatcher accepts plain `cylindrical` socket heads, not `low_cylindrical`; unsupported heads/drives are rejected explicitly.
- **Internal generation entry point:** a unified CAD-only service dispatches the six accepted families, enforces production eligibility before construction and returns a typed result with family metadata and common manifold validation. It is not a public API.
- Nominal length uses the applicable standard's measurement convention, not necessarily overall
  length. The generator accepts only `from_bearing_face` and refuses other references rather than
  guessing.
- **Thread representation is a generation option independent of standard identity, size, pitch,
  coverage and dataset.** `simplified` (default) is a cylindrical envelope at the nominal major
  diameter, never the minor diameter. `visual` adds concentric, non-helical annular grooves at the
  resolved pitch; it is a visual modelling convention, not functional thread geometry. `detailed`
  remains deferred after completed research and raises a structured error; it is not offered in
  the initial public release. No representation is silently substituted. No representation is
  labelled as a fully formed thread.
- Full and partial coverage are both supported. Partial coverage uses the dataset's threaded length
  and the resolved unthreaded shank diameter; no generic formula is applied, and a missing shank
  diameter is an error rather than an invention. The shank may be reduced, equal or enlarged
  relative to the nominal thread diameter, subject only to geometric fit inside the bearing/head
  envelope; standard-specific equal-diameter rules belong to the verified dataset. Identical
  simplified solids can represent different coverage; the resolved metadata records the
  distinction, and the nominal threaded region is not presented as fully formed thread length.
- Head features are explicit data: width across flats, head height, optional circular bearing
  face (diameter and height), optional head chamfer angle measured from the head top plane,
  optional under-head transition radius and envelope, and optional end chamfer length/angle.
  Derived quantities (ideal corner diameter `2s/sqrt3`, chamfer depth, top-face diameter, tip
  diameter) are computed by the generator, never supplied as redundant inputs.
- STEP geometry is independent of SolidWorks Toolbox and original CAD files.
- Filename example: DIN-933-M8x30.step; include pitch for fine threads and identifiers for dimensional variants or detailed geometry.
- No automatic inference of strength class, material, load rating or fit from geometry.
- **Development is synthetic-only.** Generation tests use `SYNTH` definitions that can never become
  production-supported; no public geometry endpoint exists in this milestone.

## Acceptance criteria
A user can generate a supported part without entering a standard number. All options are data-driven; resolved designation, preview and STEP correspond to the same dimensions. Unsupported combinations are rejected. Exported geometry is valid and independently importable. The site requires no account for basic configuration/download (proposed).


Serrated flange geometry is technically feasible as additive protruding teeth, but production integration is deferred; smooth-flange bolt and nut integration proceeds. The accepted research record is [`docs/research/SERRATED_FLANGE_FEASIBILITY.md`](research/SERRATED_FLANGE_FEASIBILITY.md).

M1.4.11.1 standard hexagon socket button head screw geometry (ISO 7380-1 context) and M1.4.11.2 integral flanged button-head geometry (ISO 7380-2 context) and its M1.4.11.2.1 height correction are implemented internally as synthetic geometry. M1.4.11.3 catalogue/API/graphical-selector integration is complete for the synthetic development catalogue. The six-family interface keeps the Hex socket screws family with Cylindrical, Button and Flanged button forms. M1.6.2 — interactive selection workflow — is complete. M1.6.3.1 adds authoritative exact nominal threaded-length selection and options. M1.6.3.2 — live frontend catalogue and dependent selections — is complete for catalogue/options; M1.6.3.3 — standard disambiguation and authoritative resolved dimensional summary — is complete; M1.6.3.4 — real generation requests and artifact state — and M1.6.3.4.3 — explicit catalogue exposure and representative development curation — are complete. Exact threaded-length selection is authoritative catalogue data: full coverage has no exact partial length; partial coverage may carry an explicit nominal length only when declared by the dataset. Countersunk nominal length includes the head; set screws remain full-only; nuts and washers have no external threaded-length selection. No client-supplied mechanical length is applied. The public API resolves only a unique compatible standard/dataset identity; multiple candidates return ordered structured ambiguity and must be explicitly disambiguated. The internal domain resolver retains its deterministic ISO-first default for non-API tooling.

The initial geometry scope is frozen at six families and 23 implemented variants. The mock configurator uses a family-first dependency chain with deterministic fallback and downstream invalidation; live async integration is deferred. The mock configurator summary uses fixture-derived wrench sizes and internal-hex Allen key sizes; the synthetic M10/M12 series is 16/18 mm, distinct from traditional DIN 17/19 mm and therefore must remain explicitly series-labelled. Smooth-flange hexagonal bolts and smooth-flange hexagonal nuts are implemented as synthetic geometry variants with graphical Standard/Flanged head and Standard/Thin/Flanged nut selectors, API/catalogue support and mock summary wrench sizes with explicit conical upper flange angles, revised synthetic head heights, corrected M8 flange-nut chamfers and M8 bolt coverage; public API/frontend exposure was completed for the curated development catalogue in M1.6.3.4.3 (SYNTH 9094 and 9032 development-scoped).
