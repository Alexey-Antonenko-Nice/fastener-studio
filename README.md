# Fastener Studio

A geometry-first parametric metric fastener configurator for mrbrico.pro, inspired by Fin Studio.

Select a component by its shape, drive and dimensions, discover matching DIN/ISO standards, preview the model and download an independent STEP file. No standard-number memorization or catalogue browsing required.

## Current prototype baseline

**M1.9.3 — expanded ISO 4017 bolt lengths: implemented.** Documented Böllhoff catalogue lengths now cover M6 (17 lengths), M8 (18) and M10 (18), including M8×40 and M10×20. Pitches, Simplified/Visual and all M6/M8/M10 selections are preserved. See `docs/research/M1.9.3_BOLT_LENGTH_SOURCE_TABLE.md`.

**M1.9.2 — M8/M10 production catalogue expansion: implemented.** The production ISO 4017:2014 hex bolts, ISO 4032:2023 hex nuts and ISO 7089:2000 plain washers cover M6, M8 and M10. M1.9.2 initially offered bolt lengths M6 16/20, M8 20/30 and M10 30/40 mm; pitches are 1.0/1.25/1.5 mm. See `docs/research/M1.9.2_M8_M10_SOURCE_TABLE.md`.

**M1.8.1 — first production catalogue slice: implemented.** ISO 4017:2014 M6 fully threaded hex bolt, lengths 16 mm and 20 mm, is available on the canonical production catalogue path `data/datasets/`. A Waitress production entry point serves it with development mode disabled. The browser journey and production smoke test cover both lengths and both simplified/visual appearances. Detailed remains unavailable. See `docs/research/PRODUCTION_CATALOGUE_SLICE_M1.8.1.md`.

**M1.7.2 — cone-point set-screw geometry correction: implemented.** Synthetic cone tips were corrected from ~0.67d to a finite **0.10d** tip with 90° included angle, preserving overall nominal length and drive/thread contracts. Dataset revisions changed; all 42 affected combinations generated and round-tripped, flat/dog/cup geometry verified unchanged. See external M1.7.2 evidence.

**M1.7.1 — exhaustive mechanical generation verification: implemented.** All 600 reachable configuration/representation combinations generated actual STEP artifacts in an isolated external cache, re-imported successfully, and passed geometry/bbox/volume/checksum checks. See the external M1.7.1 evidence.

**M1.7 — integrated prototype acceptance and stabilization: implemented.** The current
baseline combines six families, 23 variants, 14 eligible development datasets, 307
reachable mechanical configurations, authoritative resolution, isolated CAD generation,
persistent STEP and preview caches, the interactive Three.js viewer, expanded mode,
corrected viewer lifecycle and verified STEP download. Integration was rechecked in a
fresh external clone, actual browser workflow, all-family downloads and STEP round-trip.
Historical milestone paragraphs below describe the state at their milestone; the
current state is M1.7. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for the known limitation register.

## Project status

**M1.1 — application foundation: implemented.** The application starts independently, serves one static status page, exposes health and version endpoints, and performs CAD work in an isolated worker subprocess with STEP export verification.

**M1.1.1 — CI and CAD worker hardening: implemented.** CAD worker execution is bounded by a per-process concurrency gate with a structured saturation response, worker timeouts terminate the whole process tree on Windows and Linux, and `.github/workflows/ci.yml` runs the suite on both operating systems.

**M1.2 / M1.2.1 — classification, dataset schema (1.2) and standard resolution: implemented.** Four component categories with stable identifiers, a versioned JSON dataset schema with variant- and length-specific dimensions, strict validation and provenance, exact integer-micrometre numerics, an explicit CAD modelling policy, and a pure resolver (ISO preferred by default; explicit editions, forms and datasets never substituted) exercised against synthetic fixtures.

**M1.3.1 — open-source fastener library investigation: completed.** cq_warehouse, FreeCAD Fasteners Workbench and BOSL2 were inspected for licences, dimensional provenance, ISO 4017 handling, geometry and thread algorithms, and coordinate conventions. No third-party code, data or runtime dependency was adopted.

