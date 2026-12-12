# M1.8.2 — private HTTPS staging verification

**Status:** documentation of a private staging check. This is not a public production
release, deployment approval or performance benchmark.

## Deployed revision

- Staging checkout: `D:\work\fasteners-staging`
- `git rev-parse HEAD`: `2797ef68c9a8f6995cee4aa18bdbf46afbeffc30`
- Commit: merge of `m1.8.1-production-hex-bolt` into main

## Environment

Private HTTPS staging served from **Alexey’s Windows PC**. No signed artifact URLs or
tokens are recorded here.

## Browser observations

Windows 10 desktop and Android browser were checked independently.

| Device | First generation wait | Initial cache state | Repeat |
|---|---:|---|---|
| Windows 10 | approximately 55 s | unknown | appeared instant |
| Android | approximately 55 s | unknown | appeared instant |

The wait values are approximate user observations, not instrumented timings. The initial cache
state was not recorded, so the first waits cannot be attributed solely to cold-cache generation.

## Verified selection and artifact

Selection: **ISO 4017:2014 → M6×20 → Visual**.

- Production generation API: **cache HIT**, lookup **3.649 ms**
- HTTPS preview: **HTTP 200**, preview cache **HIT**
- Downloaded STEP: **244,882 bytes**
- STEP SHA-256: `f8576be3a58414fdffefdbbe0fea3f2700e0a9d4932520d77ecafd7f54fb35d3`
- The downloaded STEP hash matched **both** the API artifact hash and the preview source hash.

## Scope and caveats

- Private staging on Alexey’s Windows PC only; no public availability claim.
- Initial cache state on each device is unknown.
- The approximately 55 s first waits and the “instant” repeat are qualitative observations.
- Signed artifact URLs and tokens are intentionally omitted.
