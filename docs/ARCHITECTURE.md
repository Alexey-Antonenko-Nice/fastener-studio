# Architecture (proposed)

## Boundaries
Web UI → configuration resolver → validated dimensional dataset → geometry generator → preview / STEP export.

The resolver is the sole authority for supported combinations. The geometry engine receives an explicit resolved specification, not arbitrary user input. Preview and STEP must share that specification and geometry revision.

## Implementation status (M1.1)

The foundation is implemented and tested; the resolver, dataset and geometry builders are not.
Verified decisions:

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

## Repository layout
```text
src/fastener_studio/    # importable package (independent of Fin Studio)
  app.py                # create_app(settings, worker_client)
  config.py             # FS_* environment settings
  api/                  # blueprints: health, version, diagnostics
  domain/errors.py      # structured error contract
  cad/                  # protocol.py, client.py, worker.py
  geometry/             # measure.py, diagnostic.py (diagnostic solid only)
  export/step.py        # STEP export, re-import, equivalence
frontend/               # static page served by the application
tests/                  # pytest: infrastructure (fast) + cad-marked (kernel)
scripts/                # setup.ps1, run.ps1, test.ps1
data/                   # planned: versioned, permitted dimensional records
docs/                   # specifications, decisions, ADRs
deploy/                 # planned: nginx + systemd unit (no deployment in M1.1)
```


## Data model
Standard identity (organization, number, edition, form); geometry family; drive/recess form; nominal diameter and pitch; allowed lengths; thread coverage rules; head/shank/point/recess dimensions; units; dimensional convention (nominal/min/max); provenance and verification status. Do not assume DIN and ISO geometries are interchangeable. Use separate records or explicitly proven equivalent geometry.

## Geometry
Modular head, recess, shank, thread, nut, washer and set-screw point builders where reusable. Keep standard-specific exceptions explicit. Avoid fragile Boolean operations and unnecessary detail. Validate topology, expected solid count, key dimensions and STEP round-trip. Multi-material nut geometry may require separately documented representation.

## Interface and operations

**Implemented in M1.1** (local development only):

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | Application liveness; never starts a CAD process |
| GET | `/api/health/cad` | Bounded worker probe; `503` + `degraded` when CAD is unavailable |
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


## Testing

Planned: every supported dimensional combination at resolver level; representative boundary
sizes and lengths at geometry level; invalid combinations; equivalent vs differing DIN/ISO
dimensions; coordinate origin; pitch and thread length; export/import and preview consistency.
Run tests in CI before release.

**Implemented in M1.1:**

```powershell
.\scripts\test.ps1               # infrastructure tests, no CadQuery (fast)
.\scripts\test.ps1 -IncludeCad   # full suite, real kernel (~20 s)
```

Test split: infrastructure tests (`test_app`, `test_errors`, `test_health`, `test_worker_protocol`,
`test_worker_client`) run without CadQuery by injecting a stub worker; tests marked `cad`
(`test_geometry`, `test_step`, `test_end_to_end`) build real geometry, export STEP, re-import it
and assert geometric equivalence within the documented tolerances.
