// Fastener Studio M1.6.3.2 live catalogue/options configurator.
// Vanilla ES modules: no framework, no bundler, no JavaScript geometry engine.

import { fetchCatalogue, fetchOptions } from "./api-client.js";
import { formatMetricDiameter, resolveDimensionInput, sliderIndexForValue } from "./dimension-input.js";
import {
  FAMILIES,
  FAMILY_BY_ID,
  applyCatalogue,
  applyCatalogueError,
  applyLiveOptions,
  applyLiveOptionsError,
  beginLiveOptionsRequest,
  createLiveState,
  headFormLabel,
  liveSelectionDescription,
  liveOptionsPayload,
  liveThreadLengthOptions,
  liveThreadLengthValue,
  normalizeLiveSelection,
  normalizeOptions,
  nutFormLabel,
  parseLiveThreadLength,
  selectLiveFamily,
  setCatalogueLoading,
  updateLiveSelection,
  visibleControls,
  canDownload,
} from "./live-state.js";

const byId = (id) => document.getElementById(id);
let state = createLiveState();
let optionsAbort = null;
let optionsRun = 0;
let pendingFocus = null;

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
const WASHER_LABELS = { flat: "Standard flat", large_flat: "Large series flat" };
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
    image.src = `/${item.image}`;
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
    tile.innerHTML = `<img class="family-image" src="/${family.asset}" alt=""><span class="family-tile-label">${family.label}</span>`;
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

function renderViewport() {
  const family = FAMILY_BY_ID[state.familyId] ?? FAMILIES[0];
  const placeholder = byId("placeholder-icon");
  placeholder.innerHTML = `<img src="/${family.asset}" alt="">`;
  const loading = state.catalogueRequest.status === "loading";
  const failed = state.catalogueRequest.status === "error";
  const empty = state.catalogueEmpty;
  byId("placeholder-title").textContent = loading
    ? "Loading catalogue"
    : failed
      ? "Catalogue unavailable"
      : empty
        ? "No catalogue datasets"
        : family.label;
  const copy = loading
    ? "Requesting the authoritative catalogue and compatible selections from API v1."
    : failed
      ? "The catalogue service could not be reached. Use Retry in the Parameters panel."
      : empty
        ? "The server returned no eligible catalogue families. No illustrative dimensions are substituted."
        : "Schematic placeholder. The generated CAD model and interactive view arrive in a later milestone.";
  byId("placeholder-copy").textContent = copy;
  byId("viewport-badge").textContent = "SCHEMATIC PLACEHOLDER";
  byId("toolbar-status").textContent = "Preview unavailable · placeholder view";
}

function stale(run, token) {
  return run !== optionsRun || token !== state.optionsRequest.epoch;
}

async function refreshOptions() {
  if (!state.familyId || !state.selections || state.catalogueRequest.status !== "ready" || state.catalogueEmpty) return;
  const run = ++optionsRun;
  optionsAbort?.abort();
  optionsAbort = new AbortController();
  const started = beginLiveOptionsRequest(state);
  state = started.state;
  const token = started.token;
  render();
  const family = FAMILY_BY_ID[state.familyId];
  let working = { ...state.selections };
  let raw = null;
  let baseRaw = null;
  let diameterRaw = null;
  let lengthRaw = null;
  let threadRaw = null;
  try {
    raw = await fetchOptions(liveOptionsPayload(state.familyId, working), { signal: optionsAbort.signal });
    baseRaw = raw;
    if (stale(run, token)) return;
    let options = normalizeOptions(raw, working);
    working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability, { initial: true });

    if (working.diameterMm) {
      raw = await fetchOptions(liveOptionsPayload(state.familyId, working, { diameter: true }), { signal: optionsAbort.signal });
      diameterRaw = raw;
      if (stale(run, token)) return;
      options = normalizeOptions(raw, working);
      working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
    }

    if (family.category === "headed_fastener" || family.category === "set_screw") {
      if (working.lengthMm) {
        raw = await fetchOptions(liveOptionsPayload(state.familyId, working, { diameter: true, length: true }), { signal: optionsAbort.signal });
        lengthRaw = raw;
        if (stale(run, token)) return;
        options = normalizeOptions(raw, working);
        working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
      }
      if (family.category === "headed_fastener" && working.threadLength) {
        raw = await fetchOptions(liveOptionsPayload(state.familyId, working, { diameter: true, length: true, thread: true }), { signal: optionsAbort.signal });
        threadRaw = raw;
        if (stale(run, token)) return;
        options = normalizeOptions(raw, working);
        working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
      }
      if (working.pitchMm) {
        raw = await fetchOptions(liveOptionsPayload(state.familyId, working, { diameter: true, length: true, thread: true, pitch: true }), { signal: optionsAbort.signal });
        if (stale(run, token)) return;
        options = normalizeOptions(raw, working);
        working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
      }
    } else if (family.category === "nut" && working.pitchMm) {
      raw = await fetchOptions(liveOptionsPayload(state.familyId, working, { diameter: true, pitch: true }), { signal: optionsAbort.signal });
      pitchRaw = raw;
      if (stale(run, token)) return;
      options = normalizeOptions(raw, working);
      working = normalizeLiveSelection(state.familyId, working, options, state.familyAvailability);
    }

    if (raw) {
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
      state = applyLiveOptions(state, token, merged, working);
    }
    render();
  } catch (error) {
    if (error?.name === "AbortError") return;
    if (stale(run, token)) return;
    state = applyLiveOptionsError(state, token, error);
    render();
  }
}

