# Architecture (proposed)

## Boundaries
Web UI → configuration resolver → validated dimensional dataset → geometry generator → preview / STEP export.

The resolver is the sole authority for supported combinations. The geometry engine receives an explicit resolved specification, not arbitrary user input. Preview and STEP must share that specification and geometry revision.

## Implementation status (M1.1 / M1.1.1 / M1.2 / M1.4.2 / M1.4.4.2 / M1.4.5 / M1.4.6 / M1.4.7 / M1.4.7.1 / M1.4.7.2 / M1.4.8 / M1.4.8.1; detailed research closed in M1.4.3)

The application foundation and the domain layer are implemented and tested; fastener CAD geometry
is not. Verified decisions:

- Python 3.13.7, CadQuery 2.8.0, OCP 7.9.3.1.1, Flask 3.1.3, waitress 3.0.2, locked in `uv.lock`
  (see [ADR-0001](adr/0001-dependency-reproducibility-and-artifact-versioning.md)).
- Flask application factory with injected settings and worker client; the parent process never
  imports CadQuery.
- One CAD worker subprocess per request, JSON on stdin/stdout, hard timeout, process-tree kill,
  server-chosen job directory, no client-supplied paths or parameterised operations.
- Health is split: `/api/health` is application liveness only, `/api/health/cad` runs a bounded
  worker probe and degrades to HTTP 503 without taking down the application.
- STEP export is verified by re-import and geometric comparison, not byte equality.
- The diagnostic solid (`POST /api/diagnostics/box`) is a foundation self-check, not a product
  component, and is isolated in `src/fastener_studio/geometry/diagnostic.py`.

**M1.1.1 hardening (implemented):**

- One process-wide gate bounds CAD worker execution; the default is one worker, configurable
  with `FS_MAX_CONCURRENT_WORKERS` (validated 1–8).
- A saturated request is refused immediately with `503` `worker_saturated` and `Retry-After: 1`;
  no worker is started and nothing is queued.
- Worker timeouts terminate the whole process tree (`taskkill /F /T` on Windows, `SIGKILL` to the
  process group on Linux), and the slot is released after cleanup.
- `.github/workflows/ci.yml` runs the infrastructure and full CadQuery suites on Windows and Linux
  with a frozen lockfile.

**M1.2 domain foundation (implemented):**

- Four component categories (headed fasteners, set screws, nuts, washers) with stable identifiers
  and a conservative head/drive compatibility matrix.
- Versioned JSON dataset schema 1.2 with strict validation, category-specific typed dimensions,
  common/variant/length dimension composition, explicit nominal/min/max/CAD values and modelling
  policies, rule identifiers and provenance/publication metadata ([DATASET_SCHEMA.md](DATASET_SCHEMA.md)).
- Integer micrometre/millidegree representation; exact diameter, pitch and length matching.
- Pure domain resolver with deterministic ISO-first ordering/default preference for internal callers, exact explicit standard matching,
  distinct invalid-combination and missing-dataset errors, and a typed resolved definition.
- Production eligibility gate: verified **and** publication-permitted only.
- Twelve synthetic fixtures under `tests/fixtures/datasets/`; `data/datasets/` remains empty and no
  fastener resolution endpoint is exposed yet.

## Repository layout
```text
src/fastener_studio/    # importable package (independent of Fin Studio)
  app.py                # create_app(settings, worker_client)
  config.py             # FS_* environment settings
  api/                  # blueprints: health, version, diagnostics
  domain/               # classification, standards, dataset, catalogue, resolver, resolved
  cad/                  # protocol.py, client.py, worker.py, concurrency.py
  geometry/             # measure.py, diagnostic.py, external_body.py, hex_head.py,
                        # socket_head.py, countersunk_head.py, washer.py,
                        # hex_nut.py, visual_thread.py,
                        # validation.py, options.py
  export/step.py        # STEP export, re-import, equivalence
frontend/               # static page served by the application
tests/                  # pytest: infrastructure, domain and cad-marked suites
  fixtures/datasets/    # synthetic datasets (never production data)
scripts/                # setup.ps1, run.ps1, test.ps1
data/                   # datasets/ (empty) + catalogue/ (planning catalogue)
docs/                   # specifications, schema, decisions, ADRs
deploy/                 # planned: nginx + systemd unit (no deployment yet)
```


## Domain model and resolution (M1.2)

The domain pipeline is strictly one-directional and contains no CAD dependency:

```text
user selection      domain/classification.py   stable ids, compatibility, selection objects
      ↓
classification      domain/classification.py   head/drive/point/nut/washer geometry + attributes
      ↓
standard identity   domain/standards.py        system, number, part, edition, form, dataset id
      ↓
dimensional dataset domain/dataset.py          validated JSON data, nominal/min/max/CAD values
      ↓
standard resolution domain/resolver.py         candidate filtering, preference, validation
      ↓
resolved definition domain/resolved.py         typed values + provenance + eligibility
```

- **Selection** (`HeadedSelection`, `SetScrewSelection`, `NutSelection`, `WasherSelection`)
  describes what the user asked for; it is independent of the resolved geometry model.
- **Classification** uses stable identifiers (`hex`, `external_hex`, `cup`, `split_spring`, …).
  `HEAD_DRIVE_COMPATIBILITY` is a conservative guard rail; datasets still declare their own pairs.
