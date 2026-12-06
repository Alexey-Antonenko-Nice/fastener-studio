# Fastener Studio frontend (M1.6.3.2.2)

The frontend is a dependency-free set of native ES modules served directly by
Flask. The six-family workspace presents the `socket-cap` internal family as
**Hex socket screws**, containing cylindrical, button and flanged button forms.
There is no bundler, framework or JavaScript geometry engine.

## Local visual startup

```powershell
$env:FS_ENV="development"
$env:FS_DEVELOPMENT_ENABLED="true"
$env:FS_HOST="127.0.0.1"
$env:FS_CATALOGUE_DIR="D:\work\fasteners\tests\fixtures\datasets"
.\scripts\run.ps1
```

Default URL: **http://127.0.0.1:8771/**.

The development catalogue is request-independent server configuration. The
browser never sends `trusted_development` or a host/port override. Production
startup with an empty production catalogue is a valid empty state.

## Validation / test commands

```powershell
cd frontend
npm run build   # syntax validation only; no bundle is generated
npm test        # Node built-in test runner, 61 focused tests
```

## Live catalogue and options

M1.6.3.2 replaces the active mock engineering data with:

- `GET /api/v1/catalogue` for supported family variants, standards and enums;
- `POST /api/v1/catalogue/options` for compatible diameters, pitches, lengths,
  coverages, exact threaded lengths, representations and standard identities.

`api-client.js` is the only module that calls Fetch. It uses same-origin endpoints,
validates response shape, maps structured API/network failures to
`ApiClientError`, passes AbortSignals and never supplies development flags.

`live-state.js` owns the live state:

- static presentation metadata comes from `presentation.js`;
- catalogue availability maps the six static families to API variants;
- a progressive options sequence establishes diameter → nominal length →
  exact thread option → pitch, preserving compatible values and falling back
  deterministically;
- request epochs and AbortController prevent stale successful/error responses
  from applying;
- options failure clears obsolete dependent lists and standards while retaining
  current constraints for Retry; loading/empty/catalogue-error/unavailable are
  explicit and no illustrative dimensions are substituted;
- upstream family/head/drive controls remain usable while dependent controls are
  disabled during an options request; focus is restored after the response.

`app.js` renders the accepted workspace and does not read mock dimensional
records. Summary values are limited to authoritative selection/option data;
resolved dimensions, tool sizes and standard identity remain pending for
M1.6.3.3. Download STEP stays disabled.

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
- `api-client.js` — same-origin catalogue/options Fetch client.
- `live-state.js` — live catalogue/options selection state, normalization, epochs.
- `presentation.js` — static family labels, ids, assets and control defaults.
- `state.js` / `mock-data.js` — legacy M1.6.1 test fixtures; no longer imported by
  the active configurator.
- `assets/fasteners/` — shaded family rasters and HLR parameter assets.
- `tests/` — Node API-client, live-state, legacy state and shell tests.