**M1.4.1 — first independent hexagonal generator: implemented.** `geometry/hex_head.py` builds a simplified external-hexagonal headed fastener from a typed `ResolvedFastener`, with explicit thread-representation options, reduced/equal/enlarged synthetic shanks, synthetic fixtures and geometry/STEP validation.

**M1.4.2 — visual non-helical thread representation: implemented.** A second representation adds concentric annular grooves at the resolved pitch. It is a lightweight visual convention, not functional thread geometry; `simplified` remains the default and `detailed` is still refused, never silently substituted. A measured groove-count budget protects the CAD path.

**M1.4.3 — detailed helical thread research: closed; detailed deferred.** Five focused research milestones investigated global and direct helical construction, overlength trimming, end-chamfer clipping and periodic blocks. Useful verification principles and external experimental artifacts are preserved, but no construction met the combined geometry, physical-volume, STEP, feature-preservation and resource requirements for production. The initial public release supports `simplified` and `visual`; `detailed` remains reserved and rejected. See [docs/research/HELICAL_THREAD_FEASIBILITY.md](docs/research/HELICAL_THREAD_FEASIBILITY.md).

**M1.4.4.1 — reusable external body extraction: implemented.** Head-agnostic body/thread construction and body validation were extracted; external hexagonal geometry, metadata and STEP references were unchanged across 16 pre/post configurations.

**M1.4.4.2 — cylindrical socket-head cap screw generator: implemented (synthetic).** A cylindrical head with an internal regular-hexagonal socket, optional external head chamfers and socket entrance chamfer is supported over synthetic schema-1.3 definitions, reusing the shared body/thread builder. `simplified` and `visual` are supported; `detailed` remains deferred. No ISO 4762/DIN 912 data or conformity is claimed.

**M1.4.8.1 — set screw thread coverage and cup-point correction: implemented (synthetic).** Visual grooves now cover the socket region wherever wall material remains, and cup points use a coordinated external cone plus narrow annular contact face.

**M1.4.8 — set screw generator: implemented (synthetic).** One generator covers flat, cone, dog and cup point set screws with internal-hex or slotted drives, simplified or visual external threads, manifold solids and research-only placement checks. M1.4.9 scalability is documented separately; M1.5 (STEP generation service) is the next planned milestone.

**M1.6.1.3 — point illustration and independent panel scrolling: implemented.** Point sections are cropped per geometry so flat/conical/dog/cup remain visually distinct; the desktop workspace is viewport-height constrained and the configuration parameters scroll independently while the central Selection Summary stays fixed. Countersunk drive selectors use orthographic SVG line art. M1.6.2 remains next.

**M1.6.1 — graphical configurator workspace: implemented.** A dependency-free ES-module frontend provides the accepted permanent three-column layout, six original CAD-derived family tiles, a placeholder model viewport, family-dependent controls, one combined Thread length dropdown and a disabled STEP download placeholder. Data is explicitly illustrative until M1.6.3. Start at `http://127.0.0.1:8771/`; frontend tests use `cd frontend; npm test`. M1.6.2 is next.

**M1.5.4 — versioned generation API and integration testing: implemented.** `/api/v1` exposes dataset-driven catalogue discovery, dependent options, controlled resolution, cached generation, signed artifact metadata and leased STEP download. Production is the default; development is an explicit server-side mode restricted to development/test environments and loopback binding. See `docs/API_V1.md`. M1.6 (configurator and 3D viewer) is next.

**M1.5.3 — persistent STEP artifact management and deterministic caching: implemented.** The CAD-boundary cache uses versioned canonical SHA-256 identities, production/development namespaces, integrity-verified manifests, atomic directory publication, process-wide per-root coordination, bounded retention/eviction, bounded quarantine cleanup, and installed-version kernel compatibility. A warm cache hit does not start a CAD subprocess. M1.5.4 (generation API and integration testing) is next.

**M1.5.2 — CAD worker integration and resource safeguards: implemented.** The isolated worker has a versioned `generate_fastener` operation, typed resolved-definition wire transport, trusted development/production policy, STEP artifact transfer and cleanup, structured failures, existing timeout/concurrency safeguards and a verified 400-period benchmark. M1.5.3 artifact caching is complete; M1.5.4 is next.

**M1.5.1 — unified geometry dispatcher and generation service: implemented.** One internal CAD entry point dispatches all six families, enforces production eligibility before construction, preserves family metadata and applies a common manifold-solid validation boundary. Worker integration is deferred to M1.5.2.

