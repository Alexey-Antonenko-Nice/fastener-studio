# Fastener Studio

A geometry-first parametric metric fastener configurator for mrbrico.pro, inspired by Fin Studio.

Select a component by its shape, drive and dimensions, discover matching DIN/ISO standards, preview the model and download an independent STEP file. No standard-number memorization or catalogue browsing required.

## Project status

**M1.1 — application foundation: implemented.** The application starts independently, serves one static status page, exposes health and version endpoints, and performs CAD work in an isolated worker subprocess with STEP export verification.

**M1.1.1 — CI and CAD worker hardening: implemented.** CAD worker execution is bounded by a per-process concurrency gate with a structured saturation response, worker timeouts terminate the whole process tree on Windows and Linux, and `.github/workflows/ci.yml` runs the suite on both operating systems.

Deliberately **not** implemented yet: DIN/ISO dimensional datasets, standard resolution, real fastener geometry, thread geometry, the configurator UI, the 3D viewer, caching, user registration and public deployment.

## Requirements

| Requirement | Version / note |
|---|---|
| Windows / Linux | Windows 10/11 is the verified local environment; Linux is covered by CI (see below) |
| Python | 3.13.7 (`py -3.13`); selected automatically through `.python-version` |
| uv | dependency and environment manager — <https://docs.astral.sh/uv/> |
| PowerShell | Windows PowerShell 5.1 or PowerShell 7+ (local scripts only) |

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

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push to `main`, every pull request
targeting `main`, and on manual `workflow_dispatch`.

| Item | Value |
|---|---|
| Platforms | `ubuntu-latest` and `windows-latest` |
| Python | 3.13.7 (installed by uv from `.python-version`) |
| uv | pinned to 0.12.4 by `astral-sh/setup-uv@v10.4.0` |
| Lock check | `uv lock --check` fails if `uv.lock` is stale |
| Install | `uv sync --frozen --group dev` — no second lockfile, no re-resolution |
| Tests | infrastructure (`-m "not cad"`) **and** the full CadQuery suite on both platforms |
| Bounds | job `timeout-minutes: 30`, `fail-fast: false` so both platforms report |
| Permissions | `contents: read` only; no secrets, no deployment |

The workflow has **not been executed on GitHub** as part of M1.1.1 — it was validated locally for
syntax and against the locked dependency set, and the same commands pass on Windows. Its first real
run is the acceptance check for the Linux half of the matrix.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Static status page from `frontend/` |
| GET | `/api/health` | Application liveness only — never starts a CAD process |
| GET | `/api/health/cad` | Bounded worker probe (`200` with runtime versions, `503` `degraded` when CAD fails, `503` error envelope when saturated) |
| GET | `/api/version` | Application, API and worker-protocol versions |
| POST | `/api/diagnostics/box` | Runs the diagnostic 40 × 20 × 10 mm block through the worker; **not** a fastener |

Failures use one envelope: `{"error": {"code": "...", "message": "...", "fields": [...], "details": {...}}}`
with stable codes such as `not_found`, `invalid_request`, `worker_timeout`, `worker_crashed`,
`worker_saturated` and `internal_error`. Internal exception text is never returned to clients.
`worker_saturated` responses also carry `Retry-After: 1`.

## CAD worker concurrency

All real CAD work — the diagnostic operation and the deep `/api/health/cad` probe — shares one
process-wide gate. Cheap endpoints (`/api/health`, `/api/version`, the static page) never touch it.

- Default limit **1** concurrent CAD worker, configurable with `FS_MAX_CONCURRENT_WORKERS` (1–8).
- When every slot is taken, the request is **refused immediately** with `503` and code
  `worker_saturated`; it is never queued and no additional worker is started.
- The slot is released after success, worker failure, timeout, spawn failure and job-directory
  cleanup, so a failed request cannot wedge the service.
- **The limit is per application process.** Two server processes, two containers or two machines
  each get their own limit; it is not a cluster-wide guarantee. Run one process per host (or size
  the limit accordingly) until a distributed queue exists.

## Worker timeout and cleanup guarantees

- A worker that exceeds `FS_WORKER_TIMEOUT` is killed together with its **descendant processes**:
  `taskkill /F /T` on Windows, `SIGKILL` to the worker's process group on Linux.
- Termination is bounded (kill, wait, drain pipes) and targets only that worker's tree; unrelated
  processes are never signalled.
- The per-request job directory is removed after termination, and the concurrency slot is released
  only after cleanup finishes.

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
| `FS_MAX_CONCURRENT_WORKERS` | `1` | Concurrent CAD workers **per application process** (1–8; anything else is refused at startup) |
| `FS_JOB_ROOT` | system temp | Parent directory for per-request worker job directories |

## Repository layout

```text
src/fastener_studio/   application, API, domain errors, CAD client/worker/gate,
                       geometry (diagnostic only) and STEP export
frontend/              one static page: index.html, styles.css, app.js
tests/                 infrastructure tests + CadQuery-marked geometry tests;
                       tests/support/ holds worker and process-tree stand-ins
scripts/               setup.ps1, run.ps1, test.ps1
.github/workflows/     ci.yml — Windows and Linux matrix
docs/                  specification, architecture, standards policy, roadmap, ADRs
.gitattributes         LF line endings on every platform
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
