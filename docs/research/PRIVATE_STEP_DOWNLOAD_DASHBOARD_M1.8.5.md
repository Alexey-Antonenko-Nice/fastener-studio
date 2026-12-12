# M1.8.5 — private STEP download dashboard

**Status:** implemented on `m1.8.5-private-download-dashboard`; uncommitted for review. The live VPS was not touched.

## Metric and recording rule

The dashboard metric is **“STEP downloads served.”** It counts successful full-file `GET` responses from the artifact download handler. It is not a count of unique visitors, completed saves or unique models.

Recorded:
- every successful full-file `GET`, including cache-served downloads;
- repeated downloads as separate rows.

Not recorded:
- generation, metadata, preview GETs, `HEAD`, redirects, failed requests, partial/`Range` responses, or invalid-token requests.

The event is written before the response body is streamed. A visitor can cancel the transfer or decline the save after the server response has been counted.

If history recording fails, the STEP response still succeeds and the application logs the diagnostic.

## Event fields

`occurred_at_utc`, `dataset_id`, `dataset_revision`, `standard_designation`, `diameter_mm`, `pitch_mm`, `nominal_length_mm`, `thread_appearance`, `filename`, `bytes`, `sha256`.

These values come from the validated artifact context and resolved definition. No signed URL, artifact token, IP address or browser identifier is stored in the event table.

## Persistence

- SQLite file: `step-downloads.sqlite3`.
- Configurable directory: `FS_DOWNLOAD_EVENTS_DIR`.
- The directory must be absolute and outside both the repository and artifact cache; startup validation enforces this.
- WAL mode, `busy_timeout=5000`, short-lived connections and a schema index on `occurred_at_utc`.
- History survives service restarts, deployments and artifact-cache eviction.

## Relationship to Fin Studio `/admin`

Fin Studio is maintained separately at `D:\work\Fin\3D_fin\fin_python` (not a Git checkout in this workspace). Its `/admin` page is protected by HTTP Basic with username `alexey` and a PBKDF2 password hash stored in Fin’s `state/settings.json`; the handler also rate-limits admin attempts by client address. There is no shared session or shared credential store with Fastener Studio, so reusing that authentication would couple two independently deployed applications. The applications therefore remain separate.

- Fin Studio keeps `/admin` and its existing protection.
- Fastener Studio owns only `/fastener-studio/admin/`; its WSGI root does not register `/admin` and returns `404` there.
- The Fin admin page now links to `/fastener-studio/admin/`.
- That link is only a navigation aid: opening the Fastener page, its data endpoints, or its CSV directly still requires the **separate Fastener admin credential**.

## Private admin page

Fastener dashboard route, on both the public prefix mount and the staging-root mount:

- `/fastener-studio/admin/`

Protected subroutes beneath it:

- `/fastener-studio/admin/api/summary` and `/fastener-studio/admin/api/events`;
- `/fastener-studio/admin/export.csv` with the same UTC date filter.

Protection is HTTP Basic with a **separate admin credential**: `FS_ADMIN_USERNAME` and `FS_ADMIN_PASSWORD`. Supplied and configured credential strings are UTF-8 encoded before constant-time comparison, so non-ASCII passwords are supported. The dashboard returns `404` until the event directory and both credential values are configured. Use HTTPS.

The page reuses the existing Fin Studio administration layout: **Files issued — all time**, separate **Simplified — all time** and **Visual — all time** cards, the selected-range configuration breakdown, and paginated history. Each row shows local issue time, **Anonymous** visitor, and a glanceable label such as `ISO 4017:2014 · M6×20 · P1 · Visual`; the **Parameters & checksum** disclosure holds dataset revision, filename, byte count and SHA-256. There is no email/contact counter. An empty database shows zero and a useful empty state.

CSV export follows the selected project (`fastener-studio`) and UTC date range, and includes a `project` column. Fastener and Fin totals remain separate applications; only Fastener events are queried here. A cached STEP response adds one Fastener event; generation and preview rotation add none.