**M1.4.9.1 — final scalability boundary verification: complete.** Actual CAD coverage is M1, M1.2, M2.5, M16 and M36; M24 is exploratory plus one supplementary sample. 100/200/400-period specimens are research-only, not routine CI. M1.5 (STEP generation service) is next.

**M1.4.9 — M1–M36 dimensional scalability verification: complete.** Synthetic resolved-model matrix covers all six families; this is engine-range verification, not production catalogue coverage.

**M1.4.10.1.2 — flange bolt head-height correction: implemented (synthetic).** Synthetic overall head heights are now M4 4.2, M6 6.5, M10 10.0, M12 11.5 and M16 15.0 mm (M8 has no flange fixture). All three M16 wrench-size comparison specimens use k=15.0 mm. A dedicated M6 × 16, k=6.0 planar regression case is retained with its original dimensions. The conical flange construction is unchanged.

**M1.4.10.4.1 - unified fastener summary and dimensional consistency: implemented (mock frontend).** Wrench sizes for external hex forms and Allen key sizes for internal hex drives now come from explicit fixture-derived mock records; summary groups are consistent across families. M10/M12 remain the synthetic ISO-like 16/18 mm series, not traditional DIN 17/19 mm.

**M1.4.11.1.1 - continuous rounded button-head profile: implemented (synthetic internal geometry).** Replaced the 48-station polyline crown with one exact revolved elliptical `REVOLUTION` surface, reduced the rim/plateau proportions, and preserved the socket and accepted dimensions. The synthetic fixture revision is now `2026-12-05.6`; public integration remains deferred.

**M1.6.3.2 - live frontend catalogue and dependent selections: implemented.** The active configurator loads the authoritative API v1 catalogue and compatible options, maps all six static families to actual variants, and uses a progressive options sequence with request epochs/AbortController. Loading, empty, catalogue-error and options-error states are explicit; no mock dimensions are substituted. M1.6.3.2.1 acceptance verification confirmed M8 exact 22/24 mm selections restrict standards to 9001/9002 respectively, M4 flange partial-only lengths normalize correctly, all 23 variants work in-browser, stale async responses are ignored, options failures clear stale options and retry, and mock modules never load. Resolved dimensions, tool sizes and standard disambiguation followed in M1.6.3.3; actual generation is now implemented in M1.6.3.4; STEP download was subsequently enabled in M1.6.5.

**M1.6.3.2.2 - discrete dimensional sliders and revised selection sequence: implemented.** Dimensional parameters use discrete catalogue-index sliders with adjacent editable fields instead of dropdowns. The accepted headed sequence is diameter → nominal length → thread length → pitch, with progressive options discovered using upstream constraints only. M8 × 40 exact 22/24 mm remain reachable, M4 partial-only flange lengths preserve Full/numeric distinctions, fine pitches remain reachable, and all 354 catalogue configurations pass revised progressive reachability. Slider drafts do not issue requests; only a completed change/valid typed commit does. The options API now advertises only diameters/pitches with a viable length/thread option, so the revised discovery sequence never receives an incompatible pitch.

**M1.6.3.2.2.1 - dimensional slider presentation corrections: implemented.** Nominal-diameter fields display conventional metric notation (`M8`, `M10`, fractional `M2.5`) without redundant trailing zeros, while API state retains the canonical decimal string. Thread-length sliders present numeric partial lengths ascending and Full last when available; this is frontend presentation only, and the backend option order is unchanged.

**M1.6.3.3 - standard disambiguation and authoritative resolved dimensional summary: implemented.** The live configurator now calls `/api/v1/resolve`: unique compatible identities resolve automatically, multiple identities show geometry-first candidate differences and require explicit selection, and the central summary displays only backend-resolved dimensions, thread status, standard identity and synthetic/production provenance. M16 wrench-size candidates remain unselected until the user chooses; M8 exact 22/24 resolve to SYNTH 9001/9002; generation and STEP download remain disabled. All 354 catalogue configurations resolve correctly and all 23 variants were exercised in-browser.

