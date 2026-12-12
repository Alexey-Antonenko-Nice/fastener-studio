# Fastener Studio frontend (M1.7)

The frontend is a native ES-module application served directly by Flask. It
uses a pinned, locally vendored Three.js build for the CAD preview renderer; it
has no application framework and no bundler. The six-family workspace presents the `socket-cap` internal family as
**Hex socket screws**, containing cylindrical, button and flanged button forms.
Three.js is a visualization library only. It never constructs mechanical
geometry, recomputes crease-aware normals or changes the accepted indexed mesh.

## Local visual startup

```powershell
$env:FS_ENV="development"
$env:FS_DEVELOPMENT_ENABLED="true"
$env:FS_HOST="127.0.0.1"
$env:FS_CATALOGUE_DIR="D:\work\fasteners\tests\fixtures\datasets"
.\scripts\run.ps1
```

Default URL: **http://127.0.0.1:8771/**.
With `FS_URL_PREFIX=/fastener-studio`, the same server also serves
`http://127.0.0.1:8771/fastener-studio/`; root remains available. Asset and API
paths follow the mount used to load the page.

The development catalogue is request-independent server configuration. The
browser never sends `trusted_development` or a host/port override. Production
startup with an empty production catalogue is a valid empty state.

## Validation / test commands

```powershell
cd frontend
npm ci          # reproducible install from package-lock.json
npm run build   # syntax validation only; no bundle is generated
npm test        # 132 tests; actual-mesh fixture when FS_PREVIEW_FIXTURE is supplied (otherwise 131 pass + 1 skip)
```

## Live catalogue and options

M1.6.3.2 replaces the active mock engineering data with:

- `GET /api/v1/catalogue` for supported family variants, standards and enums;
- `POST /api/v1/catalogue/options` for compatible diameters, pitches, lengths,
  coverages, exact threaded lengths, representations and standard identities;
- `POST /api/v1/resolve` for authoritative standard identity, resolved
  dimensions, nominal/thread metadata, provenance and eligibility.

`api-client.js` is the only module that calls Fetch. It uses same-origin endpoints,
validates response shape, maps structured API/network failures to
`ApiClientError`, passes AbortSignals and never supplies development flags.

`live-state.js` owns the live state:

- static presentation metadata comes from `presentation.js`;
- catalogue availability maps the six static families to API variants;
- a progressive options sequence establishes diameter → nominal length →
  exact thread option → pitch, preserving compatible values and falling back
  deterministically;
- request epochs and AbortController prevent stale successful/error options and
  resolve responses from applying; resolve requests carry their own epoch/key and
  are invalidated immediately on any committed selection or identity change;
- options failure clears obsolete dependent lists and standards while retaining
  current constraints for Retry; loading/empty/catalogue-error/unavailable are
  explicit and no illustrative dimensions are substituted;
- upstream family/head/drive controls remain usable while dependent controls are
  disabled during an options request; focus is restored after the response;
- a unique automatic identity is not treated as an explicit preference across
  later changes; an explicit identity is preserved only while compatible.

`app.js` renders the accepted workspace and does not read mock dimensional
records. Once the option set is ready it resolves the committed selection:
unique identities are selected explicitly and resolved automatically; multiple
identities display geometry-first candidate cards and require an explicit choice.
The central summary is built in `resolved-summary.js` from the actual
`/api/v1/resolve` response. No dimension is reconstructed from labels, assets or
nominal formulas. Download STEP and generation stay disabled.

The direct API option lists are broad for each dependent control while the final
selected combination remains catalogue-backed. The final thread request sends
the selected `thread_coverage` and exact `threaded_length_mm`, so exact M8 22/24
selections restrict the compatible standard identities while the full numeric
thread list remains available. Request payloads contain only public selection
fields.

## Selection workflow

The six families use a family-first dependency chain. Changing head/nut/washer
form, set-screw point/drive, diameter, nominal length, thread length or pitch,
representation clears downstream resolution/artifact state and reloads compatible
options. Family switching intentionally resets to that family's defaults.
Graphical controls are native radio groups with keyboard focus restoration after
rerender. Dimensional controls are native discrete range inputs with adjacent
text fields. While options are in flight, upstream family/head/drive controls
remain usable and dependent controls are temporarily disabled; family switching
is never blocked.

Options stages:

- headed fastener: variant → diameter → nominal length → exact thread → pitch;
- set screw: point/drive → diameter → nominal length → pitch (full only);
- nut: form → diameter → pitch;
- washer: form → diameter.

