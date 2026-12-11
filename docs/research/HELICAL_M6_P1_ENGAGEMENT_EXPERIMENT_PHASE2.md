# M6/P1 bounded engagement experiment — M2.5.2 closeout

**Disposition:** sampled evidence only; some refinement children remain unresolved. No design-fit
or continuous-travel conclusion follows. The [M2.5.1 specification](HELICAL_M6_P1_ENGAGEMENT_SPEC_PHASE2.md)
and its decision table remain unchanged. The experiment is based on repository HEAD
`adf5124b42c03c41184984334e40808c4e19ccfb`; the specification's own baseline is
`457a676575f490900c91cf8a77d9d40e96943b8f`.

The bolt and nut STEP SHA-256 hashes were rechecked as
`0253c483439d3cd3f0899a2c3a6057f96dbec6b1718682652d48081a9e030a81` and
`0f50dc1afc882ee07066de83cce6fa8bd85fb552c510253459b911f8cef03930`. Nominal phase remains
210°, with `Rz(210° + 360°s)` and translation `(0,0,-10+s)` in millimetres.
The original STEP imports recorded one bolt solid, 44 faces and `786.398194 mm³`, and one
nut solid, 35 faces and `314.996789 mm³`. The original controls reproduced the specification's
separation, touching, `1e-6` and `1e-3` overlap cases and two-solid sum.

Evidence and scripts are under `D:\work\fastener-research\M2.5.2-M6-P1-engagement`. Original
`poses.jsonl`, `refinement.jsonl`, `sensitivity.jsonl`, `validation.jsonl`, and
`validation_one.jsonl` are preserved. New `closeout-*` files are separate; the earlier
`correction.md` and `tables-corrected.md` are historical, superseded where they disagree with
this closeout. `scripts\closeout.py` is the new common-and-distance validation runner.

## Signed volumes and adjudication

All 19 rows of `validation_one.jsonl` were recomputed from their stored signed components
(`closeout-signed-audit.json`). None contains a negative component, and no total or verdict
changes **from removing absolute-value summation in those rows**. The i16 Boolean failed;
its volume is null, not zero. The validators now retain signed values, flag negative components
as indeterminate, and record a failed Boolean with null volume.

The original sensitivity pose i20 at 209.5° did contain a negative component
`-1.1343164429342388e-6 mm³`, alongside `+5.432685093073495e-5` and
`+4.568053230125546e-7 mm³`. Its signed sum is `5.3649339810813264e-5 mm³`. The fresh
common was empty and cannot validate that component's orientation or volume; the pose remains
indeterminate.

The earlier correction omitted conflicting sequential common results in `validation.jsonl`.
They have no corresponding same-run distance, so they cannot independently establish a
decision-table verdict. Nevertheless, disagreement in common volume makes the affected pose
indeterminate under the conservative repeatability rule. Compared with the earlier correction,
**r04a, r04b, r05a, r05b, r06a, r06b and r07a change from interference to indeterminate**.
r04a changes from `0.0012810889201544226` to `0.10967321671925204 mm³` in that sequential
record; the other six have an empty sequential common versus a positive original common.
The `0.109673... mm³` result is not reproduced and has no same-run distance; it is not the
largest reproduced overlap. The original and sequential r04a volumes both exceed the
interference threshold, so this is a total-volume disagreement, not by itself a demonstrated
verdict disagreement. i7, i16, i23, i33 and r01 remain indeterminate.

| Original set | Contact-compatible | Interference | Indeterminate |
|---|---:|---:|---:|
| 41 nominal poses | 35 | 1 | 5 |
| 11 original refinement poses | 1 | 2 | 8 |
| Combined 52 original poses | 36 | 3 | 13 |
| Four new refinement midpoints | 1 | 3 | 0 |

These are point classifications, not an assertion that all original contact-compatible poses
were revalidated. In particular, i4 and i14 originally recorded a zero-volume solid, not an
empty common; their later sequential common was empty. r07b has only the original
contact-compatible record, not a separate fresh-process validation.

The largest reproduced positive common is **r05a at s=0.96875**, `0.012467847727394458 mm³`,
eight valid closed solids, reproduced in original and fresh runs. It remains **indeterminate
overall** because the sequential common was empty. The largest resolved nominal overlap is i1,
`0.000367553476100584 mm³`.

The earlier fresh common-only phase probes at r05a recorded `6.955000524608512e-5 mm³` at
209.5° and zero at 210.5°. They did not record distance on those same posed inputs, so these
values alone do not establish decision-table verdicts or change the 210° nominal phase.

## Same-input controls and localization

The new runner computes Boolean common and distance on the same posed inputs, records both
statuses, and checks each solid's signed volume, validity and shells. Each control starts with
fresh STEP imports; the prefix run reuses those imports for the preceding nominal poses and the
target. The i1 prefix is i0; the i33 prefix is i0 then i1, **not the full original i0–i32
history**. An interrupted full-prefix attempt is retained as `closeout-i33-prefix.jsonl`.

| Pose | Isolated vs prefix | Total volume | Recorded region summary |
|---|---|---:|---|
| i1 | both operations done; both interference | both `0.000367553476100584` | both 3 solids, matching signed volumes, shell descriptors and local boxes |
| i33 | both operations done; both interference | both `0.0005770276829490137` | both 3 solids, matching signed volumes, shell descriptors and local boxes |

Matching region summaries do **not** prove identical full face/edge topology. For i33, the
original sweep instead recorded one solid and `0.0031290788803769176 mm³`, while the earlier
sequential validation recorded an empty common. Thus the original and later region counts and
totals disagree; i33 stays indeterminate. These controls do not reproduce the full original
history or isolate a cause, so no kernel-level or operation-order cause is asserted.

