# M1.8.1 — first production catalogue slice

**Status:** implemented on `m1.8.1-production-hex-bolt`; uncommitted for review. Deployment is
separate. Detailed remains unavailable.

## Data source and dataset

- Standard: **ISO 4017:2014**, fully threaded hexagon head screw. The versioned
  source file records this edition; the publisher webpage displays 2022. The edition conflict is
  documented, not silently substituted.
- Dataset: `data/datasets/iso-4017-2014-m6-full-hex.json`, revision `2026-12-12.1`.
- Configuration: M6 × 1.0 mm coarse, external hex, full thread, lengths **16 mm** and **20 mm**.

Versioned source file: **Longze Engineering `fastener-standards.json` v1.1.0**, SHA-256
`86418081ec1e44b4ca4b951a6562944919c9d02e6983c35c5839f68296f8f182`; `LICENSE` SHA-256
`9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411`; CC BY 4.0.
Seven ISO 4017 M6 rows provide `width_across_flats_mm=10.0` and `head_height_mm=4.0`; each row's
`source` field points to `https://www.fasteners.eu/standards/iso/4017/`.

The versioned file **does not contain** s/k min-max, `dw`, `r`, `e`, `da`, `c`, or length ranges.
Those supplemental webpage values are not published as versioned-source limits. The dataset uses:

| Key | Value | Basis |
|---|---|---|
| s | 10.0 nominal | versioned JSON field |
| k | 4.0 nominal | versioned JSON field |
| dw | 8.88 CAD | modelling value from supplemental page; not versioned-file limit |
| r | 0.25 CAD | modelling value from supplemental page; not versioned-file limit |
| d / P | 6.0 / 1.0 | ISO 4017 M6 size/pitch |
| bearing height | 0.5 CAD | Fastener Studio modelling |
| head chamfer | 25° **cad** | Fastener Studio modelling |
| transition envelope | 8.88 CAD | Fastener Studio modelling |
| end chamfer | 0.8 mm / 40° **cad** | Fastener Studio modelling |

M6×16 and M6×20 length availability was corroborated from the Böllhoff stock catalogue.
The **publisher-cited** DOI `10.5281/zenodo.24716249` remains **independently unverified** in this
review and is open. No ISO standard text is redistributed.

### Chamfer-angle trace

Both modelling angles are now declared with `cad`, not `nominal`:

- `head_chamfer_angle_deg`: dataset `cad: "25.0"` → schema angle `value_mdeg=25000`,
  resolver `source="cad"` → `hex_head._angle_dimension` → validated range5–80° → head chamfer depth
  and metadata `head_chamfer_angle_deg=25.0`.
- `end_chamfer_angle_deg`: dataset `cad: "40.0"` → `value_mdeg=40000`, resolver `source="cad"` →
  `_angle_dimension` → range5–85° → end-chamfer construction and metadata
  `end_chamfer_angle_deg=40.0`.

The production smoke suite resolves and directly generates both M6×16 and M6×20 with these
metadata values; the four API/browser cases still generate and download. No standard limit is
claimed for either angle.

### Provenance fields and limits

Versioned source file `fastener-standards.json` v1.1.0 has seven ISO 4017 M6 rows. Its
`width_across_flats_mm=10.0` and `head_height_mm=4.0` fields support the nominal `s` and `k`.
The file has no min/max s/k, `dw`, `r`, `e`, `da`, `c`, or length range. Therefore those values
are not published as versioned-file limits: `dw/r` are CAD modelling values, other limits are
omitted, and lengths come from the Böllhoff catalogue. The DOI is cited by the publisher but was
not independently verified in this review.

Production rule: `Dataset.production_supported` requires non-`SYNTH`, `verification=verified`, and
`reuse=permitted`; production catalogue exposure additionally requires `catalogue_scope=production`.
The dataset satisfies these and resolves as production-supported.

## Canonical path and production startup

- Canonical catalogue directory: **`data/datasets/`** in config, app loader and documentation.
  Synthetic fixtures remain under `tests/fixtures/datasets/` and are not production-discovered.
- Added `src/fastener_studio/production.py` and `pyproject` entry
  `fastener-studio-production`.
- `FS_ENV=production` is now accepted. Production startup requires `FS_ARTIFACT_ID_SECRET`,
  disallows development enablement, and uses Waitress.
- `scripts/run-production.ps1` defaults to **127.0.0.1:8772**, supports `-HostAddress`, `-Port`,
  `-Threads`; uses `FS_PYTHON` when the worktree has no `.venv`.
- Existing `scripts/run.ps1` and `python -m fastener_studio` remain development-only and unchanged.

