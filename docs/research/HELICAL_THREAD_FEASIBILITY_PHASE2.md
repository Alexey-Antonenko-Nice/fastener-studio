# Helical thread feasibility — phase 2 research

- **Status:** research complete; Detailed remains unavailable
- **Branch:** `research/helical-threads`
- **Baseline:** `cccd94c5d24dd0ac383df9cb9eea2bf18589ac0c`
- **Evidence:** `D:\work\fastener-research\M2.1.1-helical-feasibility`

## Objective

Reopen genuine external helical B-rep construction research using the accepted prototype
as an unchanged foundation. This milestone does not activate Detailed threads, does not
modify Simplified or Visual geometry, and makes no normative or manufacturing claim.

## Previous findings

The closed M1.4.3.1 research rejected subtractive sweep (A), additive sweep (B), global
smooth loft (C) and controlled sweep (E). Direct independent B-spline surfaces (D) produced
the only physically useful trimmed specimens but did not establish complete-fastener or
M4 full-length reliability. Historical scripts and STEP samples were recovered; the
complete-fastener and exact M4 evidence remain missing.

## Mathematical assumptions

For nominal diameter `d`, pitch `P`, single-start right-hand thread and lead = `P`:

- `H = sqrt(3) P / 2`
- `d2 = d - 3H/4`
- `D1 = d - 5H/4`
- `d3 = d - 17H/12`

The researched external axial profile uses major diameter `d`, width `P/8` at the flat
crest, width `P/6` at the flat root, flank width `17P/48` each, radial depth `17H/24`,
root diameter `d3` and a 60° included flank angle. The synthetic M6/P1 values are
crest 0.125 mm, root 0.166667 mm, flank 0.354167 mm and depth 0.613435 mm. Widths sum to
one pitch and the flank crosses `d2` at `P/2`.

## Investigated approaches and actual results

| Approach | Result | Decision |
|---|---|---|
| A — subtractive sweep | M6×1 valid cylinder without thread; M6×20 `Bnd_Box is void` | rejected |
| B — additive sweep | M6×1 overhang to +2.833 mm for L=1; M6×20 `Bnd_Box is void` | rejected |
| C — periodic one-pitch direct blocks | M6×20 122 faces, 5.21 MB, 9.34 s; M10/P1 and M16/P2 fallback valid | promising, limited |
| D — direct axial-profile B-spline surfaces + overlength/trim | M6×20 27 faces, 1.08 MB, 5.21 s, one solid; M3/M4/M8/M10P1.5 valid; fractional 5–20 mm valid | **recommended with limits** |

D M6×20 B-rep volume is 453.427 mm³ versus 454.562 analytic (-0.25%); mesh 451.834
(-0.60%). Independent one-pitch measurement: crest 6.000061, root 4.773178 (expected
4.773131), lead 1.00253 mm, flank 59.17° (nominal 60°). STEP round-trip is exact within
1e-3 mm bbox and 1e-5 relative volume. Preview: 15,024 vertices, 16,164 triangles,
554,560 bytes and 12.47 s; all preview limits satisfied.

D fails for M10/P1 and M16/P2 at the tested station density (4 free edges); higher
density makes them valid but outside the 15 s target or 120 s timeout. C is the reliability
fallback but has 4–5× the face count and 5.2–7.8 MB STEP files, and fractional-phase
handling is not implemented.

## Rejected techniques

A and B are rejected for the measured reasons above; the new profile did not remove
their sweep/frame/boolean failure. Historical global loft and controlled sweep remain
rejected. No candidate is accepted for production.

## Recommended construction direction

Proceed to a focused M2.1.2 development effort around **D: direct axial-profile
B-spline surfaces with overlength integer-turn construction and planar trimming**.
Use C periodic assembly only as a reliability fallback for long fine-pitch cases while
D termination is stabilized. Complete-fastener integration, runout/chamfer policy,
internal threads, metrology and manual SolidWorks acceptance remain open.

## Remaining uncertainties

Station-density termination for long fine pitches; integration with head/transition/
shank; internal thread and engagement; production runout; B-spline editability in CAD;
manual CAD/LibreCAD inspection; no ISO/DIN or manufacturing claim.

## Proposed next milestone

M2.1.2 should stabilize D termination and fractional trimming, integrate one controlled
external-thread fastener without changing existing Simplified/Visual generators, and
obtain manual SolidWorks acceptance before any Detailed API exposure.

Detailed threads remain unsupported. No application, API, cache, worker, preview,
resource-limit or production-eligibility change was made.