async function loadCatalogue() {
  optionsRun += 1;
  optionsAbort?.abort();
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
  const controls = visibleControls(state.familyId);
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
      "Head form availability comes from the live catalogue. Dimensions remain unresolved until the summary milestone.",
      2, false,
    ));
  }

  if (controls.includes("point")) {
    container.append(makeGraphicChoice(
      "Point", "set-point",
      state.availableOptions.points.map((value) => ({ value, label: optionLabel("point", value), image: `assets/fasteners/point-${value}.svg` })),
      s.point,
      (value) => { state = updateLiveSelection(state, { point: value }); render(); refreshOptions(); },
      "Point availability comes from the live catalogue. The point is included in nominal length.",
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
      "Nut form availability comes from the live catalogue.",
      2, false,
    ));
  }

  if (controls.includes("washerForm")) {
    container.append(makeGraphicChoice(
      "Washer form", "washer-form",
      state.availableOptions.washerForms.map((value) => ({
        value,
        label: optionLabel("washerForm", value),
        image: value === "large_flat" ? "assets/fasteners/washer-large.svg" : "assets/fasteners/washer-normal.svg",
      })),
      s.washerForm,
      (value) => { state = updateLiveSelection(state, { washerForm: value }); render(); refreshOptions(); },
      "Washer form availability comes from the live catalogue.",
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
      help: "Discrete catalogue diameters. Enter M8, 8, 8.0 or 8,0.",
      kind: "diameter",
      disabled: dependentDisabled,
    }));
  }
  if (controls.includes("length")) {
    const help = state.familyId === "countersunk"
      ? "Nominal length includes the countersunk head. Discrete catalogue lengths only."
      : state.familyId === "set-screw"
        ? "Nominal length includes the point. Discrete catalogue lengths only."
        : "Discrete catalogue lengths. Enter 20, 20.0 or 20,0.";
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
      help: "Full or an exact partial length from the live catalogue. Enter Full or a numeric value.",
      kind: "thread",
      disabled: dependentDisabled,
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
      help: "Discrete catalogue pitches. Enter 1.25 or 1,25.",
      disabled: dependentDisabled,
    }));
  }
  if (controls.includes("appearance")) {
    container.append(makeRadioRow("Thread appearance", "thread-appearance", [
      { value: "simplified", label: "Simplified" },
      { value: "visual", label: "Visual" },
    ], s.appearance, (value) => {
      state = updateLiveSelection(state, { appearance: value }); render(); refreshOptions();
    }, "Representations advertised by the live catalogue.", dependentDisabled));
  }

  const candidateCount = state.availableOptions.standards.length;
  container.append(makeStatic(
    "Standard identity",
    candidateCount === 0
      ? "No compatible identity"
      : candidateCount === 1
        ? state.availableOptions.standards[0].designation
        : "Multiple candidates — disambiguation pending",
    "Resolution and explicit standard selection follow in M1.6.3.3.",
  ));
}

