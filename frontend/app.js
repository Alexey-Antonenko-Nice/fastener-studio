// Fastener Studio M1.6.3.2 live catalogue/options configurator.
// Vanilla ES modules: no framework, no bundler, no JavaScript geometry engine.

import { downloadArtifact, downloadUrlValid, fetchCatalogue, fetchOptions, fetchPreview, generateModel, resolveSelection } from "./api-client.js";
import { parsePreviewMesh } from "./preview-parser.js";
import { PreviewViewer } from "./preview-viewer.js";
import { previewResponseIsCurrent } from "./preview-state.js";
import { formatMetricDiameter, resolveDimensionInput, sliderIndexForValue } from "./dimension-input.js";
import {
  FAMILIES,
  FAMILY_BY_ID,
  applyCatalogue,
  applyCatalogueError,
  applyLiveOptions,
  applyLiveOptionsError,
  applyResolveAmbiguous,
  applyResolveError,
  applyResolveSuccess,
  applyGenerationError,
  applyGenerationSuccess,
  applyPreviewError,
  applyPreviewReady,
  beginGenerationRequest,
  beginPreviewRequest,
  beginLiveOptionsRequest,
  beginResolveRequest,
  canGenerate,
  createLiveState,
  generationPayload,
  generationResponseMatches,
  generationSignature,
  headFormLabel,
  identityKey,
  liveResolveKey,
  liveResolvePayload,
  markResolveNoIdentity,
  selectLiveIdentity,
  selectionComplete,
  liveSelectionDescription,
  liveOptionsPayload,
  liveThreadLengthOptions,
  liveThreadLengthValue,
  normalizeLiveSelection,
  normalizeOptions,
  preferredIdentitySelection,
  nutFormLabel,
  parseLiveThreadLength,
  selectLiveFamily,
  setCatalogueLoading,
  updateLiveSelection,
  visibleControls,
  washerSeriesLabel,
  applyDownloadError,
  applyDownloadStarted,
  beginDownloadRequest,
  canDownload,
  canRetryPreview,
  resetDownload,
} from "./live-state.js";
import { buildSummaryGroups, candidateDiscriminators } from "./resolved-summary.js";

const byId = (id) => document.getElementById(id);
let state = createLiveState();
let optionsAbort = null;
let optionsRun = 0;
let resolveAbort = null;
let resolveRun = 0;
let generationAbort = null;
let generationRun = 0;
let previewAbort = null;
let previewRun = 0;
let previewViewer = null;
let renderedArtifact = null;
let downloadAbort = null;
let expanded = false;
let expandReturnFocus = null;
let pendingFocus = null;
const candidateDetailCache = new Map();

const DRIVE_LABELS = {
  external_hex: "External hex",
  internal_hex: "Internal hex socket",
  slotted: "Slotted",
  phillips: "Phillips-style cross",
  pozidriv: "Pozidriv-style cross",
  hexalobular: "Hexalobular",
};
const POINT_LABELS = { cup: "Cup point", flat: "Flat point", cone: "Cone point", dog: "Dog point" };
const NUT_LABELS = { hex: "Normal", thin_hex: "Thin", flanged: "Flanged" };
const WASHER_LABELS = { flat: "Normal series", large_flat: "Large series" };
const REPRESENTATION_LABELS = { simplified: "Simplified", visual: "Visual", not_applicable: "Not applicable" };

function displayMm(value) {
  return String(value ?? "").replace(/\.0$/, "");
}

function optionLabel(kind, value) {
  if (kind === "drive") return DRIVE_LABELS[value] ?? value;
  if (kind === "point") return POINT_LABELS[value] ?? value;
  if (kind === "nutForm") return NUT_LABELS[value] ?? value;
  if (kind === "washerForm") return WASHER_LABELS[value] ?? value;
  if (kind === "appearance") return REPRESENTATION_LABELS[value] ?? value;
  return String(value);
}

function makeSelect(id, label, options, value, onChange, help, disabled = false) {
  const group = document.createElement("div");
  group.className = "control-group";
  const labelNode = document.createElement("label");
  labelNode.htmlFor = id;
  labelNode.textContent = label;
  const select = document.createElement("select");
  select.id = id;
  select.disabled = disabled;
  for (const item of options) {
    const option = document.createElement("option");
    option.value = String(item.value ?? item);
    option.textContent = item.label ?? String(item);
    if (option.value === String(value)) option.selected = true;
    select.append(option);
  }
  select.addEventListener("change", () => onChange(select.value));
  group.append(labelNode, select);
  if (help) {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = help;
    group.append(note);
  }
  return group;
}

function makeDiscreteSlider({
  id,
  label,
  items,
  value,
  onCommit,
  help,
  kind = "dimension",
  disabled = false,
  emptyMessage = "No compatible catalogue values.",
  onUnresolved = null,
}) {
  const group = document.createElement("div");
  group.className = "control-group dimension-control";
  const heading = document.createElement("div");
  heading.className = "dimension-heading";
  const labelNode = document.createElement("label");
  labelNode.htmlFor = `${id}-input`;
  labelNode.className = "control-label";
  labelNode.textContent = label;
  const input = document.createElement("input");
  input.type = "text";
  input.id = `${id}-input`;
  input.className = "dimension-input";
  input.autocomplete = "off";
  input.inputMode = kind === "thread" ? "text" : "decimal";
  input.disabled = disabled || items.length === 0;
  heading.append(labelNode, input);
  group.append(heading);

  const range = document.createElement("input");
  range.type = "range";
  range.id = `${id}-slider`;
  range.className = "dimension-slider";
  range.min = "0";
  range.max = String(Math.max(items.length - 1, 0));
  range.step = "1";
  range.disabled = disabled || items.length <= 1;
  range.setAttribute("aria-label", `${label} slider`);
  group.append(range);

  const scale = document.createElement("div");
  scale.className = "slider-scale";
  const first = document.createElement("span");
  const last = document.createElement("span");
  first.textContent = items.length ? items[0].label : "Unavailable";
  last.textContent = items.length ? items[items.length - 1].label : "";
  if (items.length <= 1) last.textContent = "";
  scale.append(first, last);
  group.append(scale);

  const validation = document.createElement("p");
  validation.className = "dimension-validation";
  validation.id = `${id}-validation`;
  validation.setAttribute("role", "status");
  validation.setAttribute("aria-live", "polite");
  group.append(validation);
  const setValidation = (message, state = "") => {
    validation.textContent = message;
    validation.classList.toggle("is-invalid", state === "invalid");
    validation.classList.toggle("is-loading", state === "loading");
  };
  input.setAttribute("aria-describedby", `${id}-validation`);
  range.setAttribute("aria-describedby", `${id}-validation`);

  let committed = items.find((item) => item.value === String(value)) ?? items[0] ?? null;
  const showCommitted = () => {
    if (!committed) {
      input.value = "";
      range.value = "0";
      input.setAttribute("aria-label", `${label} value`);
      range.setAttribute("aria-valuetext", "No compatible values");
      return;
    }
    input.value = committed.text;
    range.value = String(Math.max(items.indexOf(committed), 0));
    input.setAttribute("aria-label", `${label} value`);
    range.setAttribute("aria-valuetext", committed.label);
  };
  showCommitted();
  if (!items.length) setValidation(emptyMessage, "loading");
  else if (disabled) setValidation("Loading compatible options…", "loading");

  const clearValidation = () => {
    if (items.length) setValidation(disabled ? "Loading compatible options…" : "", disabled ? "loading" : "");
  };
  const chooseIndex = (index, { commit = false } = {}) => {
    const item = items[index];
    if (!item) return;
    if (commit) {
      committed = item;
      input.value = item.text;
      range.setAttribute("aria-valuetext", item.label);
      setValidation("");
      onCommit(item.value);
    } else {
      input.value = item.text;
      range.setAttribute("aria-valuetext", item.label);
      setValidation("");
    }
  };

  range.addEventListener("input", () => {
    chooseIndex(Number(range.value), { commit: false });
  });
  range.addEventListener("change", () => {
    const item = items[Number(range.value)];
    if (!item) return;
    if (committed?.value === item.value) {
      input.value = item.text;
      return;
    }
    chooseIndex(Number(range.value), { commit: true });
  });

  input.addEventListener("input", clearValidation);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      showCommitted();
      setValidation("");
      return;
    }
    if (event.key !== "Enter") return;
    event.preventDefault();
    const item = resolveDimensionInput(input.value, items, kind);
    if (!item) {
      if (onUnresolved && onUnresolved(input.value)) {
        setValidation("Switching to a compatible standard…", "loading");
        return;
      }
      setValidation(`Unsupported value. Choose an available ${kind === "thread" ? "thread length" : "catalogue value"}.`, "invalid");
      return;
    }
    if (item.value === committed?.value) {
      input.value = item.text;
      setValidation("");
      return;
    }
    committed = item;
    chooseIndex(items.indexOf(item), { commit: true });
  });
  input.addEventListener("blur", () => {
    if (input.value === committed?.text) {
      setValidation("");
      return;
    }
    const item = resolveDimensionInput(input.value, items, kind);
    if (!item) {
      showCommitted();
      setValidation("Invalid value restored to the committed catalogue value.", "invalid");
      return;
    }
    if (item.value === committed?.value) {
      input.value = item.text;
      setValidation("");
      return;
    }
    committed = item;
    chooseIndex(items.indexOf(item), { commit: true });
  });

  if (help) {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = help;
    group.append(note);
  }
  return group;
}

