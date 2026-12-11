# Internal helical integration regression — Phase 2 audit

- **Status:** M2.4.6 audit complete; seven accepted internal configurations regenerated and
  revalidated. Three fresh representative artifacts were subsequently accepted 3/3 in SolidWorks.
- **Baseline:** `f8e2882631fdc1d73413a4a160b35198c4d525e5`.
- **Scope:** audit/regression/bounded metrology only. No geometry, tests, dependencies or
  application contracts changed.

## Accepted internal inventory

| Variant | Reference | Height | Historical native volume | Faces |
|---|---|---:|---:|---:|
| Normal | M3/P0.5 | 2.4 | 47.566969 | 34 |
| Normal | M6/P1 | 5.0 | 314.996679 | 35 |
| Normal | M8/P1.25 | 6.5 | 676.144534 | 35 |
| Thin | M3/P0.5 | 1.8 | 35.289122 | 32 |
| Thin | M6/P1 | 3.0 | 187.686325 | 31 |
| Smooth flanged | M4/P0.7 | 6.0 | 248.989340 | 38 |
| Smooth flanged | M6/P1 | 8.0 | 626.496305 | 37 |

All seven historical STEP artifacts are present, SHA-256 match original acceptance records,
re-import as one valid solid/closed shell, and pass current preview validation.

## Fresh regeneration

All seven fresh native/STEP builds succeeded with the current committed implementation,
default 1.0 mm overlength, full mechanical interval and canonical phase.

- Native volume differences vs historical STEP re-import: ≤3.3e−4 mm³, relative ≤1.04e−6.
- Faces/edges/vertices identical for all seven.
- Fresh STEP compare/preview pass; historical/fresh preview V/T/bytes identical.
- Fresh STEP hashes differ because of serialization/order; geometry remains consistent at the
  audited metrics, but complete geometric equivalence is **not established**.

## Catalogue coverage

Live development internal catalogue, deduplicated by `(dataset, variant, D, P, resolved height)`:

- **23** resolved internal mechanical configurations.
- **8 normal**, **8 thin**, **7 smooth flanged**.
- **23** distinct full-cavity signatures `(D,P,height)`.
- **7 accepted**, **2 failed**, **14 untested**.
- Reference-level threaded variant coverage 21/21.

No prior internal catalogue count was established in M1.7.1/M2.3.7; 23 is the current count, not
a reconciliation of an old internal number. Catalogue enumeration is not generation coverage.

## Cavity and accounting

Cavity-tool deviations remain −0.044% to −0.087%, all below0.1%. Runtime accounting criterion
unchanged. Accepted residuals and threshold utilization:

| Ref | Residual | Threshold | Utilization |
|---|---:|---:|---:|
| Normal M3 | −0.000131 | 0.000476 | 27.6% |
| Normal M6 | +0.001876 | 0.003150 | 59.5% |
| Normal M8 | +0.002112 | 0.006761 | 31.2% |
| Thin M3 | −0.000014 | 0.000353 | 3.9% |
| Thin M6 | +0.000393 | 0.001877 | 21.0% |
| Flanged M4 | +0.000105 | 0.002490 | 4.2% |
| Flanged M6 | +0.000162 | 0.006265 | 2.6% |

Removed and independent overlap are distinct columns in `volume.md`. No exact Boolean equality
or cause of residuals is claimed.

## M8 failures preserved

1. **M8 thin ×4**: final material-volume accounting; residual+0.004612 vs permitted0.004136;
   native validity/envelope passed; STEP/preview not performed.
2. **M8 flanged**: final cavity-subtraction native B-rep validity
   (`InvalidGeometry: Detailed nut is not a valid B-rep.`); cavity accuracy −0.0190%; accounting/
   STEP/preview not performed.

Distinct stages; causes unestablished. Entrance hypothesis for flanged M8 (7.4<D8 vs successful
M6/M4 entrances >D) remains untested and is not an accepted cause.

## M4/P0.7 lead finding

Bounded boundary-tracking on original and fresh M4, three radii/start intervals, axial step0.0875,
angular boundary0.25°:

- lead **0.699985–0.700025 mm**;
- deviation from0.7 ≤0.000025 mm;
- RMS0.093–0.139°, max0.293°;
- original/fresh common series identical at displayed precision;
- M6/P1 positive control1.000020;
- smooth-bore and Visual annular-groove negative controls show no helical progression.

**Disposition A:** independently measured lead consistent with nominal pitch within justified
±0.0001 mm uncertainty. Historical unreliable axial-period mean0.687455 is not accepted.

## Metrology inventory

- Final-material major/minor: coarse sampled ranges only.
- Final effective pitch, crest/root widths, flank angle, pitch-line thickness, global minimum
  wall: unestablished on complete nuts.
- Isolated M2.4.2 cavity profile remains distinct and is not transferred.
- M4 lead now established; other per-nut lead evidence remains partial.

## Tests/environment

- Full1085 passed; infrastructure523, 562 deselected; CAD562; frontend131+1 skip; mesh132/132.
- No new tests for this audit.
- Environment `D:\work\fv-repair`, Python3.13.7, CadQuery2.8.0, OCP7.9.3.1.1; ordinary `.venv`
  OCP CRC error remains. No dependency version changed.

## Application isolation

No public Detailed activation. Internal builders are exported only from `geometry.helical`; no
generation/API/worker/cache/preview/frontend import. No eligibility/contract change.

## Renewed SolidWorks acceptance

Alexey independently inspected the three fresh artifacts in SolidWorks on 11 December 2026 and
accepted all three: **3/3**, observation “No issues. Everything looks fine.”

| Fresh specimen | SHA-256 | Result |
|---|---|---|
| normal-M6-P1 | `0f50dc1afc882ee07066de83cce6fa8bd85fb552c510253459b911f8cef03930` | accepted |
| thin-M3-P0.5 | `a701454cff921f1d64aace20d39a0ef3ce561bc5d6a12ae7ca92e7f43fe86a65` | accepted |
| flanged-M4-P0.7 | `002cc40d77d1143fac717f8eeac95f7669cb05fabc2abf83fa4f8cd4333d66b3` | accepted |

No separate SolidWorks numerical measurements were reported. Volumes and M4 lead remain
automated-audit findings. The other four fresh artifacts were not selected for renewed manual
review.

## Disposition

1. Automated regression: **7/7 checked, 0 failures/inconclusive comparisons/missing refs** among
   accepted configurations; historical integrity pass.
2. M4 lead: **A**, 0.699985–0.700025 mm.
3. Historical acceptance: seven historical artifacts retain accepted identities.
4. Renewed verification: normal M6, thin M3 and flanged M4 fresh artifacts **accepted 3/3**
   (Alexey, SolidWorks, 11 December 2026; “No issues. Everything looks fine.”). Historical seven
   remain separately accepted.

## M2.5 prerequisites

Suitable external/internal reference pairs: external M6/P1 + normal/flanged M6; external M8/P1.25 +
normal M8; external M3/P0.5 + thin M3. Before engagement: define clearance/tolerance basis, phase
alignment, cross-kernel evidence, complete final profile metrology and explicit fit criteria.
No engagement experiment started.