- **Standard identity** never contains classification. A DIN and an ISO dataset with the same
  family are separate records. A user preference may name system, number, part, edition,
  form and dataset id; incomplete preferences are accepted only when exactly one dataset
  matches, otherwise the request is ambiguous (editions/forms are never guessed or sorted
  into a "current" choice).
- **Datasets** are validated on load ([DATASET_SCHEMA.md](DATASET_SCHEMA.md)); they contain no
  executable expressions. Dimensions carry nominal/min/max/CAD values and compose from common
  size dimensions, per-variant overrides and per-length overrides, validated against the exact
  selected variant.
- **Resolution** is pure: it filters datasets by classification, applies the explicit preference
  or the internal ISO-first default, validates the size/pitch/length/coverage combination for the exact
  variant, resolves dimensions through the declared modelling policy, and returns a
  `ResolvedFastener` recording the variant, standard, dataset revision, dimension sources and
  policies, thread tolerance, product grade, length reference, provenance and production
  eligibility. It never changes the user's diameter, pitch or length, never invents a dimension
  and never falls back from an explicitly requested ineligible dataset.
- **Numerics**: integer micrometres (lengths) and millidegrees (angles). JSON accepts millimetres
  with at most three decimals; more precision is rejected, not rounded. The resolved model emits
  `value_um`/`value_mm` and `value_mdeg`/`value_deg`, never a bare value with a unit.
- **Production eligibility** requires `verification.status == "verified"` **and**
  `publication.reuse_status == "permitted"` **and** a non-synthetic identity (`SYNTH` is barred
  structurally, whatever the metadata says). The production loader rejects synthetic datasets;
  `require_production=True` refuses ineligible datasets without substituting another standard.
  These metadata are declarations, not proof of source authenticity or redistribution rights.

No HTTP endpoint exposes resolution yet. When one is added, it must call the resolver and must not
read datasets directly.

## Serrated flange research closure (M1.4.10.3.x)

Serrated flange geometry was investigated outside the application code. Additive
protruding teeth preserve the nominal planar bearing reference at Z=0 and are
technically feasible; subtractive teeth were rejected because they recess into the
bearing plane. No serration schema, dispatch, generator, cache, API or frontend
integration exists. The complete engineering record is
[`docs/research/SERRATED_FLANGE_FEASIBILITY.md`](research/SERRATED_FLANGE_FEASIBILITY.md).
Smooth-flange integration (M1.4.10.4) proceeds; serrated flange production
integration is deferred.

## Rounded button-head geometry (M1.4.11.1)

`geometry/button_head.py` adds an internal synthetic `button`/`internal_hex`
generator. It reuses the accepted external-body and socket construction
conventions and adds a short full-diameter rim, one exact elliptical `REVOLUTION` crown and an
explicit compact flat top plateau. The earlier segmented polyline crown was
replaced after manual inspection; the corrected B-rep has 16 faces / 33 edges
for M6 versus 63 / 127 before. Unified dispatch registers the head; the synthetic fixture is
intentionally absent from the public catalogue/API support maps, so catalogue/API
exposure remains deferred to M1.4.11.3. Existing cylindrical socket-head, flange,
thread and cache compatibility are unchanged. No global generator/export compatibility revision was incremented; the button fixture
has an independent dataset identity, and revision `2026-12-05.6` plus changed
resolved profile dimensions naturally invalidate prior development button cache
entries. Public button cache access does not exist.

## Integral flanged button-head geometry (M1.4.11.2)

`geometry/button_head.py` now accepts `flanged_button` in addition to `button`.
The integral collar is part of the same revolved head wire; the exact elliptical
crown, socket and external body are reused. After manual inspection the overall
head heights were reduced (revision `2026-12-05.2`) and the socket is allowed to
descend into the collar while remaining above the bearing plane. Unified dispatch includes the
variant. The synthetic fixture remains absent from public catalogue/API support
maps; public integration is deferred to M1.4.11.3. Standard button-head geometry
and all other families are unchanged.

## Hex socket family integration (M1.4.11.3)

Development catalogue support now includes `button` and `flanged_button` with
`internal_hex`, alongside `cylindrical`. All three resolve through explicit
datasets and generate through the same unified worker/cache/API path. Production
catalogue remains empty. The frontend retains the `socket-cap` internal family id
but presents **Hex socket screws** with three graphical head forms.

## Interactive selection workflow (M1.6.2, revised M1.6.3.2.2)

The active frontend uses a family-first dependency chain: family → head/nut/washer
form or set-screw point/drive → nominal diameter → nominal length → thread length
→ thread pitch. Upstream changes recompute dependent option lists; compatible
values are retained and incompatible values are normalized deterministically.
A meaningful change increments the request epoch and clears resolved, preview and
artifact state. Family switching intentionally resets to family defaults rather
than restoring a prior configuration.

Selection mutation and options-response tokens use the existing monotonic epoch
mechanism. The authoritative backend exact threaded-length contract and options
arrived in M1.6.3.1; the active catalogue/options frontend, request epochs and the
revised dependency sequence arrived in M1.6.3.2/M1.6.3.2.2. M1.6.3.3 adds standard
disambiguation and the resolved dimensional summary; generation remains a later
step. Ambiguous standards must surface candidates rather than selecting the first
match.

