# Fastener Studio API v1

The HTTP API exposes the existing catalogue, resolver, generation service and
persistent STEP cache. It never imports CadQuery/OCP; generation runs only in the
isolated CAD worker.

## Version and modes

- API prefix: `/api/v1`
- Production is the default mode.
- The production catalogue is dataset-driven and may be empty. Only datasets
  with `catalogue_scope=production` that are independently production-eligible
  and supported by an accepted generator are exposed.
- Development mode requires server-side `FS_DEVELOPMENT_ENABLED=true`, an
  environment of `development` or `test`, and a loopback `FS_HOST`
  (`127.0.0.1`, `localhost` or `::1`). It is never selectable by a request
  parameter. A non-loopback host with development enabled is a startup error. Development responses carry `mode: "development"` and
  `synthetic: true`; artifacts use the `development` cache namespace.
- No Host or forwarded-IP header is used as an authorization mechanism.

## Catalogue exposure

Datasets carry `provenance.publication.catalogue_scope`:

- `test_only`: internal domain/research and automated-test use only; absent from
  the application API.
- `development`: visible only in the trusted server-side development mode.
- `production`: visible in development and production only when independently
  production-eligible.

The active scope filter is applied to `GET /catalogue`, `POST /catalogue/options`,
`POST /resolve`, `POST /generate`, artifact metadata, preview and artifact download
reconstruction. Explicit `standard` or `dataset_id` preferences cannot bypass it.
A signed token whose selection is no longer exposed returns `artifact_not_found`
404 and is never reassigned; the cache is not consulted for that token.

Production eligibility remains `verified` + `permitted` + non-SYNTH. Scope never
grants eligibility. Missing scope defaults to `test_only`; invalid scope values are
rejected at dataset load.

## Endpoints

### `GET /api/v1/catalogue`

Returns dataset-driven families, standards and enumerations. Families include
classification, available standards, diameters, pitches, lengths, coverages and
representations. It does not return normative dimensional tables, full dataset
records or geometry.

### `POST /api/v1/catalogue/options`

Accepts a partial selection and returns dependent option sets:

```json
{"category":"headed_fastener","head":"countersunk"}
```

The response includes available drives, diameters, pitches, lengths, coverages,
standards, dataset revisions and `standard_ambiguous`. Only candidates with at
least one compatible size and, when supplied, compatible length/coverage/thread
constraints contribute to `standards`/`standard_ambiguous`; incompatible filters
produce controlled empty lists. It does not return a
Cartesian product.

When a nominal length is supplied, the options also include:

```json
{
  "thread_coverages": ["full", "partial"],
  "thread_length_options": [
    {"thread_coverage": "full"},
    {"thread_coverage": "partial", "threaded_length_mm": "16.0"}
  ],
  "thread_length_options_require_length": false
}
```

When diameter, length, coverage or exact thread criteria are supplied, the
advertised `diameters_mm` and `pitches_mm` include only sizes that retain at least
one option satisfying those criteria. This lets clients discover lengths before
pitch and discover pitches after the thread selection without receiving a pitch
that has no viable configuration (for example M8 x 40 exact 22 advertises only
1.25 mm pitch).

`thread_length_options` is derived only from matching eligible dataset entries.
Full appears only when a full-coverage option exists; a numeric partial entry
appears only when the dataset declares that exact nominal threaded length.
Values are deduplicated and ordered full-first, then numerically. A partial-only
length never advertises Full. When no nominal length is supplied the array is
empty and `thread_length_options_require_length` is true; the frontend requests
the thread options after selecting length. An exact `threaded_length_mm` filter
returns only the matching partial entry.

### Standard selection behavior

Options expose every compatible standard identity and set `standard_ambiguous`
when more than one exists. For a complete selection, the public API resolves only
when exactly one compatible candidate identity remains:

- zero candidates: existing structured failure;
- one candidate: normal resolution;
- multiple distinct candidate identities: HTTP 409 `ambiguous_standard`;
- explicit `standard`/`dataset_id` resolving to one candidate: normal;
- explicit preference still matching multiple editions/forms/datasets: structured
  ambiguity.

