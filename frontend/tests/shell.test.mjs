import test from "node:test";
import assert from "node:assert/strict";
import { readFile, stat as statFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");
const read = (name) => readFile(path.join(root, name), "utf8");

test("workspace shell has three explicit column regions", async () => {
  const html = await read("index.html");
  assert.match(html, /class="workspace"/);
  assert.match(html, /family-panel/);
  assert.match(html, /viewport-region/);
  assert.match(html, /config-panel/);
  assert.match(html, /role="radiogroup"/);
});

test("family tiles are generated for all six accepted families", async () => {
  const app = await read("app.js");
  const mock = await read("mock-data.js");
  for (const label of [
    "Hexagonal bolts",
    "Hex socket screws",
    "Countersunk screws",
    "Set screws",
    "Hexagonal nuts",
    "Plain washers",
  ]) {
    assert.match(mock, new RegExp(label));
  }
  assert.match(app, /family-tile/);
  assert.match(app, /aria-checked/);
});

test("combined thread-length control exists and redundant coverage control does not", async () => {
  const app = await read("app.js");
  const html = await read("index.html");
  assert.match(app, /Thread length/);
  assert.doesNotMatch(html, /id="thread-coverage"/);
  assert.doesNotMatch(html, /Thread coverage/i);
  assert.match(app, /"thread-length"/);
  assert.match(app, /dimension-slider/);
  assert.match(app, /dimension-input/);
});

test("generation is explicit and download remains disabled", async () => {
  const html = await read("index.html");
  const app = await read("app.js");
  const client = await read("api-client.js");
  assert.match(html, /id="generate-model"[^>]*disabled/);
  assert.match(html, /id="generate-status"[^>]*role="status"/);
  assert.match(html, /id="download-step"[^>]*disabled/);
  assert.match(app, /generateCurrentModel/);
  assert.match(app, /canGenerate/);
  assert.match(app, /generationResponseMatches/);
  assert.match(client, /\/api\/v1\/generate/);
  assert.match(client, /\/api\/v1\/artifacts\//);
  assert.doesNotMatch(app, /fetch\s*\(/);
});

test("responsive three-column styling and focus treatment exist", async () => {
  const css = await read("styles.css");
  assert.match(css, /22fr/);
  assert.match(css, /50fr/);
  assert.match(css, /28fr/);
  assert.match(css, /@media \(max-width: 820px\)/);
  assert.match(css, /focus-visible/);
});

test("viewport is clearly marked as a schematic placeholder", async () => {
  const html = await read("index.html");
  const app = await read("app.js");
  assert.match(html, /SCHEMATIC PLACEHOLDER/);
  assert.match(html, /not a generated model/i);
  assert.match(app, /Schematic placeholder/);
  assert.doesNotMatch(app, /from "three"/);
});


test("all eighteen parameter selectors use uniform CAD line assets", async () => {
  const app = await read("app.js");
  assert.match(app, /image\.src = item\.image;/);
  for (const needle of [
    "makeGraphicChoice",
    "point-${value}.svg",
    "drive-set-${drive}.svg",
    "drive-countersunk-${drive}.svg",
    "head-bolt-standard.svg",
    "head-bolt-flanged.svg",
    "head-socket-cylindrical.svg",
    "head-socket-button.svg",
    "head-socket-flanged-button.svg",
    "head-socket-cylindrical.svg",
    "head-socket-button.svg",
    "head-socket-flanged-button.svg",
    "nut-normal.svg",
    "nut-flanged.svg",
    "washer-normal.svg",
  ]) {
    assert.match(app, new RegExp(needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  }
  for (const file of [
    "hex-bolt.png",
    "socket-cap.png",
    "countersunk.png",
    "set-screw.png",
    "hex-nut.png",
    "washer.png",
    "drive-set-internal_hex.svg",
    "drive-set-slotted.svg",
    "drive-countersunk-slotted.svg",
    "drive-countersunk-phillips.svg",
    "drive-countersunk-pozidriv.svg",
    "drive-countersunk-internal_hex.svg",
    "drive-countersunk-hexalobular.svg",
    "point-cup.svg",
    "point-flat.svg",
    "point-cone.svg",
    "point-dog.svg",
    "head-bolt-standard.svg",
    "head-bolt-flanged.svg",
    "head-socket-cylindrical.svg",
    "head-socket-button.svg",
    "head-socket-flanged-button.svg",
    "nut-normal.svg",
    "nut-thin.svg",
    "nut-flanged.svg",
    "washer-normal.svg",
    "washer-large.svg",
  ]) {
    const stat = await statFile(path.join(root, "assets", "fasteners", file));
    assert.ok(stat.size > 1000, file);
  }
});

test("set screws have no specific thread-length option in the UI model", async () => {
  const stateSource = await read("state.js");
  assert.match(stateSource, /set-screw.*threadLength|threadLength.*set-screw/);
  const mock = await read("mock-data.js");
  const start = mock.indexOf('"set-screw"');
  const end = mock.indexOf('"hex-nut"', start);
  assert.ok(start >= 0 && end > start);
  assert.equal(mock.slice(start, end).includes("threadLengths"), false);
});

test("selection summary and download control live under the central viewport", async () => {
  const html = await read("index.html");
  const viewport = html.indexOf("viewport-region");
  const summary = html.indexOf("central-summary");
  const config = html.indexOf("config-panel");
  assert.ok(viewport >= 0 && summary > viewport && config > summary);
  const configSlice = html.slice(config);
  assert.equal(configSlice.includes('id="summary-list"'), false);
  assert.equal(configSlice.includes('id="download-step"'), false);
  const summarySlice = html.slice(summary, config);
  assert.match(summarySlice, /id="summary-list"/);
  assert.match(summarySlice, /id="download-step"/);
});

test("engineering variant images are large enough for desktop inspection", async () => {
  const css = await read("styles.css");
  assert.match(css, /height: 92px/);
  assert.match(css, /graphic-grid/);
});


test("point and drive illustrations declare the correct source semantics", async () => {
  const manifest = JSON.parse(await read("assets/fasteners/manifest.json"));
  for (const point of ["flat", "cone", "dog", "cup"]) {
    const entry = manifest.assets[`point-${point}.svg`];
    assert.equal(entry.source_variant.point, point);
    assert.equal(entry.dataset_revision, "2026-12-07.1");
    assert.equal(entry.scale_group, "set-screw-points");
  }
  for (const drive of ["slotted", "phillips", "pozidriv", "internal_hex", "hexalobular"]) {
    assert.equal(manifest.assets[`drive-countersunk-${drive}.svg`].source_variant.drive, drive);
    assert.equal(manifest.assets[`drive-countersunk-${drive}.svg`].scale_group, "countersunk-drives");
  }
  assert.equal(manifest.assets["drive-set-internal_hex.svg"].dataset_revision, "2026-12-07.1");
  assert.equal(manifest.assets["drive-set-slotted.svg"].dataset_revision, "2026-12-07.2");
  for (const name of ["head-socket-cylindrical.svg", "head-socket-button.svg", "head-socket-flanged-button.svg"]) {
    assert.equal(manifest.assets[name].scale_group, "hex-socket-head-forms");
    assert.equal(manifest.assets[name].rendering_style, "HLR visible-edge SVG");
    assert.equal(manifest.assets[name].display_orientation, "head at top; body extending downward");
  }
  for (const name of ["nut-normal.svg", "nut-thin.svg", "nut-flanged.svg"]) {
    assert.equal(manifest.assets[name].scale_group, "nut-forms");
  }
  for (const name of ["head-bolt-standard.svg", "head-bolt-flanged.svg"]) {
    assert.equal(manifest.assets[name].scale_group, "hex-bolt-head-forms");
    assert.equal(manifest.assets[name].rendering_style, "HLR visible-edge SVG");
    assert.equal(manifest.assets[name].display_orientation, "head at top; body extending downward");
    assert.deepEqual(manifest.assets[name].projection_direction, [1.2, -1.4, 1.0]);
  }
  for (const name of ["head-socket-cylindrical.svg", "head-socket-button.svg", "head-socket-flanged-button.svg"]) {
    assert.equal(manifest.assets[name].scale_group, "hex-socket-head-forms");
    assert.equal(manifest.assets[name].rendering_style, "HLR visible-edge SVG");
    assert.equal(manifest.assets[name].display_orientation, "head at top; body extending downward");
  }
  for (const name of ["nut-normal.svg", "nut-thin.svg", "nut-flanged.svg"]) {
    assert.equal(manifest.assets[name].display_orientation, "bearing face at bottom; bore visible from above");
    assert.deepEqual(manifest.assets[name].projection_direction, [1.15, -1.35, 0.85]);
  }
  for (const name of ["washer-normal.svg", "washer-large.svg"]) {
    assert.equal(manifest.assets[name].scale_group, "washer-forms");
  }
  for (const name of ["hex-bolt.png", "socket-cap.png", "countersunk.png", "set-screw.png", "hex-nut.png", "washer.png"]) {
    assert.equal(manifest.assets[name].rendering_style, "VTK shaded raster");
  }
  assert.equal(Object.keys(manifest.assets).length, 27);
  for (const name of ["nut-normal.svg", "nut-thin.svg", "washer-normal.svg", "washer-large.svg"]) {
    assert.equal(manifest.assets[name].rendering_style, "HLR visible-edge SVG");
  }
});


test("desktop layout constrains workspace height and scrolls parameters independently", async () => {
  const css = await read("styles.css");
  assert.match(css, /@media \(min-width: 1181px\)/);
  assert.match(css, /height: 100vh/);
  assert.match(css, /grid-auto-rows: minmax\(0, 1fr\)/);
  assert.match(css, /config-controls[\s\S]*overflow-y: auto/);
  assert.match(css, /central-summary[\s\S]*min-height: 0/);
  assert.match(css, /download-block[\s\S]*grid-template-columns/);
  assert.match(css, /body\.viewer-expanded/);
});


test("summary exposes live head/form identity and pending tool resolution", async () => {
  const app = await read("app.js");
  const summary = await read("resolved-summary.js");
  assert.match(app, /Head form/);
  assert.match(summary, /Wrench size \(s\)/);
  assert.match(summary, /Allen key \(SW\)/);
  assert.match(summary, /Pending resolution/);
  assert.match(app, /head-bolt-flanged\.svg/);
  assert.match(app, /nut-flanged\.svg/);
  assert.match(app, /Resolving selection…/);
  assert.match(app, /Select a standard to display mechanical dimensions\./);
  assert.match(app, /Resolution failed\. Retry resolution\./);
  assert.match(app, /Resolved from the authoritative catalogue\./);
  assert.match(app, /Preferred identity selected automatically/);
  assert.match(app, /preferredIdentitySelection/);
  assert.match(app, /visibleControls\(state\.familyId, state\.availableOptions\)/);
});


test("summary uses stable semantic groups and explicit unavailable markers", async () => {
  const app = await read("app.js");
  const summary = await read("resolved-summary.js");
  const thread = summary.indexOf("Selection and thread");
  const dimensions = summary.indexOf("Mechanical dimensions");
  const standard = summary.indexOf("Standard and dataset");
  assert.ok(thread >= 0 && dimensions > thread && standard > dimensions);
  for (const label of ["Nominal diameter", "Nominal length", "Thread pitch", "Thread length", "Thread appearance"]) {
    assert.ok(summary.includes(label), label);
  }
  for (const label of ["Wrench size (s)", "Allen key (SW)", "Compatible identities", "Standard"]) {
    assert.ok(app.includes(label) || summary.includes(label), label);
  }
  assert.match(app, /RESOLVED/);
  assert.match(app, /SELECT STANDARD/);
});


test("active configurator consumes live catalogue options rather than mock dimensions", async () => {
  const app = await read("app.js");
  const live = await read("live-state.js");
  const client = await read("api-client.js");
  const html = await read("index.html");
  assert.match(app, /fetchCatalogue/);
  assert.match(app, /fetchOptions/);
  assert.doesNotMatch(app, /mockDimensions/);
  assert.match(client, /\/api\/v1\/catalogue/);
  assert.match(client, /\/api\/v1\/catalogue\/options/);
  assert.match(client, /\/api\/v1\/resolve/);
  assert.match(live, /thread_length_options/);
  assert.match(live, /standard_ambiguous/);
  assert.match(live, /selectedIdentity/);
  assert.match(html, /M1\.9\.2/);
  assert.doesNotMatch(html, /Illustrative data/);
  assert.match(html, /Loading the authoritative catalogue/);
});


test("preview integration uses the local Three.js module and exposes the signed lifecycle", async () => {
  const app = await read("app.js");
  const viewer = await read("preview-viewer.js");
  const html = await read("index.html");
  assert.match(app, /fetchPreview/);
  assert.match(app, /parsePreviewMesh/);
  assert.match(app, /PreviewViewer/);
  assert.match(app, /loadPreviewForArtifact/);
  assert.match(viewer, /from "\.\/vendor\/three\.module\.js"/);
  assert.doesNotMatch(viewer, /https?:\/\/(?!www\.w3\.org\/2000\/svg)/);
  assert.match(html, /preview-viewer/);
  assert.match(html, /Retry preview/);
  assert.match(html, /id="fit-view"/);
});


test("integrated viewer shell exposes compact actions, expanded mode and current messages", async () => {
  const app = await read("app.js");
  const html = await read("index.html");
  assert.match(html, /id="expand-view"/);
  assert.match(html, /class="download-block"/);
  assert.doesNotMatch(html, /download-hint/);
  assert.match(html, /id="download-step"[^>]*disabled/);
  assert.match(app, /downloadCurrentArtifact/);
  assert.match(app, /downloadArtifact/);
  assert.match(app, /function setExpanded/);
  assert.match(app, /viewer-expanded/);
  assert.match(app, /Escape/);
  assert.match(app, /Download STEP/);
});


test("viewer disposal invalidates usability and app recoverably recreates it", async () => {
  const viewer = await read("preview-viewer.js");
  const app = await read("app.js");
  assert.match(viewer, /isUsable\(\)/);
  assert.match(viewer, /this\.disposed = true;\n    this\.available = false;/);
  assert.match(viewer, /onDispose\?\.\(this\)/);
  assert.match(app, /function viewerIsUsable/);
  assert.match(app, /onDispose:/);
  assert.doesNotMatch(app, /if \(viewerInitError\) throw viewerInitError/);
});
