# M6/P1 boundary-section check of the overlap control

- **Status:** M2.5.5 boundary section complete for one pose/plane.
- **Baseline:** `0718357bd3e7883a521b689f530852022137a60c`.
- **Pose:** bolt identity; nut Z=−9.9375 mm, rotation232.5°; plane assembly Z=−7.4375 mm.
- Inputs: bolt `0253c483…`, clearance `a193364f…`, overlap rev2 `2da3690e…`.

## Method

Each finished STEP was sectioned independently with the plane. Section edges were connected into
closed wires at1e−6 mm; no open contours or repairs occurred. Nut material is the outer hex face
cut by the bore hole. Planar face intersection gives the shared area, independent of the earlier
point classifier and whole-solid Boolean (though both use OCCT).

## Contour and area results

| Component | Edges | Closed wires | Open | Wire areas (mm²) | Material (mm²) |
|---|---:|---:|---:|---|---:|
| Bolt | 4 | 1 | 0 | 22.718231 | 22.718231 |
| Clearance nut | 10 | 2 | 0 | 86.602540 outer; 23.455799 bore | 63.147030 |
| Overlap rev2 | 11 | 2 | 0 | 86.602540 outer; 22.440852 bore | 64.160536 |

Shared planar area:

| Pair | Exact shared area (mm²) |
|---|---:|
| Bolt vs clearance | **0.000000** |
| Bolt vs overlap rev2 | **0.396848079** |

Chord sensitivity for overlap: 0.005 mm→0.400290; 0.001→0.398465; 0.0002→0.397225 mm². It converges
toward exact0.396848. Clearance remains0 at all tolerances.

Earlier point-classifier estimate was0.557675 mm²; boundary exact is0.396848 mm², lower by
0.160827 mm² (−28.84%).

## Evidence

- `plots/clearance-section.png`, `plots/overlap-section.png`
- `sections/*-material.step`, `sections/overlap-shared.step`
- `raw/*-section-edges.brep`, `contours.json`
- `results.json`, `tolerance.json`
- Scripts: `boundary_check.py`, `tolerance_plot.py`, `raw_contours.py`

## Conclusion

At this plane the boundary evidence **supports local section overlap** for overlap rev2, with a
closed0.396848 mm² shared region; clearance has zero. This is a single-plane 2D result only. It does
not establish a 3D overlap volume, continuous engagement, manufacturing tolerance or design fit.
The earlier whole-solid Boolean returning empty while this planar boundary intersection is nonzero
remains an explicit kernel-level disagreement.
