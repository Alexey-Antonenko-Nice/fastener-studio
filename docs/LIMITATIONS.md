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
- Research-only countersunk slotted, Phillips-style, Pozidriv-style and hexalobular full
  screws are implemented for M6/P1×20. Independent SolidWorks acceptance is pending per
  drive. Approximations are not normative; partially threaded and other countersunk variants
  remain out of scope. Nominal length includes head; thread length is body-only.
- Research-only countersunk internal-hex full screws are implemented for M6/P1×20 and
  M6×12. Independent SolidWorks acceptance is pending. Other countersunk drive forms and
  partially threaded countersunk screws remain out of scope. Nominal countersunk length
  includes the head; thread length is body-only, not the nominal length.
- Research-only flanged button-head socket screws are implemented for M6/P1×20 full;
  M6×16 full also passes automated checks. Independent SolidWorks acceptance is pending.
  Serrated collars, countersunk and partially threaded socket screws remain out of scope.
  M6×25 full remains deferred under the isolated-helical envelope limitation.
- Standard button-head socket M6/P1×20 and M6/P1×16 full are fully accepted in the tested
  synthetic reference domain, including independent SolidWorks verification. Flanged button,
  countersunk and partially threaded socket screws remain out of scope; this is not universal
  button-head support. M6×25 full remains deferred due to the pre-existing isolated-helical
  axial-envelope limitation.
- Research-only cylindrical socket screws are implemented for the full-thread M6/P1×20
  reference; independent SolidWorks acceptance is pending. Partially threaded, button-head,
  flanged-button and countersunk socket screws are not implemented or offered by the UI/API.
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