**M1.6.3.3.1 - unified mechanical summary layout: implemented.** The central summary now uses one declarative family-specific schema in every resolution state: **Selection and thread** (or Selection for washers), **Mechanical dimensions**, and **Standard and dataset**. Resolved values, pending positions, em-dash non-applicable positions and not-established values keep stable property locations across forms; socket, nut, hex and drive variants use identical common positions. Standard provenance is compact (one designation, part/form, dataset/revision, status and production eligibility), and summary/viewport heights are stable within each family.

**M1.6.3.3.2 - summary simplification and redundant control removal: implemented.** Unresolved mechanical properties now render a neutral em dash while retaining pending/not-applicable/not-established state internally and in accessible descriptions. Resolution state is communicated once in the summary title row. Drive selectors appear only when the live catalogue exposes multiple compatible drives; canonical external-hex and internal-hex drives remain committed and are still sent to the options and resolve APIs. Summary heights and property positions are unchanged.

**M1.6.3.3.3 - automatic preferred-standard resolution and optional dimensional alternatives: implemented.** A complete valid geometry selection now automatically commits the catalogue's preferred compatible identity and resolves without a mandatory standard-selection step. The standard selector remains available after geometry controls for optional dimensional series, marks the preferred candidate, and preserves explicit alternatives while compatible. Standard-scoped options control diameters, lengths, thread lengths and pitches; incompatible dimensions are normalized deterministically. Strict backend ambiguity protection is unchanged.

**M1.6.3.4 - actual CAD generation requests and artifact state: implemented.** The frontend now has an explicit Generate 3D model action, canonical generation payload, correlated artifact lifecycle, cache-aware success state, structured failure/retry handling and selection invalidation. Generation uses the existing worker/cache/artifact API in development mode; the viewport remains a schematic placeholder and STEP download remains disabled for M1.6.5.

**M1.6.3.4.3 - explicit catalogue exposure and representative development catalogue: implemented.** Datasets now declare `provenance.publication.catalogue_scope` (`test_only`, `development`, `production`) under schema 1.8. The development API exposes the 14 curated representative datasets and rejects test-only datasets across catalogue, options, resolve, generate and artifact reconstruction; production visibility still requires independent production eligibility. SYNTH 9070 is the eligible M6 socket representative and SYNTH 9032 is development-scoped after exact reconciliation with its accepted M8 configuration. Legacy fixtures remain on disk for tests/research.

**M1.6.4.1 - CAD-derived preview mesh feasibility and backend foundation: implemented.** The isolated CAD worker can re-import a verified STEP cache artifact and return a bounded, indexed, crease-aware preview mesh; the signed artifact lifecycle now exposes `GET /api/v1/artifacts/{id}/preview`. The mesh is source-SHA bound, uses millimetre CAD coordinates and does not modify STEP or the existing cache. The frontend viewport remains the schematic placeholder; the interactive viewer is M1.6.4.2. Measurements, format comparison, validation and proposed cache architecture are documented in `docs/PREVIEW_FOUNDATION.md`.

**M1.6.4.2.1 - persistent integrity-checked preview cache: implemented.** Repeated preview requests for the same verified STEP artifact and tessellation configuration are served from an independent `previews/` sidecar without starting a CAD worker. The cache has versioned manifests, source-SHA/identity checks, atomic publication, active-lease protection, separate quotas/retention and `X-Preview-Cache: HIT|MISS`. STEP cache keys, artifacts and maintenance are unchanged; source STEP availability and signed catalogue authorization are still required on every warm hit.

**M1.6.4.2.2 - browser 3D rendering of authoritative CAD previews: implemented.** Three.js renders the signed indexed-mesh-v1 preview in the central viewport after explicit CAD generation. The frontend parses and validates the backend mesh without recomputing normals or mechanical geometry, preserves source millimetre coordinates, fits an orthographic engineering camera, and exposes preview loading/error/retry state with stale-response protection. Rotate/Zoom/Pan/Reset remain disabled; Fit is available. STEP download remains disabled. Automated browser verification covers all six families and 23 variants, plus failure, retry, stale and WebGL-unavailable paths.

