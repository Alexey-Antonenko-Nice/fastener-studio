# Flanged button-head hex socket screws with genuine helical threads

- **Status:** isolated full-thread flanged-button integration implemented; native/STEP/
  preview pass; independent SolidWorks acceptance pending. Public Detailed remains unsupported.
- **Reference:** SYNTH 9096:2026, `synth-flanged-button-9096` rev `2026-12-05.2`,
  M6/P1 ×20 full, standard flanged button head, internal hex, refined D.
- **Evidence:** `D:\work\fastener-research\M2.3.4.3-flanged-button-socket-screws`

## Reference dimensions

| Property | Value |
|---|---:|
| Diameter / pitch / length | 6.0 / 1.0 / 20.0 mm |
| Total head height | 3.3 mm |
| Crown diameter | 10.5 mm |
| Collar diameter / thickness | 14.5 / 1.2 mm |
| Rim / plateau | 0.5 / 6.2 mm |
| Socket WAF / depth | 4.0 / 2.4 mm |
| Socket bottom Z | 0.9 mm |
| Socket entrance diameter / depth | 5.0 / 0.35 mm |
| Under-head transition | 0.3 mm |
| End chamfer | 0.6 mm / 45° |
| Overall length | 23.3 mm |

Synthetic, non-normative. `head_height=3.3` already includes the 1.2 collar; collar
thickness is not added twice.

## Architecture

`geometry/helical/socket_bolt.py` now selects the accepted `build_button_head_fastener` for
both standard and flanged button heads. The Z≥0 head/recess region is exactly the Simplified
mechanical head; the shared helical body, chamfer and connector helpers are reused.

No crown, collar or socket algorithm is duplicated. The head isolation box uses the maximum
of crown and collar diameter (14.5), so the integral collar is not clipped. Cylindrical and
standard button behavior remain unchanged. No API/worker/cache/frontend activation.

## Integral collar and total head-height interpretation

- Collar: 14.5 diameter × 1.2 thick; bearing plane Z=0.
- Crown begins above the collar/rim; total head height is 3.3, not 4.5.
- No separate washer, serration, seam or disconnected collar.
- Socket depth 2.4 gives bottom Z=0.9, extending 0.3 into the collar's axial region.

This is the accepted mechanical geometry; the recess is not shortened.

## Elliptical crown

The accepted analytical construction is preserved: cylindrical rim, one exact revolved
elliptical arc, 6.2 plateau. Exported/re-imported body contains one `REVOLUTION` crown
surface. No sampled/conical/spherical approximation.

## Coordinates and regions

Axis Z; bearing Z=0; collar/crown +Z; body −Z; tip Z=−20; head top Z=3.3.

| Region | Z |
|---|---|
| Collar | 0 .. 1.2 |
| Crown/rim/plateau | 1.2 .. 3.3 |
| Socket recess | 0.9 .. 3.3, empty |
| Socket bottom | 0.9 |
| Transition | −0.3 .. 0 |
| Thread | −20 .. 0 full |
| End chamfer | −20 .. −19.4 |

## Material separation

- Axis Z=2.5 and Z=1.0: empty intended socket.
- Z=0.8 below socket: material.
- r=2.7, Z=2.5 socket wall: material.
- r=3.5, Z=1.0 between socket/collar: material.
- r=6.0, Z=0.5 collar: material.
- r=5.5, Z=0.5 beyond crown diameter: collar material.
- r=7.5 outside collar: empty.
- Crown material at r=3.5, Z=3.0; threaded core material.

Nominal axial web below recess is **0.9 mm**; the recess penetrates the collar's axial
region by **0.3 mm** as specified.

## Helical body and integration

Refined-D, L=20, canonical phase, 0.002 mm root overlap, algorithm `M2.2.2-D1/E5-2`.
Tip chamfer 0.6 mm/45° removes **1.090429 mm³**, no fragments. One valid solid/closed shell;
continuous core; no internal partition, inappropriate shoulder or disconnected collar.

## Primary result

- Volume **779.288068 mm³**; head/collar 323.793397; body 455.494671.
- 45 faces / 118 edges / 78 vertices.
- STEP **1,252,812 bytes**, SHA-256
  `9845a2d6fa11459b0b8b096bf5edf3fe25256972caeb62bcdaabf34198d8db76`.
- STEP re-import 779.288114 mm³; compare pass.
- Preview 16,436 vertices / 18,734 triangles / 619,288 bytes; volume deviation 0.710%;
  zero boundary/non-manifold/winding/degenerate.
- Eight-angle lead **0.999947 mm**, RMS 0.000256.
- Construction ~14.5 s.

## Stages

A head/collar 323.793397 mm³; C isolated 454.331769; D chamfered 453.241339; F
thread+connector 455.493242; H complete 779.288068. All one valid solid/shell.

## Representation comparison

| Representation | Total | Head/collar | Body | STEP |
|---|---:|---:|---:|---:|
| Simplified | 886.485545 | 323.793397 | 562.692148 | 54,274 |
| Visual | 785.460078 | 323.793397 | 461.666681 | 247,063 |
| **Detailed** | **779.288068** | **323.793397** | **455.494671** | **1,252,812** |

Head/collar volume is exactly shared; collar/crown/socket dimensions are shared.

## Additional specimen

M6/P1×16 full passes native/STEP/preview:

- volume **688.432914 mm³**; 42 faces;
- STEP 1,136,091 bytes;
- SHA-256 `31a7192e8c4a2e012c216b528b76d9b1827a3adc40784bd56cd78604a165e1d7`;
- preview pass; construction ~21.4 s.

M6/P1×25 was not revisited; the documented isolated-helical axial-envelope limitation
remains deferred.

## Cross-kernel status

**Independent SolidWorks acceptance is pending.** Native/STEP/preview success is not
cross-kernel verification. No universal flanged button-head claim.

## Tests

Eight new flanged-button CAD tests plus the cylindrical and standard button suites. Backend
**995 passed**; infrastructure **502**; CadQuery **493**; frontend **132** with actual mesh.

## Limitations

- Standard flanged button/full only; serrated collars, countersunk and partial excluded.
- No strength/ISO/DIN claim; cross-kernel verification pending.
- Detailed remains unavailable through the application.
- M6×25 full remains deferred under the isolated-helical envelope limitation.

## Proposed M2.3.5

Countersunk socket screw integration, preserving the cylindrical, standard button and
flanged button references. Do not reopen termination/E5 research.
