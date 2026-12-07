/**
 * Parser for the accepted indexed-mesh-v1 payload.
 *
 * The backend is authoritative for tessellation and normals. This module only
 * validates and exposes typed-array views; it never repairs or recomputes mesh
 * data and never changes source coordinates.
 */

export const PREVIEW_MAGIC = "FSPV";
export const PREVIEW_VERSION = 1;
export const PREVIEW_HEADER_BYTES = 16;
export const PREVIEW_MAX_BYTES = 32 * 1024 * 1024;
export const PREVIEW_MAX_VERTICES = 500_000;
export const PREVIEW_MAX_TRIANGLES = 750_000;
const NORMAL_UNIT_TOLERANCE = 1e-3;

export class PreviewParseError extends Error {
  constructor(message, { code = "preview_invalid_mesh" } = {}) {
    super(message);
    this.name = "PreviewParseError";
    this.code = code;
  }
}

function isLittleEndian() {
  return new Uint8Array(new Uint16Array([1]).buffer)[0] === 1;
}

function finiteArray(array, label) {
  for (let index = 0; index < array.length; index += 1) {
    if (!Number.isFinite(array[index])) {
      throw new PreviewParseError(`${label} contains a non-finite value.`, {
        code: "preview_non_finite",
      });
    }
  }
}

export function parsePreviewMesh(input, {
  maxBytes = PREVIEW_MAX_BYTES,
  maxVertices = PREVIEW_MAX_VERTICES,
  maxTriangles = PREVIEW_MAX_TRIANGLES,
} = {}) {
  const buffer = input instanceof ArrayBuffer
    ? input
    : ArrayBuffer.isView(input)
      ? input.buffer.slice(input.byteOffset, input.byteOffset + input.byteLength)
      : null;
  if (!(buffer instanceof ArrayBuffer)) {
    throw new PreviewParseError("Preview payload is not a binary buffer.", {
      code: "preview_invalid_payload",
    });
  }
  if (buffer.byteLength < PREVIEW_HEADER_BYTES) {
    throw new PreviewParseError("Preview header is truncated.", { code: "preview_truncated" });
  }
  if (!Number.isInteger(maxBytes) || maxBytes < PREVIEW_HEADER_BYTES) {
    throw new PreviewParseError("Preview size limit is invalid.", { code: "preview_invalid_limit" });
  }
  if (buffer.byteLength > maxBytes) {
    throw new PreviewParseError("Preview exceeds the accepted byte limit.", { code: "preview_too_large" });
  }

  const header = new DataView(buffer);
  const magic = String.fromCharCode(
    header.getUint8(0), header.getUint8(1), header.getUint8(2), header.getUint8(3),
  );
  if (magic !== PREVIEW_MAGIC) {
    throw new PreviewParseError("Preview magic is invalid.", { code: "preview_bad_magic" });
  }
  const version = header.getUint16(4, true);
  const flags = header.getUint16(6, true);
  if (version !== PREVIEW_VERSION) {
    throw new PreviewParseError(`Unsupported preview version ${version}.`, { code: "preview_bad_version" });
  }
  if (flags !== 0) {
    throw new PreviewParseError("Preview flags are not supported.", { code: "preview_bad_flags" });
  }
  const vertexCount = header.getUint32(8, true);
  const triangleCount = header.getUint32(12, true);
  if (vertexCount < 1 || triangleCount < 1) {
    throw new PreviewParseError("Preview mesh is empty.", { code: "preview_empty" });
  }
  if (!Number.isInteger(maxVertices) || vertexCount > maxVertices) {
    throw new PreviewParseError("Preview vertex count exceeds the accepted limit.", {
      code: "preview_too_many_vertices",
    });
  }
  if (!Number.isInteger(maxTriangles) || triangleCount > maxTriangles) {
    throw new PreviewParseError("Preview triangle count exceeds the accepted limit.", {
      code: "preview_too_many_triangles",
    });
  }

  const positionsBytes = vertexCount * 12;
  const normalsBytes = vertexCount * 12;
  const indicesBytes = triangleCount * 12;
  const expectedBytes = PREVIEW_HEADER_BYTES + positionsBytes + normalsBytes + indicesBytes;
  if (expectedBytes !== buffer.byteLength) {
    throw new PreviewParseError("Preview byte layout does not match its counts.", {
      code: "preview_bad_length",
    });
  }
  if (!isLittleEndian()) {
    throw new PreviewParseError("This browser does not expose little-endian typed arrays.", {
      code: "preview_bad_endianness",
    });
  }

  const positions = new Float32Array(buffer, PREVIEW_HEADER_BYTES, vertexCount * 3);
  const normals = new Float32Array(buffer, PREVIEW_HEADER_BYTES + positionsBytes, vertexCount * 3);
  const indices = new Uint32Array(buffer, PREVIEW_HEADER_BYTES + positionsBytes + normalsBytes, triangleCount * 3);

  finiteArray(positions, "Preview positions");
  finiteArray(normals, "Preview normals");
  for (let index = 0; index < normals.length; index += 3) {
    const length = Math.hypot(normals[index], normals[index + 1], normals[index + 2]);
    if (!Number.isFinite(length) || Math.abs(length - 1) > NORMAL_UNIT_TOLERANCE) {
      throw new PreviewParseError("Preview normal is not unit length.", {
        code: "preview_bad_normal",
      });
    }
  }
  let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity, zmin = Infinity, zmax = -Infinity;
  for (let index = 0; index < positions.length; index += 3) {
    const x = positions[index], y = positions[index + 1], z = positions[index + 2];
    if (x < xmin) xmin = x;
    if (x > xmax) xmax = x;
    if (y < ymin) ymin = y;
    if (y > ymax) ymax = y;
    if (z < zmin) zmin = z;
    if (z > zmax) zmax = z;
  }
  for (let index = 0; index < indices.length; index += 1) {
    if (indices[index] >= vertexCount) {
      throw new PreviewParseError("Preview triangle index is out of range.", {
        code: "preview_bad_index",
      });
    }
  }
  return {
    positions,
    normals,
    indices,
    vertexCount,
    triangleCount,
    byteLength: buffer.byteLength,
    bbox: [xmin, xmax, ymin, ymax, zmin, zmax],
  };
}
