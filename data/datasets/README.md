# Production dimensional datasets

This directory is intentionally **empty** in M1.2.

It is the only location the application's catalogue loader reads for production
data (`load_catalogue("data/datasets")`). Synthetic test fixtures live under
`tests/fixtures/datasets/` and are never loaded from here.

A dataset may only be placed in this directory when it satisfies every rule in
`docs/DATASET_SCHEMA.md` (schema version 1.1):

- schema version `1.0`, valid against the parser in
  `src/fastener_studio/domain/dataset.py`;
- complete provenance: source, standard edition, verification status, verifier
  and date, reuse/publication status;
- verification status `verified` **and** reuse status `permitted`, and a non-`SYNTH`
  identity, before it can be described as production-supported;
- the production loader (`load_catalogue(..., production=True)`) rejects `SYNTH`
  datasets structurally, regardless of their metadata;
- dimensional values independently verified against an authoritative source.

The provenance fields are declarations, not proof of authenticity or permission: keep
the consulted source, edition, verifier and permission record outside the repository
and review them before marking a dataset verified/permitted.

Until then, the catalogue is empty by design and `/api` exposes no fastener
resolution endpoint.
