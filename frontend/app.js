// Fastener Studio M1.6.1 configurator shell.
// Vanilla ES modules: no framework, no bundler, no JavaScript geometry engine.

import {
  FAMILIES,
  FAMILY_BY_ID,
  applyOptionsResponse,
  beginOptionsRequest,
  canDownload,
  createInitialState,
  headFormLabel,
  headLabel,
  isHeaded,
  mockDimensions,
  nutFormLabel,
  parseThreadLengthValue,
  selectFamily,
  selectionDescription,
  threadLengthOptions,
  threadLengthValue,
  updateSelection,
  visibleControls,
} from "./state.js";

const byId = (id) => document.getElementById(id);
let state = createInitialState("hex-bolt");

const DRIVE_LABELS = {
  external_hex: "External hex",
  internal_hex: "Internal hex socket",
  slotted: "Slotted",
  phillips: "Phillips-style cross",
  pozidriv: "Pozidriv-style cross",
  hexalobular: "Hexalobular",
};

const POINT_LABELS = {
  cup: "Cup point",
  flat: "Flat point",
  cone: "Cone point",
  dog: "Dog point",
};

const NUT_LABELS = { hex: "Normal", thin_hex: "Thin", flanged: "Flanged" };
const WASHER_LABELS = { flat: "Standard flat", large_flat: "Large series flat" };
const REPRESENTATION_LABELS = {
  simplified: "Simplified",
  visual: "Visual",
  not_applicable: "Not applicable",
};

function optionLabel(kind, value) {
  if (kind === "drive") return DRIVE_LABELS[value] ?? value;
  if (kind === "point") return POINT_LABELS[value] ?? value;
  if (kind === "nutForm") return NUT_LABELS[value] ?? value;
  if (kind === "washerForm") return WASHER_LABELS[value] ?? value;
  if (kind === "appearance") return REPRESENTATION_LABELS[value] ?? value;
  return String(value);
}