## Authoritative threaded-length contract (M1.6.3.1)

`threaded_length_mm` is an optional exact nominal partial-thread selection. It is
parsed through the existing decimal millimetre-to-micrometre path, stored as
`HeadedSelection.threaded_length_um`, included in the canonical selection mapping
and filtered against the dataset's explicit `LengthOption.partial_thread_length_um`.
It never applies an arbitrary client length to geometry.

Full coverage carries no exact threaded length. Partial coverage may omit the
field only when the candidate is unique; distinct partial lengths produce the
existing ambiguity response with candidate identities and dimensional
discriminators. Contradictory full+exact requests are rejected. Options expose
`thread_length_options` only for a selected nominal length, deduplicated and
ordered (full first, then numeric), plus `thread_length_options_require_length`.
When length/thread criteria are present, advertised diameters and pitches include
only sizes with at least one viable option; this keeps the revised
length-before-pitch discovery sequence free of incompatible pitch candidates.
All other option lists remain derived from eligible datasets.

Cache identity versus request identity: the raw signed selection keeps
`threaded_length_um` when supplied, but the geometry cache identity excludes that
request-only field. Resolved thread/dimensions/standard/dataset/policy already
carry geometry equivalence, so an explicit unique partial length and the same
unqualified partial request share one cache key and one STEP artifact while their
signed tokens may differ. Different resolved threaded lengths remain distinct
through the resolved thread fields. Cache schema/compatibility revisions were
not changed.

Resolved responses add `nominal.length_reference`, overall length/source, and a
`thread` object with coverage, exact nominal threaded length and status
(`exact_nominal`, `full_length`, `not_established`, `not_applicable`). Cache
identity already consumes the canonical selection and resolved thread, so full,
partial and exact variants are distinct; no compatibility revision changed.
Signed tokens that omit the new field remain decodable. Exact values are included
in new tokens.

## Public API identity uniqueness (M1.6.3.1.2)

The HTTP boundary calls the pure resolver with a unique-identity requirement. A
complete unqualified selection with more than one compatible standard/dataset
identity returns structured 409 ambiguity rather than the resolver's internal
preference-ordered default. Candidate ordering remains ISO-first/system/number/
part/edition/form/dataset, and every candidate carries identity, revision,
nominal dimensions, threaded length and relevant dimensional discriminators.
Explicit standard/dataset preference still resolves normally and still refuses
multiple remaining editions/forms/datasets. `/generate` uses the same policy, so
ambiguous requests fail before the cache or CAD worker. Internal tools/tests keep
the established default resolver behavior. Artifact reconstruction uses the same
unique-identity policy; legacy tokens that now match multiple identities are
rejected as unavailable rather than reassigned.

## Live frontend catalogue/options (M1.6.3.2)

The active frontend keeps static presentation metadata in `presentation.js` and
loads all engineering availability from same-origin API v1 endpoints. `api-client.js`
is the only Fetch boundary and sends no development flags. `live-state.js` maps
the six static families to catalogue variants, then runs a progressive options
sequence (variant → diameter → nominal length → exact thread option → pitch) using
AbortController and monotonic epochs. Only the latest sequence may apply. The UI
distinguishes catalogue loading, empty catalogue, catalogue error, options loading,
options error and unavailable options; it never substitutes mock dimensional
records. The final dependency lists are merged from the stage responses; lengths come
from the diameter stage, thread options from the length stage, pitches from the
thread stage and standard identities from the final pitch stage. Pitch options
are filtered by length/thread viability, so M8 × 40 exact 22 advertises only
1.25 mm pitch rather than an incompatible pitch from another size. The final request
includes the selected coverage/exact thread criteria so M8 22/24 restrict the
compatible standard identities; the full numeric list remains available. An
options failure clears obsolete dependent lists/standards but retains selection
constraints for Retry. Upstream family/head/drive controls remain enabled while
dependent controls load, and focus is restored after the async response.

Dimensional controls are discrete range inputs whose numeric domain is the index
of an ordered authoritative option list; no continuous millimetre interval is
selectable. A compact adjacent text field accepts equivalent decimal spellings
and M-prefixed diameters, displays the committed diameter in M notation (M8,
M10, fractional M2.5) without redundant zeros, and never silently rounds. The
backend decimal string remains canonical. Thread-length presentation orders
numeric partials ascending and places Full last when available; the backend
option array is not reordered. Slider `input` events update only the draft text;
native `change` or a valid Enter/blur commit updates state and starts one
progressive request sequence. Invalid drafts remain local and issue no request.

Summary fields are authoritative resolved values; standard resolution and tool
dimensions come from `/api/v1/resolve` as described below. Actual generation is
available from M1.6.3.4; Download STEP remains disabled for M1.6.5.

## Authoritative resolution and disambiguation (M1.6.3.3)

`api-client.js` adds `resolveSelection` as a same-origin POST to
`/api/v1/resolve`; the successful response is validated for selection,
classification, standard, dimensions, nominal, thread, mode and eligibility.
`live-state.js` keeps committed selection, compatible identities, selected
identity (and whether it was automatic or explicit), resolve epoch/key,
resolve candidates, resolved payload and resolve error separate. A resolved
payload is attached to the exact canonical selection/identity key; any
committed change invalidates it immediately and increments the resolve epoch.
AbortController plus run/key checks reject stale success and stale error
responses.

