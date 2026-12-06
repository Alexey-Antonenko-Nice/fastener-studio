# Preview foundation (M1.6.4.1)

## Scope

This milestone adds a narrow backend foundation for a future browser preview. It
does **not** replace the schematic viewport, does not add an interactive frontend
viewer and does not activate STEP downloading.

The preview mesh is always derived from the same validated STEP artifact as the
download. No independent JavaScript CAD generator exists.

## Selected format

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

Header size 16 bytes. Settings and source identity are carried in response
headers; the payload contains only geometry arrays. Content type is
`application/vnd.fastener.preview-mesh`.

Measured comparison on five representative STEP artifacts: indexed mesh
1,206,584 bytes total, binary STL 1,799,460 bytes and GLB 1,210,444 bytes.
Indexed mesh was the smallest, preserves explicit normals/winding and needs no
GLTF runtime. STL duplicates all triangle vertices and has no smooth vertex
normals. GLB was 3,860 bytes larger than the indexed mesh on the same samples and
would add a GLTF loader dependency for M1.6.4.2.

## Tessellation source

The worker re-imports and tessellates the **verified STEP cache artifact**. It does
not regenerate CAD. This supports existing warm cache entries and guarantees that
preview and STEP refer to the same source bytes. The application copies only the
verified cache artifact into the worker's owned job directory; no caller-created
path crosses the process boundary.

## Accuracy policy

- linear deflection **0.02 mm**
- angular deflection **0.2 rad**
- crease/smoothing angle **35°**

The mesh retains cylindrical/elliptical smoothness through vertex normals while
splitting normals at sharp hex flats, chamfers and unrelated face boundaries.
Coordinates remain source millimetres with Z as the fastener axis; no axis
conversion or independent normalization is applied.

Measured 32 preview specimens:

- all finite positions/normals
- no zero-area triangles
- no boundary edges or non-manifold edges after position welding
- consistent outward winding
- maximum volume deviation 0.00513 relative (0.513%)
- maximum bounding-box error 0.01865 mm
- maximum 13,395 vertices, 15,596 triangles, 508,648 mesh bytes
- worst observed preview wall time 6.88 s including worker startup

These are tessellation tolerances, not a claim of exact B-rep equivalence.

## Preview identity

```text
sha256({
  source_sha256,
  format, format_version,
  linear_deflection_mm, angular_deflection_rad, crease_angle_deg,
  exporter_revision
})
```

This identity is separate from the STEP cache identity. It is returned in
`X-Preview-Identity`; it is not a STEP cache key and does not alter existing cache
compatibility.

## Cache relationship

The foundation intentionally does **not** persist preview files. Existing STEP
cache quotas, leases, manifests and cleanup are unchanged. Preview generation
holds the STEP artifact lease and releases it after generating the response.

A future M1.6.4.2 sidecar cache is proposed at
`<cache_root>/previews/<namespace>/<identity>` with atomic publication and its own
size/entry limits. Preview eviction or corruption must never remove or mutate a
STEP entry. Adding that sidecar must not require invalidating existing STEP
caches or changing generator/exporter compatibility revisions.

## Security and limits

`GET /api/v1/artifacts/{id}/preview` uses the existing signed token and scope
re-resolution. It rejects invalid, expired and now-test-only tokens with 404 before
preview work. It never accepts a filesystem path and cannot bypass catalogue or
production eligibility. Bounds:

- vertices 500,000
- triangles 750,000
- preview bytes 32 MiB
- existing 120 s worker timeout and concurrency gate
- existing 16 MiB STEP source bound

Preview failures are structured (`preview_unavailable`, worker/cache errors) and
do not invalidate the STEP artifact.

## Frontend boundary

No viewport, controls, generation lifecycle, download behavior or mechanical
summary changed. M1.6.4.2 will add an indexed-mesh parser, camera fitting, smooth
normal rendering, optional edge rendering and the interactive viewer. It will
consume the same `preview_url` exposed in artifact metadata.