**M1.6.4.2.3 - interactive CAD-style camera controls: implemented.** The ready preview supports middle-drag orbit, Ctrl+middle-drag pan, cursor-centered wheel zoom, toolbar Rotate/Zoom/Pan left-drag modes, Fit (F) and Reset. The orthographic camera preserves source millimetres and Z-up geometry, uses a stable fitted orbit target, updates a live orientation triad and disposes pointer/render resources. Rotate/Zoom/Pan modes, Fit and Reset are enabled only for the current ready preview; STEP download remains disabled. Camera interaction makes zero mechanical API, preview or CAD worker requests.

**M1.6.4.3 - visual quality, workspace ergonomics and integrated viewer acceptance: implemented.** The central viewport is now the dominant workspace element: short-desktop layouts reclaim header/footer/action space, generated previews receive at least 300 px (1366) / 250 px (1280) of canvas height, Generate and disabled Download share a compact action row, and an application-level expanded inspection mode reuses the existing renderer/model (Escape restores). Obsolete future-milestone copy and duplicated status text were removed. All 23 variants, M16 alternatives, simplified/visual pairs, navigation, expanded mode, geometry-buffer hashes and responsive layouts were verified with real browser/WebGL captures. STEP download was subsequently enabled in M1.6.5.

**M1.6.4.3.1 - expanded viewport lifecycle regression correction: implemented.** A disposed `PreviewViewer` previously retained `available=true`, so a later preview could reuse it and call `scene.add` on a null scene, producing the reported persistent `PREVIEW ERROR`. Disposal now invalidates usability, unregisters the viewer, and the app cleans up/recreates a valid viewer on the next preview. Retry can recover viewer initialization failures without regenerating the STEP artifact. Real-browser lifecycle verification covers 20 expand/restore cycles, Escape, selection invalidation, resize, retry, WebGL context loss, all 23 variants and M16 alternatives.

**M1.6.5 - verified STEP downloading and artifact delivery: implemented.** The existing Download STEP action now retrieves the authorized signed artifact with a bounded same-origin Fetch, verifies content type, declared/actual byte counts (16 MiB bound) and SHA-256 through Web Crypto, then hands the exact original bytes to a safe browser download. Filename metadata is descriptive and sanitized; download state is correlated with the current selection/generation/artifact, rapid clicks are suppressed, stale downloads are aborted, network errors retain the artifact, and expired/unavailable artifacts disable download while allowing explicit generation. Download is independent of preview rendering; no CAD regeneration or independent export occurs.

**M1.6.3.1 - authoritative catalogue options and exact threaded-length API: implemented (synthetic development catalogue).** `threaded_length_mm` now selects only explicit partial catalogue entries; options expose deduplicated `thread_length_options` and dataset revisions; resolved metadata distinguishes exact nominal, full-length, not-established and not-applicable semantics. The full 354-row synthetic selection matrix, 354-row progressive option reachability and 10 real-worker artifacts passed. M1.6.3.1.1 verified that an explicit unique partial threaded length and the otherwise identical unqualified request share one geometry cache identity while retaining different signed request tokens. M1.6.3.1.2 removes silent public-API standard selection: multiple compatible standard/dataset identities return ordered 409 ambiguity, generation is rejected before the CAD worker, and legacy ambiguous artifact tokens are rejected rather than reassigned. M1.6.3.2 is next.

**M1.6.2 - interactive selection workflow audit and refinement: complete (mock-only validation).** All 23 implemented geometry variants were exercised; dependent option normalization, family/form switching, stale-state invalidation, summary consistency, keyboard focus and responsive behavior were verified. Three defects were corrected: slotted set-screw diameter coverage, normal/large washer dimensional records, and keyboard focus restoration after rerender. M1.6.3 is next.

**M1.4.11.3 - button head catalogue, API and graphical selector integration: implemented (synthetic development availability).** The existing `socket-cap` family is now **Hex socket screws** with Cylindrical, Button and Flanged button head forms. Development catalogue, resolution, real CAD worker, STEP/cache and API v1 support are enabled for `synth-button-9095` and `synth-flanged-button-9096`; production remains unavailable. M1.6.2 is next.

**M1.4.11.2.1 - flanged button-head height correction: implemented (synthetic internal geometry).** Reduced all seven overall head heights to the accepted synthetic targets (M3 1.65 … M12 6.6 mm) and allowed the socket to extend into the integral collar while remaining strictly above the bearing plane. The fixture revision is `2026-12-05.2`; M1.4.11.3 is next.