After compatible options are ready, the frontend requests a unique identity
explicitly. With multiple identities it sends one unqualified resolve; the
structured 409 `ambiguous_standard` response is a normal disambiguation state
and supplies candidate dimensions. Candidate cards show only properties the
resolver actually returned (wrench/Allen size, head/nut/washer dimensions,
flange/crown/collar) plus stable standard/edition/form/dataset/revision
identity. No first-candidate or ISO-first selection occurs. A user-selected
identity is preserved only while it remains compatible; an automatic unique
selection is not treated as an explicit preference across later changes.

The resolved summary is built in `resolved-summary.js` from a declarative,
family-specific property schema. Permanent sections are **Selection and thread**
(Selection for washers), **Mechanical dimensions**, and **Standard and dataset**.
The same schema renders pending, resolving, ambiguous, resolved and failed states;
positions do not depend on which values happen to be present.

Each family reserves stable mechanical positions. Ordinary/flanged hex bolts use
Wrench size, Head height, Flange diameter, Flange thickness, Flange upper angle,
Overall length and Length reference. All socket forms use Head diameter, Head
height, Allen key, Socket depth, Flange diameter, Flange thickness, Overall
length and Length reference. Countersunk drives keep the common head positions
plus a fixed Drive details position; set screws keep fixed Allen/drive/point
detail positions; nut and washer forms keep identical family positions.
Non-applicable properties render an em dash, resolved missing properties render
`Not established`, and unresolved applicable properties render `Pending
resolution`. Thread metadata (`exact_nominal`, `full_length`, `not_established`,
`not_applicable`) is never converted into a fabricated full/formed length.

Unresolved applicable values are displayed as an em dash rather than repeating
`Pending resolution` in every row. Each row carries an internal state
(`pending`, `not_applicable`, `not_established` or `resolved`) and an accessible
description, so the visible simplification does not erase the engineering
distinction. Resolution state is communicated once in the summary title row,
next to the status badge.

Drive controls are rendered only when the catalogue reports more than one
compatible drive for the family. Hexagonal bolts and hex socket screws normalize
to their canonical external-hex/internal-hex drive, retain it in committed
selection state, show it in the Selection Summary, and include it in every
options and resolve request. Countersunk and set-screw families retain their
graphical drive selector when the catalogue exposes multiple drives. The rule is
option-driven, not a permanent family exclusion; zero compatible drives keep the
existing unavailable/error path.

A complete valid selection automatically commits the first catalogue identity
returned by the backend's `preference_sort_key` ordering (ISO first, then system,
number, part, edition, form and dataset id). The frontend does not maintain a
separate engineering preference table and does not re-sort the response. This
ordering is deterministic preference ordering, not a claim that a later edition
is current; the backend still refuses unqualified ambiguity.

The active identity lifecycle is explicit: exactly one or multiple identities
select the preferred identity automatically; an explicit alternative is preserved
while compatible; geometry-form changes clear it and re-evaluate; incompatible
identities fall back to the current preferred identity. Automatically selected
identities remain `auto` and are not user preferences. Resolve requests always
carry the complete standard identity; `/api/v1/resolve` and `/api/v1/generate`
retain their strict ambiguity safeguards.

The options endpoint accepts a complete `standard` preference alongside upstream
geometry filters. The frontend uses this to scope diameter, length, exact thread
length and pitch options to the active standard, and to discover alternatives
from the unfiltered upstream response. Changing standards recomputes options and
preserves compatible values, normalizing incompatible ones deterministically.
Candidate discriminators are obtained through the existing 409 ambiguity
response, cached per selection, and do not leave the interface ambiguous.

The compact standard selector is placed after geometry form/drive/point and
before dimensional sliders. Multiple candidates show the preferred candidate
first and clearly selected; exactly one identity shows no interactive selector.
The Selection Summary always displays the active standard.

## CAD generation and artifact state (M1.6.3.4)

Generation is explicitly user-triggered from a resolved selection. The frontend
uses the existing `POST /api/v1/generate` canonical payload (same selection fields
as resolve plus representation and complete standard); it never sends resolved
dimensions, client development overrides or artifact identifiers. A successful
response is accepted only when its canonical selection, standard dataset/revision,
thread coverage and requested representation match the committed resolve. The
signed artifact id, bytes, SHA-256, safe filename, metadata/download URLs,
dataset provenance, request id and cache-hit flag are retained. Signed ids are
never constructed.

Generation state is `idle -> generating -> ready | error`, with its own run
counter, epoch and signature. Any meaningful selection/standard/representation
change resets artifact eligibility; late success/error responses are rejected.
Duplicate clicks are suppressed synchronously. Browser abort is client-side only;
no server worker cancellation is claimed. Structured worker/cache/network errors
are mapped to concise messages; invalid artifacts are cleared and Retry requires
deliberate user action. Download STEP remains disabled; artifact downloads are
used only by external verification. The viewport remains a schematic placeholder.

Generation uses the existing cache: cold responses are reported as generated,
warm responses as cached with the same artifact checksum. Production mode with an
empty catalogue rejects synthetic generation before the worker starts.