## Verification evidence

- Private dashboard screenshot using **seeded test events** (not live visitor data): `m185-dashboard.png`. It shows total **3**, two M6×20 Visual downloads and one M6×16 Simplified download.
- Fin Studio `/admin` returned `401` anonymously and `200` with its own credential; the page contains the Fastener link. Fastener `/fastener-studio/admin/` returned `401` directly without its credential, on both prefixed and root-mounted app configurations; Fastener `/admin/` returned `404`.
- Real-application gate test: generate and preview **0**, first download **1**, cached repeat download **2**, metadata/HEAD/invalid token/Range **still 2**, restart and reopen **2**. CSV contained the same two events; downloaded STEP SHA matched the API artifact and preview source. Anonymous admin requests were denied.
- Dashboard tests: **9 passed**, including incorrect non-ASCII username, incorrect non-ASCII password and correct non-ASCII password coverage for page, data and CSV.
- Fin Studio source check: `/admin` and `/admin/data` return `401` anonymously and `200` with the Fin credential; the admin page contains the Fastener link.
- Full backend from this worktree with `D:\work\fv-repair\Scripts\python.exe`: **944 passed, 0 failed, 0 skipped**.
- Frontend: **132 passed, 1 skipped, 0 failed**.
- No tests or changes were applied to the live VPS.
- No signed URLs or tokens are recorded in the report, screenshot or evidence.

## VPS setup notes

### Reverse proxy

Keep the existing Fin `/admin` route pointed at Fin Studio. Route the public Fastener prefix (`/fastener-studio/`) to the Fastener Studio process. The Fastener dashboard is always `/fastener-studio/admin/`, including on the staging hostname.

### Database location

Use a directory outside the checkout and artifact cache, for example:

```text
/var/lib/fastener-studio/downloads
```

Create it writable only by the service account, then set:

```text
FS_DOWNLOAD_EVENTS_DIR=/var/lib/fastener-studio/downloads
```

The service creates `step-downloads.sqlite3` there on first start.

### Admin credential

Set a separate username and long random password in the service environment:

```text
FS_ADMIN_USERNAME=...
FS_ADMIN_PASSWORD=...
```

Do not reuse `FS_ARTIFACT_ID_SECRET` or commit credentials. The admin pages are disabled (`404`) until the database directory and both credential values exist. Serve them over HTTPS.

### Backup

Use SQLite's online backup rather than copying a live WAL database:

```bash
sqlite3 /var/lib/fastener-studio/downloads/step-downloads.sqlite3 \
  ".backup '/var/backups/fastener-studio/step-downloads-$(date -u +%Y%m%dT%H%M%SZ).sqlite3'"
```

For a cold copy, stop the service and copy the database plus any `-wal`/`-shm` files.

### Date recording begins

Recording begins with the first successful full-file STEP `GET` after the event directory is configured. There is no backfill of earlier downloads. Timestamps are UTC; the dashboard filters by UTC calendar date.

### Disable

Unset `FS_ADMIN_USERNAME`/`FS_ADMIN_PASSWORD` to disable the dashboard, or unset `FS_DOWNLOAD_EVENTS_DIR` to disable both history and the dashboard. Download serving remains unchanged.

## Changed paths

Fastener Studio worktree (`m1.8.5-private-download-dashboard`, based on `origin/main` `670b7da`):

- `src/fastener_studio/api/v1.py`
- `src/fastener_studio/app.py`
- `src/fastener_studio/config.py`
- `src/fastener_studio/admin/`
- `tests/test_download_admin.py`
- `tests/test_app.py`
- `README.md`
- `docs/ROADMAP.md`
- `docs/research/PRIVATE_STEP_DOWNLOAD_DASHBOARD_M1.8.5.md`

Separate Fin Studio source (not a Git checkout):

- `D:\work\Fin\3D_fin\fin_python\web\admin.html` — link only; Fin authentication and `/admin` handlers unchanged.

No live VPS files were modified.
