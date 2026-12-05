# Fastener Studio API v1

The HTTP API exposes the existing catalogue, resolver, generation service and
persistent STEP cache. It never imports CadQuery/OCP; generation runs only in the
isolated CAD worker.

## Version and modes

- API prefix: `/api/v1`
- Production is the default mode.
- The production catalogue is dataset-driven and may be empty. Only
  production-eligible datasets supported by an accepted generator are exposed.
- Development mode requires server-side `FS_DEVELOPMENT_ENABLED=true`, an
  environment of `development` or `test`, and a loopback `FS_HOST`
  (`127.0.0.1`, `localhost` or `::1`). It is never selectable by a request
  parameter. A non-loopback host with development enabled is a startup error. Development responses carry `mode: "development"` and
  `synthetic: true`; artifacts use the `development` cache namespace.
- No Host or forwarded-IP header is used as an authorization mechanism.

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
standards and `standard_ambiguous`. It does not return a Cartesian product.

### `POST /api/v1/resolve`

Accepts a complete public selection and returns safe resolution metadata:
selection, classification, standard/edition, nominal dimensions, resolved
`dimensions` (decimal `value_mm`/`value_deg`, canonical internal units),
coverage, representations and coordinate conventions. It never invokes CAD.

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
selection and rechecks current eligibility; it does not regenerate.

### `GET /api/v1/artifacts/{id}/download`

Streams the verified STEP file with `application/step`, attachment filename and
length. The cache lease remains held through streaming and is released on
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
  "thread_coverage": "full",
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
process/configuration scoped; a server restart may invalidate them. Expired, corrupted, evicted or ineligible artifacts return 404 and are not
regenerated automatically.

## Thread-length integration gap

API v1 currently accepts `thread_coverage` (`full` or `partial`) but has no
`threaded_length_mm` request field. Resolution returns nominal diameter, pitch,
coverage and nominal length, but does not expose a resolved specific threaded
length. The M1.6.1 combined **Thread length** control therefore remains mock-only:
a specific UI value conceptually maps to `thread_coverage: "partial"` plus a
future `threaded_length_mm`, while full maps to `thread_coverage: "full"`.
M1.6.3 must extend the selection/resolution contract before this control drives
real generation. No such backend support is claimed now.

## Errors

Structured envelope:

```json
{"error":{"code":"invalid_request","message":"...","fields":["..."]}}
```

Representative codes: `invalid_request`, `invalid_selection`,
`unsupported_configuration`, `unsupported_representation`,
`no_matching_dataset`, `ambiguous_standard`, `dataset_not_production_eligible`,
`artifact_not_found`, `artifact_expired`, `worker_saturated`,
`worker_timeout`, `artifact_cache_capacity_exhausted`. Responses retain stable
status classes and `Retry-After` where the existing worker gate supplies it.
Internal paths and stack traces are not exposed.

## Limits and deployment

- HTTP request body: configured `FS_MAX_REQUEST_BYTES` (default 8 KiB for this
  selection-only API; Flask `MAX_CONTENT_LENGTH`). JSON nesting is limited to 16
  levels; malformed/oversized input is rejected before resolution or cache.
- Worker request/response/stderr, artifact and timeout limits from M1.5.2:
  64 KiB, 1 MiB, 64 KiB, 16 MiB, 120 s.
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