**M1.4.11.2 - flanged hexagon socket button head screw geometry: implemented (synthetic internal geometry).** Adds an integral flat collar to the accepted rounded button head, reusing the exact elliptical crown, internal hex socket and external body. The synthetic `synth-flanged-button-9096` dataset is development-only and is not yet exposed through the public catalogue, API or frontend; M1.4.11.3 is next.

**M1.4.11.1 - standard hexagon socket button head screw geometry: implemented (synthetic internal geometry).** Adds an analytical rounded button head with a short full-diameter rim, quarter-ellipse crown, flat top plateau and internal hex socket. The synthetic `synth-button-9095` dataset is development-only and is not yet exposed through the public catalogue, API or frontend; M1.4.11.2 is next.

**M1.4.10.4 - smooth-flange fastener integration: implemented (synthetic development availability).** Hexagonal bolts now select Standard or Flanged heads; hexagonal nuts select Standard, Thin or Flanged forms. The existing mock configurator, catalogue/API resolution, real CAD worker and STEP artifact/cache path support the accepted smooth-flange variants. Production remains unavailable; live frontend/API integration is still deferred. M1.4.11.1 is next.

**M1.4.10.3 / M1.4.10.3.1 / M1.4.10.3.2 — serrated flange research: closed; production integration deferred.** Additive protruding serrations are technically feasible and preserve a selectable smooth bearing plane at Z=0; subtractive serrations were rejected for the intended representation. No experimental geometry was integrated. See [Serrated flange feasibility](docs/research/SERRATED_FLANGE_FEASIBILITY.md). M1.4.10.4 — smooth-flange fastener integration — is next.

**M1.4.10.2.1 — flange-nut chamfers, M8 coverage and assembly orientation: implemented (synthetic).** M8 flange-nut fixtures now declare the exterior top chamfer and upper/lower bore entrance cones. M8 has been added to the synthetic flange-bolt fixture with full/partial and simplified/visual coverage. Comparison assemblies now rotate the nut 180° and place its bearing face at the selected clamped thickness. Dataset revisions: flange bolts `2026-12-05.4`, M8 flange nut `2026-11-27.3`.

**M1.4.10.2 — smooth-flange hexagonal nut geometry: implemented (synthetic).** Adds an integral conical smooth flange to the existing nut family, with explicit `flange_diameter`, `flange_thickness` and `flange_upper_angle_deg`, simplified or visual internal metric threads, and upper/lower bore entrances. Normal/thin nuts and accepted flange-bolt geometry are unchanged. Public API/frontend integration is deferred. Approved future button-head milestones: M1.4.11.1, M1.4.11.2 and M1.4.11.3.

**M1.4.10.1.1 — conical flange and wrench-size verification: implemented (synthetic).** The flange now has an explicit `flange_upper_angle_deg`: 0° reproduces the accepted planar flange, while the characteristic synthetic specimens use 20° with a revolved conical upper surface intersecting the hexagonal head. M16 wrench-size comparisons at 21/22/24 mm demonstrate independent `width_across_flats`; these are synthetic comparisons and do not assert unverified standard dimensions. Public API/frontend integration remains deferred.

**M1.4.10.1 — smooth-flange hexagonal bolt geometry: implemented (synthetic).** Adds the existing `flanged_hex` headed classification with an integral circular flange, planar bearing surface and planar upper shoulder. `flange_diameter` and `flange_thickness` are explicit resolved dimensions; overall head height includes the flange. The variant is synthetic/internal-only; public API and frontend integration are deferred to M1.4.10.4. M1.4.10.2 (flange nuts) is next.

**M1.4.8.3 — flat-point geometry correction: implemented.** Synthetic `SYNTH 9080`/`9081` flat-point variants now use a broad 0.8 d distal face with a short 45° peripheral chamfer; Cone, Dog and Cup construction is unchanged. Dataset revisions were bumped so canonical cache identities change. This remains synthetic, non-normative data. M1.6.1.4 (frontend asset regeneration) remains separate.

**M1.4.8.2 — slotted set screws and final visual-thread verification: implemented (synthetic).** Slotted drives are supported for flat, cone, dog and cup points.