function makeStatic(label, value, help) {
  const group = document.createElement("div");
  group.className = "control-group";
  const labelNode = document.createElement("span");
  labelNode.className = "control-label";
  labelNode.textContent = label;
  const valueNode = document.createElement("div");
  valueNode.className = "static-value";
  valueNode.textContent = value;
  group.append(labelNode, valueNode);
  if (help) {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = help;
    group.append(note);
  }
  return group;
}

function makeStatus(message, { error = false } = {}) {
  const node = document.createElement("p");
  node.className = error ? "catalogue-status is-error" : "catalogue-status";
  node.setAttribute("role", "status");
  node.textContent = message;
  return node;
}

function makeRetry(label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "retry-button";
  button.textContent = label;
  button.addEventListener("click", action);
  return button;
}

function makeRadioRow(label, name, options, value, onChange, help, disabled = false) {
  const fieldset = document.createElement("fieldset");
  fieldset.className = "control-group";
  fieldset.style.border = "0";
  fieldset.style.padding = "0";
  fieldset.style.margin = "0";
  const legend = document.createElement("legend");
  legend.className = "control-label";
  legend.textContent = label;
  legend.style.padding = "0";
  const row = document.createElement("div");
  row.className = "radio-row";
  for (const item of options) {
    const pill = document.createElement("label");
    pill.className = "radio-pill";
    const input = document.createElement("input");
    input.type = "radio";
    input.name = name;
    input.value = item.value ?? item;
    input.checked = input.value === String(value);
    input.disabled = disabled;
    input.addEventListener("change", () => {
      if (input.checked) onChange(input.value);
    });
    const text = document.createElement("span");
    text.textContent = item.label ?? String(item);
    pill.append(input, text);
    row.append(pill);
  }
  fieldset.append(legend, row);
  if (help) {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = help;
    fieldset.append(note);
  }
  return fieldset;
}

function makeGraphicChoice(label, name, options, value, onChange, help, columns = 2, disabled = false) {
  const fieldset = document.createElement("fieldset");
  fieldset.className = "control-group graphic-choice";
  fieldset.style.border = "0";
  fieldset.style.padding = "0";
  fieldset.style.margin = "0";
  const legend = document.createElement("legend");
  legend.className = "control-label";
  legend.textContent = label;
  legend.style.padding = "0";
  const grid = document.createElement("div");
  grid.className = "graphic-grid";
  grid.style.gridTemplateColumns = `repeat(${columns}, minmax(0, 1fr))`;
  for (const item of options) {
    const choice = document.createElement("label");
    choice.className = "graphic-option";
    const input = document.createElement("input");
    input.type = "radio";
    input.name = name;
    input.value = item.value;
    input.checked = input.value === String(value);
    input.disabled = disabled;
    input.addEventListener("change", () => {
      if (input.checked) onChange(input.value);
    });
    const card = document.createElement("span");
    card.className = "graphic-card";
    const image = document.createElement("img");
    image.src = item.image;
    image.alt = "";
    image.loading = "lazy";
    const text = document.createElement("span");
    text.className = "graphic-label";
    text.textContent = item.label;
    card.append(image, text);
    choice.append(input, card);
    grid.append(choice);
  }
  fieldset.append(legend, grid);
  if (help) {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = help;
    fieldset.append(note);
  }
  return fieldset;
}

function driveImage(familyId, drive) {
  if (familyId === "set-screw") return `assets/fasteners/drive-set-${drive}.svg`;
  if (familyId === "countersunk") return `assets/fasteners/drive-countersunk-${drive}.svg`;
  return null;
}

function renderFamilyTiles() {
  const grid = byId("family-grid");
  grid.replaceChildren();
  const catalogueReady = state.catalogueRequest.status === "ready" && !state.catalogueEmpty;
  const availableFamilies = FAMILIES.filter((family) => catalogueReady && state.familyAvailability?.[family.id]?.available);
  for (const family of FAMILIES) {
    const available = availableFamilies.includes(family);
    const tile = document.createElement("button");
    tile.type = "button";
    tile.className = "family-tile";
    if (!available) tile.classList.add("is-unavailable");
    tile.dataset.family = family.id;
    tile.disabled = !available;
    tile.setAttribute("role", "radio");
    tile.setAttribute("aria-checked", String(family.id === state.familyId && available));
    tile.tabIndex = family.id === state.familyId && available ? 0 : -1;
    tile.innerHTML = `<img class="family-image" src="${family.asset}" alt=""><span class="family-tile-label">${family.label}</span>`;
    tile.addEventListener("click", () => {
      if (!available) return;
      state = selectLiveFamily(state, family.id);
      render();
      refreshOptions();
    });
    tile.addEventListener("keydown", (event) => {
      const keys = ["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"];
      if (!keys.includes(event.key) || availableFamilies.length === 0) return;
      event.preventDefault();
      const index = availableFamilies.findIndex((item) => item.id === family.id);
      const delta = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : -1;
      const next = availableFamilies[(Math.max(index, 0) + delta + availableFamilies.length) % availableFamilies.length];
      state = selectLiveFamily(state, next.id);
      render();
      refreshOptions();
      byId(`family-${next.id}`)?.focus();
    });
    tile.id = `family-${family.id}`;
    grid.append(tile);
  }
}

function previewStale(run, artifact, signature, requestEpoch, previewToken) {
  return !previewResponseIsCurrent({
    run,
    currentRun: previewRun,
    requestEpoch,
    currentRequestEpoch: state.request?.epoch,
    previewToken,
    currentPreviewToken: state.preview?.epoch,
    artifactId: artifact.id,
    currentArtifactId: state.artifact?.id,
    artifactSha256: artifact.sha256,
    currentArtifactSha256: state.artifact?.sha256,
    signature,
    currentSignature: generationSignature(state),
    status: state.preview?.status,
  });
}

function previewSuperseded(run, artifact, signature, requestEpoch, previewToken) {
  return (
    run !== previewRun ||
    state.request?.epoch !== requestEpoch ||
    state.artifact?.id !== artifact.id ||
    state.artifact?.sha256 !== artifact.sha256 ||
    state.artifact?.signature !== signature ||
    generationSignature(state) !== signature ||
    state.preview?.epoch !== previewToken
  );
}

function invalidateRenderedPreview() {
  previewAbort?.abort();
  previewAbort = null;
  previewRun += 1;
  previewViewer?.clear();
  renderedArtifact = null;
  byId("viewport-stage")?.classList.remove("has-preview");
}

function syncPreviewArtifact() {
  const artifact = state.artifact;
  const signature = generationSignature(state);
  if (!artifact) {
    if (renderedArtifact || previewAbort) invalidateRenderedPreview();
    return;
  }
  if (renderedArtifact && (
    renderedArtifact.id !== artifact.id ||
    renderedArtifact.sha256 !== artifact.sha256 ||
    renderedArtifact.signature !== signature ||
    !signature
  )) {
    invalidateRenderedPreview();
  }
}

function handleViewerError(message) {
  const artifact = state.artifact;
  if (!artifact || state.preview?.status !== "ready") return;
  state = applyPreviewError(state, state.preview.epoch, artifact, generationSignature(state), {
    code: "webgl_context_lost",
    message: message || "The browser lost the WebGL context.",
  });
  invalidateRenderedPreview();
  render();
}

function viewerIsUsable(viewer) {
  return Boolean(viewer?.isUsable?.());
}

function ensurePreviewViewer() {
  if (!viewerIsUsable(previewViewer)) {
    previewViewer?.dispose();
    previewViewer = null;
  }
  if (viewerIsUsable(previewViewer)) return previewViewer;
  const host = byId("preview-viewer");
  if (!host) throw new Error("The preview viewport is unavailable.");
  const viewer = new PreviewViewer(host, {
    onError: handleViewerError,
    onDispose: (disposed) => {
      if (previewViewer === disposed) previewViewer = null;
      if (expanded) closeExpandedForInvalidPreview();
    },
  });
  previewViewer = viewer;
  try {
    viewer.initialize();
  } catch (error) {
    if (previewViewer === viewer) previewViewer = null;
    viewer.dispose();
    throw error;
  }
  return viewer;
}