function makeSelect(id, label, options, value, onChange, help) {
  const group = document.createElement("div");
  group.className = "control-group";
  const labelNode = document.createElement("label");
  labelNode.htmlFor = id;
  labelNode.textContent = label;
  const select = document.createElement("select");
  select.id = id;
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

function makeRadioRow(label, name, options, value, onChange, help) {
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

function makeGraphicChoice(label, name, options, value, onChange, help, columns = 2) {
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
  for (const family of FAMILIES) {
    const tile = document.createElement("button");
    tile.type = "button";
    tile.className = "family-tile";
    tile.dataset.family = family.id;
    tile.setAttribute("role", "radio");
    tile.setAttribute("aria-checked", String(family.id === state.familyId));
    tile.tabIndex = family.id === state.familyId ? 0 : -1;
    tile.innerHTML = `<img class="family-image" src="/${family.asset}" alt=""><span class="family-tile-label">${family.label}</span>`;
    tile.addEventListener("click", () => {
      state = selectFamily(state, family.id);
      render();
      byId(`family-${family.id}`)?.focus();
    });
    tile.addEventListener("keydown", (event) => {
      const keys = ["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"];
      if (!keys.includes(event.key)) return;
      event.preventDefault();
      const index = FAMILIES.findIndex((item) => item.id === family.id);
      const delta = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : -1;
      const next = FAMILIES[(index + delta + FAMILIES.length) % FAMILIES.length];
      state = selectFamily(state, next.id);
      render();
      byId(`family-${next.id}`)?.focus();
    });
    tile.id = `family-${family.id}`;
    grid.append(tile);
  }
}

function renderViewport() {
  const family = FAMILY_BY_ID[state.familyId];
  const placeholder = byId("placeholder-icon");
  placeholder.innerHTML = `<img src="/${family.asset}" alt="">`;
  byId("placeholder-title").textContent = family.label;
  const copy = isHeaded(state.familyId)
    ? "Schematic placeholder. The generated CAD model and interactive view arrive in a later milestone."
    : "Schematic placeholder. This illustration is not a generated CAD model.";
  byId("placeholder-copy").textContent = copy;
  byId("viewport-badge").textContent = "SCHEMATIC PLACEHOLDER";
  byId("toolbar-status").textContent = "Preview unavailable · placeholder view";
}

function renderControls() {
  const container = byId("config-controls");
  container.replaceChildren();
  const family = FAMILY_BY_ID[state.familyId];
  const controls = visibleControls(state.familyId);
  const s = state.selections;

  if (isHeaded(state.familyId) && !controls.includes("headForm")) {
    container.append(makeStatic("Head geometry", headLabel(state.familyId), "Family form selected in the left panel."));
  }

  if (controls.includes("headForm")) {
    const headFormImages = {
      hex: "assets/fasteners/head-bolt-standard.svg",
      flanged_hex: "assets/fasteners/head-bolt-flanged.svg",
      cylindrical: "assets/fasteners/head-socket-cylindrical.svg",
      button: "assets/fasteners/head-socket-button.svg",
      flanged_button: "assets/fasteners/head-socket-flanged-button.svg",
    };
    container.append(makeGraphicChoice(
      "Head form",
      "head-form",
      state.availableOptions.headForms.map((value) => ({
        value,
        label: headFormLabel(value),
        image: headFormImages[value],
      })),
      s.headForm,
      (value) => {
        state = updateSelection(state, { headForm: value });
        render();
      },
      state.familyId === "socket-cap"
        ? "Cylindrical, button and flanged button forms all use the internal hex drive. Dimensions are illustrative fixture-derived mock values."
        : "Standard and flanged forms share the same nominal thread and drive; flange dimensions are illustrative mock values.",
      2,
    ));
  }

  if (controls.includes("point")) {
    container.append(makeGraphicChoice(
      "Point",
      "set-point",
      state.availableOptions.points.map((value) => ({
        value,
        label: optionLabel("point", value),
        image: `assets/fasteners/point-${value}.svg`,
      })),
      s.point,
      (value) => {
        state = updateSelection(state, { point: value });
        render();
      },
      "Axial-section point illustrations from the accepted set-screw model; the cup cavity is the internal notch. The point is included in nominal length.",
    ));
  }

  if (controls.includes("nutForm")) {
    container.append(makeGraphicChoice(
      "Nut form",
      "nut-form",
      state.availableOptions.nutForms.map((value) => ({
        value,
        label: optionLabel("nutForm", value),
        image: value === "thin_hex"
          ? "assets/fasteners/nut-thin.svg"
          : value === "flanged"
            ? "assets/fasteners/nut-flanged.svg"
            : "assets/fasteners/nut-normal.svg",
      })),
      s.nutForm,
      (value) => {
        state = updateSelection(state, { nutForm: value });
        render();
      },
      "Relative proportions are illustrative; dataset availability will come from API v1.",
    ));
  }

  if (controls.includes("washerForm")) {
    container.append(makeGraphicChoice(
      "Washer form",
      "washer-form",
      state.availableOptions.washerForms.map((value) => ({
        value,
        label: optionLabel("washerForm", value),
        image: value === "large_flat" ? "assets/fasteners/washer-large.svg" : "assets/fasteners/washer-normal.svg",
      })),
      s.washerForm,
      (value) => {
        state = updateSelection(state, { washerForm: value });
        render();
      },
      "Relative proportions are illustrative; dataset availability will come from API v1.",
    ));
  }

  if (controls.includes("drive")) {
    const driveOptions = state.availableOptions.drives.map((value) => ({
      value,
      label: optionLabel("drive", value),
      image: driveImage(state.familyId, value),
    }));
    if (driveOptions.some((item) => item.image)) {
      container.append(makeGraphicChoice(
        "Drive",
        `${state.familyId}-drive`,
        driveOptions,
        s.drive,
        (value) => {
          state = updateSelection(state, { drive: value });
          render();
        },
        "Original approximate drive-recess illustrations. Not a certified screwdriver compatibility claim.",
        2,
      ));
    } else {
      container.append(makeSelect("drive-control", "Drive", driveOptions, s.drive, (value) => {
        state = updateSelection(state, { drive: value });
        render();
      }));
    }
  }

  const diameterOptions = state.availableOptions.diameters.map((value) => ({ value, label: `M${value}` }));
  const lengthOptions = (state.availableOptions.lengths ?? []).map((value) => ({ value, label: `${value} mm` }));
  const pitchOptions = (state.availableOptions.pitches?.[s.diameterMm] ?? []).map((value) => ({ value, label: `${value} mm` }));

  if (controls.includes("diameter")) {
    container.append(makeSelect("diameter-control", "Nominal diameter", diameterOptions, s.diameterMm, (value) => {
      state = updateSelection(state, { diameterMm: value });
      render();
    }));
  }

  if (controls.includes("length")) {
    const lengthHelp = state.familyId === "countersunk"
      ? "Nominal length includes the countersunk head."
      : state.familyId === "set-screw"
        ? "Nominal length includes the point."
        : null;
    container.append(makeSelect("length-control", "Nominal length", lengthOptions, s.lengthMm, (value) => {
      state = updateSelection(state, { lengthMm: value });
      render();
    }, lengthHelp));
  }

  if (controls.includes("pitch")) {
    container.append(makeSelect("pitch-control", "Thread pitch", pitchOptions, s.pitchMm, (value) => {
      state = updateSelection(state, { pitchMm: value });
      render();
    }));
  }

  if (controls.includes("threadLength")) {
    const options = threadLengthOptions(state);
    const help = options.length <= 1
      ? "Only full length is available for this illustrative selection."
      : "One control: full length or a specific nominal threaded length. Specific values are not a separate coverage setting.";
    container.append(makeSelect("thread-length-control", "Thread length", options, threadLengthValue(state), (value) => {
      state = updateSelection(state, { threadLength: parseThreadLengthValue(value) });
      render();
    }, help));
  }

  if (controls.includes("appearance")) {
    container.append(makeRadioRow("Thread appearance", "thread-appearance", [
      { value: "simplified", label: "Simplified" },
      { value: "visual", label: "Visual" },
    ], s.appearance, (value) => {
      state = updateSelection(state, { appearance: value });
      render();
    }, "Simplified: lightweight CAD geometry. Visual: recognizable non-helical thread geometry. Detailed helical representation is deferred."));
  }

  container.append(makeStatic("Standard identity", state.selections.standard ?? "Resolved from shape", "The authoritative standard and edition will be resolved by API v1 in a later integration step."));
}

function summaryGroups() {
  const s = state.selections;
  const dimensions = mockDimensions(state);
  const externalHex = state.familyId === "hex-bolt" || state.familyId === "hex-nut";
  const internalHex = s.drive === "internal_hex";
  const thread = [];
  const form = [];
  const standard = [];

  // Thread and body, in a stable order for every family where it applies.
  if (s.diameterMm) thread.push(["Nominal diameter", `M${s.diameterMm}`]);
  if (s.lengthMm) thread.push(["Nominal length", `${s.lengthMm} mm`]);
  if (s.pitchMm) thread.push(["Thread pitch", `${s.pitchMm} mm`]);
  if (state.familyId === "set-screw") {
    thread.push(["Thread length", "Full length (fixed)"]);
  } else if (s.threadLength) {
    thread.push(["Thread length", s.threadLength.mode === "full" ? "Full length" : `${s.threadLength.mm} mm`]);
  }
  if (dimensions?.thickness) thread.push(["Washer thickness", `${dimensions.thickness} mm`]);
  if (dimensions?.holeDiameter) thread.push(["Washer hole", `${dimensions.holeDiameter} mm`]);
  if (dimensions?.externalDiameter) thread.push(["Washer outside", `${dimensions.externalDiameter} mm`]);
  if (state.familyId !== "washer") {
    thread.push(["Thread appearance", REPRESENTATION_LABELS[s.appearance] ?? s.appearance]);
  }

  // Head, form and drive, including the tool size explicitly resolved for the
  // selected manufacturing form.
  if (s.headForm) form.push(["Head form", headFormLabel(s.headForm)]);
  else if (isHeaded(state.familyId)) form.push(["Head form", headLabel(state.familyId)]);
  if (s.nutForm) form.push(["Nut form", nutFormLabel(s.nutForm)]);
  if (s.washerForm) form.push(["Washer form", optionLabel("washerForm", s.washerForm)]);
  if (s.drive) form.push(["Drive", optionLabel("drive", s.drive)]);
  if (s.point) form.push(["Point", optionLabel("point", s.point)]);

  if (externalHex) {
    form.push(["Wrench size (s)", dimensions?.s != null ? `${dimensions.s} mm` : "Unavailable"]);
  }
  if (internalHex) {
    form.push(["Allen key size (SW)", dimensions?.recess != null ? `${dimensions.recess} mm` : "Unavailable"]);
  }
  if (dimensions?.headDiameter != null) {
    form.push(["Head diameter", `${dimensions.headDiameter} mm`]);
  }
  if (s.headForm || isHeaded(state.familyId)) {
    form.push(["Head height", dimensions?.k != null ? `${dimensions.k} mm` : "Unavailable"]);
  }
  if (s.nutForm) {
    form.push(["Nut height", dimensions?.m != null ? `${dimensions.m} mm` : "Unavailable"]);
  }
  if (s.headForm === "flanged_hex" || s.headForm === "flanged_button" || s.nutForm === "flanged") {
    form.push(["Flange diameter", dimensions?.flangeDiameter != null ? `${dimensions.flangeDiameter} mm` : "Unavailable"]);
    if (dimensions?.flangeThickness != null) {
      form.push(["Flange thickness", `${dimensions.flangeThickness} mm`]);
    }
  }

  // Standard and dataset identity are deliberately last; the summary badge
  // still states that these values are illustrative mock data.
  standard.push(["Standard", dimensions?.dataset ?? "Unavailable (mock)"]);
  standard.push(["Resolution status", "Illustrative mock"]);

  const groups = [
    { title: "Thread and body", rows: thread },
    { title: "Head, form and drive", rows: form },
    { title: "Standard and dataset", rows: standard },
  ];
  return groups.filter((group) => group.rows.length > 0);
}


function renderSummary() {
  const groups = summaryGroups();
  const list = byId("summary-list");
  list.replaceChildren();
  for (const group of groups) {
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
  byId("family-context").textContent = `${FAMILY_BY_ID[state.familyId].label} · ${FAMILY_BY_ID[state.familyId].category.replaceAll("_", " ")}`;
  byId("summary-state").textContent = "Illustrative";
  byId("summary-state").title = "Illustrative frontend data; not a resolved or production catalogue offering.";
  byId("summary-note").textContent = "Illustrative frontend selection. Not a production offering. Tool sizes follow synthetic fixture records: M10 is 16 mm and M12 is 18 mm (ISO-like), not traditional DIN 17/19 mm. Standard identity, dimensions and downloads are placeholders until API integration.";
  byId("placeholder-copy").textContent = `${selectionDescription(state)} — schematic placeholder, not generated CAD.`;
}

function renderDownload() {
  const button = byId("download-step");
  const enabled = canDownload(state);
  button.disabled = !enabled;
  button.setAttribute("aria-disabled", String(!enabled));
  const status = byId("download-status");
  if (!enabled) {
    status.textContent = "No generated artifact yet.";
  }
}

function render() {
  const active = document.activeElement;
  const activeId = active?.id || null;
  const activeName = active?.getAttribute?.("name") || null;
  const activeValue = active?.value ?? null;
  renderFamilyTiles();
  renderViewport();
  renderControls();
  renderSummary();
  renderDownload();
  // Controls are rebuilt on selection changes. Restore focus to the equivalent
  // rebuilt control so keyboard users can continue without tabbing from scratch.
  if (activeId) {
    byId(activeId)?.focus({ preventScroll: true });
  } else if (activeName && activeValue != null) {
    const replacement = Array.from(document.querySelectorAll(`input[name="${activeName}"]`))
      .find((input) => input.value === activeValue);
    replacement?.focus({ preventScroll: true });
  }
}

render();
