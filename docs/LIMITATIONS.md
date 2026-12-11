# Known prototype limitations

This document separates intentional/deferred limitations from defects. A documented
deferred feature is not an M1.7 prototype-acceptance failure.

## Data and standards

Cone-point geometry was corrected in M1.7.2 (finite 0.10d tip, 90° included angle); it remains synthetic and non-normative.

- All 14 exposed datasets are **synthetic development** datasets. Synthetic values
  demonstrate mechanical behavior and software behavior; they are not normative
  manufacturing data and do not claim ISO, DIN or other conformity.
- The **production catalogue is empty**. Production eligibility remains independently
  enforced and no synthetic dataset is production eligible.
- Detailed helical threads are **not offered by the UI/API**. Research-only external-thread
  construction has one fully verified partial specimen (M6/P1×30 b15) and the M6/P1×20 full
  reference; other partial configurations remain unsupported. See
  `docs/research/HELICAL_PARTIAL_BOLTS_PHASE2.md`.
- M8/P1.25×20 flanged is rejected: SolidWorks imports it hollow despite valid OCCT
  geometry, STEP and preview. F3 imports solid but replaces the R0.3 fillet; F5 fails
  preview; F6 runout preserves the fillet but F/H import hollow. No fillet-preserving
  correction is adopted. M8 research is closed; dedicated cross-kernel termination/topology
  work is deferred.
- M8/P1.25×20 under-head connector stage F is the earliest SolidWorks hollow import. F3
  (root-side cone) imports solid but changes the under-head fillet; F5 cylindrical-neck
  candidates fail preview. Neither is adopted; M8 remains rejected. Do not substitute a
  candidate without independent acceptance.
- M8/P1.25×20 flanged detailed STEP is rejected by SolidWorks as hollow/no-mass despite
  passing OpenCASCADE native/STEP and preview checks. It is not accepted; M6/P1×20 is the
  accepted flanged reference. Interoperability stage diagnosis is pending independent
  SolidWorks verification.
- M2.4.5 smooth flanged nut: SYNTH 9094 M6/P1 and M4/P0.7 independently accepted (22/22); M8/P1.25
  (SYNTH 9032) failed final subtraction validity. M4 final lead is established by M2.4.6 at0.699985–0.700025 mm
  (disposition A, ±0.0001); full final profile/global wall metrology remains incomplete. No serrated flange,
  app activation, universal support, strength/fit/engagement/ISO-DIN claim.
- M2.4.4 thin hex nut: M6/P1 h3 and M3/P0.5 h1.8 independently accepted (20/20); M8/P1.25 h4 failed
  final independent volume accounting (residual +0.004612 mm³) and is not accepted. M3 lead is
  phase-progression only; full final profile metrology remains incomplete. Independent SolidWorks
  acceptance complete for M6/M3. No global wall/strength/fit/engagement/ISO-DIN, no smooth-flanged nut, no public
  Detailed support.
- M2.4.3 Detailed normal hex nut: M6/P1, M8/P1.25 and M3/P0.5 synthetic references built as
  Simplified nut minus the accepted cavity; cavity deviations −0.049% to −0.087%; external
  envelope preserved; independent SolidWorks acceptance complete (30/30). Final-nut profile metrology is
  partial (major/minor range, lead, phase, occupancy); full crest/root/flank remains cavity-tool
  based. No thin/flanged nut, fit, engagement, strength, global wall or ISO/DIN claim.
- M2.4.2 reusable internal generator: seven isolated references are independently accepted
  (49/49) with canonical phase and right-hand lead. Cavity-volume deviations −0.031% to −0.0983%
  at default 1.0 mm overlength. The 0.5 mm overlength is phase-invariant but outside the 0.1%
  cavity target (−0.1086%) and is not accepted/equivalent. Primary profile matches M2.4.1.1.
  Phase verified within 0.25° sampling. No nut, engagement, tolerance-class, strength or ISO/DIN
  support. Peak memory not captured. Project `.venv` OCP restoration remains operational.
- M2.4.1 seven isolated internal specimens are independently accepted (49/49). Primary profile
  metrology measured major/minor/effective pitch, crest/root/flank widths, pitch-line thickness,
  included angle and lead. Residuals: effective pitch −0.00238 mm, crest +0.00229 mm, flank
  −0.00115 mm, angle −0.183°, pitch-line +0.00125 mm; uncertainties ±0.001–0.002 mm and ±0.05°.
  Lead is resolution-limited (±0.001 mm). No reusable internal generator/nut integration exists.
  No ISO/DIN, tolerance class, fit, strength or functional engagement claim.
- M2.3.7 audit: 22 accepted complete references cover 22 of 270 external configurations
  across all 18 external mechanical variants. All 22 regenerated with matching face counts and
  volumes within ~0.00135 mm³, but STEP serialization is not byte-identical and full
  bidirectional geometric deviation is not established. Per-reference lead/flank and global
  minimum-wall metrology remain incomplete. Cross-kernel, termination/E5, isolated-helical
  robustness and set-screw performance limitations remain. No universal support/strength/
  ISO/DIN claim. M2.3.7 is accepted: eight representative regenerated specimens passed 32/32
  checks; fourteen retain historical acceptance and partial geometric equivalence. Fresh suites
  pass and historical hashes match. No complete mathematical equivalence is claimed.
- Remaining set-screw variants (slotted flat/cone/dog/cup and internal-hex cone/dog/cup)
  are independently accepted for M6/P1×8 after 42/42 manual checks. M2.3.6 is complete for
  all eight point/drive combinations. Dog points are excluded from groove cutting to preserve
  the functional cylinder/shoulder. M6×12 remains isolated-helical blocked. One reference
  length per variant; no universal/strength/ISO/DIN/locking claim.