Dimensional sliders use integer indices into ordered authoritative option lists.
No continuous millimetre interval is selectable. Diameter, length and pitch are
ordered numerically and deduplicated. Nominal-diameter fields display conventional
metric notation (`M3`, `M8`, `M10`, fractional `M2.5`) without redundant trailing
zeros while committed state keeps the backend decimal string. Thread-length
presentation is numeric ascending first, then Full last when advertised; this is
a frontend-only presentation order and the backend array remains full-first. Slider `input` updates only the adjacent draft field;
native `change`, Enter or a valid blur commits one request sequence. Text entry
accepts `8`, `8.0`, `8.00`, `M8`, `m8` and unambiguous decimal-comma forms such as
`1,25`, resolves them to the authoritative backend string, and rejects unsupported
values without rounding. Escape restores the committed value; invalid blur
restores it and leaves a concise message. A slider movement that is not committed
never updates the summary or API state.

`thread_length_options` from the API defines the one combined Thread length
control. A partial-only nominal length never shows Full. A numeric value equal to
nominal length is never reinterpreted as Full. No local dimensional table or
nominal-diameter formula is used.

## Resolution and disambiguation

After options are ready, `POST /api/v1/resolve` receives the canonical committed
selection, exact threaded length, representation and, when selected, an explicit
standard/dataset preference (`system`, `number`, part/edition/form, `dataset_id`).
A unique compatible identity resolves automatically. Multiple identities produce
the structured 409 `ambiguous_standard` state; candidate cards show the returned
mechanical discriminators (wrench/Allen size, head/nut/washer dimensions,
flange/crown/collar) and stable standard/edition/form/dataset/revision identity.
No first candidate is selected automatically. Editing dimensions clears an
incompatible identity and never locks the sliders to a chosen dataset.

The summary distinguishes exact nominal threaded length, full coverage,
not-established and not-applicable thread metadata. Missing expected dimensions
are marked `Not established`; unrelated properties are omitted. Synthetic
development datasets and production eligibility are shown. Resolve failures are
separate from 409 ambiguity and expose a controlled Retry using the current
selection and identity. No `/generate` or artifact request is made.

## Simplified unavailable values and drive visibility

Applicable properties awaiting resolution now display a neutral em dash, with
`Pending resolution` retained only in the row's internal state and accessible
description. Not-applicable values still display an em dash; applicable values
missing after a successful resolution still display `Not established`. The
summary title row carries one compact resolution message instead of repeating
status text in every property.

Drive selection controls are data-driven: the control is omitted when the live
catalogue exposes exactly one compatible drive, but the canonical drive remains
in committed selection state, in the Selection Summary and in every options and
resolve payload. Countersunk and set-screw drive selectors remain available when
multiple drives exist. If a future catalogue exposes multiple drives for a
family, the selector appears automatically.

## Catalogue exposure

The frontend consumes the server-side exposure-scoped catalogue. It has no
client-side scope override and does not send dataset eligibility metadata.
Test-only and production-only datasets are filtered by the API; development mode
continues to show the curated representative development datasets only.

## CAD preview rendering and camera controls (M1.6.4.2.2 / M1.6.4.2.3)

The backend exposes a signed, persistently cached indexed-mesh preview. After a
successful explicit generation the frontend retrieves that preview, validates
the binary layout and renders it with a local Three.js build. The original CAD
millimetres and Z axis are preserved; camera fitting is presentation-only.

A pre-generation schematic remains visible. A generated model is never shown
until the binary validates and the renderer is ready. Preview failure retains the
STEP artifact and offers Retry preview without regenerating CAD. Stale responses
are correlated to the current artifact/selection and cannot replace a newer
model. The camera supports middle-drag orbit, Ctrl+middle-drag pan, cursor-centered wheel
zoom, toolbar Rotate/Zoom/Pan left-drag modes, Fit (F) and Reset. Source millimetres,
Z-up orientation and the mechanical mesh are preserved; the orbit target is derived
from model bounds. The live orientation triad follows the actual camera. STEP
download is enabled for a valid artifact; edge rendering is deferred.

## Verified STEP downloading (M1.6.5)

Download STEP uses the signed artifact's `download_url` only. The browser performs a
bounded same-origin Fetch, verifies `application/step`, declared/actual bytes and
SHA-256 with Web Crypto, then initiates a Blob/anchor download with the server's
descriptive filename. The artifact is not regenerated and preview/WebGL state is
irrelevant. Download state is correlated to the current selection, generation and
artifact; rapid duplicate clicks are suppressed, stale retrieval is aborted, network
errors retain the artifact for retry, and expired/unavailable artifacts disable the
button while enabling explicit Generate. A 16 MiB bound caps memory use.