Candidates are ordered deterministically by `preference_sort_key` (ISO first,
then system, number, part, edition, form, dataset id). Ordering is only for the
response; it never authorizes selecting the first candidate. The internal domain
resolver retains its established default for non-API callers/tools, but the HTTP
boundary always requires a unique identity.

For the synthetic M16 flange-bolt series (`SYNTH 9090`/`9091`/`9092` with
24/21/22 mm WAF), an unqualified complete request returns 409 with all three
candidates and their WAF discriminators. Explicit standard identity selects
9090=24, 9091=21 or 9092=22. Clients must handle `standard_ambiguous` and require
explicit user selection; no silent default is available from the public API.

### `POST /api/v1/resolve`

Accepts a complete public selection and returns safe resolution metadata:
selection, classification, standard/edition plus dataset identity/revision,
nominal dimensions, resolved `dimensions` (decimal `value_mm`/`value_deg`,
canonical internal units), thread/length metadata, representations and
coordinate conventions. It never invokes CAD.

For headed fasteners the resolved response includes:

```json
{
  "nominal": {
    "diameter_mm": "8.0",
    "pitch_mm": "1.25",
    "length_mm": "30.0",
    "length_reference": "from_bearing_face",
    "overall_length_mm": "35.3",
    "overall_length_source": "derived_bearing_face_plus_head_height"
  },
  "thread": {
    "coverage": "partial",
    "nominal_threaded_length_mm": "16.0",
    "threaded_length_status": "exact_nominal"
  },
  "thread_coverage": "partial",
  "requested_representation": "simplified"
}
```

Status values are `exact_nominal` (partial with explicit nominal threaded
length), `full_length` (full-coverage length where the domain establishes it),
`not_established` (coverage exists but no numerical nominal threaded length is
declared) and `not_applicable` (no external thread length, including nuts and
washers). Null is not used to mean several different things. No unthreaded or
fully-formed-thread length is fabricated.

Development catalogue support includes the accepted synthetic `flanged_hex`
headed variant, `flanged` nut variant, and the `button` / `flanged_button`
internal-hex socket head forms (`synth-button-9095`, `synth-flanged-button-9096`). They resolve through the existing
selection/standard contracts and generate through the existing worker/cache
path. They are not production catalogue offerings. Generation responses expose
the selected classification; nut/washer classification includes the resolved
`nut_geometry`/`washer_geometry` alias while preserving existing selection
identifiers.

For `flanged_button`, `head_diameter` is the crown diameter above the collar,
`head_height` includes the integral collar, `flange_diameter` is the collar
outside diameter and `flange_thickness` is its axial thickness. For `button`,
the same crown fields apply without flange fields.

### `POST /api/v1/generate`

Pipeline: validate -> resolve -> enforce eligibility -> options -> cache
`get_or_generate` -> signed artifact reference -> metadata response. A cache hit
does not start a worker.

### `GET /api/v1/artifacts/{id}`

Returns safe metadata for the signed artifact reference. It re-resolves the
selection against the active exposure scope and production eligibility, and
returns 404 without reassigning or regenerating if the selection is no longer
available.

### `GET /api/v1/artifacts/{id}/preview`

Returns the browser preview mesh derived from the **same verified STEP artifact**
as the signed token. The endpoint requires the normal signed artifact lifecycle,
current catalogue exposure and production eligibility. It re-resolves the
selection and verifies the source STEP artifact before preview delivery.

A persistent sidecar cache is keyed by source STEP SHA-256 plus preview
format/settings/exporter/kernel compatibility. A warm hit is validated for
manifest/identity/source/bytes/SHA/binary layout and served without a CAD worker.
A miss stages a verified source copy into the isolated worker, validates the
mesh, atomically publishes `preview.bin` + `manifest.json`, and returns it.

Response:

- `Content-Type: application/vnd.fastener.preview-mesh`
- exact `Content-Length`
- `Cache-Control: no-store`
- `X-Preview-Cache: HIT|MISS`
- `X-Preview-Identity`, `X-Preview-Format`, `X-Preview-Format-Version`
- `X-Preview-Source-Sha256`, `X-Preview-Vertices`, `X-Preview-Triangles`
- tessellation setting headers

The binary format is the versioned indexed mesh documented in
`docs/PREVIEW_FOUNDATION.md`. The STEP file is never rewritten. Preview failures
are structured (`preview_unavailable`, `preview_cache_busy`,
`preview_cache_capacity_exhausted`, `preview_cache_corrupt`, worker/cache codes)
and never invalidate the STEP artifact. Invalid/expired/test-only tokens return
`artifact_not_found` 404 before preview generation. No filesystem path or cache
override is exposed.

### `GET /api/v1/artifacts/{id}/download`

The response is `application/step` with `Content-Length` and an attachment
`Content-Disposition`. The filename is deterministic for the signed selection and
contains family/form, nominal dimensions, full/partial coverage (including exact
threaded length), representation and the resolved standard identity, e.g.
`HexBolt_D6.0_L20.0_P1.0_Full_Simplified_SYNTH9060-2026.step`. Only
`[A-Za-z0-9._-]` is used; the server rejects unsafe names. Clients must verify the
declared/actual byte count and the metadata SHA-256 against the generated artifact.
The browser enforces a 16 MiB maximum and does not treat download as a geometry
operation.



Streams the verified STEP file with `application/step`, attachment filename and
length. The same active-scope re-resolution is required; an old token for a
now test-only dataset is rejected before any cache lease. The cache lease remains held through streaming and is released on
completion, early close or transfer failure. Range and conditional requests are
not implemented.

## Selection payload

```json
{
  "category": "headed_fastener",
  "head": "hex",
  "drive": "external_hex",
  "diameter_mm": "6",
  "pitch_mm": "1",
  "length_mm": "20",
  "thread_coverage": "partial",
  "threaded_length_mm": "13",
  "representation": "simplified",
  "standard": {"system": "ISO", "number": "4017", "edition": "2022"}
}
```

Length fields are decimal millimetre values with at most three fractional
digits, converted exactly to canonical integer micrometres. Fractional
diameters such as `1.2`, `1.4` and `2.5` are preserved. Unknown fields are
rejected.

Public callers cannot supply resolved dimensions, worker wire definitions,
provenance/eligibility overrides, generation policy, `trusted_development`,
cache namespaces or output paths.

## Artifact identifiers

Identifiers are HMAC-signed server tokens containing the canonical selection,
requested representation, namespace, exact cache identity, artifact size and
artifact SHA-256, purpose/version, and expiration. They are opaque, do not expose cache
keys or filesystem paths, and default to a one-hour lifetime
(`FS_ARTIFACT_ID_TTL`). A raw cache key is not sufficient authorization.
Lookup recalculates the expected canonical cache identity and rejects a token
when dataset revision, resolved dimensions, generator/exporter/kernel
compatibility or representation has changed. Identifiers are
process/configuration scoped; a server restart may invalidate them. The geometry cache identity is intentionally request-insensitive to an explicitly supplied exact threaded length when the resolved thread is otherwise identical: an exact and a unique unqualified partial selection share one STEP cache entry, while their signed tokens preserve their different request criteria. Different resolved threaded lengths remain distinct. Expired, corrupted, evicted or ineligible artifacts return 404 and are not
regenerated automatically. Tokens created before `threaded_length_um` existed
remain decodable because the field is omitted for full and unqualified partial
selections. Exact-length tokens include the field. An old token for an omitted
partial selection that is now ambiguous is rejected rather than reconstructed
against an arbitrary candidate.

## Exact threaded-length selection

`threaded_length_mm` is an optional decimal millimetre string (the existing
numeric convention also accepts JSON numbers) converted exactly to canonical
micrometres. It is valid only for headed fasteners with
`thread_coverage: "partial"`.

Rules:

