# Countersunk remaining drive forms with genuine helical threads

- **Status:** M6/P1×20 full slotted, Phillips-style, Pozidriv-style and hexalobular
  references are fully accepted in independent SolidWorks, each after six manual checks
  (24/24 total). M2.3.5 is complete for all five existing countersunk drive forms within the
  tested synthetic reference domain. Public Detailed remains unsupported.
- **Reference dataset:** `synth-countersunk-9077`, revision `2026-12-03.2`,
  `SYNTH 9077:2026`, M6/P1 ×20 full, refined D, for all four forms.
- **Evidence:** `D:\work\fastener-research\M2.3.5.2-countersunk-drive-forms`

## Selected references and dimensions

Common mechanical head: diameter **12.0**, axial height **4.2**, countersunk **90°**,
junction diameter **6.0**, rim **1.2**, overall **20.0 including head**, body-only helical
length **15.8**, tip chamfer **0.7/45°**.

| Drive | Drive dimensions |
|---|---|
| Slotted | slot width 1.6, slot length 12.8, depth 1.8 |
| Phillips-style | recess diameter 8.0, arm width 1.8, bottom diameter 4.5, depth 1.8, taper 20° |
| Pozidriv-style | Phillips values plus secondary span 7.0, width 0.8, depth 0.6 |
| Hexalobular | major 5.0, minor 4.0, WAF 4.0, depth 2.2 |

Synthetic, non-normative; no Philips/Pozidriv/Torx/ISO conformity claimed.

## Architecture

`countersunk_bolt.py` now dispatches all five accepted countersunk drives to the existing
Simplified mechanical head/recess generator, then reuses the shared body-only helical
generator and chamfer helper. No drive algorithm was duplicated or redesigned. The
`socket_bolt.py` entry point still rejects countersunk forms. Internal-hex behavior is
unchanged.

## Coordinates and helical intervals

Top plane Z=0; head negative; tip Z=−20; nominal length includes head. Head interval
[−4.2,0]; body/helical interval [−20,−4.2], length 15.8. Socket bottoms:

- Slotted/Phillips/Pozidriv: −1.8, web 2.4 mm.
- Hexalobular: −2.2, web 2.0 mm.

## Drive preservation

- Slotted: 1.6×12.8 open-ended slot; perimeter openings intended; one closed B-rep shell.
- Phillips-style: accepted cross cutter, taper and bottom; no redesign.
- Pozidriv-style: accepted secondary features preserved; 61 faces versus 45 for Phillips and
  lower volume, confirming the secondary cuts remain.
- Hexalobular: accepted 72-point six-lobe approximation retained; 101 faces; no new profile.

## Results matrix

| Drive | Volume | Head volume | Faces | STEP bytes | Preview | SolidWorks |
|---|---:|---:|---:|---:|---|---|
| Slotted | 657.062925 | 299.757660 | 33 | 987,009 | pass | **accepted** |
| Phillips-style | 659.527335 | 302.222639 | 45 | 1,027,770 | pass | **accepted** |
| Pozidriv-style | 655.532386 | 298.228578 | 61 | 1,102,195 | pass | **accepted** |
| Hexalobular | 655.808180 | 298.505234 | 101 | 1,249,594 | pass | **accepted** |

All are one valid solid/one closed shell, overall 20, tip −20, head/collar 12×4.2, one
`CONE` bearing surface. Preview has zero boundary/non-manifold/winding/degenerate defects.

Representation totals:

| Drive | Simplified | Visual | Detailed |
|---|---:|---:|---:|
| Slotted | 742.233183 | 662.476236 | 657.062925 |
| Phillips | 744.698162 | 664.941215 | 659.527335 |
| Pozidriv | 740.704101 | 660.947153 | 655.532386 |
| Hexalobular | 740.980757 | 661.223809 | 655.808180 |

Head-region volumes match the corresponding Simplified/Visual geometry within Boolean
tolerance.

## STEP and preview

All four complete STEP files are B-rep, re-import/compare pass, and retain the conical head
and drive. Preview sizes are consistent with indexed-mesh-v1; no mesh repair.

## Lead and phase

All four share the identical 15.8 mm isolated helical body construction. The inherited
eight-angle measurement from M2.3.5.1 is lead **0.999961 mm**, RMS 0.000106, right-hand. It is
recorded as inherited shared-body metrology, not a new per-drive measurement.

## Material separation

Axis is empty for every intended recess; material is present at Z=−2.6 below all recesses,
at the cone r=4.5/Z=−2.0, at the junction and along the threaded core and tip. Slotted lateral
openings at x=±5, Z=−0.5 are intended and do not open the shell. No strength claim.

## Failure register

No drive-form construction, STEP or preview failure in this bounded matrix. No additional
lengths were attempted. All four references are independently accepted in SolidWorks.

## Tests

Eight new tests (four parametrized drive references plus slotted opening, Pozidriv secondary
features, hexalobular profile and partial rejection). Internal-hex regressions retained.
Backend **1012 passed**; infrastructure **502**; CadQuery **510**; frontend **132** with
actual mesh.

## Limitations

- Only M6/P1×20 full per drive; no additional lengths.
- Only these synthetic drive approximations; no normative conformity or driver
  compatibility claim.
- Cross-kernel acceptance is limited to the tested M6/P1×20 references and the separately
  accepted internal-hex M6×20/M6×12 references.
- Detailed remains unavailable through the application.

## Proposed M2.3.6

Set-screw integration, keeping these countersunk results as a separate verified family until
manual acceptance is complete.
