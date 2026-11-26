# Product specification

## Purpose
Fastener Studio is the second parametric CAD project intended for mrbrico.pro, following Fin Studio. Its primary goal is to minimize the time from engineering intent to a usable STEP model, without requiring knowledge of DIN/ISO identifiers.

## User workflow
1. Select component family and visual geometry.
2. Select compatible drive (where applicable).
3. Select nominal metric diameter, pitch and length where applicable.
4. Select full/partial threading if supported; derive standard thread length automatically.
5. Resolve matching standards; show explicit alternatives if dimensions differ.
6. View a rotatable model, key dimensions and exact designation.
7. Download STEP with a deterministic filename; optional detailed thread mode.

Only verified valid combinations are offered. Invalid or ambiguous requests must never silently resolve to a different part. Standard lookup is an optional secondary navigation mode.

## Component families
| Family | User-facing selections |
|---|---|
| Bolts and screws | Head, drive, diameter, pitch, nominal length, thread coverage |
| Set screws | Point (flat/cone/dog/cup), drive, diameter, pitch, length |
| Nuts | Shape/type, diameter, pitch |
| Washers | Type/form, nominal mating fastener diameter |

Later: pins, retaining rings and other standard mechanical components.

Head types: hexagonal, flanged hexagonal, cylindrical socket, low cylindrical, cheese, countersunk, raised countersunk, pan, button and flanged button. Drives: external hex, internal hex, slot, Phillips (H), Pozidriv (Z), internal hexalobular. Cheese and cylindrical socket heads are distinct geometry families. Drive options depend on standards and size.

## Geometry and output
- Millimetres; Z axis along component axis. Define insertion origin and positive direction per family before implementation.
- Nominal length uses the applicable standard's measurement convention, not necessarily overall length.
- Default lightweight thread representation; explicitly disclose that it is simplified. Detailed helical threads are optional and deferred until validated.
- STEP geometry is independent of SolidWorks Toolbox and original CAD files.
- Filename example: DIN-933-M8x30.step; include pitch for fine threads and identifiers for dimensional variants or detailed geometry.
- No automatic inference of strength class, material, load rating or fit from geometry.

## Acceptance criteria
A user can generate a supported part without entering a standard number. All options are data-driven; resolved designation, preview and STEP correspond to the same dimensions. Unsupported combinations are rejected. Exported geometry is valid and independently importable. The site requires no account for basic configuration/download (proposed).
