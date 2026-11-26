# Architecture (proposed)

## Boundaries
Web UI → configuration resolver → validated dimensional dataset → geometry generator → preview / STEP export.

The resolver is the sole authority for supported combinations. The geometry engine receives an explicit resolved specification, not arbitrary user input. Preview and STEP must share that specification and geometry revision.

## Proposed repository layout
```text
frontend/          # visual configurator and 3D viewer
backend/           # API and generation service
backend/geometry/  # CadQuery builders
data/             # versioned, permitted dimensional records (at root)
tests/             # resolver, dimensional and geometric tests
docs/              # specifications and decisions
```

## Data model
Standard identity (organization, number, edition, form); geometry family; drive/recess form; nominal diameter and pitch; allowed lengths; thread coverage rules; head/shank/point/recess dimensions; units; dimensional convention (nominal/min/max); provenance and verification status. Do not assume DIN and ISO geometries are interchangeable. Use separate records or explicitly proven equivalent geometry.

## Geometry
Modular head, recess, shank, thread, nut, washer and set-screw point builders where reusable. Keep standard-specific exceptions explicit. Avoid fragile Boolean operations and unnecessary detail. Validate topology, expected solid count, key dimensions and STEP round-trip. Multi-material nut geometry may require separately documented representation.

## Interface and operations
Proposed API: enumerate valid options, resolve configuration, generate preview, export STEP. Validate inputs server-side. Use bounded generation limits, safe filenames, deterministic cache keys including data/generator version and thread mode, and resource limits for public requests. No arbitrary CAD code from clients. Mesh preview format and web stack to be selected after reviewing Fin Studio implementation; no assumptions about its existing code.

## Testing
Test every supported dimensional combination at resolver level; representative boundary sizes and lengths at geometry level; invalid combinations; equivalent vs differing DIN/ISO dimensions; coordinate origin; pitch and thread length; export/import and preview consistency. Run tests in CI before release.
