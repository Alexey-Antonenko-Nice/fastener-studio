# Preview foundation and persistent cache (M1.6.4.1 / M1.6.4.2.1)

## Scope

The backend can derive a browser preview mesh from the same validated STEP
artifact as the signed download. M1.6.4.2.1 adds a persistent, integrity-checked
preview sidecar cache. The frontend viewport remains schematic; no browser mesh
parser, interactive viewer or STEP download activation is implemented.

## Format and coordinates

**indexed-mesh-v1**, little-endian:

| Field | Type | Meaning |
|---|---|---|
| magic | 4 bytes | `FSPV` |
| version | uint16 | `1` |
| flags | uint16 | `0` |
| vertex_count | uint32 | vertices |
| triangle_count | uint32 | triangles |
| positions | float32 × 3 × N | CAD mm, Z axis unchanged |
| normals | float32 × 3 × N | unit, crease-aware |
| indices | uint32 × 3 × T | outward-wound triangles |

Content type: `application/vnd.fastener.preview-mesh`. Header size is 16 bytes.
Positions retain source CAD millimetres and orientation; no axis conversion or
normalization is applied.

## Tessellation source and accuracy

The isolated worker re-imports the **verified STEP artifact** and never
regenerates mechanical CAD. Settings remain the accepted values:

- linear deflection **0.02 mm**
- angular deflection **0.2 rad**
- crease angle **35°**

The crease rule keeps cylindrical/elliptical surfaces smooth while preserving
sharp hex flats, chamfers and unrelated face boundaries. Measured on 32
specimens in M1.6.4.1: all watertight/manifold, zero degenerate/boundary/
non-manifold edges, maximum volume deviation 0.0051289, maximum bbox error
0.018646 mm.

## Persistent cache layout

```text
<cache_root>/
    production/...                 existing STEP cache (unchanged)
    development/...                existing STEP cache (unchanged)
    previews/
        production/
            <identity[:2]>/<preview-identity>/
                preview.bin
                manifest.json
        development/...
        .corrupt/                  quarantined preview entries only
```

The preview tree is logically independent. Existing STEP cache traversal,
maintenance and quotas only inspect `<cache_root>/production` and
`<cache_root>/development`, so preview directories are never interpreted as STEP
entries. No STEP migration or invalidation occurs.

## Identity

```text
preview_identity = sha256(canonical_json({
  source_sha256,
  format, format_version,
  linear_deflection_mm, angular_deflection_rad, crease_angle_deg,
  exporter_revision,
  kernel_compatibility
}))
```

The STEP cache key, STEP SHA-256, preview cache identity and preview SHA-256 are
distinct. Identity contains no tokens, timestamps, request IDs or paths. Changing
tessellation settings or compatibility creates a new preview identity while
leaving STEP identity untouched.

## Manifest contract

Versioned `manifest.json` contains:

- manifest/cache schema version, preview identity and namespace;
- source STEP SHA-256/bytes and source STEP cache key;
- format/version, tessellation settings and exporter/kernel compatibility;
- fixed preview filename, bytes and SHA-256;
- vertex/triangle counts, mesh bbox, validation results;
- UTC creation timestamp.

No signed artifact token is persisted. A cache hit validates the manifest,
source association, compatibility, fixed filename, regular-file/symlink rules,
byte bounds, SHA-256, binary header/version/counts and exact array layout before
serving bytes. No CAD worker is used for a valid hit.

## Atomic publication and recovery

A miss runs the existing tessellation pipeline into a `.staging-<uuid>` directory,
writes `preview.bin` and `manifest.json` with file `fsync`, validates the complete
staged entry, then atomically `os.replace`s it into the identity directory.
Incomplete `.staging-*` entries are never considered valid and are cleaned after
the configured age. File fsync is implemented; crash durability of the directory
rename is not claimed beyond the filesystem's atomic-replace semantics.

Corrupt entries are rejected. Inactive entries are moved to `previews/.corrupt`;
an entry currently leased is reported as `preview_cache_corrupt` rather than
removed underneath a reader. A later request regenerates from the valid STEP
artifact. Corruption never deletes or invalidates a STEP entry.

## Concurrency and locking

Single-process deployment remains assumed. The preview cache reuses the established
bounded striped single-flight coordinator:

- lock order: source STEP lease -> preview identity coordinator -> maintenance/
  publication -> active preview lease;