**M1.4.7.2 — countersunk transition and STEP solid integrity: implemented (synthetic).** Countersunk heads now use a sharp cone-to-body junction with no under-head toroidal bead, and exports are single manifold solids. The previous fillet semantics were inappropriate for the conical head.

**M1.4.7.1 — countersunk head/drive correction: implemented (synthetic).** Representative heads now use a finite rim, non-reversing junction and explicit tip chamfers; five drives are distinct: slotted, tapered Phillips-style cross, Pozidriv-style dual cross, internal hex and smooth six-lobe hexalobular.

**M1.4.7 — countersunk screw generator: implemented (synthetic).** One generator covers flat countersunk heads with slotted, generic cross-recessed and internal-hex drives, simplified and basic flat-root visual external threads, including-head length, and research seating compatibility. No certified Phillips/Pozidriv or ISO/DIN conformity is claimed.

**M1.4.6.2 — shared metric thread mathematics and refined external visual profile: implemented (synthetic).** A single domain module now defines the fundamental triangle, basic pitch, internal minor and external basic/design minor diameters. The external visual profile is refined to the basic flat-root 60-degree profile; simplified external and internal geometry are unchanged.

**M1.4.6 — hexagonal nut generator: implemented (synthetic).** One generator covers normal (`hex`) and thin (`thin_hex`) nuts with simplified or visual non-helical internal threads, external hex chamfers and bore entrance chamfers. The simplified bore is the basic internal minor diameter; visual internal threads use the basic 60-degree internal profile and are non-functional. Simplified external bolts intentionally interfere with the nominal bore, documenting the representation limitation.

**M1.4.5 — plain washer generator: implemented (synthetic).** One shared generator covers normal-series (`flat`) and large-series (`large_flat`) plain washers over existing schema dimensions, with an open concentric bore, exact thickness, analytical volume validation and STEP round-trip. Spring, split, toothed and other specialized washers remain unsupported.

Deliberately **not** implemented yet: additional production families beyond ISO 4017 M6, partial-thread production data, Detailed threads, user registration and public deployment. Detailed helical thread geometry is **deferred** after completed research; it is not on the initial public-release critical path.

## Domain foundation

| Layer | Module | Responsibility |
|---|---|---|
| User selection | `domain/classification.py` | Headed, set-screw, nut and washer requests in canonical micrometres |
| Classification | `domain/classification.py` | Stable identifiers and head/drive compatibility |
| Standard identity | `domain/standards.py` | System, number, part, edition, form, dataset id/revision |
| Datasets | `domain/dataset.py`, `domain/catalogue.py` | Versioned JSON schema, strict validation, deterministic loading |
| Resolution | `domain/resolver.py` | Candidate filtering, ISO-first preference, exact combination checks |
| Resolved definition | `domain/resolved.py` | Typed dimensions, thread/length semantics, provenance, eligibility |

No layer in `domain/` imports CadQuery, OCP or Flask, and resolution never starts a CAD worker. The
schema is documented in [docs/DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md); production datasets live
in the canonical `data/datasets/` path; M1.9.2 supplies the verified M6/M8/M10 bolt, nut and washer families.
Synthetic (`SYNTH`) fixtures can never become production-supported, even if their metadata is
edited, and the production loader rejects them structurally. Resolved lengths are emitted as
`value_um`/`value_mm` and angles as `value_mdeg`/`value_deg`.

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
.\scripts\run.ps1                # development: http://127.0.0.1:8771
$env:FS_ARTIFACT_ID_SECRET = "replace-with-a-persistent-secret"
.\scripts\run-production.ps1     # production: http://127.0.0.1:8772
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

### Optional URL prefix

Set `FS_URL_PREFIX=/fastener-studio` for the Fastener Studio process on
`127.0.0.1:8788`. The same process continues to serve the root deployment; the prefix
is an additional mount, not a redirect of root requests. Use an empty setting for
the existing root-only behavior. Prefixes consist of slash-separated letters,
digits, `_` or `-`, have no trailing slash, and may not start with `/api`.

