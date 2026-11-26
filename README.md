# Fastener Studio

A geometry-first parametric metric fastener configurator for mrbrico.pro, inspired by Fin Studio.

Select a component by its shape, drive and dimensions, discover matching DIN/ISO standards, preview the model and download an independent STEP file. No standard-number memorization or catalogue browsing required.

## Project status

**M1.1 — application foundation: implemented.** The application starts independently, serves one static status page, exposes health and version endpoints, and performs CAD work in an isolated worker subprocess with STEP export verification.

Deliberately **not** implemented yet: DIN/ISO dimensional datasets, standard resolution, real fastener geometry, thread geometry, the configurator UI, the 3D viewer, caching, user registration and public deployment.

## Requirements

| Requirement | Version / note |
|---|---|
| Windows | 10/11 — the supported local environment |
| Python | 3.13.7 (`py -3.13`); selected automatically through `.python-version` |
| uv | dependency and environment manager — <https://docs.astral.sh/uv/> |
| PowerShell | Windows PowerShell 5.1 or PowerShell 7+ |

## Quick start

```powershell
.\scripts\setup.ps1              # create .venv from uv.lock, verify the CAD stack
.\scripts\run.ps1                # http://127.0.0.1:8771
.\scripts\test.ps1               # infrastructure tests (no CadQuery)
.\scripts\test.ps1 -IncludeCad   # full suite, includes the CAD kernel
```

Manual equivalent:

```powershell
uv sync --frozen --group dev
.\.venv\Scripts\python.exe -m fastener_studio --port 8771
.\.venv\Scripts\python.exe -m pytest -m "not cad" --basetemp .pytest-tmp
```

`--port` overrides the default 8771; Fin Studio listens on 8765, so both can run side by side.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Static status page from `frontend/` |
| GET | `/api/health` | Application liveness only — never starts a CAD process |
| GET | `/api/health/cad` | Bounded worker probe (`200` with runtime versions, or `503` `degraded`) |
| GET | `/api/version` | Application, API and worker-protocol versions |
| POST | `/api/diagnostics/box` | Runs the diagnostic 40 × 20 × 10 mm block through the worker; **not** a fastener |

Failures use one envelope: `{"error": {"code": "...", "message": "...", "fields": [...], "details": {...}}}`
with stable codes such as `not_found`, `invalid_request`, `worker_timeout`, `worker_crashed`
and `internal_error`. Internal exception text is never returned to clients.

## Configuration

Environment variables use the `FS_` prefix; all have development defaults.

| Variable | Default | Meaning |
|---|---|---|
| `FS_HOST` | `127.0.0.1` | Bind address |
| `FS_PORT` | `8771` | Port |
| `FS_ENV` | `development` | `development` or `test`; other values are refused at startup |
| `FS_DEBUG` | `false` | Flask debug mode |
| `FS_WORKER_TIMEOUT` | `120` | Seconds before the CAD worker is killed |
| `FS_WORKER_PROBE_TIMEOUT` | `60` | Seconds for the `/api/health/cad` probe |
| `FS_MAX_REQUEST_BYTES` | `8192` | Maximum request body |
| `FS_JOB_ROOT` | system temp | Parent directory for per-request worker job directories |

## Repository layout

```text
src/fastener_studio/   application, API, domain errors, CAD client/worker,
                       geometry (diagnostic only) and STEP export
frontend/              one static page: index.html, styles.css, app.js
tests/                 infrastructure tests + CadQuery-marked geometry tests
scripts/               setup.ps1, run.ps1, test.ps1
docs/                  specification, architecture, standards policy, roadmap, ADRs
uv.lock                authoritative dependency lock — commit changes to it
```

## Documentation

- [Product specification](docs/PRODUCT_SPECIFICATION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Standards and data policy](docs/STANDARDS.md)
- [Roadmap](docs/ROADMAP.md)
- [ADR-0001: dependency reproducibility and geometry artefact versioning](docs/adr/0001-dependency-reproducibility-and-artifact-versioning.md)

## Licensing

Not yet selected. Public visibility does not grant redistribution rights to code or standards data.
