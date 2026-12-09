# Button-head hex socket screws with genuine helical threads

- **Status:** M6/P1×20 and M6/P1×16 standard button-head full-thread references are fully
  accepted in independent SolidWorks, including all thirteen manual checks. This is a
  bounded synthetic reference domain, not universal button-head support. Public Detailed
  remains unsupported.
- **Reference:** SYNTH 9095:2026, `synth-button-9095` rev `2026-12-05.6`,
  M6/P1 ×20 full, standard non-flanged button head, internal hex, refined D.
- **Evidence:** `D:\work\fastener-research\M2.3.4.2-button-head-socket-screws`

## Reference dimensions

| Property | Value |
|---|---:|
| Diameter / pitch / length | 6.0 / 1.0 / 20.0 mm |
| Head diameter / height | 10.5 / 3.5 mm |
| Button rim height | 0.5 mm |
| Top plateau diameter | 6.2 mm |
| Socket across flats / depth | 4.0 / 2.4 mm |
| Socket bottom Z | 1.1 mm |
| Socket entrance diameter / depth | 5.0 / 0.35 mm |
| Under-head transition radius | 0.3 mm |
| End chamfer | 0.6 mm at 45° |
| Overall length | 23.5 mm |

Synthetic, non-normative dataset. The accepted historical dimensions are confirmed by the
current fixture; no dimension was overridden.

## Architecture

The existing isolated `geometry/helical/socket_bolt.py` entry point was extended narrowly:

- cylindrical head still uses the accepted `build_socket_head_fastener`;
- standard and flanged button heads use the accepted `build_button_head_fastener`;
- both obtain the exact Z≥0 mechanical head/recess region from the Simplified generator;
- the same helical body, chamfer and connector helpers are reused.

No crown or socket algorithm was reimplemented. No application API/worker/cache/frontend/
preview activation. Cylindrical behavior is unchanged.

## Elliptical crown preservation

The head is the accepted analytical button-head construction: cylindrical rim, one exact
revolved elliptical arc, flat plateau, and internal hex socket. The crown is a single
`REVOLUTION` surface, not a sampled/conical/spherical approximation. Native surface type and
face count are preserved. No curvature/tangency claim beyond the accepted construction.

## Coordinates and regions

Axis Z; bearing plane Z=0; head +Z; body −Z; tip Z=−20; head top Z=3.5.

| Region | Z |
|---|---|
| Head | 0 .. 3.5 |
| Socket recess | 1.1 .. 3.5, empty, opens at top |
| Socket bottom | 1.1 |
| Under-head transition | −0.3 .. 0 |
| Threaded body | −20 .. 0 full |
| End chamfer | −20 .. −19.4 |

## Socket and material separation

The head/recess region is exactly shared with Simplified and Visual:
**227.504945 mm³**.

- Socket empty at axis Z=2.5 and Z=1.2.
- Material below recess at Z=1.0.
- Socket wall material at r=2.7, Z=2.5.
- Material between socket and crown at r=3.0, Z=1.5.
- Curved crown material at r=3.5, Z=3.0.
- Outside head empty; threaded core material.

The nominal axial web below the socket is 3.5−2.4=**1.1 mm**, confirmed by classification.
No through-hole, unintended crown opening or entrance shoulder.

## Helical body and integration

Refined-D full thread L=20, canonical phase, 0.002 mm root overlap, tip chamfer 0.6 mm/45°
removing 1.090429 mm³ intentionally with no fragments. Head, connector and body fuse to one
valid solid/closed shell; continuous core; no external shoulder beyond the transition.

## Primary result

- Volume **682.999717 mm³**; Simplified 790.197093; Visual 689.171626.
- Head 227.504945; body remainder 455.494772.
- 43 faces / 115 edges / 76 vertices.
- STEP **1,248,634 bytes**, SHA-256
  `81e8cc20a97898a04f3c6c40826316a7f85d51eac87de0fb6a6d169034f263e6`.
- STEP re-import 682.999754 mm³; compare pass.
- Preview 16,215 vertices / 18,582 triangles / 612,160 bytes; volume deviation 0.860%;
  zero boundary/non-manifold/winding/degenerate.
- Eight-angle lead **0.999947 mm**, RMS 0.000256.
- Construction ~14 s.

## Stages

A button head with socket 227.504945 mm³; C isolated thread 454.331769; D chamfered
453.241339; F thread+connector 455.493242; H complete 682.999717. All one valid solid/shell.

## Additional specimen — accepted

M6/P1×16 full is independently accepted and passes native/STEP/preview: 592.145459 mm³, 40 faces, STEP
1,131,913 bytes, SHA-256 `fb5ff71808c699df55f5cdbf9fe86c4ad5e0bcb371e6efa76545f94554f96afa`.
Construction took ~23 s, above the 15 s preferred target but well below the 120 s limit.

M6/P1×25 full was not constructible: the existing isolated helical generator rejected its
axial envelope. No integration artifact was produced; the existing generator was not
modified. This remains in the deferred isolated-helical research inventory, not a
button-head integration defect and not worked around.

## Cross-kernel status

**Fully accepted for the tested references.** The user independently accepted both M6/P1×20
and M6/P1×16 in SolidWorks, including all thirteen manual acceptance checks: one genuine
solid, positive mass, correct lengths, head dimensions, smooth elliptical crown, rim and
plateau, recess, entrance/bottom, material below/around recess, bearing/transition, genuine
thread, tip chamfer and representation equivalence. This is not a universal button-head
claim; untested head sizes, lengths and configurations remain unverified.

## Tests

Nine new button-head CAD tests plus the existing cylindrical socket suite: 18 targeted tests
pass. Backend suite after the later flanged-button tests: **995 passed**; infrastructure **502**;
CadQuery **493**; frontend **132** with actual mesh. The standard button reference itself is
unchanged.

## Limitations

- Standard non-flanged button head only; flanged button, countersunk and partial coverage
  excluded.
- Full thread only; internal threads out of scope.
- M6×25 full remains deferred due to the pre-existing isolated-helical axial-envelope
  limitation.
- No strength/ISO/DIN claim. Cross-kernel acceptance is limited to the tested M6×20 and
  M6×16 references.
- Detailed remains unavailable through the application.

## Proposed M2.3.4.3

Flanged button-head socket screw integration, preserving the standard button and cylindrical
references. Do not reopen deferred termination/E5 research.