In the new r05a run, the dominant solid was selected and analyzed in the **same Boolean
result** (`closeout-r05a-local.jsonl`). Its signed volume is `0.011470414373948485 mm³`.
The local B-rep enclosure has z `[4.368802642616, 5.09427752616]`, but its 12 mesh nodes have
z extrema `[3.8940658682911886, 4.8288413211497305]`. The enclosure **does not contain the
mesh**. Meshing completed with no unmeshed faces. Sections at z=4.7, 4.9, 5.0 and 5.05 all
completed with zero edges. These conflicting observations do not resolve exact upper-entrance
or end-face localization; the previous claim that the overlap does not reach z=5 is withdrawn.
The observed mesh coordinates are retained, not reinterpreted as a reliable enclosure.

## Child-interval ledger

Full machine-readable endpoint records, validation statuses and failure reasons are in
`closeout-child-ledger.jsonl`; original and new individual run records remain available. Below,
`C/V` means contact-compatible, rechecked; `C/O` means contact-compatible from the original
record only; `I/V` means interference with matching validated totals; `?` means indeterminate.
The `?` endpoint's specific reason is listed below the table. All widths are in mm.

| Left endpoint: ID @ s (status) | Right endpoint: ID @ s (status) | Width | Disposition |
|---|---|---:|---|
| i0 @ 0 (C/V) | r01 @ 0.03125 (?) | 0.03125 | unresolved: r01 |
| r01 @ 0.03125 (?) | i1 @ 0.0625 (I/V) | 0.03125 | unresolved: r01 |
| i1 @ 0.0625 (I/V) | r02 @ 0.09375 (I/V) | 0.03125 | same sampled verdict |
| r02 @ 0.09375 (I/V) | i2 @ 0.125 (?) | 0.03125 | unresolved: i2 |
| i2 @ 0.125 (?) | r03 @ 0.15625 (I/V) | 0.03125 | unresolved: i2 |
| r03 @ 0.15625 (I/V) | i3 @ 0.1875 (C/V) | 0.03125 | refined below |
| i6 @ 0.375 (C/O) | r04a @ 0.40625 (?) | 0.03125 | unresolved: r04a |
| r04a @ 0.40625 (?) | i7 @ 0.4375 (?) | 0.03125 | unresolved: r04a, i7 |
| i7 @ 0.4375 (?) | r04b @ 0.46875 (?) | 0.03125 | unresolved: i7, r04b |
| r04b @ 0.46875 (?) | i8 @ 0.5 (C/O) | 0.03125 | unresolved: r04b |
| i15 @ 0.9375 (C/O) | r05a @ 0.96875 (?) | 0.03125 | unresolved: r05a |
| r05a @ 0.96875 (?) | i16 @ 1 (?) | 0.03125 | unresolved: r05a, i16 |
| i16 @ 1 (?) | r05b @ 1.03125 (?) | 0.03125 | unresolved: i16, r05b |
| r05b @ 1.03125 (?) | i17 @ 1.0625 (C/O) | 0.03125 | unresolved: r05b |
| i22 @ 1.375 (C/O) | r06a @ 1.40625 (?) | 0.03125 | unresolved: r06a |
| r06a @ 1.40625 (?) | i23 @ 1.4375 (?) | 0.03125 | unresolved: r06a, i23 |
| i23 @ 1.4375 (?) | r06b @ 1.46875 (?) | 0.03125 | unresolved: i23, r06b |
| r06b @ 1.46875 (?) | i24 @ 1.5 (C/O) | 0.03125 | unresolved: r06b |
| i32 @ 2 (C/O) | r07a @ 2.03125 (?) | 0.03125 | unresolved: r07a |
| r07a @ 2.03125 (?) | i33 @ 2.0625 (?) | 0.03125 | unresolved: r07a, i33 |
| i33 @ 2.0625 (?) | r07b @ 2.09375 (C/O) | 0.03125 | unresolved: i33 |
| r07b @ 2.09375 (C/O) | i34 @ 2.125 (C/O) | 0.03125 | same sampled verdict; neither rechecked |

Indeterminate endpoint reasons: r01 has an invalid common solid; i2's original Boolean failed;
i16's fresh Boolean failed and the sequential common was empty. i7, i23 and i33 have changed
totals/region counts across records. r04a has the changed total above. r04b, r05a, r05b,
r06a, r06b and r07a have a positive original common and an empty sequential common. Original
contact endpoints adjacent only to an unstable endpoint were not rechecked for a transition.

The independent r03–i3 child was eligible. i3 was rechecked with both operations; each new
midpoint was run twice with fresh imports. Same-verdict children have no **observed** endpoint
transition; they are not certified clear between samples.

| Left endpoint | Right endpoint | Width | Disposition |
|---|---|---:|---|
| r03 @ 0.15625 (I/V) | d1 @ 0.171875 (I/V) | 0.015625 | same sampled verdict |
| d1 @ 0.171875 (I/V) | d2 @ 0.1796875 (I/V) | 0.0078125 | same sampled verdict |
| d3 @ 0.18359375 (C/V) | i3 @ 0.1875 (C/V) | 0.00390625 | same sampled verdict |
| d2 @ 0.1796875 (I/V) | d4 @ 0.181640625 (I/V) | 0.001953125 | same sampled verdict |
| d4 @ 0.181640625 (I/V) | d3 @ 0.18359375 (C/V) | **0.001953125** | completed sampled opposite-verdict pair |

Here d1–d4 abbreviate `r03-i3-d1`–`r03-i3-d4`. The completed width is below `1/360 mm`.
It is a separation between sampled poses, **not** a bound on a continuous transition.
