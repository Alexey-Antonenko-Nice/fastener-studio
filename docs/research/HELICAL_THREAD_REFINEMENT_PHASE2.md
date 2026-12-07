# Helical thread refinement — phase 2 research

- **Status:** research complete; Detailed remains unavailable
- **Branch:** `research/helical-threads`
- **Observed baseline:** `cccd94c5d24dd0ac383df9cb9eea2bf18589ac0c` (M2.1.1
  documentation was uncommitted in the checkout; no hash was invented)
- **Evidence:** `D:\work\fastener-research\M2.1.2-helical-refinement`

## Objective

Refine the M2.1.1 direct axial-profile B-rep construction: validate metrology, diagnose
the systematic volume deficit and long-specimen free edges, refine Method D, introduce
multi-pitch Method E blocks, and recommend a bounded strategy. Detailed is not exposed.

## Validated metrology

Independent B-rep sections (601 samples/edge, radial planes) measured refined D M6×1:

- crest diameter 6.000000 mm, root diameter 4.773131 mm;
- crest width 0.125000 mm, root width 0.168684 mm, pitch-diameter thickness
  0.498781 mm;
- flank slope 1.737698, included angle 59.84°;
- orthogonal-quarter-turn lead 1.0000 mm.

The earlier 59.17° measurement was caused by the 0.010 mm root overlap truncating the
lower flank, not by a 60° construction error. The 0.002 mm overlap retained for stable
fusion adds about 0.002 mm to the measured root flat. Eight-angle phase fitting was
attempted; 45°/315° one-pitch crests are clipped by the terminal planes, so the reliable
orthogonal phases are reported and the limitation is explicit.

## Analytical volume and error cause

Ideal periodic volume:

`V = π L/P [wc R² + wr r² + 2(wf/3)(R² + Rr + r²)]`

M6/P1×20 = 454.5622436 mm³. The M2.1.1 -0.25% deficit was caused principally by the
0.010 mm root overlap truncating the lower flank; station density 8–48 changed the error
by less than 0.005 percentage points. Reducing the overlap to 0.002 mm gives:

| Specimen | Error |
|---|---:|
| M3/P0.5×6 | -0.0998% |
| M4/P0.7×10 | -0.0781% |
| M6/P1×20 | -0.0507% |
| M8/P1.25×25 | -0.0348% |
| M10/P1.5×30 | -0.0275% |
| M10/P1×30 E5 | -0.0227% |
| M16/P2×50 E5 | -0.0222% |

M3 is at the 0.1% target boundary. No tolerance was loosened.

## Long-specimen failure

M10/P1×30 and M16/P2×50 fail at sewing with four free edges. These are longitudinal
root/flank boundary pairs, not caps. Sewing tolerances 1e-5–1e-3 mm do not close them;
station density is non-monotonic (24/32 fail, 8/12/16/48 pass). The cause is independent
root/flank boundary approximation over many turns. Short blocks of 1–10 pitches sew with
zero free edges.

## Refined Method D

Same direct axial-profile surfaces and trim, with 0.002 mm root overlap:

| Specimen | Time | Faces | STEP | Volume error |
|---|---:|---:|---:|---:|
| M3/P0.5×6 | 3.20 s | 19 | 815,033 B | -0.0998% |
| M4/P0.7×10 | 3.44 s | 20 | 876,328 B | -0.0781% |
| M6/P1×20 | 5.60 s | 27 | 1,120,433 B | -0.0507% |
| M8/P1.25×25 | 4.13 s | 27 | 1,005,771 B | -0.0348% |
| M10/P1.5×30 | 4.14 s | 27 | 1,045,488 B | -0.0275% |

All one valid solid and exact round-trip. M10/P1 and M16/P2 full-length D still fail.

## Method E

Multi-pitch direct blocks. E2 is rejected (block trim overhang 0.35359 mm for a 2 mm
block). E4 is rejected (assembly did not produce the full length). E5/E10 results:

- M6×20 E10: 7.13 s, 48 faces, 1.55 MB, -0.0492%, pass.
- M6×20 E5: 3.60 s, 42 faces, 2.29 MB, -0.0487%, pass but over 2 MiB.
- M10/P1×30 E5: 5.07 s, 62 faces, 2.96 MB, -0.0227%, pass.
- M10/P1×30 E10: 20.82 s, 166 faces, 12.03 MB, **STEP re-import invalid**.
- M16/P2×50 E5: 5.90 s, 92 faces, 5.09 MB, -0.0222%, pass.

E5 consumes block end caps at M10/M16 (2 plane faces) and is one valid solid. E10 M6 has
18 plane faces; no seam-free claim is made.

## Fractional lengths

Refined D M6 5.0/5.25/5.5/5.75/10/20 mm: all exact, one solid, errors -0.0487% to
-0.0512%, STEP 0.57–1.12 MB, all round-trip. Extended M3×5.25, M8×20.5, M10×25.25 and
M16×40.5 are valid with exact lengths. Method E fractional trimming was not implemented.

## Recommended direction

Refined Method D for M3–M10/P1.5 and fractional lengths; Method E5 as the bounded fallback
for M10/P1×30 and M16/P2×50. No automatic routing. Remaining work: shared-boundary
construction, E5 STEP-size reduction, E10 re-import, fractional E, complete-fastener
integration, runout/chamfer and internal threads. Manual SolidWorks acceptance is required.

Detailed remains unsupported. No production-facing code, fixture, API, worker, cache,
preview, frontend or resource-limit change was made.
