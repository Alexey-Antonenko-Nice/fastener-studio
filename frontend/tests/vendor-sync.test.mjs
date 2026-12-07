import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { resolve } from "node:path";

function digest(path) {
  return createHash("sha256").update(readFileSync(path)).digest("hex");
}

test("vendored Three.js version, license and build files stay synchronized", () => {
  const packageJson = JSON.parse(readFileSync(resolve("package.json"), "utf8"));
  const lock = JSON.parse(readFileSync(resolve("package-lock.json"), "utf8"));
  assert.equal(packageJson.dependencies.three, "0.180.0");
  assert.equal(lock.packages["node_modules/three"].version, packageJson.dependencies.three);
  assert.equal(lock.packages["node_modules/three"].license, "MIT");

  const core = readFileSync(resolve("vendor/three.core.js"), "utf8");
  assert.match(core, /const REVISION = '180';/);
  assert.match(readFileSync(resolve("vendor/three-LICENSE.txt"), "utf8"), /MIT/);

  const modulePath = resolve("node_modules/three/build/three.module.js");
  const corePath = resolve("node_modules/three/build/three.core.js");
  if (existsSync(modulePath) && existsSync(corePath)) {
    assert.equal(digest(resolve("vendor/three.module.js")), digest(modulePath));
    assert.equal(digest(resolve("vendor/three.core.js")), digest(corePath));
  }
});