The Standard and dataset section shows one complete designation, part/form,
dataset id/revision, synthetic/production status and production eligibility;
full provenance is available as row help. Ambiguous selections show the candidate
count and instruct selection in Parameters. Compact fixed-height rows and stable
family-level summary heights keep the summary and viewport stable within a family
while Download remains visible and disabled. No CAD is generated.

## Geometry (M1.4.2)

**Implemented:** one independent, generic generator for external-hexagonal headed fasteners,
`geometry/hex_head.py`, with two thread representations:

- `simplified` (default): cylindrical envelope at the nominal major diameter;
- `visual`: the same envelope with concentric, non-helical annular grooves in the revolved profile.

`detailed` remains a stable identifier but is rejected with a structured error. The generator
consumes a typed `ResolvedFastener` and `GeometryOptions`; it never loads a dataset, resolves a
standard, substitutes a dimension or applies a standard-specific formula. CadQuery is imported
only in the geometry layer and below; the domain layer remains kernel-free (enforced by
`tests/test_domain_isolation.py`).

The coordinate system is fixed: Z is the fastener axis, the origin is the centre of the bearing
face, the bearing plane is Z = 0, the head occupies 0 <= Z <= k and the body -L <= Z <= 0. The
hexagon is oriented with two opposite wrenching flats parallel to the YZ plane, so the width
across flats along X equals the resolved `width_across_flats`. The solid is never centred or
translated away from the insertion origin.

`geometry/external_body.py` contains the head-agnostic body and external-thread builder. It
receives an explicit permitted radial envelope rather than a width across flats; the hexagonal
generator passes `width_across_flats / 2`. This keeps the body independent of the hexagonal drive
and prepares a future cylindrical socket-head generator without adding that family now.
`geometry/validation.py` exposes `validate_external_body` for the reusable body checks; hexagonal
head checks remain in `validate_hex_head_geometry`, and socket checks are in
`validate_socket_head_geometry`. The public `build_hex_head_fastener` behaviour and metadata are
unchanged by this split.

**M1.4.10.1/1.1 smooth-flange hex bolts (synthetic):** `geometry/hex_head.py` now accepts the existing `flanged_hex` head classification in addition to `hex`, while preserving the `hex` construction path. It unions the reusable external body, a revolved hexagonal upper head and an integral circular flange. `flange_diameter`, `flange_thickness` and `flange_upper_angle_deg` are explicit resolved dimensions; overall `head_height` includes the flange. A zero angle reproduces the planar flange, while a positive angle revolves a conical upper surface that intersects the hexagonal prism. The lower bearing face remains planar; no serrations or hidden fillets are introduced. `validate_hex_head_geometry` measures the flange diameter, shoulder, bearing surface and hexagon section in addition to the shared body checks. Dataset support is synthetic and production-ineligible; the public catalogue/API and frontend remain deferred to M1.4.10.4. Synthetic overall head heights were corrected in M1.4.10.1.2 to M4 4.2, M6 6.5, M10 10.0, M12 11.5 and M16 15.0 mm; M8 has no flange fixture. The M16 comparison series all use k=15.0 mm. M1.4.10.2 added smooth-flange nuts; M1.4.10.2.1 added explicit M8 nut chamfers/entrances, M8 flange-bolt coverage and corrected assembly orientation.

**M1.4.10.2 smooth-flange hex nuts (synthetic):** `geometry/hex_nut.py` now accepts the existing `flanged` nut geometry. It unions the normal hexagonal nut blank with a revolved analytical flange profile and cuts the accepted internal bore, with optional upper/lower bore entrance cones. `flange_diameter`, `flange_thickness` and `flange_upper_angle_deg` are explicit dimensions; overall `nut_height` includes the flange. A zero angle gives a planar shoulder; positive angles give a conical upper surface intersecting the hexagon. The ordinary nut lower external chamfer is rejected for flanged nuts rather than silently removed. Normal/thin nut and flange-bolt paths remain unchanged. Production-ineligible; API/frontend integration deferred to M1.4.10.4.

**M1.4.6 hex-nut generator:** `geometry/hex_nut.py` builds normal/thin hex nuts with simplified or visual internal bores, external hex chamfers and bore entrance chamfers. Coordinates use the lower bearing-plane origin and +Z height. It is independent of headed bodies and washers.

**M1.4.5 plain-washer generator:** `geometry/washer.py` builds normal/large plain washers from existing washer dimensions with a revolved annular profile. Coordinate origin is the lower bearing-plane centre, thickness extends along +Z, and the washer has no thread geometry. It does not depend on the headed external-body builder.

**M1.4.4.2 socket-head generator:** `geometry/socket_head.py` implements a synthetic cylindrical
head with an internal regular-hexagonal socket, explicit top/lower head chamfers and an optional
socket entrance chamfer. It reuses `build_external_body`, so simplified/visual external threads,
shanks, transitions and end chamfers have one implementation. The socket is oriented with vertices
at 30 degrees, matching the hex-head convention (flats parallel to YZ, width across flats along X).
The socket bottom is a documented planar approximation. Schema 1.3 adds optional socket-head
dimensions; schema 1.2 remains accepted.

Full and partial coverage are supported; partial coverage uses the resolved unthreaded shank
diameter and the dataset-provided threaded length (never a generic formula). Reduced, equal and
enlarged shanks are supported within the head/bearing envelope. Simplified solids may be identical
when the shank diameter equals the thread diameter; coverage semantics are recorded in metadata.