- Full coverage: omit `threaded_length_mm`.
- Partial with exact: `thread_coverage: "partial"` plus
  `threaded_length_mm`, which must equal a declared
  `partial_thread_length_um` for the selected nominal length.
- Partial without exact: retained for compatibility. If only one candidate
  nominal threaded length exists it resolves; if distinct candidates exist the
  API returns `409 ambiguous_standard` with `fields:
  ["threaded_length_mm"]` and candidates carrying dataset identity,
  revision, relevant dimensions and `threaded_length_mm`.
- Full + exact, exact >= nominal length, exact on set screws/nuts/washers and
  unknown exact lengths are rejected. Set screws remain full-only; nuts and
  washers have no external threaded-length selection.
- Countersunk nominal length includes the head; `threaded_length_mm` remains the
  catalogue nominal threaded length, never the overall length or visual groove
  length.

The synthetic M16 flange-bolt comparison datasets remain distinct standards
(`SYNTH 9090`/`9091`/`9092`) with 24/21/22 mm width across flats. Options list
all three identities and revisions; explicit standard selection resolves the
intended candidate. These are not normative DIN/ISO series claims.

The exact value travels unchanged through `/resolve`, `/generate`, the signed
selection payload, worker reconstruction and cache identity. A partial request
is never turned into an arbitrary client-supplied geometry length.

## Errors

Structured envelope:

```json
{"error":{"code":"invalid_request","message":"...","fields":["..."]}}
```

Representative codes: `invalid_request`, `invalid_selection`,
`unsupported_configuration`, `unsupported_representation`,
`no_matching_dataset`, `ambiguous_standard` (including exact-thread ambiguity), `dataset_not_production_eligible`,
`artifact_not_found`, `artifact_expired`, `preview_unavailable`, `preview_cache_busy`,
`preview_cache_capacity_exhausted`, `preview_cache_corrupt`, `worker_saturated`,
`worker_timeout`, `artifact_cache_capacity_exhausted`. Responses retain stable
status classes and `Retry-After` where the existing worker gate supplies it.
Internal paths and stack traces are not exposed.

## Limits and deployment

- HTTP request body: configured `FS_MAX_REQUEST_BYTES` (default 8 KiB for this
  selection-only API; Flask `MAX_CONTENT_LENGTH`). JSON nesting is limited to 16
  levels; malformed/oversized input is rejected before resolution or cache.
- Worker request/response/stderr, artifact and timeout limits from M1.5.2:
  64 KiB, 1 MiB, 64 KiB, 16 MiB, 120 s.
- Preview bounds: 500,000 vertices, 750,000 triangles, 32 MiB serialized mesh;
  the existing worker timeout/concurrency limits apply. Persistent preview
  defaults: 256 MiB / 1,000 completed entries / 30 days / 1-hour staging cleanup,
  configurable with `FS_PREVIEW_CACHE_*` settings.
- Default one CAD worker per application process; visual complexity 400.
- Cache wait 130 s; completed-entry quota 512 MiB / 1,000 entries.
- No end-to-end HTTP deadline is enforced by the application. A request can wait
  for cache coordination and a worker under their configured bounds; HTTP server
  and reverse-proxy timeouts must be set above the intended workflow. Worker
  timeout currently maps to 503 under the established worker contract.
- Supported cache deployment: one application process per managed cache root.
  Multiple threads are supported in-process. Cross-process single-flight,
  cross-process active leases and cross-process eviction coordination are
  deferred.
- Rate limiting, deployment-wide concurrency, hard memory limits and filesystem
  quotas are deployment safeguards and are not implemented here. Immediate worker
  saturation rejection is preserved.

Local development startup (safe default):

```powershell
$env:FS_ENV="development"
$env:FS_DEVELOPMENT_ENABLED="true"
$env:FS_HOST="127.0.0.1"
```

Development mode is not authentication. If the deployment permits network access,
place it behind a trusted local/test access control layer; a client-supplied Host
or forwarded-IP header is not accepted as authorization.