function summaryGroups() {
  if (state.catalogueRequest.status !== "ready") {
    return [{ title: "Catalogue", rows: [["Status", state.catalogueRequest.status === "loading" ? "Loading authoritative catalogue" : "Catalogue request failed"]] }];
  }
  if (state.catalogueEmpty || !state.selections) {
    return [{ title: "Catalogue", rows: [["Status", "No eligible catalogue datasets"]] }];
  }
  const s = state.selections;
  const family = FAMILY_BY_ID[state.familyId];
  const thread = [];
  const form = [];
  const standard = [];
  if (s.diameterMm) thread.push(["Nominal diameter", `M${displayMm(s.diameterMm)}`]);
  if (s.lengthMm) thread.push(["Nominal length", `${displayMm(s.lengthMm)} mm`]);
  if (state.familyId === "set-screw") thread.push(["Thread length", "Full length (fixed)"]);
  else if (s.threadLength) thread.push(["Thread length", s.threadLength.mode === "full" ? "Full length" : `${displayMm(s.threadLength.mm)} mm`]);
  if (s.pitchMm) thread.push(["Thread pitch", `${displayMm(s.pitchMm)} mm`]);
  if (family.category !== "washer") thread.push(["Thread appearance", REPRESENTATION_LABELS[s.appearance] ?? s.appearance]);

  if (s.headForm) form.push(["Head form", headFormLabel(s.headForm)]);
  if (s.nutForm) form.push(["Nut form", nutFormLabel(s.nutForm)]);
  if (s.washerForm) form.push(["Washer form", optionLabel("washerForm", s.washerForm)]);
  if (s.drive) form.push(["Drive", optionLabel("drive", s.drive)]);
  if (s.point) form.push(["Point", optionLabel("point", s.point)]);
  if (s.drive === "external_hex") form.push(["Wrench size", "Pending resolution"]);
  if (s.drive === "internal_hex") form.push(["Allen key size", "Pending resolution"]);

  const count = state.availableOptions.standards.length;
  standard.push(["Standards available", count ? String(count) : "Loading or unavailable"]);
  standard.push(["Standard identity", count === 1 ? state.availableOptions.standards[0].designation : count > 1 ? "Multiple — disambiguation pending" : "Unresolved"]);
  standard.push(["Resolution status", "Live options loaded; dimensions pending M1.6.3.3"]);

  return [
    { title: "Thread and body", rows: thread },
    { title: "Head, form and drive", rows: form },
    { title: "Standard and dataset", rows: standard },
  ].filter((group) => group.rows.length > 0);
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
    for (const [label, value] of group.rows) {
      const row = document.createElement("div");
      row.className = "summary-row";
      const term = document.createElement("dt");
      term.textContent = label;
      const description = document.createElement("dd");
      description.textContent = value;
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
  const catalogueLoaded = state.catalogueRequest.status === "ready" && !state.catalogueEmpty;
  const loaded = catalogueLoaded && state.optionsRequest.status === "ready";
  byId("summary-state").textContent = loaded
    ? "LIVE OPTIONS"
    : state.catalogueRequest.status === "loading" ||
        (catalogueLoaded && !["ready", "error"].includes(state.optionsRequest.status))
      ? "LOADING"
      : "NOT AVAILABLE";
  byId("summary-state").title = "Authoritative catalogue options; resolved dimensions and standard identity arrive in M1.6.3.3.";
  byId("summary-note").textContent = loaded
    ? "Authoritative catalogue options only. No dimensional or standard identity is fabricated; resolution and the resolved summary follow in M1.6.3.3. Generation and download remain disabled."
    : "The workspace does not substitute illustrative dimensions when the catalogue is loading, empty or unavailable.";
  byId("placeholder-copy").textContent = loaded
    ? `${liveSelectionDescription(state)} — schematic placeholder, not generated CAD.`
    : byId("placeholder-copy").textContent;
}

function renderDownload() {
  const button = byId("download-step");
  const enabled = canDownload(state);
  button.disabled = !enabled;
  button.setAttribute("aria-disabled", String(!enabled));
  if (!enabled) byId("download-status").textContent = "No generated artifact. Generation remains disabled until a later milestone.";
}

function render() {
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

render();
loadCatalogue();
