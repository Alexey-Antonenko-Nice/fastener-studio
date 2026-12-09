# External helical failure and limitation register — Phase 2

Status dates from M2.3.7 audit. A fixed entry is fixed only where the cited evidence establishes it; open/deferred items are not resolved by this audit.

# Consolidated failure register

## F-01 — M16/P2 corrected E5 root interface

- Milestone: M2.2.2
- Parameters: M16x40/50/51 P2
- Dataset: synth-hex-9060
- Failure: local root-interface trim/Boolean defect
- Status: fixed
- Disposition: Historical M16 root-interface defect corrected by targeted E5 construction; accepted corrected artifacts exist.
- Evidence: docs/research + M2.2.2 evidence

## F-02 — Refined-D long-body sewing

- Milestone: M2.2
- Parameters: various long M6/M8/M16
- Dataset: synth-hex-9060
- Failure: open free edges during helical band sewing
- Status: open/deferred
- Disposition: Long-body construction can fail band sewing; do not use nominal length blindly.
- Evidence: M2.2/M2.2.1 evidence

## F-03 — Small-pitch limitations

- Milestone: M2.2
- Parameters: M1/M3 small pitch variants
- Dataset: synth-hex-9060
- Failure: sewing/preview limits
- Status: open/deferred
- Disposition: Small-pitch domain not fully supported; not re-opened.
- Evidence: M2.2 evidence

## F-04 — E5 block/seam limitations

- Milestone: M2.2
- Parameters: E5 specimens
- Dataset: various
- Failure: seam/trimming
- Status: open/deferred
- Disposition: E5 seam remains deferred construction research.
- Evidence: M2.2.2 evidence

## F-05 — Shared-boundary Method F

- Milestone: M2.1.3
- Parameters: M6/M8 research
- Dataset: synth-hex-9060
- Failure: rejected shared-boundary implementation
- Status: rejected
- Disposition: Method F rejected; not reused.
- Evidence: M2.1.3 evidence

## F-06 — M6x25 isolated axial envelope

- Milestone: M2.3.6.2
- Parameters: M6/P1x25
- Dataset: synth-set-screw-9080
- Failure: isolated-helical axial-envelope/sewing failure
- Status: open/deferred
- Disposition: No M6x25 set-screw specimen; not retried.
- Evidence: M2.3.6.2 failure register

## F-07 — M6x12 set-screw isolated sewing

- Milestone: M2.3.6.2
- Parameters: M6/P1x12, 11.05 mm band
- Dataset: synth-set-screw-9080
- Failure: Helical band sewing left 4 free edges
- Status: open/deferred
- Disposition: No M6x12 set-screw artifact; fundamental generator unchanged.
- Evidence: M2.3.6.2 failure register

## F-08 — M5x20 partial STEP comparison

- Milestone: M2.3.2
- Parameters: M5/P0.8x20 partial
- Dataset: synth-hex-9060
- Failure: STEP volume comparison failure
- Status: open/deferred
- Disposition: Recorded partial-bolt failure; not part of 22 references.
- Evidence: M2.3.2 evidence

## F-09 — M5x25 partial construction/preview

- Milestone: M2.3.2.1
- Parameters: M5/P0.8x25 E5
- Dataset: synth-hex-9060
- Failure: construction/preview failure
- Status: open/deferred
- Disposition: Recorded partial-bolt stabilization failure.
- Evidence: M2.3.2.1 evidence

## F-10 — M6x40 partial preview

- Milestone: M2.3.2.1
- Parameters: M6/P1x40 b18
- Dataset: synth-hex-9060
- Failure: preview failure
- Status: open/deferred
- Disposition: M6x40 partial is not accepted.
- Evidence: M2.3.2.1 evidence

## F-11 — M10x50 partial preview

- Milestone: M2.3.2.1
- Parameters: M10/P1.5x50
- Dataset: synth-hex-9060
- Failure: preview failure
- Status: open/deferred
- Disposition: M10x50 partial is not accepted.
- Evidence: M2.3.2.1 evidence

## F-12 — Continuous-core feasibility

- Milestone: M2.3.2.2
- Parameters: partial set
- Dataset: synth-hex-9060
- Failure: feasibility negative
- Status: closed negative
- Disposition: Continuous-core approach not adopted.
- Evidence: M2.3.2.2 evidence

## F-13 — M8 smooth flanged bolt

- Milestone: M2.3.3
- Parameters: M8/P1.25x20 full
- Dataset: synth-flange-hex-9090
- Failure: SolidWorks hollow/no mass despite native/STEP/preview
- Status: open/deferred
- Disposition: M8 flanged rejected; F3/F5/F6 did not produce a fillet-preserving accepted solution.
- Evidence: M2.3.3–M2.3.3.4

## F-14 — F3 mechanical geometry

- Milestone: M2.3.3.2
- Parameters: M8 flange F3
- Dataset: synth-flange-hex-9090
- Failure: imports solid but replaces R0.3 fillet with cone
- Status: rejected as product
- Disposition: F3 retained as positive cross-kernel control, not accepted architecture.
- Evidence: M2.3.3.2

## F-15 — F5 cylindrical neck

- Milestone: M2.3.3.2
- Parameters: M8 flange F5
- Dataset: synth-flange-hex-9090
- Failure: preview boundary failure
- Status: rejected
- Disposition: F5 not accepted.
- Evidence: M2.3.3.2

## F-16 — F6 runout

- Milestone: M2.3.3.3
- Parameters: M8 flange F6
- Dataset: synth-flange-hex-9090
- Failure: F/H import hollow
- Status: rejected
- Disposition: F6 not accepted.
- Evidence: M2.3.3.3/3.4

## F-17 — Original flat set terminal discs

- Milestone: M2.3.6.1
- Parameters: M6/P1x8 internal flat
- Dataset: synth-set-screw-9080
- Failure: artificial terminal discs; SolidWorks visual rejection
- Status: fixed by M2.3.6.1.1
- Disposition: Rejected negative retained; corrected full-length tool accepted.
- Evidence: M2.3.6.1.1

## F-18 — Groove tool diagnostic preview

- Milestone: M2.3.6.1/1.1
- Parameters: set-screw construction
- Dataset: synth-set-screw-9080
- Failure: diagnostic tool preview failure
- Status: open diagnostic
- Disposition: Tool is not a product specimen; corrected product preview passes.
- Evidence: M2.3.6.1/1.1

## F-19 — Metrology incompleteness

- Milestone: M2.3.7
- Parameters: all
- Dataset: n/a
- Failure: global/local minimum wall and per-variant lead not fully measured
- Status: open/deferred
- Disposition: Do not present sampled values as global minima.
- Evidence: this audit

## F-20 — Set-screw performance/complexity

- Milestone: M2.3.6.1.1
- Parameters: M6/P1x8 set
- Dataset: synth-set-screw-9080/9081
- Failure: ~49.9 s historical, ~5.46 MB STEP, 159 faces
- Status: open performance
- Disposition: No optimization performed; within limits.
- Evidence: M2.3.6.1.1


## Final audit status

M2.3.7 is accepted. All 20 entries remain preserved. Representative acceptance of eight regenerated specimens does not close the open/deferred entries or establish universal/strength/ISO-DIN claims.