## CAD generation and artifact state

CAD generation is explicit: the Generate 3D model button is enabled only for a
current authoritative resolution. It posts the canonical generation payload,
shows a non-percentage spinner/status, validates the artifact against the
selection and standard, and displays generated/cache-hit/failure state. A
selection, standard or representation change clears the artifact and allows a new
generation after resolution. Duplicate clicks are suppressed; late responses are
rejected. Retry is explicit after structured errors. STEP download remains
disabled and the viewport remains a schematic placeholder.

## Automatic preferred-standard resolution

A complete valid selection automatically selects the preferred catalogue identity
and resolves. The preferred identity follows backend preference ordering (ISO
first, then deterministic secondary keys); the frontend does not invent a
ranking. The compact standard selector sits after geometry form/drive/point and
before dimensional sliders. Multiple identities show the preferred candidate
first, with explicit alternatives selectable; exactly one identity has no
interactive selector. Automatically selected identities remain non-permanent;
explicit alternatives are preserved while compatible and cleared on incompatible
geometry changes.

All options requests after identity selection carry the complete active standard;
diameters, lengths, exact thread lengths and pitches are scoped to that standard.
Compatible values survive standard changes, while incompatible values normalize
deterministically. Candidate discriminators come from the existing 409 ambiguity
response and are cached; no interface remains ambiguous and no CAD is generated.

## Unified summary layout

The summary is a declarative family schema, not separate resolved/unresolved
layouts. Permanent sections are **Selection and thread** (Selection for
washers), **Mechanical dimensions**, and **Standard and dataset**. Every family
reserves fixed positions for its mechanical properties; switching socket heads,
nut forms, countersunk drives, set-screw combinations or hex bolt forms does not
move common properties. Non-applicable properties show an em dash, applicable
unresolved ones show `Pending resolution`, and missing resolved dimensions show
`Not established`. Thread appearance remains present for nuts and set screws.
Standard provenance uses one complete designation plus part/form, dataset id and
revision, synthetic/production status and eligibility; no duplicate Standard
identity row appears. Fixed row heights and compact spacing keep summary and
viewport heights stable within a family and keep Download STEP visible.

## Illustration generation

Family assets are original shaded CAD-derived raster renders. All 21 parameter
selectors are uniform HLR line assets: five countersunk drives, two set-screw
drives, four point sections, three nut forms, two washer forms, two bolt head
forms and three hex-socket head forms. Regenerate with the separate manual tool:

```powershell
.\.venv\Scripts\python.exe tools\render_frontend_assets.py
```

Source models: SYNTH 9060 hex bolt, SYNTH 9070 cylindrical socket cap, SYNTH
9095 button, SYNTH 9096 flanged button, SYNTH 9077 countersunk, SYNTH 9080/9081
set screws, SYNTH 9076 hex nuts and SYNTH 9075 washers. `manifest.json` records
provenance. Illustrations are not normative drawings and are not used as
catalogue availability.

## Layout behavior

The desktop workspace remains viewport-constrained with independently scrolling
Parameters. The central summary and disabled Download STEP remain fixed beneath
the viewport. Loading/error/empty status blocks occupy the Parameters panel.
At narrow breakpoints the layout stacks normally.

## Layout

- `index.html` — permanent three-column workspace shell.
- `styles.css` — engineering visual system, responsive and status states.
- `app.js` — live catalogue rendering, controls, orchestration and summary.
- `dimension-input.js` — pure discrete value/index parsing and validation.
- `api-client.js` — same-origin catalogue/options/generation/preview Fetch client.
- `live-state.js` — live catalogue/options selection state, normalization, epochs.
- `preview-parser.js` / `preview-state.js` — indexed-mesh validation and preview correlation.
- `camera-controller.js` / `camera-fit.js` — pure Z-up orbit/pan/zoom/Fit/Reset camera math.
- `preview-viewer.js` — local Three renderer, camera input, orientation triad and disposal.
- `resolved-summary.js` — authoritative resolved-summary and candidate discriminator formatting.
- `presentation.js` — static family labels, ids, assets and control defaults.
- `state.js` / `mock-data.js` — legacy M1.6.1 test fixtures; no longer imported by
  the active configurator.
- `assets/fasteners/` — shaded family rasters and HLR parameter assets.
- `tests/` — Node API-client, live-state, camera math, parser, lifecycle, legacy state and shell tests.
