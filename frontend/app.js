// Fastener Studio — M1.1 foundation status page.
// No framework, no build step: this module talks to the two health endpoints.

const state = { refreshing: false };

const byId = (id) => document.getElementById(id);

function setPill(node, status, text) {
  node.dataset.state = status;
  node.textContent = text;
}

async function getJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { Accept: "application/json", ...(options.headers ?? {}) },
    ...options,
  });
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const message =
      body?.error?.message ??
      body?.checks?.cad_worker?.message ??
      `Request failed with HTTP ${response.status}.`;
    throw new Error(message);
  }
  return body;
}

function formatCadRuntime(runtime) {
  if (!runtime) return "—";
  const parts = [];
  if (runtime.cadquery) parts.push(`CadQuery ${runtime.cadquery}`);
  if (runtime.ocp) parts.push(`OCP ${runtime.ocp}`);
  if (runtime.python) parts.push(`Python ${runtime.python}`);
  return parts.length ? parts.join(" · ") : "—";
}

async function refresh() {
  if (state.refreshing) return;
  state.refreshing = true;
  byId("refresh").disabled = true;
  byId("checked-at").textContent = "";

  try {
    const [health, cad, version] = await Promise.allSettled([
      getJson("/api/health"),
      getJson("/api/health/cad"),
      getJson("/api/version"),
    ]);

    if (health.status === "fulfilled" && health.value.status === "ok") {
      setPill(byId("app-status"), "ok", "available");
    } else {
      setPill(byId("app-status"), "down", "unavailable");
    }

    if (cad.status === "fulfilled") {
      setPill(byId("cad-status"), "ok", "available");
      byId("cad-runtime").textContent = formatCadRuntime(
        cad.value?.checks?.cad_worker?.runtime,
      );
    } else {
      setPill(byId("cad-status"), "down", cad.reason?.message ?? "unavailable");
      byId("cad-runtime").textContent = "—";
    }

    if (version.status === "fulfilled") {
      const info = version.value;
      byId("app-version").textContent = `v${info.version}`;
      byId("protocols").textContent = `API v${info.api_version} · worker protocol ${info.protocol_version}`;
      byId("python-version").textContent = info.python ?? "—";
    } else {
      byId("app-version").textContent = "—";
    }

    byId("checked-at").textContent = `checked ${new Date().toLocaleTimeString()}`;
  } finally {
    state.refreshing = false;
    byId("refresh").disabled = false;
  }
}

function renderDiagnostic(result) {
  const list = byId("diagnostic-result");
  const rows = [
    ["Expected size", `${result.expected.size_mm.map((n) => n.toFixed(1)).join(" × ")} mm`],
    ["Measured size", `${result.measured.size_mm.map((n) => n.toFixed(3)).join(" × ")} mm`],
    ["Expected volume", `${result.expected.volume_mm3.toFixed(1)} mm³`],
    ["Measured volume", `${result.measured.volume_mm3.toFixed(3)} mm³`],
    ["Solids / valid", `${result.measured.solid_count} / ${result.measured.valid ? "yes" : "no"}`],
    ["STEP file", `${result.step.filename} · ${(result.step.bytes / 1024).toFixed(1)} kB`],
    ["STEP sha256", `${result.step.sha256.slice(0, 16)}…`],
    [
      "Checks passed",
      `${Object.values(result.checks).filter(Boolean).length} / ${Object.keys(result.checks).length}`,
    ],
    ["Worker time", `${result.duration_ms} ms`],
  ];

  const nodes = [];
  for (const [label, value] of rows) {
    const term = document.createElement("dt");
    term.textContent = label;
    const description = document.createElement("dd");
    description.textContent = value;
    nodes.push(term, description);
  }
  list.replaceChildren(...nodes);
  list.hidden = false;
}

async function runDiagnostic() {
  const button = byId("run-diagnostic");
  const message = byId("diagnostic-message");
  button.disabled = true;
  byId("diagnostic-result").hidden = true;
  message.textContent = "Running the isolated CAD worker…";

  try {
    const payload = await getJson("/api/diagnostics/box", { method: "POST" });
    renderDiagnostic(payload.diagnostic);
    const problems = payload.diagnostic.problems ?? [];
    message.textContent = problems.length
      ? problems.join(" ")
      : "All diagnostic checks passed, including STEP export and re-import.";
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

byId("refresh").addEventListener("click", refresh);
byId("run-diagnostic").addEventListener("click", runDiagnostic);
refresh();