- no reverse path takes a STEP cache lock while holding a preview lock;
- same-key requests double-check after acquiring the coordinator;
- at most one tessellation for concurrent identical misses;
- waiting is bounded by `FS_CACHE_WAIT_SECONDS`;
- worker concurrency still uses the process CAD gate;
- active preview leases prevent eviction;
- worker failure/timeout releases coordinator and leaves no completed entry.

A warm hit does not need a worker and remains available while an unrelated CAD
worker is busy.

## Capacity and retention

Settings/defaults:

| Setting | Default |
|---|---:|
| `FS_PREVIEW_CACHE_MAX_BYTES` | 256 MiB |
| `FS_PREVIEW_CACHE_MAX_ENTRIES` | 1000 |
| `FS_PREVIEW_CACHE_RETENTION_DAYS` | 30 |
| `FS_PREVIEW_CACHE_STAGING_MAX_AGE_SECONDS` | 3600 |

The quota covers completed preview files and manifests across both development
and production namespaces. Expired/oldest eligible inactive entries are evicted
first; active previews are never evicted. If capacity cannot be obtained, the
request fails with `preview_cache_capacity_exhausted`. Staging and quarantine are
reported separately from completed usage. Logical entry/byte limits are not a
hard physical disk reservation. STEP quotas are unchanged.

## Leases and delivery

A cache hit acquires an active preview lease under the same lock that protects
eviction. The endpoint returns a bounded in-memory buffer; the lease is released
in `finally` after response construction because the buffer no longer depends on
the cached file. The endpoint also releases the STEP artifact lease. Failure,
partial construction and exceptions release both.

## API and security

`GET /api/v1/artifacts/{id}/preview` preserves the signed artifact lifecycle:

- current signed-token validation and expiry;
- current catalogue scope and independent production eligibility;
- source STEP cache authorization and SHA/byte verification before preview;
- no caller path, cache override or tessellation settings;
- `application/vnd.fastener.preview-mesh`, exact Content-Length,
  `Cache-Control: no-store`;
- existing `X-Preview-*` headers plus `X-Preview-Cache: HIT|MISS`;
- structured `preview_unavailable`, `preview_cache_busy`,
  `preview_cache_capacity_exhausted`, `preview_cache_corrupt`, worker and cache
  errors; no internal paths or exception details.

An evicted source STEP cannot be reconstructed from a preview. The artifact
lookup fails with the existing 404 semantics; an orphan preview remains until
ordinary preview retention/eviction. No complete cross-cache scan happens on
each request.

## Measured performance

M1.6.4.2.1 benchmark on 12 representative eligible specimens:

- cold preview wall: approximately 4.75-6.76 s including worker start and
  tessellation;
- warm median: **9.17-19.53 ms**;
- warm worker tessellations: **0**; cold: **1** per identity;
- 12 preview entries / 1,650,439 bytes, no staging/quarantine;
- identical bytes after cold/warm and service restart.

The 100 ms warm target was met for every measured specimen.

## Limits

- 500,000 vertices.
- 750,000 triangles.
- 32 MiB preview artifact.
- 16 MiB STEP source.
- Existing 120 s worker timeout.
- Existing 16 MiB source bound.

Vertex/triangle limits are checked immediately after kernel tessellation, before
crease splitting and serialization. OpenCASCADE may already have allocated the
tessellation arrays at that point; no hard worker memory limit is claimed.

## Failure/source dependency

- Preview failure does not invalidate STEP.
- Missing source STEP rejects preview before cache delivery.
- Source SHA/byte/identity mismatch rejects the preview entry.
- Invalid/expired/excluded tokens return 404 before preview.
- Preview cache can survive service/application restart when the same cache root
  is used and a fresh valid token is issued.

## Browser rendering (M1.6.4.2.2)

Three.js **0.180.0** (MIT) is pinned and vendored locally in
`frontend/vendor/`; no CDN or runtime network dependency is used. Three renders
the validated mesh; it does not construct mechanical geometry or replace the
backend crease-aware normals.

`preview-parser.js` validates magic/version/flags, counts, exact byte layout,
finite positions/normals, unit normals, index bounds and the accepted limits.
It exposes typed-array views without copying or repairing. `camera-fit.js`
computes a deterministic orthographic isometric fit from the mesh bbox and
viewport aspect; source millimetres, origin and Z axis remain unchanged.

`preview-viewer.js` creates `BufferGeometry` directly from positions, normals and
indices, uses a neutral steel material and deterministic lighting, renders on
demand and disposes the previous geometry/material/renderer on replacement.