- Corrected internal-hex flat-point set screw M6/P1×8 full is fully accepted in SolidWorks
  after all ten corrective manual checks. Slotted drive and cone/dog/cup points remain out of
  scope. The original restricted-interval specimen is retained only as a rejected mechanical
  termination reference. M6×12 remains blocked by the isolated-helical sewing failure;
  construction is ~49.9 s and the STEP is 5.46 MB. The diagnostic groove tool is not a product
  specimen and fails preview. Quantitative global minimum-wall metrology remains incomplete.
  Nominal length includes the point; no strength/ISO/DIN/locking claim.
- Countersunk slotted, Phillips-style, Pozidriv-style and hexalobular M6/P1×20 full are fully
  accepted in SolidWorks, each after six manual checks (24/24 total). Approximations are not
  normative; no commercial-driver compatibility is claimed. Partially threaded countersunk
  remains out of scope. Nominal length includes head; thread length is body-only.
- Countersunk internal-hex M6/P1×20 and M6/P1×12 full are fully accepted in SolidWorks.
  Together with the four remaining drive forms, M2.3.5 is complete for all five existing
  countersunk drive forms within the tested synthetic domain. Partially threaded countersunk
  remains out of scope. Nominal countersunk length includes the head; thread length is
  body-only, not the nominal length.
- Flanged button-head socket M6/P1×20 and M6/P1×16 full are fully accepted in SolidWorks.
  Serrated collars and partially threaded socket screws remain out of scope.
  M6×25 full remains deferred under the isolated-helical envelope limitation.
- Standard button-head socket M6/P1×20 and M6/P1×16 full are fully accepted in the tested
  synthetic reference domain, including independent SolidWorks verification. Partially
  threaded socket screws remain out of scope; flanged button and countersunk are separate
  accepted families. This is not universal button-head support. M6×25 full remains deferred
  under the pre-existing isolated-helical axial-envelope limitation.
- Cylindrical socket M6/P1×20 full is fully accepted in SolidWorks. Partially threaded socket
  screws remain out of scope; button-head, flanged-button and countersunk are separate
  accepted research families and are not offered by the UI/API.
- Research-only flanged external threads are implemented for the full-thread M6/P1×20 and
  M8/P1.25×20 smooth-flange references; partially threaded flanges, serrated flanges and
  flanged nuts are not implemented, and none is offered by the UI/API.
- Partial-thread research is closed for the current phase. M6/P1×40 b18 is native/STEP
  valid but preview-unsupported; M5/P0.8×20 D has a STEP volume mismatch; M5/P0.8×25 E5 has
  isolated E5 seam preview defects; M5/P0.8×25 D fails isolated sewing. Continuous-core
  band/core fusion was not validated.
- Visual representations are non-helical synthetic revolved metric profiles, not
  genuine helical threads.
- No functional bolt–nut engagement claim is made for current representations.
- Serrated flanges and research-only feature families remain deferred.

## Viewer and interaction

- Exact CAD edge visualization is deferred because the indexed mesh has no
  authoritative B-rep edge identity.
- No CAD editing, measurement or sectioning is implemented.
- Expanded mode intentionally hides the Selection Summary and action area while the
  inspection overlay is open; Restore returns them.
- Browser checksum verification requires a secure context (localhost development or
  HTTPS deployment). Unavailability is reported rather than silently skipped.

## Storage, worker and deployment

- STEP delivery is bounded to 16 MiB and uses a temporary in-memory verified buffer;
  it is not a permanent download store.
- The supported cache deployment is one application process per managed cache root.
  Cross-process single-flight, leases and eviction coordination are deferred.
- Logical cache quotas are not a hard physical disk quota. Worker/process memory is
  bounded by artifact limits, not by a total-process hard memory cap.
- Public deployment still requires HTTPS, request rate limiting, resource isolation,
  operational monitoring, cache capacity management and deployment-level concurrency
  controls.
- Browser download initiation is not proof of confirmed OS file persistence.

## Verification

- The actual-mesh parser test remains optional behind `FS_PREVIEW_FIXTURE`; a
  temporary actual mesh can be supplied by an external CAD-enabled run. The Node-only
  CI job preserves the optional skip and the vendor-integrity test. A narrow CI
  artifact handoff was not implemented because it would require cross-job
  restructuring beyond this acceptance milestone.
- M1.7.1 completed actual CAD generation and independent re-import for all **600**
  reachable configuration/representation combinations (307 mechanical configurations)
  using an isolated external cache. All 600 passed, with full history in
  `M1.7.1-exhaustive-generation`. The earlier M1.7 sampled coverage is superseded for
  generation verification; other limitations remain.
  M1.7.2 subsequently corrected the 42 cone-point combinations and re-verified them; the current cone evidence supersedes the old cone rows.
- Performance numbers are local headless Chrome/SwiftShader and local worker
  measurements; they are not universal guarantees.

## Defect classification

- **Blocking prototype defects:** none identified in M1.7/M1.7.1 verification.
- **Non-blocking defects:** stale documentation claims were corrected; no functional
  defect was found in the fresh clone, API, browser workflow, cache/worker or
  STEP/preview/download chain.
- **Technical debt:** legacy `frontend/state.js`/`mock-data.js` remain test fixtures;
  `camera-fit.js` remains a legacy/test helper; no speculative removal was performed.
- **Deferred features:** helical threads, serrated flanges, exact edges, editing,
  measurement, sectioning and public deployment hardening.