The review-only [Nginx location example](deploy/nginx-fastener-studio.conf.example)
redirects `/fastener-studio` to `/fastener-studio/` and forwards the prefix intact.
Add it to the existing server block without changing Fin Studio's port-8765 routes.
No forwarded-prefix header is trusted. Validate the complete server configuration
and deployment/security policy before applying it; this example is not a deployment
or an authorization to expose development data publicly.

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
| Frontend | separate Ubuntu job, Node.js **22.19.0** (pinned LTS), `npm run build` and `npm test` in `frontend/` |
| Frontend scope | 22 Node tests; no CadQuery, VTK, Pillow or asset regeneration required |
| Frontend bounds | job `timeout-minutes: 10` |

The backend matrix remains Windows + Linux. Frontend verification is intentionally
a separate Ubuntu job so it cannot be blocked by CAD provisioning and does not
require the asset-generation tooling.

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
| `FS_PORT` | `8771` dev / `8772` production script | Port |
| `FS_ENV` | `development` | `development`, `test` or `production` |
| `FS_CATALOGUE_DIR` | `data/datasets` | Production/development catalogue root |
| `FS_ARTIFACT_ID_SECRET` | none | Required for production startup; persistent signing secret |
| `FS_DOWNLOAD_EVENTS_DIR` | none | Absolute directory for the persistent STEP-download SQLite database; must be outside the repository and artifact cache |
| `FS_ADMIN_USERNAME` | none | Separate admin Basic-auth username; must be set with a password |
| `FS_ADMIN_PASSWORD` | none | Separate admin Basic-auth password; never commit it |
| `FS_ADMIN_PAGE_SIZE` | `50` | Recent-event page size (1–200) |
| `FS_URL_PREFIX` | empty | Optional public mount such as `/fastener-studio`; admin routes work at root and under the mount |
| `FS_DEBUG` | `false` | Flask debug mode |
| `FS_WORKER_TIMEOUT` | `120` | Seconds before the CAD worker is killed |
| `FS_WORKER_PROBE_TIMEOUT` | `60` | Seconds for the `/api/health/cad` probe |
| `FS_MAX_REQUEST_BYTES` | `8192` | Maximum request body |
| `FS_MAX_CONCURRENT_WORKERS` | `1` | Concurrent CAD workers **per application process** (1–8; anything else is refused at startup) |
| `FS_JOB_ROOT` | system temp | Parent directory for per-request worker job directories |

## Repository layout

```text
src/fastener_studio/   application, API, domain (classification, datasets, resolver),
                       CAD client/worker/gate, geometry (diagnostic, reusable external body/thread,
                       hex-head, socket-head, plain-washer and hex-nut generators) and STEP export
frontend/              ES-module configurator: index.html, styles.css, app/state modules, static CAD-derived assets
tests/                 infrastructure, domain and CadQuery-marked tests;
                       fixtures/datasets/ holds synthetic datasets;
                       support/ holds worker, process-tree and domain helpers
data/datasets/         production M6/M8/M10 bolts, nuts and washers
data/catalogue/        candidate standard catalogue (planning only, no dimensions)
scripts/               setup.ps1, run.ps1, run-production.ps1, test.ps1
.github/workflows/     ci.yml — Windows and Linux matrix
docs/                  specification, architecture, dataset schema, standards, roadmap, ADRs,
                       research closure notes
.gitattributes         LF line endings on every platform
uv.lock                authoritative dependency lock — commit changes to it
```

## Documentation

- [Product specification](docs/PRODUCT_SPECIFICATION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Dataset schema (version 1.8)](docs/DATASET_SCHEMA.md)
- [Standards and data policy](docs/STANDARDS.md)
- [Geometry engine](docs/GEOMETRY.md)
- [Helical thread feasibility research closure](docs/research/HELICAL_THREAD_FEASIBILITY.md)
- [Roadmap](docs/ROADMAP.md)
- [ADR-0001: dependency reproducibility and geometry artefact versioning](docs/adr/0001-dependency-reproducibility-and-artifact-versioning.md)
- [ADR-0002: domain model, numeric representation and dataset-driven dimensions](docs/adr/0002-domain-model-and-dimension-representation.md)
- [ADR-0003: geometry coordinate system, head orientation and thread representation](docs/adr/0003-geometry-coordinate-and-thread-representation.md)

## Licensing

Not yet selected. Public visibility does not grant redistribution rights to code or standards data.