Preview lifecycle states are `placeholder`, `pending/loading`, `ready` and
`error`. A successful generation does not imply a successful preview. Preview
failure/retry preserves the generated STEP artifact; retry does not regenerate
CAD. Preview requests are correlated by generation signature, artifact identity,
request epoch and preview run; stale successes/errors never replace a newer
model. Rotate/Zoom/Pan/Reset remain disabled; Fit is implemented for a ready
preview. STEP download remains disabled.

Reliable mechanical edge overlay is deferred: the indexed mesh has no B-rep
edge identity, and mesh creases would confuse tessellation triangle edges with
actual feature edges. The current material/crease-normal rendering is smooth
shaded without a misleading hidden-line claim.

Real-browser verification covered all six families and 23 variants, simplified/
visual pairs, M16 alternatives, failure/retry, stale responses, WebGL absence and
four responsive widths. See external M1.6.4.2.2 artifacts.

## Interactive camera (M1.6.4.2.3)

The viewer keeps the accepted orthographic camera and adds a dedicated,
deterministic camera controller (`frontend/camera-controller.js`):

- middle-drag rotates around the fitted model target;
- Ctrl+middle-drag pans in screen space;
- wheel performs bounded cursor-centered orthographic zoom;
- toolbar Rotate/Zoom/Pan select left-drag modes (accessible `aria-pressed`, cursor feedback);
- Fit preserves current orientation and re-frames the complete model; F works when
  the viewport has focus and not while a form field is focused;
- Reset restores the initial isometric orientation, target and zoom;
- one-finger touch rotates, two-finger movement pans and pinch zooms.

Camera state contains target, yaw/pitch, zoom, aspect and fit height. All values are
validated/clamped; orbit keeps Z-up and limits pitch to avoid singularities. Pan and
cursor-centered zoom operate in the camera plane. Fit preserves orientation; Reset
restores deterministic initial state. Repeated Reset is equivalent.

A small non-interactive orientation triad is rendered from the actual camera basis;
X/Y/Z are mechanical axes and update during rotation. The former static axis is
hidden in the ready model view.

Geometry is never modified by camera operations. Mesh positions/normals/indices and
source bbox remain identical before/after rotate, pan, zoom, Fit and Reset; no
mechanical API, preview or CAD request occurs. Resize preserves target, orientation
and zoom while updating projection/aspect. On-demand rendering remains; camera
navigation schedules frames only while needed. Pointer/controller resources are
removed on viewer disposal.

Measured browser interaction on the 1366×768 software WebGL run averaged ~13 ms per
frame during a real middle-drag; no network requests occurred.

## Integrated workspace ergonomics (M1.6.4.3)

The model is the dominant central element. Short-desktop CSS compacts the header,
hides the footer, tightens workspace/panel gaps and places Generate plus disabled
Download in one two-column action row. Summary and control font sizes are unchanged.
Measured canvas sizes after the correction: **1920 892×537**, **1366 639×360**,
**1280 596×312**, mobile **329×248** (no regression).

Expanded inspection mode (`Expand` / `Restore`, Escape to close) toggles
`body.viewer-expanded` and reuses the same canvas, renderer, camera and mesh. It
hides the side panels/topbar/footer and summary to provide a 1338×664 canvas at
1366×768, preserves camera target/orientation/zoom and mesh buffer hashes, makes no
network request and restores focus on close. Selection invalidation closes expanded
mode and clears the obsolete model.

User-facing future-milestone/duplicate copy was removed. One concise state message
is retained per generation/preview state; STEP download is explicitly "not yet
available" and remains disabled.

## Viewer lifecycle correction (M1.6.4.3.1)

A disposed viewer previously retained `available=true`; a later preview could reuse
it and call `scene.add()` on a null scene, producing persistent preview failure. The
viewer now invalidates `available` on disposal, exposes `isUsable()`, and notifies the
app to unregister itself. The app disposes stale viewers and creates a valid one on
the next preview; a failed initialization no longer permanently blocks Retry. The
generated STEP artifact is retained and retry/recovery does not regenerate CAD.
Expanded mode remains CSS-only and does not dispose the active viewer.

## M1.6.5 prerequisites

- Preserve camera conventions, source coordinates, preview lifecycle/security,
  expanded-mode resource reuse and disabled STEP download until STEP delivery is
  implemented.
- Implement STEP download only with signed artifact lifecycle, source verification,
  scoped access and explicit user action.
- Consider reliable B-rep edge data only if a future backend contract supplies it.
- Consider directory-fsync durability and targeted orphan cleanup only with tests.