Visual grooves use the shared basic metric flat-root profile: crest P/8, flanks 5P/16, root P/4, depth 5H/8, root d1, crest d. They are placed only in the nominal threaded
region, outside the end chamfer and under-head fillet. A single revolved wire contains all grooves;
the head is a second revolved profile intersected with the deterministic hex prism. No per-groove
Boolean cut is used. A measured 400-groove budget raises a structured error beyond that count.
See [GEOMETRY.md](GEOMETRY.md) for the profile definitions, placement policy, short-region and
runout rules.

Geometry features (hexagonal plan, top chamfer cone, optional circular bearing feature, under-head
transition, end chamfer) are built from explicit revolved profiles, avoiding
edge-selection-dependent fillets. Every input is a resolved value or an explicit option; no
default chamfer angle is hidden.

Validation (`geometry/validation.py`) checks one valid solid, positive volume, the Z extents and
overall length, width across flats and angular orientation, simplified/visual body geometry,
visual crest/root/pitch/groove count from B-rep cylinder faces, bearing feature, chamfer surfaces,
transition and end chamfer within explicit tolerances, and STEP export/re-import equivalence.
Synthetic definitions remain production-ineligible; no public geometry endpoint exists.

**Deferred:** detailed helical thread representation. The M1.4.3 research is closed; no detailed
construction met the combined geometry, physical-volume, STEP, feature-preservation and resource
requirements. Useful principles and external artifacts are preserved in
[docs/research/HELICAL_THREAD_FEASIBILITY.md](research/HELICAL_THREAD_FEASIBILITY.md). The initial
public release supports only `simplified` and `visual`.

**Planned:** additional head families and recesses, nut/washer/set-screw builders, and production
datasets only after verified permissioned data is available.

## Interface and operations

**Implemented in M1.1** (local development only):

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | Application liveness; never starts a CAD process |
| GET | `/api/health/cad` | Bounded worker probe; `503` + `degraded` when CAD fails, `503` error envelope when saturated |
| GET | `/api/version` | Application, API and worker-protocol versions |
| POST | `/api/diagnostics/box` | Fixed diagnostic solid, no client parameters |
| GET | `/` and static assets | Single frontend entry point; whitelisted extensions only |

Errors use one envelope, `{"error": {"code", "message", "fields"?, "details"?}}`; internal
exception text and filesystem paths are never returned.

**Planned:** enumerate valid options, resolve configuration, generate preview, export STEP.
Validate inputs server-side. Use bounded generation limits, safe filenames, deterministic cache
keys including data/generator version and thread mode, and resource limits for public requests.
No arbitrary CAD code from clients. Mesh preview format is still to be selected; the Fastener
Studio frontend does not need to copy Fin Studio's Plotly viewer or its static-page structure.

## Worker protocol

One JSON object in, one JSON object out, protocol version 1:

```json
{"protocol": 1, "op": "diagnostic_box", "params": {}}
{"protocol": 1, "ok": true, "op": "diagnostic_box", "result": { ... }}
{"protocol": 1, "ok": false, "op": "diagnostic_box",
 "error": {"code": "worker_failure", "message": "..."}}
```

Operations are an allow-list with an empty parameter schema, so client input cannot select an
operation, a parameter, a path or code. The worker's `--work-dir` is always created by the
application; the request body cannot influence it. The worker exits non-zero on protocol
failure and the client maps missing, malformed or failed responses to distinct error codes
(`worker_crashed`, `worker_protocol_error`, `worker_operation_error`, `worker_timeout`).


## CAD concurrency and process termination

**Gate.** `cad/concurrency.py` owns a process-wide, thread-safe counting gate. Every CAD operation
— diagnostic work and the deep `/api/health/cad` probe alike — acquires a slot before any job
directory or process is created. Acquisition is non-blocking: a full gate raises
`WorkerSaturated` (`503`, code `worker_saturated`, `Retry-After: 1`), so callers are refused
promptly instead of waiting in a hidden queue. Cheap endpoints never allocate a slot.

**Scope.** The limit applies to one application process. Two server processes, two containers or
two hosts each get their own limit; the guarantee is not cluster-wide. Running one process per host
is the current recommendation.

**Release.** The slot is held by a context manager around the whole job, so it is released on
success, worker failure, timeout, spawn failure and cleanup failure. Release happens after the job
directory is removed, never before.

**Termination.** On timeout the client kills the worker's whole tree: `taskkill /F /T /PID` on
Windows (CREATE_NEW_PROCESS_GROUP was used for the worker), `os.killpg(SIGKILL)` on Linux
(the worker was started with `start_new_session=True`). Cleanup is bounded (kill, `wait`, drain
pipes) and targets only that worker's tree; unrelated processes are never signalled. The job
directory is deleted afterwards and the slot is released.

**Known limits.** A descendant that deliberately detaches itself (Windows `DETACHED_PROCESS`, POSIX
`setsid()`) leaves the tracked tree and is not guaranteed to be killed; the worker protocol never
launches untrusted code, so this is a robustness boundary rather than an exposed attack surface.
The worker's working directory is a per-request scratch directory, not a security sandbox.

## Configurator workspace (M1.6.3.2)

