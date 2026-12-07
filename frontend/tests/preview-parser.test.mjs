import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  PREVIEW_HEADER_BYTES,
  PreviewParseError,
  parsePreviewMesh,
} from "../preview-parser.js";

function meshBuffer({
  magic = "FSPV", version = 1, flags = 0, vertices = 3, triangles = 1,
  positions = [0, 0, 0, 1, 0, 0, 0, 1, 0],
  normals = [0, 0, 1, 0, 0, 1, 0, 0, 1],
  indices = [0, 1, 2], byteLength = null,
} = {}) {
  const buffer = new ArrayBuffer(byteLength ?? PREVIEW_HEADER_BYTES + positions.length * 4 + normals.length * 4 + indices.length * 4);
  if (buffer.byteLength < PREVIEW_HEADER_BYTES) return buffer;
  const view = new DataView(buffer);
  for (let index = 0; index < 4; index += 1) view.setUint8(index, magic.charCodeAt(index));
  view.setUint16(4, version, true);
  view.setUint16(6, flags, true);
  view.setUint32(8, vertices, true);
  view.setUint32(12, triangles, true);
  let offset = PREVIEW_HEADER_BYTES;
  for (const value of positions) { view.setFloat32(offset, value, true); offset += 4; }
  for (const value of normals) { view.setFloat32(offset, value, true); offset += 4; }
  for (const value of indices) { view.setUint32(offset, value, true); offset += 4; }
  return buffer;
}

test("parses the accepted indexed-mesh layout without changing coordinates", () => {
  const mesh = parsePreviewMesh(meshBuffer());
  assert.equal(mesh.vertexCount, 3);
  assert.equal(mesh.triangleCount, 1);
  assert.deepEqual([...mesh.positions], [0, 0, 0, 1, 0, 0, 0, 1, 0]);
  assert.deepEqual([...mesh.normals], [0, 0, 1, 0, 0, 1, 0, 0, 1]);
  assert.deepEqual([...mesh.indices], [0, 1, 2]);
  assert.deepEqual(mesh.bbox, [0, 1, 0, 1, 0, 0]);
});

test("rejects malformed headers and lengths", () => {
  assert.throws(() => parsePreviewMesh(meshBuffer({ magic: "BAD!" })), (error) => error.code === "preview_bad_magic");
  assert.throws(() => parsePreviewMesh(meshBuffer({ version: 2 })), (error) => error.code === "preview_bad_version");
  assert.throws(() => parsePreviewMesh(meshBuffer({ flags: 1 })), (error) => error.code === "preview_bad_flags");
  assert.throws(() => parsePreviewMesh(meshBuffer({ byteLength: 12 })), (error) => error.code === "preview_truncated");
  assert.throws(() => parsePreviewMesh(meshBuffer({ byteLength: 200 })), (error) => error.code === "preview_bad_length");
});

test("rejects limits, non-finite values, bad normals and out-of-range indices", () => {
  assert.throws(
    () => parsePreviewMesh(meshBuffer({ vertices: 500001, triangles: 1, positions: new Array(500001 * 3).fill(0), normals: new Array(500001 * 3).fill(0) })),
    (error) => error.code === "preview_bad_length" || error.code === "preview_too_many_vertices",
  );
  assert.throws(
    () => parsePreviewMesh(meshBuffer({ positions: [NaN, 0, 0, 1, 0, 0, 0, 1, 0] })),
    (error) => error.code === "preview_non_finite",
  );
  assert.throws(
    () => parsePreviewMesh(meshBuffer({ normals: [0, 0, 2, 0, 0, 1, 0, 0, 1] })),
    (error) => error.code === "preview_bad_normal",
  );
  assert.throws(
    () => parsePreviewMesh(meshBuffer({ indices: [0, 1, 9] })),
    (error) => error.code === "preview_bad_index",
  );
});

test("accepts a response view and rejects non-binary input", () => {
  const buffer = meshBuffer();
  const view = new Uint8Array(buffer);
  assert.equal(parsePreviewMesh(view).vertexCount, 3);
  assert.throws(() => parsePreviewMesh("not a buffer"), (error) => error instanceof PreviewParseError);
});

test("rejects an oversized response before exposing arrays", () => {
  assert.throws(
    () => parsePreviewMesh(meshBuffer(), { maxBytes: 50 }),
    (error) => error.code === "preview_too_large",
  );
});


test("parses an actual backend-generated indexed mesh when a fixture is supplied", {
  skip: !process.env.FS_PREVIEW_FIXTURE,
}, () => {
  const buffer = readFileSync(process.env.FS_PREVIEW_FIXTURE);
  const mesh = parsePreviewMesh(buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.byteLength));
  assert.ok(mesh.vertexCount > 0);
  assert.ok(mesh.triangleCount > 0);
  assert.equal(mesh.positions.length, mesh.vertexCount * 3);
  assert.equal(mesh.indices.length, mesh.triangleCount * 3);
  assert.ok(mesh.positions.every(Number.isFinite));
  assert.ok(mesh.normals.every(Number.isFinite));
});