function safeDownloadFilename(value) {
  if (typeof value !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,118}\.step$/i.test(value)) {
    throw new Error("The artifact filename is not safe for browser delivery.");
  }
  if (value.includes("..") || value.includes("/") || value.includes("\\")) {
    throw new Error("The artifact filename is not safe for browser delivery.");
  }
  return value;
}

function downloadStale(run, artifact, signature, requestEpoch) {
  return (
    state.download?.run !== run ||
    state.request?.epoch !== requestEpoch ||
    state.artifact?.id !== artifact.id ||
    state.artifact?.sha256 !== artifact.sha256 ||
    state.artifact?.signature !== signature ||
    generationSignature(state) !== signature
  );
}

function syncDownloadArtifact() {
  const download = state.download;
  if (!download || download.status !== "downloading") return;
  const signature = generationSignature(state);
  if (!state.artifact || state.artifact.id !== download.artifactId ||
      state.artifact.signature !== signature) {
    downloadAbort?.abort();
    downloadAbort = null;
    state = resetDownload(state);
  }
}

async function downloadCurrentArtifact() {
  if (!canDownload(state)) return;
  const artifact = state.artifact;
  const signature = generationSignature(state);
  const requestEpoch = state.request?.epoch;
  if (!artifact || !signature || !requestEpoch) return;
  let filename;
  try {
    filename = safeDownloadFilename(artifact.filename);
  } catch (error) {
    state = applyDownloadError(state, state.download?.run ?? 0, artifact, {
      code: "download_invalid_filename",
      message: error.message,
    });
    render();
    return;
  }
  if (!downloadUrlValid(artifact.downloadUrl)) {
    state = applyDownloadError(state, state.download?.run ?? 0, artifact, {
      code: "download_invalid_url",
      message: "The artifact download URL is not authorized.",
    });
    render();
    return;
  }
  state = beginDownloadRequest(state, artifact);
  const run = state.download.run;
  downloadAbort?.abort();
  const controller = new AbortController();
  downloadAbort = controller;
  const timingStarted = performance.now();
  render();
  try {
    const transfer = await downloadArtifact(artifact.downloadUrl, {
      signal: controller.signal,
      expectedBytes: artifact.bytes,
      expectedSha256: artifact.sha256,
    });
    if (downloadStale(run, artifact, signature, requestEpoch)) return;
    const blob = new Blob([transfer.bytes], { type: "application/step" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.rel = "noopener";
    anchor.style.display = "none";
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    const initiationMs = performance.now() - timingStarted;
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    window.__fastenerDownloadMetrics = {
      artifactId: artifact.id,
      bytes: transfer.bytesLength,
      sha256: transfer.sha256,
      networkMs: transfer.networkMs,
      verificationMs: transfer.verificationMs,
      initiationMs,
      totalMs: performance.now() - timingStarted,
    };
    state = applyDownloadStarted(state, run, artifact);
    render();
  } catch (error) {
    if (error?.name === "AbortError") return;
    if (downloadStale(run, artifact, signature, requestEpoch)) return;
    state = applyDownloadError(state, run, artifact, {
      code: error?.code ?? "download_error",
      message: error?.message ?? "The STEP download failed.",
      status: error?.status ?? 0,
      requestId: error?.requestId ?? null,
    });
    render();
  } finally {
    if (downloadAbort === controller) downloadAbort = null;
  }
}

async function loadPreviewForArtifact(artifact = state.artifact) {
  if (!artifact?.previewUrl || !state.artifact || state.artifact.id !== artifact.id) return;
  const signature = generationSignature(state);
  if (!signature || artifact.signature !== signature) return;
  const requestEpoch = state.request.epoch;
  previewAbort?.abort();
  previewAbort = new AbortController();
  previewRun += 1;
  const run = previewRun;
  const controller = previewAbort;
  state = beginPreviewRequest(state, artifact, signature);
  const previewToken = state.preview.epoch;
  const metricsStarted = performance.now();
  let networkMs = 0;
  let parseMs = 0;
  let prepareMs = 0;
  render();
  try {
    const transfer = await fetchPreview(artifact.previewUrl, { signal: controller.signal });
    networkMs = performance.now() - metricsStarted;
    if (previewStale(run, artifact, signature, requestEpoch, previewToken)) return;
    const parserStarted = performance.now();
    const mesh = parsePreviewMesh(transfer.buffer);
    parseMs = performance.now() - parserStarted;
    if (previewStale(run, artifact, signature, requestEpoch, previewToken)) return;
    const viewer = ensurePreviewViewer();
    if (previewStale(run, artifact, signature, requestEpoch, previewToken)) return;
    const prepareStarted = performance.now();
    viewer.setMesh(mesh);
    prepareMs = performance.now() - prepareStarted;
    if (previewStale(run, artifact, signature, requestEpoch, previewToken)) {
      viewer.clear();
      return;
    }
    renderedArtifact = {
      id: artifact.id,
      sha256: artifact.sha256,
      signature,
    };
    state = applyPreviewReady(state, previewToken, artifact, signature, {
      bytes: transfer.bytes,
      cacheStatus: transfer.cacheStatus,
      vertexCount: mesh.vertexCount,
      triangleCount: mesh.triangleCount,
      requestId: transfer.requestId,
    });
    render();
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    if (previewSuperseded(run, artifact, signature, requestEpoch, previewToken)) {
      viewer.clear();
      return;
    }
    window.__fastenerPreviewMetrics = {
      artifactId: artifact.id,
      sourceSha256: artifact.sha256,
      networkMs,
      parseMs,
      prepareMs,
      firstFrameMs: performance.now() - metricsStarted,
      bytes: transfer.bytes,
      vertexCount: mesh.vertexCount,
      triangleCount: mesh.triangleCount,
      cache: transfer.cacheStatus,
    };
  } catch (error) {
    if (error?.name === "AbortError") return;
    if (previewStale(run, artifact, signature, requestEpoch, previewToken)) return;
    if (viewerIsUsable(previewViewer)) {
      previewViewer.clear();
    } else {
      previewViewer?.dispose();
      previewViewer = null;
    }
    renderedArtifact = null;
    state = applyPreviewError(state, previewToken, artifact, signature, {
      code: error?.code ?? "preview_error",
      message: error?.message ?? "The CAD-derived preview could not be displayed.",
      status: error?.status ?? 0,
      requestId: error?.requestId ?? null,
    });
    render();
  } finally {
    if (previewAbort === controller) previewAbort = null;
  }
}

function retryPreview() {
  if (!canRetryPreview(state)) return;
  loadPreviewForArtifact(state.artifact);
}

const CAMERA_MODE_BUTTONS = {
  rotate: "rotate-mode",
  zoom: "zoom-mode",
  pan: "pan-mode",
};

function syncCameraControls(ready) {
  for (const [mode, id] of Object.entries(CAMERA_MODE_BUTTONS)) {
    const button = byId(id);
    if (!button) continue;
    button.disabled = !ready;
    const active = Boolean(ready && previewViewer?.getMode() === mode);
    button.setAttribute("aria-pressed", String(active));
  }
  byId("fit-view").disabled = !ready;
  byId("reset-view").disabled = !ready;
  byId("expand-view").disabled = !ready;
  if (!ready && expanded) closeExpandedForInvalidPreview();
}

function updateExpandedChrome() {
  const button = byId("expand-view");
  if (!button) return;
  button.textContent = expanded ? "Restore" : "Expand";
  button.setAttribute("aria-pressed", String(expanded));
  button.title = expanded ? "Restore the workspace" : "Expand the model inspection view";
  document.body.classList.toggle("viewer-expanded", expanded);
}

function setExpanded(next) {
  if (next && !(renderedArtifact && state.preview?.status === "ready" && viewerIsUsable(previewViewer))) return;
  if (next === expanded) return;
  if (next) expandReturnFocus = document.activeElement;
  expanded = next;
  updateExpandedChrome();
  render();
  requestAnimationFrame(() => previewViewer?.resize());
  if (!next) {
    const target = expandReturnFocus;
    if (target instanceof HTMLElement && target.isConnected && target.offsetParent !== null) {
      target.focus({ preventScroll: true });
    } else {
      byId("expand-view")?.focus({ preventScroll: true });
    }
  }
}

function closeExpandedForInvalidPreview() {
  if (!expanded) return;
  expanded = false;
  updateExpandedChrome();
  requestAnimationFrame(() => previewViewer?.resize());
}

function setCameraMode(mode) {
  if (!viewerIsUsable(previewViewer) || !renderedArtifact) return;
  previewViewer.setMode(mode);
  syncCameraControls(true);
  previewViewer.canvas?.focus({ preventScroll: true });
}

function resetCameraView() {
  if (!viewerIsUsable(previewViewer) || !renderedArtifact) return;
  previewViewer.reset();
  syncCameraControls(true);
}

function renderViewport() {
  const family = FAMILY_BY_ID[state.familyId] ?? FAMILIES[0];
  const preview = state.preview ?? { status: "placeholder" };
  const stage = byId("viewport-stage");
  const placeholder = byId("viewport-placeholder");
  const host = byId("preview-viewer");
  const badge = byId("viewport-badge");
  const status = byId("toolbar-status");
  const note = byId("placeholder-note");
  const retry = byId("preview-retry");
  const axis = stage?.querySelector(".viewport-axis");
  const signature = generationSignature(state);
  const generated = Boolean(
    state.artifact && state.request?.status === "ready" &&
    signature && state.artifact.signature === signature,
  );
  const ready = preview.status === "ready" && renderedArtifact && viewerIsUsable(previewViewer);
  if (!ready && expanded) closeExpandedForInvalidPreview();
  const loading = preview.status === "loading" || preview.status === "pending";
  const failed = preview.status === "error" || preview.status === "unsupported";

  if (ready) {
    stage?.classList.add("has-preview");
    if (host) host.hidden = false;
    if (placeholder) placeholder.hidden = true;
    if (axis) axis.hidden = true;
    previewViewer.setVisible(true);
    previewViewer.resize();
    badge.textContent = "CAD-DERIVED PREVIEW";
    status.textContent = `CAD-derived preview · cache ${preview.cache ?? "UNKNOWN"}${expanded ? " · expanded" : ""}`;
    syncCameraControls(true);
    stage.dataset.previewVertices = String(preview.vertexCount ?? 0);
    stage.dataset.previewTriangles = String(preview.triangleCount ?? 0);
    stage.dataset.previewCache = String(preview.cache ?? "");
    const footnote = document.querySelector(".viewport-footnote");
    if (footnote) footnote.textContent = "CAD-derived preview · Middle-drag rotate · Ctrl+middle-drag pan · Wheel zoom · F fit · Download STEP available.";
    return;
  }

  stage?.classList.remove("has-preview");
  if (host) host.hidden = true;
  if (placeholder) placeholder.hidden = false;
  if (axis) axis.hidden = generated;
  previewViewer?.setVisible(false);
  syncCameraControls(false);
  delete stage.dataset.previewVertices;
  delete stage.dataset.previewTriangles;
  delete stage.dataset.previewCache;

  const icon = byId("placeholder-icon");
  if (icon) icon.hidden = generated;
  if (loading) {
    badge.textContent = "PREVIEW LOADING";
    byId("placeholder-title").textContent = "Preparing 3D preview";
    byId("placeholder-copy").textContent = "The CAD artifact is ready. Retrieving and validating its signed preview mesh.";
    note.hidden = false;
    note.textContent = "The model appears only after the mesh validates.";
    retry.hidden = true;
    status.textContent = "Retrieving CAD-derived preview…";
    const footnote = document.querySelector(".viewport-footnote");
    if (footnote) footnote.textContent = "Awaiting the signed CAD-derived preview mesh.";
    return;
  }
  if (failed) {
    badge.textContent = "PREVIEW ERROR";
    byId("placeholder-title").textContent = "Preview unavailable";
    byId("placeholder-copy").textContent = preview.error?.message ?? "The CAD-derived preview could not be displayed.";
    note.hidden = false;
    note.textContent = "The generated STEP artifact is retained; no replacement model is shown.";
    retry.hidden = !canRetryPreview(state);
    status.textContent = "Preview unavailable";
    const footnote = document.querySelector(".viewport-footnote");
    if (footnote) footnote.textContent = "A preview failure does not invalidate the generated STEP artifact.";
    return;
  }

  badge.textContent = "SCHEMATIC PLACEHOLDER";
  const catalogueLoading = state.catalogueRequest.status === "loading";
  const catalogueFailed = state.catalogueRequest.status === "error";
  const empty = state.catalogueEmpty;
  byId("placeholder-title").textContent = catalogueLoading
    ? "Loading catalogue"
    : catalogueFailed
      ? "Catalogue unavailable"
      : empty
        ? "No catalogue datasets"
        : family.label;
  const copy = catalogueLoading
    ? "Requesting the authoritative catalogue and compatible selections from API v1."
    : catalogueFailed
      ? "The catalogue request failed. No illustrative dimensions are substituted."
      : empty
        ? "The server returned no eligible catalogue families. No illustrative dimensions are substituted."
        : "Schematic placeholder. Generate an explicit CAD artifact to display its authoritative preview.";
  byId("placeholder-copy").textContent = copy;
  note.hidden = false;
  note.textContent = "This is not a generated model.";
  retry.hidden = true;
  status.textContent = "Preview unavailable · placeholder view";
  const footnote = document.querySelector(".viewport-footnote");
  if (footnote) footnote.textContent = "Generate a model to inspect its authoritative CAD-derived preview. Download STEP enables after generation.";
  prefixPreviewIcon(family);
}

function prefixPreviewIcon(family) {
  const icon = byId("placeholder-icon");
  if (icon && !icon.hidden) icon.innerHTML = `<img src="${family.asset}" alt="">`;
}

function stale(run, token) {
  return run !== optionsRun || token !== state.optionsRequest.epoch;
}

function resolveKeyFor(identity) {
  return liveResolveKey(
    state.familyId,
    state.selections,
    identity,
    state.selections?.appearance ?? null,
  );
}

function resolveStale(run, token, key) {
  return run !== resolveRun || token !== state.resolveRequest.epoch || key !== state.resolveRequest.key;
}

async function resolveWithIdentity(identity) {
  abortGeneration();
  if (!state.familyId || !state.selections || !selectionComplete(state.familyId, state.selections)) return;
  const key = resolveKeyFor(identity);
  if (!key) return;
  if (state.resolveRequest.key === key && ["loading", "ready"].includes(state.resolveRequest.status)) return;
  resolveRun += 1;
  const run = resolveRun;
  resolveAbort?.abort();
  resolveAbort = new AbortController();
  const started = beginResolveRequest(state, identity, key);
  state = started.state;
  const token = started.token;
  render();
  try {
    const raw = await resolveSelection(
      liveResolvePayload(state.familyId, state.selections, identity, state.selections.appearance),
      { signal: resolveAbort.signal },
    );
    if (resolveStale(run, token, key)) return;
    state = applyResolveSuccess(state, token, key, raw);
    render();
  } catch (error) {
    if (error?.name === "AbortError") return;
    if (resolveStale(run, token, key)) return;
    if (error?.status === 409 && error?.code === "ambiguous_standard") {
      state = applyResolveAmbiguous(state, token, key, error);
    } else {
      state = applyResolveError(state, token, key, error);
    }
    render();
  }
}

async function resolveUnqualified() {
  abortGeneration();
  if (!state.familyId || !state.selections || !selectionComplete(state.familyId, state.selections)) return;
  const key = resolveKeyFor(null);
  if (!key) return;
  if (state.resolveRequest.key === key && ["loading", "ambiguous", "ready"].includes(state.resolveRequest.status)) return;
  resolveRun += 1;
  const run = resolveRun;
  resolveAbort?.abort();
  resolveAbort = new AbortController();
  const started = beginResolveRequest(state, null, key);
  state = started.state;
  const token = started.token;
  render();
  try {
    const raw = await resolveSelection(
      liveResolvePayload(state.familyId, state.selections, null, state.selections.appearance),
      { signal: resolveAbort.signal },
    );
    if (resolveStale(run, token, key)) return;
    state = applyResolveSuccess(state, token, key, raw);
    render();
  } catch (error) {
    if (error?.name === "AbortError") return;
    if (resolveStale(run, token, key)) return;
    if (error?.status === 409 && error?.code === "ambiguous_standard") {
      state = applyResolveAmbiguous(state, token, key, error);
    } else {
      state = applyResolveError(state, token, key, error);
    }
    render();
  }
}

async function refreshResolution() {
  if (state.catalogueRequest.status !== "ready" || state.catalogueEmpty ||
      state.optionsRequest.status !== "ready" || !state.selections) return;
  if (!selectionComplete(state.familyId, state.selections)) return;
  const candidates = state.compatibleIdentities?.length
    ? state.compatibleIdentities
    : state.availableOptions.standards;
  if (!candidates.length) {
    state = markResolveNoIdentity(state);
    render();
    return;
  }
  const selected = state.selectedIdentity
    ? candidates.find((candidate) => identityKey(candidate) === identityKey(state.selectedIdentity))
    : null;
  const active = selected ?? candidates[0] ?? null;
  if (active) await resolveWithIdentity(active);
}

async function selectResolutionIdentity(key) {
  const candidate = state.resolveCandidates.find((item) => identityKey(item) === key) ??
    state.compatibleIdentities.find((item) => identityKey(item) === key);
  if (!candidate) return;
  if (state.selectedIdentity && identityKey(state.selectedIdentity) === key &&
      state.selectedIdentitySource === "explicit" &&
      ["ready", "loading"].includes(state.resolveRequest.status)) return;
  state = selectLiveIdentity(state, candidate);
  render();
  await refreshOptions();
}

const GENERATION_ERROR_MESSAGES = {
  network_error: "Generation service could not be reached. Retry generation.",
  worker_unavailable: "CAD generation is unavailable. Retry generation.",
  worker_timeout: "CAD generation timed out. Retry generation.",
  worker_saturated: "CAD generation is busy. Retry generation.",
  worker_crashed: "The CAD worker failed. Retry generation.",
  worker_protocol_error: "The CAD worker returned an invalid response. Retry generation.",
  artifact_cache_busy: "Artifact cache is busy. Retry generation.",
  artifact_cache_capacity_exhausted: "Artifact storage is full. Free space before retrying.",
  artifact_cache_storage_failure: "Artifact storage failed. Retry generation.",
  dataset_not_production_eligible: "This selection is not eligible for production generation.",
  no_matching_dataset: "Generation is unavailable for this selection.",
  standard_not_available: "Generation is unavailable for this selection.",
  ambiguous_standard: "Generation is unavailable for this selection.",
  invalid_selection: "Generation is unavailable for this selection.",
  invalid_response: "The generation response was invalid. Retry generation.",
  artifact_mismatch: "The generated artifact did not match the current selection.",
};

function generationFailure(error, fallbackCode = "generation_error") {
  const code = error?.code ?? fallbackCode;
  return {
    code,
    status: error?.status ?? 0,
    requestId: error?.requestId ?? null,
    message: GENERATION_ERROR_MESSAGES[code] ?? "Generation failed. Retry generation.",
  };
}

function generationStale(run, token, signature) {
  return run !== generationRun ||
    token !== state.request?.epoch ||
    signature !== state.request?.signature;
}

function abortGeneration() {
  generationRun += 1;
  generationAbort?.abort();
  generationAbort = null;
}

async function generateCurrentModel() {
  if (!canGenerate(state)) return;
  const payload = generationPayload(state);
  const signature = generationSignature(state);
  const resolvedSnapshot = state.resolved;
  if (!payload || !signature || !resolvedSnapshot) return;

  generationAbort?.abort();
  generationRun += 1;
  const run = generationRun;
  generationAbort = new AbortController();
  state = beginGenerationRequest(state, signature);
  const token = state.request.epoch;
  render();

  try {
    const body = await generateModel(payload, { signal: generationAbort.signal });
    if (generationStale(run, token, signature)) return;
    if (!generationResponseMatches(body, payload, resolvedSnapshot)) {
      state = applyGenerationError(state, token, signature, {
        code: "artifact_mismatch",
        message: GENERATION_ERROR_MESSAGES.artifact_mismatch,
        requestId: body?.request_id ?? null,
      });
      render();
      return;
    }
    state = applyGenerationSuccess(state, token, signature, body);
    render();
    const artifact = state.artifact;
    if (artifact) void loadPreviewForArtifact(artifact);
  } catch (error) {
    if (error?.name === "AbortError") return;
    if (generationStale(run, token, signature)) return;
    state = applyGenerationError(state, token, signature, generationFailure(error));
    render();
  }
}

function retryResolution() {
  if (state.selectedIdentity) resolveWithIdentity(state.selectedIdentity);
  else if (state.resolveRequest.status === "error") resolveUnqualified();
  else refreshResolution();
}

async function candidateDetailsFor(candidates, working, run, token) {
  if (candidates.length <= 1) return candidates;
  const key = liveResolveKey(state.familyId, working, null, working.appearance);
  if (!key) return candidates;
  if (candidateDetailCache.has(key)) return candidateDetailCache.get(key);
  try {
    await resolveSelection(
      liveResolvePayload(state.familyId, working, null, working.appearance),
      { signal: optionsAbort.signal },
    );
  } catch (error) {
    if (error?.name === "AbortError") return candidates;
    if (stale(run, token)) return candidates;
    const details = error?.status === 409 && error?.code === "ambiguous_standard"
      ? error.details?.candidates
      : null;
    if (Array.isArray(details) && details.length) {
      candidateDetailCache.set(key, details);
      return details;
    }
  }
  return candidates;
}

async function refreshOptions() {
  if (!state.familyId || !state.selections || state.catalogueRequest.status !== "ready" || state.catalogueEmpty) return;
  abortGeneration();
  const run = ++optionsRun;
  optionsAbort?.abort();
  resolveAbort?.abort();
  resolveRun += 1;
  optionsAbort = new AbortController();
  const started = beginLiveOptionsRequest(state);
  state = started.state;
  const token = started.token;
  render();
  const family = FAMILY_BY_ID[state.familyId];
  let working = { ...state.selections };
  let candidateRaw = null;
  let selectionRaw = null;
  let raw = null;
  let baseRaw = null;
  let diameterRaw = null;
  let lengthRaw = null;
  let threadRaw = null;
  try {
    // Discover identities compatible with the upstream geometry. This request
    // is deliberately unfiltered by standard so all alternatives stay visible.
    candidateRaw = await fetchOptions(
      liveOptionsPayload(state.familyId, working),
      { signal: optionsAbort.signal },
    );
    if (stale(run, token)) return;
    const candidateOptions = normalizeOptions(candidateRaw, working);
    const candidates = candidateOptions.standards;
    let selectionCandidates = candidates;
    if (selectionComplete(state.familyId, working)) {
      selectionRaw = await fetchOptions(
        liveOptionsPayload(state.familyId, working, {
          diameter: true, length: true, thread: true, pitch: true,
        }),
        { signal: optionsAbort.signal },
      );
      if (stale(run, token)) return;
      selectionCandidates = normalizeOptions(selectionRaw, working).standards;
    }
    // Geometry selection outranks standard preference: an automatic choice
    // must be compatible with the requested dimensions where possible. An
    // explicit choice remains eligible so switching series can normalize its
    // dimensions rather than silently dropping the user's standard.
    const automaticPool = selectionCandidates.length ? selectionCandidates : candidates;
    const choice = preferredIdentitySelection(
      state.selectedIdentitySource === "explicit" ? candidates : automaticPool,
      state.selectedIdentity,
      state.selectedIdentitySource,
    );
    const active = choice.identity;
    if (!active) {
      state = applyLiveOptions(state, token, candidateRaw, working, []);
      render();
      await refreshResolution();
      return;
    }

    // All dimensional requests are scoped to the active standard.
    raw = await fetchOptions(
      liveOptionsPayload(state.familyId, working, {}, active),
      { signal: optionsAbort.signal },
    );
    baseRaw = raw;
    if (stale(run, token)) return;
    let options = normalizeOptions(raw, working);
    working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability, { initial: true });

    if (working.diameterMm) {
      raw = await fetchOptions(
        liveOptionsPayload(state.familyId, working, { diameter: true }, active),
        { signal: optionsAbort.signal },
      );
      diameterRaw = raw;
      if (stale(run, token)) return;
      options = normalizeOptions(raw, working);
      working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
    }

    if (family.category === "headed_fastener" || family.category === "set_screw") {
      if (working.lengthMm) {
        raw = await fetchOptions(
          liveOptionsPayload(state.familyId, working, { diameter: true, length: true }, active),
          { signal: optionsAbort.signal },
        );
        lengthRaw = raw;
        if (stale(run, token)) return;
        options = normalizeOptions(raw, working);
        working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
      }
      if (family.category === "headed_fastener" && working.threadLength) {
        raw = await fetchOptions(
          liveOptionsPayload(state.familyId, working, { diameter: true, length: true, thread: true }, active),
          { signal: optionsAbort.signal },
        );
        threadRaw = raw;
        if (stale(run, token)) return;
        options = normalizeOptions(raw, working);
        working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
      }
      if (working.pitchMm) {
        raw = await fetchOptions(
          liveOptionsPayload(state.familyId, working, { diameter: true, length: true, thread: true, pitch: true }, active),
          { signal: optionsAbort.signal },
        );
        if (stale(run, token)) return;
        options = normalizeOptions(raw, working);
        working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
      }
    } else if (family.category === "nut" && working.pitchMm) {
      raw = await fetchOptions(
        liveOptionsPayload(state.familyId, working, { diameter: true, pitch: true }, active),
        { signal: optionsAbort.signal },
      );
      if (stale(run, token)) return;
      options = normalizeOptions(raw, working);
      working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
    }

    if (raw) {
      // Keep dimensional options scoped to the active standard; do not merge
      // the cross-standard discovery response into the active series.
      const merged = {
        ...raw,
        options: {
          ...(raw.options ?? {}),
          diameters_mm: baseRaw?.options?.diameters_mm ?? raw.options?.diameters_mm ?? [],
          lengths_mm: diameterRaw?.options?.lengths_mm ?? raw.options?.lengths_mm ?? [],
          thread_length_options: lengthRaw?.options?.thread_length_options ?? raw.options?.thread_length_options ?? [],
          thread_coverages: lengthRaw?.options?.thread_coverages ?? raw.options?.thread_coverages ?? [],
          pitches_mm:
            threadRaw?.options?.pitches_mm ??
            lengthRaw?.options?.pitches_mm ??
            diameterRaw?.options?.pitches_mm ??
            raw.options?.pitches_mm ??
            [],
          representations: baseRaw?.options?.representations ?? raw.options?.representations ?? [],
        },
      };
      state = applyLiveOptions(state, token, merged, working, candidates);
      const ordered = choice.source === "auto"
        ? [active, ...candidates.filter((candidate) => identityKey(candidate) !== identityKey(active))]
        : candidates;
      state = {
        ...state,
        selectedIdentity: active,
        selectedIdentitySource: choice.source,
        compatibleIdentities: ordered,
        resolveCandidates: ordered,
      };
      const details = await candidateDetailsFor(candidates, working, run, token);
      if (!stale(run, token) && Array.isArray(details) && details.length) {
        const byKey = new Map(details.map((candidate) => [identityKey(candidate), candidate]));
        const enriched = ordered.map((candidate) => byKey.get(identityKey(candidate)) ?? candidate);
        state = {
          ...state,
          selectedIdentity: byKey.get(identityKey(active)) ?? active,
          compatibleIdentities: enriched,
          resolveCandidates: enriched,
        };
      }
    }
    render();
    await refreshResolution();
  } catch (error) {
    if (error?.name === "AbortError") return;
    if (stale(run, token)) return;
    state = applyLiveOptionsError(state, token, error);
    render();
  }
}

async function loadCatalogue() {
  abortGeneration();
  candidateDetailCache.clear();
  optionsRun += 1;
  optionsAbort?.abort();
  resolveRun += 1;
  resolveAbort?.abort();
  state = setCatalogueLoading(state);
  render();
  try {
    const catalogue = await fetchCatalogue();
    state = applyCatalogue(state, catalogue);
    render();
    if (!state.catalogueEmpty) await refreshOptions();
  } catch (error) {
    state = applyCatalogueError(state, error);
    render();
  }
}

function identityCandidates() {
  if (state.resolveCandidates?.length) return state.resolveCandidates;
  if (state.compatibleIdentities?.length) return state.compatibleIdentities;
  return state.availableOptions?.standards ?? [];
}

function makeIdentityOption(candidate, preferred = false) {
  const label = document.createElement("label");
  label.className = "identity-option";
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "standard-identity";
  input.value = identityKey(candidate);
  input.checked = Boolean(state.selectedIdentity && identityKey(state.selectedIdentity) === input.value);
  input.disabled = state.resolveRequest.status === "loading";
  input.addEventListener("change", () => selectResolutionIdentity(input.value));
  const body = document.createElement("span");
  body.className = "identity-option-body";
  const titleRow = document.createElement("span");
  titleRow.className = "identity-option-title";
  const designation = document.createElement("strong");
  designation.textContent = candidate.designation ?? `${candidate.system ?? ""} ${candidate.number ?? ""}`.trim();
  titleRow.append(designation);
  if (preferred) {
    const badge = document.createElement("span");
    badge.className = "identity-preferred";
    badge.textContent = "Preferred";
    titleRow.append(badge);
  }
  body.append(titleRow);
  const discriminators = candidateDiscriminators(candidate, state.familyId, state.selections?.headForm);
  if (discriminators.length) {
    const detail = document.createElement("span");
    detail.className = "identity-option-detail";
    detail.textContent = discriminators.map(([key, value]) => `${key}: ${value}`).join(" · ");
    body.append(detail);
  }
  const provenance = document.createElement("span");
  provenance.className = "identity-option-provenance";
  provenance.textContent = [candidate.edition, candidate.form, candidate.dataset_id, candidate.dataset_revision]
    .filter(Boolean).join(" · ");
  body.append(provenance);
  label.append(input, body);
  return label;
}

function renderIdentitySection() {
  const group = document.createElement("div");
  group.className = "control-group identity-control";
  const heading = document.createElement("p");
  heading.className = "control-label";
  heading.textContent = "Standard and dimensional series";
  group.append(heading);

  if (state.catalogueRequest.status !== "ready" || state.catalogueEmpty) {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = "Compatible identities load with the catalogue.";
    group.append(note);
    return group;
  }
  if (state.optionsRequest.status !== "ready") {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = state.optionsRequest.status === "loading"
      ? "Loading compatible identities…"
      : "Compatible identities are unavailable.";
    group.append(note);
    return group;
  }
  if (!selectionComplete(state.familyId, state.selections)) {
    const note = document.createElement("p");
    note.className = "help-text";
    note.textContent = "Complete the dimensional selection to resolve compatible identities.";
    group.append(note);
    return group;
  }

  const candidates = identityCandidates();
  if (!candidates.length) {
    const note = document.createElement("p");
    note.className = "status-line is-error";
    note.textContent = "No compatible standard or dataset identity.";
    group.append(note);
    return group;
  }

  if (candidates.length === 1) {
    const candidate = candidates[0];
    const card = document.createElement("div");
    card.className = "identity-unique";
    const designation = document.createElement("strong");
    designation.textContent = candidate.designation ?? "Compatible identity";
    const detail = document.createElement("span");
    detail.className = "identity-option-provenance";
    detail.textContent = [candidate.edition, candidate.form, candidate.dataset_id, candidate.dataset_revision]
      .filter(Boolean).join(" · ");
    card.append(designation, detail);
    group.append(card);
    const status = document.createElement("p");
    status.className = "help-text";
    status.textContent = state.resolveRequest.status === "loading"
      ? "Unique identity selected. Resolving authoritative dimensions…"
      : state.resolveRequest.status === "ready"
        ? "Unique identity resolved."
        : "Unique identity selected.";
    group.append(status);
  } else {
    const help = document.createElement("p");
    help.className = "help-text";
    help.textContent = state.selectedIdentitySource === "explicit"
      ? "Alternative dimensional series selected explicitly. Other compatible identities remain available."
      : "Preferred identity selected automatically. Choose another identity only when a different dimensional series is required.";
    group.append(help);
    if (state.resolveRequest.status === "loading" && !state.resolveRequest.error) {
      const checking = document.createElement("p");
      checking.className = "help-text";
      checking.textContent = "Checking mechanical differences…";
      group.append(checking);
    }
    const fieldset = document.createElement("fieldset");
    fieldset.className = "identity-options";
    const legend = document.createElement("legend");
    legend.className = "sr-only";
    legend.textContent = "Compatible standard or dataset identity";
    fieldset.append(legend);
    for (const [index, candidate] of candidates.entries()) fieldset.append(makeIdentityOption(candidate, index === 0));
    group.append(fieldset);
  }

  if (state.resolveRequest.status === "ambiguous") {
    const note = document.createElement("p");
    note.className = "status-line";
    note.textContent = "The preferred identity could not be resolved automatically. Select an identity below.";
    group.append(note);
  } else if (state.resolveRequest.status === "error") {
    const error = document.createElement("p");
    error.className = "status-line is-error";
    error.textContent = state.resolveRequest.error?.message ?? "Resolution failed.";
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "retry-button";
    retry.textContent = "Retry resolution";
    retry.addEventListener("click", retryResolution);
    group.append(error, retry);
  } else if (state.resolveRequest.status === "no_identity") {
    const note = document.createElement("p");
    note.className = "status-line is-error";
    note.textContent = "No compatible identity exists for this complete selection.";
    group.append(note);
  }
  return group;
}

async function tryCompatibleStandardForThread(text) {
  if (!state.familyId || !state.selections) return false;
  const mm = Number(String(text).replace(",", "."));
  if (!Number.isFinite(mm) || mm <= 0) return false;
  const mmText = mm.toFixed(1);
  const requested = { ...state.selections, threadLength: { mode: "specific", mm: mmText } };
  try {
    const raw = await fetchOptions(
      liveOptionsPayload(state.familyId, requested, {
        diameter: true, length: true, thread: true, pitch: true,
      }),
      { signal: optionsAbort?.signal },
    );
    const candidates = normalizeOptions(raw, requested).standards;
    if (!candidates.length) return false;
    state = {
      ...state,
      selections: requested,
      selectedIdentity: candidates[0],
      selectedIdentitySource: "auto",
      compatibleIdentities: candidates,
    };
    render();
    await refreshOptions();
    return true;
  } catch (error) {
    if (error?.name === "AbortError") return true;
    return false;
  }
}

function renderControls() {
  const container = byId("config-controls");
  container.replaceChildren();
  container.classList.toggle("is-busy", state.optionsRequest.status === "loading");

  if (state.catalogueRequest.status === "loading") {
    container.append(makeStatus("Loading authoritative catalogue…"));
    return;
  }
  if (state.catalogueRequest.status === "error") {
    container.append(makeStatus(state.catalogueRequest.error?.message ?? "Catalogue request failed.", { error: true }));
    container.append(makeRetry("Retry catalogue", loadCatalogue));
    return;
  }
  if (state.catalogueEmpty) {
    container.append(makeStatus("No eligible catalogue datasets are available in this environment.", { error: true }));
    return;
  }
  if (!state.familyId || !state.selections) {
    container.append(makeStatus("No selectable family is available.", { error: true }));
    return;
  }

  if (state.optionsRequest.status === "loading") {
    container.append(makeStatus("Loading compatible options…"));
  } else if (state.optionsRequest.status === "error") {
    container.append(makeStatus(state.optionsRequest.error?.message ?? "Compatible options could not be loaded.", { error: true }));
    container.append(makeRetry("Retry options", refreshOptions));
  } else if (!state.availableOptions.available) {
    container.append(makeStatus("No compatible catalogue options exist for this selection.", { error: true }));
  }

  const family = FAMILY_BY_ID[state.familyId];
  const controls = visibleControls(state.familyId, state.availableOptions);
  const s = state.selections;
  const dependentDisabled = state.optionsRequest.status === "loading";

  if (family.category === "headed_fastener" && family.id !== "countersunk") {
    const headFormImages = {
      hex: "assets/fasteners/head-bolt-standard.svg",
      flanged_hex: "assets/fasteners/head-bolt-flanged.svg",
      cylindrical: "assets/fasteners/head-socket-cylindrical.svg",
      button: "assets/fasteners/head-socket-button.svg",
      flanged_button: "assets/fasteners/head-socket-flanged-button.svg",
    };
    container.append(makeGraphicChoice(
      "Head form", "head-form",
      state.availableOptions.heads.map((value) => ({ value, label: headFormLabel(value), image: headFormImages[value] })),
      s.headForm,
      (value) => { state = updateLiveSelection(state, { headForm: value }); render(); refreshOptions(); },
      "Catalogue-backed head options.",
      2, false,
    ));
  }

  if (controls.includes("point")) {
    container.append(makeGraphicChoice(
      "Point", "set-point",
      state.availableOptions.points.map((value) => ({ value, label: optionLabel("point", value), image: `assets/fasteners/point-${value}.svg` })),
      s.point,
      (value) => { state = updateLiveSelection(state, { point: value }); render(); refreshOptions(); },
      "Catalogue-backed point; included in nominal length.",
      2, false,
    ));
  }

  if (controls.includes("nutForm")) {
    container.append(makeGraphicChoice(
      "Nut form", "nut-form",
      state.availableOptions.nutForms.map((value) => ({
        value,
        label: optionLabel("nutForm", value),
        image: value === "thin_hex" ? "assets/fasteners/nut-thin.svg" : value === "flanged" ? "assets/fasteners/nut-flanged.svg" : "assets/fasteners/nut-normal.svg",
      })),
      s.nutForm,
      (value) => { state = updateLiveSelection(state, { nutForm: value }); render(); refreshOptions(); },
      "Catalogue-backed nut forms.",
      2, false,
    ));
  }

  if (controls.includes("washerForm")) {
    container.append(makeGraphicChoice(
      "Washer form", "washer-form",
      state.availableOptions.washerForms.map((value) => ({
        value,
        label: washerSeriesLabel(value, state.familyAvailability?.washer?.variants),
        image: value === "large_flat" ? "assets/fasteners/washer-large.svg" : "assets/fasteners/washer-normal.svg",
      })),
      s.washerForm,
      (value) => { state = updateLiveSelection(state, { washerForm: value }); render(); refreshOptions(); },
      "Catalogue-backed washer forms.",
      2, false,
    ));
  }

  if (controls.includes("drive")) {
    const driveOptions = state.availableOptions.drives.map((value) => ({
      value, label: optionLabel("drive", value), image: driveImage(state.familyId, value),
    }));
    if (driveOptions.some((item) => item.image)) {
      container.append(makeGraphicChoice(
        "Drive", `${state.familyId}-drive`, driveOptions, s.drive,
        (value) => { state = updateLiveSelection(state, { drive: value }); render(); refreshOptions(); },
        "Original approximate drive-recess illustrations. Drive availability comes from the live catalogue.",
        2, false,
      ));
    } else {
      container.append(makeSelect("drive-control", "Drive", driveOptions, s.drive, (value) => {
        state = updateLiveSelection(state, { drive: value }); render(); refreshOptions();
      }, null, false));
    }
  }

  container.append(renderIdentitySection());

  const diameterItems = state.availableOptions.diameters.map((value) => ({
    value, numeric: Number(value), text: formatMetricDiameter(value), label: formatMetricDiameter(value),
  }));
  const lengthItems = state.availableOptions.lengths.map((value) => ({
    value, numeric: Number(value), text: String(value), label: `${displayMm(value)} mm`,
  }));
  const pitchItems = (state.availableOptions.pitches?.[s.diameterMm] ?? []).map((value) => ({
    value, numeric: Number(value), text: String(value), label: `${displayMm(value)} mm`,
  }));
  const threadItems = liveThreadLengthOptions(state).map((item) => ({
    value: item.value,
    numeric: item.value === "full" ? null : Number(item.value.slice("specific:".length)),
    text: item.value === "full" ? "Full" : item.value.slice("specific:".length),
    label: item.label,
  }));

  if (controls.includes("diameter")) {
    container.append(makeDiscreteSlider({
      id: "diameter",
      label: "Nominal diameter",
      items: diameterItems,
      value: s.diameterMm,
      onCommit: (value) => {
        state = updateLiveSelection(state, { diameterMm: value }); render(); refreshOptions();
      },
      help: "Catalogue diameters; M8 / 8 / 8.0 / 8,0.",
      kind: "diameter",
      disabled: dependentDisabled,
    }));
  }
  if (controls.includes("length")) {
    const help = state.familyId === "countersunk"
      ? "Catalogue length; includes countersunk head."
      : state.familyId === "set-screw"
        ? "Catalogue length; includes the point."
        : "Catalogue nominal lengths.";
    container.append(makeDiscreteSlider({
      id: "length",
      label: "Nominal length",
      items: lengthItems,
      value: s.lengthMm,
      onCommit: (value) => {
        state = updateLiveSelection(state, { lengthMm: value }); render(); refreshOptions();
      },
      help,
      disabled: dependentDisabled,
    }));
  }
  if (controls.includes("threadLength")) {
    container.append(makeDiscreteSlider({
      id: "thread-length",
      label: "Thread length",
      items: threadItems,
      value: liveThreadLengthValue(state),
      onCommit: (value) => {
        state = updateLiveSelection(state, { threadLength: parseLiveThreadLength(value) }); render(); refreshOptions();
      },
      help: "Catalogue Full or exact partial length.",
      kind: "thread",
      disabled: dependentDisabled,
      onUnresolved: (text) => {
        void tryCompatibleStandardForThread(text);
        return true;
      },
    }));
  }
  if (controls.includes("pitch")) {
    container.append(makeDiscreteSlider({
      id: "pitch",
      label: "Thread pitch",
      items: pitchItems,
      value: s.pitchMm,
      onCommit: (value) => {
        state = updateLiveSelection(state, { pitchMm: value }); render(); refreshOptions();
      },
      help: "Catalogue pitches; 1.25 or 1,25.",
      disabled: dependentDisabled,
    }));
  }
  if (controls.includes("appearance")) {
    container.append(makeRadioRow("Thread appearance", "thread-appearance", [
      { value: "simplified", label: "Simplified" },
      { value: "visual", label: "Visual" },
    ], s.appearance, (value) => {
      state = updateLiveSelection(state, { appearance: value }); render(); refreshOptions();
    }, "Catalogue-backed thread representation.", dependentDisabled));
  }

}

function summaryGroups() {
  if (state.catalogueRequest.status !== "ready") {
    return [{ title: "Selection and thread", rows: [{ id: "catalogue", label: "Status", value: state.catalogueRequest.status === "loading" ? "Loading authoritative catalogue" : "Catalogue request failed", help: null }] }];
  }
  if (state.catalogueEmpty || !state.selections || !state.familyId) {
    return [{ title: "Selection and thread", rows: [{ id: "catalogue", label: "Status", value: "No eligible catalogue datasets", help: null }] }];
  }
  const compatible = state.compatibleIdentities?.length
    ? state.compatibleIdentities
    : state.availableOptions?.standards ?? [];
  return buildSummaryGroups({
    familyId: state.familyId,
    selections: state.selections,
    resolved: state.resolved,
    resolveStatus: state.resolveRequest.status,
    selectedIdentity: state.selectedIdentity,
    compatibleIdentities: compatible,
  });
}

function summaryNote(resolveStatus) {
  if (state.catalogueRequest.status === "loading") return "Loading authoritative catalogue…";
  if (state.catalogueRequest.status === "error") return "Catalogue unavailable.";
  if (state.catalogueEmpty) return "No eligible catalogue datasets are available in this environment.";
  if (state.optionsRequest.status === "loading") return "Resolving selection…";
  if (state.optionsRequest.status === "error" || resolveStatus === "unavailable") {
    return "Resolution unavailable for this selection.";
  }
  if (resolveStatus === "ready") return "Resolved from the authoritative catalogue.";
  if (resolveStatus === "ambiguous") return "Select a standard to display mechanical dimensions.";
  if (resolveStatus === "loading") return "Resolving selection…";
  if (resolveStatus === "error") return "Resolution failed. Retry resolution.";
  if (resolveStatus === "no_identity") return "No compatible standard identity exists for this selection.";
  if (state.optionsRequest.status === "ready" && !selectionComplete(state.familyId, state.selections)) {
    return "Complete the selection to display mechanical dimensions.";
  }
  return "Resolution is waiting for a complete selection and compatible options.";
}


function renderSummary() {
  const list = byId("summary-list");
  list.replaceChildren();
  for (const group of summaryGroups()) {
    const section = document.createElement("div");
    section.className = "summary-section";
    const heading = document.createElement("h4");
    heading.textContent = group.title;
    const rows = document.createElement("div");
    rows.className = "summary-section-rows";
    for (const item of group.rows) {
      const row = document.createElement("div");
      row.className = item.id === "standard" ? "summary-row summary-row--standard" : "summary-row";
      if (item.state) row.dataset.state = item.state;
      const term = document.createElement("dt");
      term.textContent = item.label;
      const description = document.createElement("dd");
      description.textContent = item.value;
      description.title = item.value;
      if (item.help) {
        term.title = item.help;
        description.title = item.help;
      }
      row.append(term, description);
      rows.append(row);
    }
    section.append(heading, rows);
    list.append(section);
  }
  const family = FAMILY_BY_ID[state.familyId];
  byId("family-context").textContent = state.catalogueRequest.status === "loading"
    ? "Loading catalogue"
    : state.catalogueRequest.status === "error"
      ? "Catalogue unavailable"
      : state.catalogueEmpty
        ? "No catalogue datasets"
        : family
          ? `${family.label} · ${family.category.replaceAll("_", " ")}`
          : "Catalogue unavailable";
  const loaded = state.catalogueRequest.status === "ready" && !state.catalogueEmpty;
  const resolveStatus = state.resolveRequest.status;
  let badge = "LOADING";
  if (!loaded) badge = state.catalogueRequest.status === "ready" ? "NOT AVAILABLE" : "LOADING";
  else if (state.optionsRequest.status === "error" || resolveStatus === "unavailable") badge = "NOT AVAILABLE";
  else if (resolveStatus === "ready") badge = "RESOLVED";
  else if (resolveStatus === "ambiguous") badge = "SELECT STANDARD";
  else if (resolveStatus === "loading") badge = "RESOLVING";
  else if (resolveStatus === "error") badge = "RESOLVE ERROR";
  else if (resolveStatus === "no_identity") badge = "NO IDENTITY";
  else if (state.optionsRequest.status === "ready" && !selectionComplete(state.familyId, state.selections)) {
    badge = "SELECT DIMENSIONS";
  } else if (state.optionsRequest.status === "ready") {
    badge = "WAITING";
  }
  byId("summary-state").textContent = badge;
  byId("summary-state").title = "Authoritative resolved metadata from /api/v1/resolve; no CAD generated.";
  byId("summary-note").textContent = summaryNote(resolveStatus);
  // Viewport copy is owned by renderViewport so preview state cannot be
  // overwritten by summary refreshes.
}

function renderDownload() {
  const generate = byId("generate-model");
  const generateStatus = byId("generate-status");
  const request = state.request ?? { status: "idle", error: null };
  const artifact = state.artifact;
  const signature = generationSignature(state);
  const artifactValid = Boolean(
    artifact && signature && artifact.signature === signature &&
    artifact.sha256 && request.status === "ready",
  );
  const generating = request.status === "generating";
  const eligible = canGenerate(state);
  const download = state.download ?? { status: "idle", error: null, artifactUnavailable: false };

  generate.disabled = generating || !eligible;
  generate.setAttribute("aria-disabled", String(generate.disabled));
  generate.classList.toggle("is-generating", generating);
  byId("generate-label").textContent = generating
    ? "Generating 3D model…"
    : request.status === "error" || download.artifactUnavailable
      ? "Generate 3D model"
      : artifactValid
        ? "Model generated"
        : "Generate 3D model";
  generateStatus.classList.toggle("is-error", request.status === "error");
  generateStatus.title = artifactValid
    ? `Artifact ${artifact.bytes} bytes · SHA-256 ${artifact.sha256}${artifact.requestId ? ` · request ${artifact.requestId}` : ""}`
    : "";
  if (generating) {
    generateStatus.textContent = "Generating 3D model…";
  } else if (request.status === "error") {
    generateStatus.textContent = `Generation failed. ${request.error?.message ?? "Retry generation."}`;
  } else if (artifactValid) {
    generateStatus.textContent = artifact.cacheHit
      ? "Model generated from a cached artifact."
      : "Model generated.";
  } else if (eligible) {
    generateStatus.textContent = "Ready for CAD generation.";
  } else {
    generateStatus.textContent = "Generation unavailable.";
  }

  const downloadButton = byId("download-step");
  const downloadStatus = byId("download-status");
  const downloadReady = canDownload(state);
  downloadButton.disabled = !downloadReady;
  downloadButton.setAttribute("aria-disabled", String(downloadButton.disabled));
  downloadButton.title = artifactValid
    ? `Download ${artifact.filename} (${artifact.bytes} bytes, SHA-256 ${artifact.sha256})`
    : "Generate a model to enable STEP download.";
  if (!artifactValid) {
    downloadStatus.textContent = "Generate a model to enable STEP download.";
  } else if (download.status === "downloading") {
    downloadButton.textContent = "Preparing download…";
    downloadStatus.textContent = "Preparing download…";
  } else if (download.status === "started") {
    downloadButton.textContent = "Download STEP";
    downloadStatus.textContent = "Download started.";
  } else if (download.status === "error") {
    downloadButton.textContent = download.artifactUnavailable ? "Download STEP" : "Retry download";
    downloadStatus.textContent = download.artifactUnavailable
      ? "Artifact expired or unavailable. Generate a new model."
      : `Download failed. ${download.error?.message ?? "Retry download."}`;
  } else {
    downloadButton.textContent = "Download STEP";
    downloadStatus.textContent = "Ready to download.";
  }
}

function render() {
  syncPreviewArtifact();
  syncDownloadArtifact();
  const active = document.activeElement;
  const focus = active && active !== document.body
    ? {
        id: active.id || null,
        name: active.getAttribute?.("name") || null,
        value: active.value ?? null,
      }
    : pendingFocus;
  renderFamilyTiles();
  renderViewport();
  renderControls();
  renderSummary();
  renderDownload();
  if (!focus) return;
  let replacement = focus.id ? byId(focus.id) : null;
  if (!replacement && focus.name && focus.value != null) {
    replacement = Array.from(document.querySelectorAll(`input[name="${focus.name}"]`))
      .find((input) => input.value === focus.value);
  }
  if (replacement && !replacement.disabled) {
    replacement.focus({ preventScroll: true });
    pendingFocus = null;
  } else if (replacement) {
    // The focused control is temporarily disabled while options load. Restore
    // it on the next enabled render once the authoritative response applies.
    pendingFocus = focus;
  } else {
    pendingFocus = null;
  }
}

window.__fastenerPreviewDebug = () => ({
  state: {
    preview: state.preview,
    artifactId: state.artifact?.id ?? null,
    artifactSha256: state.artifact?.sha256 ?? null,
    generationSignature: generationSignature(state),
  },
  metrics: window.__fastenerPreviewMetrics ?? null,
  viewer: previewViewer?.getStats() ?? null,
  camera: previewViewer?.getCameraState() ?? null,
  mesh: previewViewer?.getMeshInfo() ?? null,
  mode: previewViewer?.getMode() ?? null,
});

byId("generate-model").addEventListener("click", generateCurrentModel);
byId("download-step").addEventListener("click", downloadCurrentArtifact);
byId("preview-retry").addEventListener("click", retryPreview);
byId("fit-view").addEventListener("click", () => previewViewer?.fit());
byId("reset-view").addEventListener("click", resetCameraView);
byId("expand-view").addEventListener("click", () => setExpanded(!expanded));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && expanded) {
    event.preventDefault();
    setExpanded(false);
  }
});
for (const [mode, id] of Object.entries(CAMERA_MODE_BUTTONS)) {
  byId(id).addEventListener("click", () => setCameraMode(mode));
}
window.addEventListener("beforeunload", () => previewViewer?.dispose());

render();
loadCatalogue();