The frontend is a dependency-free native ES-module application served by Flask
from `frontend/`. `index.html` defines the permanent three-column workspace.
`presentation.js` holds static family ids/labels/assets and control defaults;
`api-client.js` is the same-origin Fetch boundary; `live-state.js` maps catalogue
variants and normalizes progressive options with epochs/AbortController;
`dimension-input.js` parses discrete slider/text values; `resolved-summary.js`
formats the authoritative resolved response; `app.js` renders the live controls,
identity selection, resolve states and summary. `state.js` and
`mock-data.js` remain only as legacy test fixtures and are not imported by the
active configurator.

Catalogue loading, empty catalogue, catalogue error, options loading/error and
unavailable options have explicit UI states. No mock dimensions are substituted.
The combined Thread length control is populated from API
`thread_length_options`, including partial-only exact lengths. Dimensional
controls are discrete catalogue sliders with adjacent editable fields; graphical
form/point/drive selectors retain the accepted HLR assets. Slider drafts do not
issue requests. The central viewport stays clearly
labelled as a schematic placeholder and no JavaScript geometry engine exists.
Responsive 22/50/28 desktop proportions, independent Parameters scrolling and
mobile stacking are unchanged. `npm run build` performs syntax validation;
`npm test` uses Node's built-in runner.

## Generation API and artifact services (M1.5.1-M1.5.4)

The CAD-bearing modules remain behind the application boundary:

- `geometry/generation.py` is the unified CAD entry point and is worker-only.
- `cad/client.py` runs the isolated subprocess with bounded request/response/stderr capture.
- `cad/cache.py` is application-side and stores integrity-verified STEP/manifest entries with deterministic SHA-256 identities, production/development namespaces, atomic directory publication and bounded retention.
- `api/v1.py` is a thin HTTP layer over `api/catalogue_service.py`, the cache service and the signed artifact-id service. Catalogue discovery, dependent options and resolution never import CadQuery/OCP or start a worker.
- `api/artifacts.py` issues HMAC-signed selection/representation/namespace/cache-key/artifact-checksum tokens with an expiration; lookup recomputes the canonical identity and compares it with the token before leasing an entry. Downloads re-resolve against the active catalogue exposure, recheck eligibility, acquire a cache lease and hold it through streaming. The scope is deliberately not part of the cache identity; a signer token for a now-unexposed dataset returns 404 before cache lookup.

Catalogue access has an explicit `catalogue_scope` (`test_only`, `development`,
`production`) independent of production eligibility. The API applies it to
catalogue discovery, dependent options, resolution, generation and artifact
reconstruction. Test-only datasets remain available to internal domain/research
tests but not to the application API. Development scope is visible only in the
trusted development mode; production scope is visible in production only when
the dataset independently satisfies the existing verified/permitted/non-SYNTH
gate. Scope never overrides production eligibility. Missing scope defaults to
`test_only`.

Production is the default API mode and exposes only production-scoped,
production-eligible, generator-supported catalogue entries. Development mode is
an explicit server configuration restricted to development/test environments and
a loopback host, and is never selectable by a request parameter. The supported cache deployment is one application process per cache root; cross-process single-flight and active leases are deferred.

## Preview foundation and persistent sidecar cache (M1.6.4.1 / M1.6.4.2.1)

`cad/preview.py` is the application-side orchestrator and imports no
CadQuery/OCP. It copies a verified STEP cache artifact into the isolated worker,
which re-imports the STEP and produces a versioned indexed mesh. A selected
preview is therefore always tied to the exact source artifact; CAD is not
regenerated and STEP is not rewritten.

The worker operation `tessellate_artifact` accepts only the source SHA/byte count
and bounded tessellation settings; the source filename is fixed by the client.
The mesh is validated for finite positions/normals, indices, degenerate
triangles, winding, watertightness, manifoldness, bbox and volume deviation.
`GET /api/v1/artifacts/{id}/preview` uses the signed token, catalogue scope and
production eligibility before calling the worker, then returns
`application/vnd.fastener.preview-mesh` with no-store cache headers.

`cad/preview_cache.py` adds a logically independent persistent sidecar cache under
`<cache_root>/previews/<namespace>/<identity>`. It reuses the established striped
single-flight coordinator and active-lease bookkeeping, but has its own identity,
manifest schema, quotas, staging and quarantine. STEP cache traversal and
maintenance only inspect `<cache_root>/production` and
`<cache_root>/development`, so preview entries are never treated as STEP entries.
No STEP entry is migrated, rewritten or invalidated.

A cache hit validates the manifest, source SHA/bytes/cache key, settings,
exporter/kernel compatibility, fixed filename, symlink/regular-file rules, SHA-256,
binary header/version/counts and exact array layout. A miss stages a complete
entry, verifies it, then atomically renames it into place. The API re-verifies the
currently authorized source STEP before any preview lookup. Active preview leases
protect entries from eviction. Lock order is source STEP lease -> preview identity
coordinator -> maintenance/publication -> active preview lease; no reverse path
takes a STEP cache lock while holding a preview lock.

Preview identity is source SHA + format/version + tessellation settings +
exporter and kernel compatibility; it remains distinct from the STEP cache key.
See `docs/PREVIEW_FOUNDATION.md` for the manifest contract, defaults and resource
limits.

### Browser renderer (M1.6.4.2.2)

