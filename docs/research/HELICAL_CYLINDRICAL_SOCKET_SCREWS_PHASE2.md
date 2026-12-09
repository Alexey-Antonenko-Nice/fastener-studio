# Cylindrical-head hex socket screws with genuine helical threads

- **Status:** M6/P1×20 full cylindrical socket is fully accepted in independent SolidWorks.
  This is a bounded synthetic reference domain, not universal socket-screw support. Public
  Detailed remains unsupported.
- **Reference:** SYNTH 9070:2026, `synth-socket-9070` rev `2026-12-02.1`,
  M6/P1 ×20 full, cylindrical head, internal hex socket, refined D.
- **Evidence:** `D:\work\fastener-research\M2.3.4.1-cylindrical-socket-screws`

## Reference dimensions

| Property | Value |
|---|---:|
| Diameter / pitch / length | 6.0 / 1.0 / 20.0 mm |
| Thread coverage | full |
| Head diameter / height | 10.0 / 6.0 mm |
| Socket across flats / depth | 5.0 / 3.0 mm |
| Socket bottom Z | 3.0 mm |
| Socket entrance diameter / depth | 6.2 / 0.4 mm |
| Head lower chamfer | 0.3 axial / 0.3 radial |
| Head top chamfer | 0.5 axial / 0.5 radial |
| Under-head transition radius | 0.25 mm |
| End chamfer | 0.8 mm at 40° |
| Overall length | 26.0 mm |

Synthetic, non-normative dataset.

## Architecture

New isolated entry point:
`geometry/helical/socket_bolt.py`, later extended narrowly for the standard button head (M2.3.4.2) and flanged button head
(M2.3.4.3). The cylindrical reference here is unchanged.

It reuses:

- the accepted simplified socket-head construction to obtain the exact head/recess region
  Z≥0 (no new socket algorithm);
- the accepted `build_helical_thread`;
- `_chamfer_body` and `_make_connector` from the complete-bolt integration;
- existing STEP and preview infrastructure.

The ordinary and flanged modules are unchanged. No application API, worker, cache, preview
activation or frontend wiring.

## Coordinates and regions

Axis Z; bearing plane Z=0; head +Z; body −Z; tip Z=−20; head top Z=6.

| Region | Z |
|---|---|
| Head | 0 .. 6 |
| Socket recess | 3 .. 6 (empty, opens at top) |
| Socket bottom | 3.0 |
| Under-head transition | −0.25 .. 0 |
| Threaded body | −20 .. 0 full |
| End chamfer | −20 .. −19.2 |

## Socket preservation and material separation

The head/recess region is exactly the accepted Simplified head region and has the same
volume in Simplified, Visual and Detailed: **399.721603 mm³**. The socket is empty at the
axis and above its planar bottom; material remains below Z=3 and around the socket walls.
No through-hole is present.

Independent classification:
- axis at Z=4.5 and 3.2: empty (intended socket);
- Z=2.9 below recess: material;
- head wall at r=3, Z=4: material;
- outside head r=5.2: empty;
- threaded core Z=−10: material.

## Helical body and integration

Accepted refined-D thread L=20 with canonical phase; 0.002 mm root overlap; tip chamfer
0.8 mm/40° removes 1.744116 mm³ intentionally, no fragments. The body is fused to the
under-head connector and the exact socket head. One valid solid/closed shell; core
continuous; no external shoulder beyond the head/transition envelope.

## Primary verified result

- Volume **854.164415 mm³**; Simplified 960.781986; Visual 865.073649.
- Head region 399.721603 mm³; body remainder 454.442812 mm³.
- 41 faces / 108 edges / 71 vertices.
- STEP **1,188,596 bytes**, SHA-256
  `3b6d21e1097352c8accc91a02d544a3e70856d81dd2ca883f73ef44279c3cb48`.
- STEP re-import 854.164570 mm³; compare pass.
- Preview 16,678 vertices / 18,908 triangles / 627,184 bytes;
  volume deviation 0.509%; zero boundary/non-manifold/winding/degenerate.
- Eight-angle lead **0.999947 mm**, RMS 0.000256.
- Construction ~10 s.

## Stages

A head with recess 399.721603 mm³; C isolated thread 454.331769; D chamfered 452.587653;
F thread+connector 454.440518; H complete 854.164415. All are valid one-shell solids.
The socket is part of the head before final fusion; no separate post-assembly cut is used.

## Cross-kernel status

**Fully accepted for the tested reference.** The M6/P1×20 cylindrical socket passed
independent SolidWorks acceptance. This is not a universal socket-screw claim; untested
sizes, lengths and forms remain unverified.

## Additional specimen

No additional fully threaded M6 socket length exists in the accepted dataset. M5 full lacks
a resolved under-head transition; M6×30 is partial and out of scope. No additional specimen
was generated.

## Tests

Nine new CAD tests cover dataset/dimensions, envelope, head/socket preservation, cavity and
material below, genuine grooves, STEP round-trip, preview boundary absence, partial rejection
and unsupported button head. Backend suite after the later button/flanged-button tests: **995 passed**; infrastructure 502; CadQuery 493; frontend 132 with actual mesh. The cylindrical reference itself remains unchanged.

## Limitations

- Full thread coverage only; partially threaded socket screws out of scope.
- Cylindrical head/internal hex only; button/flanged button/countersunk out of scope.
- No strength certification, functional engagement or ISO/DIN conformity.
- Cross-kernel acceptance is limited to the tested M6/P1×20 cylindrical reference.
- Detailed remains unavailable through the application API, worker, cache, preview endpoint
  and frontend.

## Proposed M2.3.4.2

Button-head socket screw integration, preserving this cylindrical reference and the ordinary/
flanged supported-domain limits. Do not reopen deferred termination/E5 research.
