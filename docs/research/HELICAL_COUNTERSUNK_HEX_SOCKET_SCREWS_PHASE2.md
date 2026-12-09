# Countersunk internal-hex screws with genuine helical threads

- **Status:** M2.3.5 complete. M6/P1×20 and M6/P1×12 countersunk internal-hex references are
  fully accepted in independent SolidWorks, and the four remaining countersunk drive forms
  are separately accepted. Public Detailed remains unsupported.
- **Reference:** SYNTH 9077:2026, `synth-countersunk-9077` rev `2026-12-03.2`,
  M6/P1 ×20 full, countersunk internal-hex, refined D.
- **Evidence:** `D:\work\fastener-research\M2.3.5.1-countersunk-hex-socket-screws`

## Reference dimensions

| Property | Value |
|---|---:|
| Diameter / pitch | 6.0 / 1.0 mm |
| Nominal overall length | 20.0 mm, including head |
| Head diameter | 12.0 mm |
| Axial head height | 4.2 mm |
| Countersink included angle | 90° |
| Head junction diameter | 6.0 mm |
| Rim height | 1.2 mm |
| Socket WAF / depth | 4.0 / 2.2 mm |
| Socket bottom Z | −2.2 mm |
| Entrance diameter / depth | 4.8 / 0.4 mm |
| Tip chamfer | 0.7 mm at 45° |

Synthetic, non-normative.

## Coordinates and length semantics

Axis Z; **top mounting plane Z=0**; head extends negative Z; body farther negative; tip
Z=−20; overall length equals nominal 20. The head height is **not added** to nominal length.

| Region | Z |
|---|---|
| Head top | 0 |
| Rim | 0 .. −1.2 |
| Conical head | −1.2 .. −4.2 |
| Head/body junction | −4.2 |
| Helical body interval | −20 .. −4.2 |
| Thread construction length | 15.8 mm |
| Socket recess | −2.2 .. 0, empty |
| Socket bottom | −2.2 |
| Tip chamfer | −20 .. −19.3 |

The effective isolated helical length is `L − k = 15.8`, not the nominal 20.

## Architecture

New dedicated `geometry/helical/countersunk_bolt.py` because countersunk coordinates and
length semantics differ from ordinary headed screws. It was later extended to the remaining
countersunk drives (M2.3.5.2). It reuses:

- accepted `build_countersunk_fastener` Simplified mechanical head;
- accepted `build_helical_thread` and `_chamfer_body`;
- existing STEP/preview infrastructure.

No separate transition/connector is used: the accepted countersunk model has a sharp
cone/cylinder junction at Z=−4.2. The existing `socket_bolt.py` still rejects countersunk
forms. Cylindrical/button/flanged-button behavior is unchanged. No API/worker/cache/frontend
activation.

## Header preservation

The exact Z∈[−4.2,0] mechanical head/recess region is isolated from the Simplified model.
Detailed head volume is **302.478084 mm³**, matching Simplified/Visual within numerical
Boolean tolerance. Head diameter 12, height 4.2, 90° cone and junction diameter 6 are
preserved. The conical bearing surface is not altered.

## Socket

WAF 4.0, depth 2.2, bottom Z=−2.2, entrance 4.8/0.4, orientation and opening preserved. The
blind recess has no through-hole or unintended opening through the cone/rim. Material web
below the socket is 2.0 mm.

## Material separation

- Axis Z=−1.0: empty intended socket.
- Z=−2.5: material below recess.
- r=2.4, Z=−1.0: socket wall material.
- r=3.5, Z=−2.5: material between socket and cone.
- r=4.5, Z=−2.0: conical head material.
- r=5.5, Z=−0.5: rim material.
- r=6.3 outside head: empty.
- Z=−4.3: head/body junction material.
- Thread core and tip: material.

No strength claim.

## Helical construction

Refined-D, body-only length **15.8 mm**, interval −20..−4.2, canonical phase, 0.002 mm root
overlap, algorithm `M2.2.2-D1/E5-2`. Tip chamfer 0.7/45° removes **1.635942 mm³**;
rejected fragments 0.

## Integration

Body translated to the head/body junction and fused to the exact head. One valid solid/one
closed shell; continuous core; no connector, no thread through the conical bearing surface,
no inappropriate shoulder or internal partition.

## Primary result

- Volume **659.783468 mm³**; head 302.478084; body 357.305384.
- 36 faces / 94 edges / 61 vertices.
- STEP **996,819 bytes**, SHA-256
  `41e827d8e7da58f1cf456675c25dbd1f766c33af287f4a8b915f1fa8324fab3f`.
- STEP re-import 659.782693 mm³; compare pass.
- Preview 12,000 vertices / 13,126 triangles / 445,528 bytes; volume deviation 0.419%;
  zero boundary/non-manifold/winding/degenerate.
- Eight-angle lead **0.999961 mm**, RMS 0.000106.
- Construction ~9.4 s.

## Stages

A countersunk head 302.478084 mm³; C isolated body (15.8) 358.942536; D chamfered body
357.306595; H complete 659.783468. No connector stage exists.

## Representation comparison

| Representation | Total | Head region | Body region | STEP |
|---|---:|---:|---:|---:|
| Simplified | 744.953607 | 302.478085 | 442.475523 | 45,956 |
| Visual | 665.196660 | 302.478085 | 362.718575 | 197,958 |
| **Detailed** | **659.783468** | **302.478084** | **357.305384** | **996,819** |

Head region uses the common Z∈[−4.2,0] interval. Head volume matches within numerical
Boolean tolerance; head diameter, height, 90° cone and socket are shared.

## Additional specimen

M6/P1×12 full (body 7.8 mm) passes native/STEP/preview:

- volume **478.032757 mm³**; 28 faces;
- STEP 671,571 bytes;
- SHA-256 `e3ebc134b2737a7b1fa4df58fe95f20fb011c570fc6f074d5e5009c1b1792ddf`;
- preview pass; construction ~9.0 s.

## Cross-kernel status

Independent SolidWorks acceptance is pending. OpenCASCADE/STEP/preview success does not
establish interoperability; no universal countersunk support.

## Tests

Nine new countersunk CAD tests. Backend **1004 passed**; infrastructure **502**; CadQuery
**502**; frontend **132** with actual mesh.

## Limitations

- Internal-hex countersunk full only; slotted/Phillips/Pozidriv/hexalobular, countersunk
  partial and other countersunk forms are out of scope.
- No strength/ISO/DIN claim; cross-kernel pending.
- Detailed remains unavailable through the application.
- Do not add head height to nominal length; do not extend thread through the cone.

## Proposed M2.3.5.2

Add the remaining countersunk drive forms sharing the same body-only helical integration.
Do not reopen termination/E5 research.