`frontend/preview-parser.js` validates the backend indexed-mesh-v1 bytes and
returns typed-array views. `frontend/camera-fit.js` computes an orthographic
isometric camera from the mesh bbox and aspect ratio without normalizing the
model. `frontend/preview-viewer.js` uses pinned, locally vendored Three.js
0.180.0 to create `BufferGeometry` directly from positions/normals/indices,
applies deterministic lights/material, renders on demand and disposes replaced
GPU resources.

The viewport fetches only the signed `preview_url` of the current artifact after
explicit generation, enforces content type/length/size, parses before creating
GPU resources, and correlates every response with generation signature,
artifact identity, request epoch and preview run. Failure/retry preserves the STEP
artifact; stale responses are rejected even if abort is ignored. Rotate/Zoom/Pan/
Reset remain disabled; Fit reuses the deterministic camera. STEP download remains
disabled.

### Camera interaction (M1.6.4.2.3)

`frontend/camera-controller.js` is a pure, deterministic camera model: target,
yaw/pitch, orthographic zoom, aspect and fitted height. Orbit keeps Z-up and clamps
pitch; pan and cursor-centered zoom operate in the camera plane; Fit preserves
orientation; Reset restores the initial fitted isometric view. It never touches
mesh/STEP data.

`PreviewViewer` applies camera state to the one orthographic Three camera, handles
middle-drag orbit, Ctrl+middle-drag pan, wheel zoom, toolbar left-drag modes,
one/two-finger touch, F/Fit and Reset, updates the actual orientation triad, and
schedules rendering on demand. Pointer capture, cancellation and viewer disposal
remove handlers; only the current ready preview enables controls. Resize preserves
user target/orientation/zoom while updating projection.

Camera interaction makes no mechanical API, preview, worker or cache request.
### Integrated viewer ergonomics (M1.6.4.3)

The central viewport uses compact short-desktop chrome: the brand block collapses,
the footer is hidden, workspace/panel gaps shrink, the summary is compact and the
Generate/disabled-Download actions share one two-column row. This is CSS-only; no
control or summary font is reduced. Measured canvas results: 1920 892×537, 1366
639×360, 1280 596×312, mobile 329×248.

Expanded mode toggles `body.viewer-expanded`, makes the existing viewport-region a
fixed application-level overlay, hides side panels/topbar/footer and the central
summary, and reuses the same renderer, canvas, camera, model and orientation triad.
The Expand button becomes Restore; Escape restores; focus returns to a usable
control. Selection invalidation closes expanded mode and clears the viewer. Entering
or leaving makes no API/preview/worker request; camera target/orientation/zoom and
mesh buffer hashes are unchanged.

### Viewer lifecycle correction (M1.6.4.3.1)

`PreviewViewer.dispose()` now atomically invalidates `available`, clears scene/camera/
canvas/material, and notifies the app through `onDispose`. `isUsable()` requires an
undisposed, available viewer with live renderer, scene, camera and canvas. The app
disposes/unregisters stale viewers and constructs a fresh one on the next preview;
it no longer latches a failed initialization, so Retry can recover. A disposed viewer
therefore cannot be reused for `setMesh`, and a failed preview does not poison later
generation. Expanded mode remains presentation-only and does not dispose the viewer.

### Verified STEP download (M1.6.5)

The browser uses the signed artifact `download_url` only. `downloadArtifact` enforces a
same-origin `/api/v1/artifacts/<token>/download` route, `application/step`, a positive
declared and expected size up to 16 MiB, streams/bounds actual bytes, rejects
truncated/oversized data, and verifies SHA-256 with Web Crypto before handing exact
bytes to a Blob/anchor download. The app tracks a separate download run and aborts it
when the artifact/selection/generation epoch changes. Network/checksum errors retain
the generated artifact for retry; expired/unavailable artifacts disable download and
allow explicit Generate. No worker, cache generation or independent exporter is used
for downloading. Filenames are server-derived, deterministic, sanitized and include
family/form, dimensions, coverage/threaded length, representation and standard identity.

## Testing

Planned: every supported dimensional combination at resolver level; representative boundary
sizes and lengths at geometry level; invalid combinations; equivalent vs differing DIN/ISO
dimensions; coordinate origin; pitch and thread length; export/import and preview consistency.
Run tests in CI before release.

**Implemented (M1.1 / M1.1.1 / M1.4.2):**

```powershell
.\scripts\test.ps1               # infrastructure tests, no CadQuery
.\scripts\test.ps1 -IncludeCad   # full suite, real kernel
```

915 tests: 490 infrastructure and 425 CadQuery-marked. The original 464 baseline tests are retained; focused body, socket-head, countersunk, washer, nut, shared-metric and schema tests were added. Infrastructure tests cover the factory,
error contract, health/version, worker protocol, worker client, concurrency gate/saturation,
process-tree cleanup, dataset schema 1.2 (including the hexagonal generator dimensions) and
resolver behaviour. The `cad` tests build real geometry, validate the generator contract, export
STEP, re-import it and assert geometric equivalence within the documented tolerances.

CI (`.github/workflows/ci.yml`) runs both groups on `windows-latest` and `ubuntu-latest` with
Python 3.13.7, a frozen `uv.lock` and `uv lock --check`. The workflow has not yet executed on
GitHub; Linux behaviour is therefore **unverified locally** and will be proven by the first run.