Verified command:

```powershell
$env:FS_PYTHON = 'D:\work\fv-repair\Scripts\python.exe'
$env:FS_ARTIFACT_ID_SECRET = '<persistent-secret>'
.\scripts\run-production.ps1 -Port 8787
```

Health returned `ok`; `/api/v1/catalogue` returned `mode=production`, one family, one standard,
lengths16/20.

## Browser journey

Production server on loopback; development disabled. Only **Hexagonal bolts** is enabled; other
family tiles are disabled. Two captures are retained with their distinct catalogue editions.

### Earlier capture — ISO 4017:2022

The earlier four-case run used dataset `iso-4017-2022-m6-full-hex` and is retained unchanged as
historical evidence. Its final image is `m181-browser-final.png`.

| Length | Appearance | Browser selection reflected | Preview | Download |
|---:|---|---|---|---|
| 16 | simplified | nominal16, overall20 | CAD-derived | 62,233 B, SHA `f8b970…` |
| 16 | visual | nominal16, overall20 | CAD-derived | 204,260 B, SHA `5a2242…` |
| 20 | simplified | nominal20, overall24 | CAD-derived | 62,233 B, SHA `e391bd…` |
| 20 | visual | nominal20, overall24 | CAD-derived | 244,850 B, SHA `b1d91b…` |

These four downloads matched the API artifact byte counts and SHA-256. The image displays
**ISO 4017:2022**.

### Current capture — ISO 4017:2014

Fresh-cache production server on `127.0.0.1:8788`; browser selected **ISO 4017:2014 → M6×20 →
Visual**. The page displayed:

- Standard: **ISO 4017:2014**
- Dataset: **`iso-4017-2014-m6-full-hex` · `2026-12-12.1`**
- Nominal length **20 mm**, overall length **24 mm**, thread appearance **Visual**
- Preview state **CAD-derived**, generation **cache MISS**, download ready

| Check | Value |
|---|---|
| Downloaded bytes | **244,850** |
| Downloaded SHA-256 | `36f77fd07e0d5e030dfada79274b1b13597b09ff1f93230d90bf8e0ec3046f7d` |
| API artifact bytes | 244,850 |
| API artifact SHA-256 | `36f77fd07e0d5e030dfada79274b1b13597b09ff1f93230d90bf8e0ec3046f7d` |
| Preview source SHA-256 | `36f77fd07e0d5e030dfada79274b1b13597b09ff1f93230d90bf8e0ec3046f7d` |
| Preview mesh bytes | 468,784 |
| API cache after browser generation | hit |
| Production mode / synthetic | production / false |

Download SHA, API artifact SHA and preview source SHA are identical. Evidence:
`m181-2014-browser-final.png`, `browser-2014-text.json`, `browser-2014-shot.json`,
`browser-2014-artifact.json`, and `m181-2014-browser-download.step`.

The browser runs were automated via Chrome DevTools Protocol; no manual click-through was performed.

## Automated verification

`tests/test_production_catalogue_slice.py`:

- **7 passed in 49.38 s** after the `cad` angle change.
- production-only catalogue/resolve;
- both lengths × both representations;
- resolved `head_chamfer_angle_deg` and `end_chamfer_angle_deg` sources are `cad`;
- direct generator metadata for both M6×16 and M6×20 is 25° and 40°;
- bbox length check (`zmin=-length`, `zmax=4.0`);
- preview source SHA and STEP byte/hash match;
- Detailed rejection.

Full backend from this worktree with `D:\work\fv-repair\Scripts\python.exe`:

- Initial run: **1 failed, 921 passed**. The failure was the obsolete
  `test_production_dataset_directory_is_empty` assertion; it was updated to assert the single
  M1.8.1 production dataset.
- Final run: **922 passed, 0 failed, 0 skipped in 529.78 s**.
- The suite includes the seven production tests and the updated fixture-directory test.

Frontend: **131 passed, 1 skipped, 0 failed**.

The current browser capture is under the 2014 identity; the earlier 2022 capture is retained only as
historical evidence. Direct tests verify both lengths and `cad` angles under 2014.

## Remaining release blockers

- Deployment/TLS/reverse proxy/DNS/monitoring and secret management are not implemented.
- Production catalogue has one family, one diameter and two lengths; other app families are
  deliberately disabled.
- CAD latency is significant; one worker and cache/storage sizing need operational validation.
- The data licence is CC BY 4.0 with attribution; legal review remains advisable.
- Full backend suite: 922 passed, 0 failed, 0 skipped. Focused production slice: 7 passed.
  Browser evidence predates the source-only angle/edition corrections.
