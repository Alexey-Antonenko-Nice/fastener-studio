# Fastener Studio frontend (M1.6.1)

The frontend is a dependency-free set of native ES modules served directly by
Flask. The six-family workspace presents the `socket-cap` internal family as
**Hex socket screws**, containing cylindrical, button and flanged button forms. There is no bundler, runtime framework or JavaScript geometry engine.

## Local visual startup

```powershell
.\scripts\run.ps1
```

or:

```powershell
$env:FS_ENV="development"
$env:FS_HOST="127.0.0.1"
.\scripts\run.ps1
```

Default URL: **http://127.0.0.1:8771/**

The configurator uses illustrative frontend data in M1.6.1. API integration and
generated model preview are planned for subsequent milestones. To enable the
synthetic development API for demos, set:

```powershell
$env:FS_DEVELOPMENT_ENABLED="true"
$env:FS_CATALOGUE_DIR="D:\work\fasteners\tests\fixtures\datasets"
```

Development mode requires a loopback host.

## Validation / test commands

```powershell
cd frontend
npm run build   # syntax validation only; no bundle is generated
npm test        # Node built-in test runner, 36 focused tests
```

## Illustration generation

The selection summary exposes fixture-derived wrench sizes for external hex forms and Allen key sizes for internal hex drives. The family assets are original shaded CAD-derived raster renders. All 21 parameter selectors are uniform HLR line assets: five countersunk drives, two set-screw drives, four point sections, three nut forms, two washer forms, two bolt head forms and three hex-socket head forms. Regenerate them with the separate manual tool (requires the local
development environment with CadQuery/VTK and Pillow; not a runtime dependency):

```powershell
.\.venv\Scripts\python.exe tools\render_frontend_assets.py
```

Family assets are VTK-shaded raster renders. Countersunk drives, set-screw drives,
nut/washer forms and set-screw point sections are HLR line SVGs. The point
sections use the corrected SYNTH 9080/9081 revisions and a common scale/orientation. Source models: SYNTH 9060 hex bolt, SYNTH 9070 cylindrical socket cap, SYNTH 9095 button, SYNTH 9096 flanged button, SYNTH 9077
countersunk (all five drives), SYNTH 9080/9081 set screws (four points, two
drives), SYNTH 9076 hex nuts (normal/thin) and SYNTH 9075 washers (normal/large).
The asset generator uses local HLR tooling; this is asset tooling only, never a
runtime dependency. `manifest.json` records source dataset/revision, variant,
dimensions, representation, projection, sectioning, style and scale group.
These are illustrative UI assets, not normative drawings.

## Selection workflow

The six families use a family-first dependency chain. Changing a head/nut/washer
form, set-screw point/drive, diameter, pitch, length or appearance normalizes the
dependent options and clears resolved/artifact state. Family switching intentionally
resets to defaults. Graphical controls are native radio groups with keyboard focus
restoration after rerender. The current data is mock-only; exact catalogue-driven
thread-length and standard resolution await M1.6.3.

## Layout behavior

The desktop workspace is constrained to the browser viewport. The configuration panel heading remains stationary and its parameter content scrolls independently when needed; the central Selection Summary and Download STEP control stay fixed beneath the viewport. At narrow breakpoints the layout returns to normal stacked page scrolling.

## Layout

- `index.html` — permanent three-column workspace shell.
- `styles.css` — neutral engineering visual system and responsive rules.
- `app.js` — family tiles, viewport placeholder, family-dependent controls.
- `state.js` — selections, options, resolution, artifact/preview/request slices.
- `mock-data.js` — explicitly illustrative data; not a production catalogue.
- `assets/fasteners/` — accepted shaded family rasters and uniform HLR parameter line SVGs generated from accepted CAD models.
- `tests/` — Node state and shell tests.

## Thread-length API gap

The combined **Thread length** dropdown maps full length to
`thread_coverage: "full"` and a specific value to a future
`thread_coverage: "partial"` plus `threaded_length_mm`. API v1 currently accepts
only `thread_coverage`; it does not expose resolved `threaded_length_um` in the
selection response and cannot request multiple specific threaded-length variants.
This is an explicit M1.6.3 integration extension, not implemented backend
support.
