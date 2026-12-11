"use strict";

// Simplify page (issue #48): each file is sent to POST /api/simplify, which
// reduces it, analyses the full and the reduced mesh and returns both results,
// previews and the reduced STL. Selecting a row shows the two meshes side by
// side (turning together) and every result of both.

const $ = (id) => document.getElementById(id);
const MAX_BYTES = 32 * 1024 * 1024;
// Same list as pyshape.web.WEB_EXTENSIONS (checked by the tests).
const EXTENSIONS = [".stl", ".obj", ".ply", ".off", ".glb", ".3mf", ".dae", ".msh", ".inp", ".mesh",
  ".xyz", ".pts"];
const MESH_FILE = new RegExp(`(${EXTENSIONS.map((e) => e.replace(".", "\\.")).join("|")})$`, "i");
let chosen = [];    // { file, path }, path relative to the chosen folder
let results = [];   // { name, payload } or { name, error }, in table order
let selected = -1;  // index in results shown in the comparison
let busy = false;
let stopRequested = false;
let settingsUsed = null;  // form values of the last run, for pyshape_settings.txt

function status(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}

function syncOutputUnits() {
  $("output-units").disabled = $("units").value === "as-is";
}

const CONTROLS = ["run", "folder", "files", "recursive", "units", "target-faces", "keep-volume", "keep-centroid",
  "keep-inertia", "max-error", "axes", "output-units", "workers"];

function setBusy(value) {
  busy = value;
  for (const id of CONTROLS) $(id).disabled = value;
  if (!value) {
    syncOutputUnits();
    $("run").disabled = !meshFiles().length;
  }
  $("stop").hidden = !value;
  $("download-all").disabled = value || !results.some((r) => r.payload);
}

function preserveList() {
  return [["keep-volume", "volume"], ["keep-centroid", "centroid"], ["keep-inertia", "inertia"]]
    .filter(([id]) => $(id).checked).map(([, name]) => name);
}

function targetFaces() {
  const value = Math.round(Number($("target-faces").value));
  return Number.isFinite(value) && value >= 4 ? value : null;
}

// --- Numbers --------------------------------------------------------------------

function percent(value) {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  const p = value * 100;
  if (Math.abs(p) < 0.0005) return "0 %";
  return `${p > 0 ? "+" : "−"}${Math.abs(p).toPrecision(2)} %`;
}

function number(value) {
  if (value === null || value === undefined) return "–";
  if (value === 0) return "0";
  const a = Math.abs(value);
  return a >= 1e5 || a < 1e-3 ? value.toExponential(4) : String(Number(value.toPrecision(6)));
}

function relativeOf(payload, key) {
  const row = payload.comparison.find((r) => r.key === key);
  return row ? row.relative : null;
}

// --- Table --------------------------------------------------------------------------

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function keptText(payload) {
  if (!payload.preserve.length) return "none";
  if (!payload.preserved.length) return "not corrected";
  const names = payload.preserved.map((name) => name[0].toUpperCase() + name.slice(1)).join(", ");
  // Exact to round-off, or (volume with inertia on an ellipsoid) to the error left.
  return payload.correction_residual > 1e-9
    ? `${names} (to ${payload.correction_residual.toExponential(0)})` : names;
}

function renderTable() {
  const body = $("files-table");
  body.replaceChildren();
  results.forEach((item, index) => {
    const row = document.createElement("tr");
    row.className = "selectable" + (index === selected ? " selected" : "");
    row.tabIndex = 0;
    row.append(cell(String(index + 1)), cell(item.name));
    if (item.payload) {
      const p = item.payload;
      row.append(cell(`${p.faces_before} → ${p.faces_after}`, "value"), cell(keptText(p)));
      for (const key of ["volume", "surface_area", "axis_S", "axis_I", "axis_L"]) {
        row.append(cell(percent(relativeOf(p, key)), "value"));
      }
      const note = p.correction_note || p.reduced.warnings.find((w) => !w.startsWith("the mesh was reduced"));
      row.append(cell(note ? `done: ${note}` : `done in ${p.seconds} s`, note ? "warning" : "ok"));
    } else if (item.error) {
      row.append(cell("", ""), cell(""), cell(""), cell(""), cell(""), cell(""), cell(""),
        cell(item.error, "failed"));
    } else {
      for (let k = 0; k < 7; k++) row.append(cell(""));
      row.append(cell("waiting", "pending"));
    }
    row.addEventListener("click", () => select(index));
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(index); }
    });
    body.append(row);
  });
}

function select(index) {
  selected = index;
  renderTable();
  const item = results[index];
  const payload = item && item.payload;
  views.forEach((view) => view.set([]));
  $("comparison").replaceChildren();
  $("download-mesh").disabled = !payload;
  if (!payload) {
    $("detail-info").textContent = item?.error || "";
    return;
  }
  views[0].set(payload.preview_original?.triangles || []);
  views[1].set(payload.preview_reduced?.triangles || []);
  $("caption-original").textContent = `Full mesh: ${payload.faces_before} faces`
    + (payload.preview_original && payload.preview_original.shown_faces < payload.faces_before
      ? ` (${payload.preview_original.shown_faces} shown)` : "");
  $("caption-reduced").textContent = `Reduced mesh: ${payload.faces_after} faces`
    + (payload.preview_reduced && payload.preview_reduced.shown_faces < payload.faces_after
      ? ` (${payload.preview_reduced.shown_faces} shown)` : "");
  const kept = payload.preserved.length ? `${payload.preserved.join(", ")} kept `
      + (payload.correction_residual > 1e-9
        ? `to a relative error of ${payload.correction_residual.toExponential(1)}` : "exactly")
    : payload.preserve.length ? `not corrected (${payload.correction_note})` : "no correction";
  $("detail-info").textContent = `${item.name}: ${payload.faces_before} → ${payload.faces_after} faces `
    + `in ${payload.rounds} rounds, ${payload.seconds} s; ${kept}; largest collapse error `
    + `${number(payload.max_collapse_error)} (file units).`;
  const body = $("comparison");
  let group = null;
  for (const row of payload.comparison) {
    if (row.group !== group) {
      group = row.group;
      const tr = document.createElement("tr");
      tr.className = "group";
      const th = document.createElement("th");
      th.colSpan = 5;
      th.textContent = group;
      tr.append(th);
      body.append(tr);
    }
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "metric-name";
    button.dataset.metric = row.key;
    button.textContent = row.label;
    name.append(button);
    // No error for the vertex and face counts (difference null): their change is the reduction.
    const error = row.relative !== null ? percent(row.relative) : row.difference === null ? ""
      : row.difference === 0 ? "0" : `${row.difference > 0 ? "+" : "−"}${number(Math.abs(row.difference))}`;
    tr.append(name, cell(number(row.original), "value"), cell(number(row.reduced), "value"),
      cell(row.unit, "unit"), cell(error, "value"));
    body.append(tr);
  }
  if (window.pyshapeHelp) pyshapeHelp.refresh(body);
}

// --- Files and run ------------------------------------------------------------------

// Paths inside a picked folder start with the folder's own name; drop it.
function fromFolder(file) {
  return { file, path: file.webkitRelativePath.split("/").slice(1).join("/") || file.name };
}

function meshFiles() {
  const recursive = $("recursive").checked;
  return chosen
    .filter(({ path }) => MESH_FILE.test(path))
    .filter(({ path }) => recursive || !path.includes("/"))
    .sort((a, b) => a.path.localeCompare(b.path, undefined, { numeric: true }));
}

function showSelection() {
  const files = meshFiles();
  const skipped = chosen.length - files.length;
  const large = files.filter(({ file }) => file.size > MAX_BYTES).length;
  $("selection").textContent = files.length
    ? `${files.length} mesh file${files.length > 1 ? "s" : ""} chosen`
      + (skipped ? `; ${skipped} other file${skipped > 1 ? "s" : ""} skipped`
        + ($("recursive").checked ? "" : " (subfolders are off)") : "")
      + (large ? `; ${large} larger than 32 MiB will fail` : "") + "."
    : "No mesh files chosen. Each file up to 32 MiB.";
  $("run").disabled = busy || !files.length;
  status(files.length ? "Ready: press Simplify." : "Choose a folder or mesh files to begin.");
}

$("folder").addEventListener("change", () => {
  chosen = [...$("folder").files].map(fromFolder);
  $("files").value = "";
  showSelection();
});
$("files").addEventListener("change", () => {
  chosen = [...$("files").files].map((file) => ({ file, path: file.name }));
  $("folder").value = "";
  showSelection();
});
$("recursive").addEventListener("change", showSelection);

$("units").addEventListener("change", syncOutputUnits);
syncOutputUnits();

$("stop").addEventListener("click", () => {
  stopRequested = true;
  status("Stopping after the current file…");
});

async function simplifyFile(file, parallel = false) {
  const data = new FormData();
  data.append("file", file);
  data.append("target_faces", String(settingsUsed.target));
  data.append("preserve", settingsUsed.preserve.join(",") || "none");
  if (settingsUsed.maxError !== "") data.append("max_error", settingsUsed.maxError);
  data.append("units", settingsUsed.units);
  data.append("axes", settingsUsed.axes);
  data.append("output_units", settingsUsed.outputUnits);
  data.append("include_preview", "true");
  data.append("include_stl", "true");
  if (parallel) data.append("parallel", "true");
  const response = await fetch("/api/simplify", { method: "POST", body: data });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(payload.detail)
      ? payload.detail.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join("; ") : payload.detail;
    throw new Error(detail || `HTTP ${response.status}`);
  }
  return payload;
}

$("simplify-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const files = meshFiles();
  if (busy || !files.length) return;
  const target = targetFaces();
  if (target === null) {
    status("The target number of faces must be a whole number of at least 4.", true);
    return;
  }
  const maxError = $("max-error").value.trim();
  if (maxError !== "" && !(Number(maxError) >= 0)) {
    status("The largest surface error must be a number of at least 0, or empty.", true);
    return;
  }
  settingsUsed = { target, preserve: preserveList(), maxError, units: $("units").value,
    axes: $("axes").value, outputUnits: $("output-units").value,
    workers: Math.max(1, Math.round(Number($("workers").value)) || 1) };
  results = files.map(({ path }) => ({ name: path }));
  selected = -1;
  renderTable();
  stopRequested = false;
  setBusy(true);
  $("progress").hidden = false;
  $("progress").max = files.length;
  $("progress").value = 0;
  let failed = 0, finished = 0, next = 0;
  async function worker() {
    while (!stopRequested && next < files.length) {
      const i = next++;
      status(`Simplifying ${files[i].path} (${finished + 1} of ${files.length})…`);
      try {
        if (files[i].file.size > MAX_BYTES) throw new Error("larger than 32 MiB");
        results[i].payload = await simplifyFile(files[i].file, settingsUsed.workers > 1);
      } catch (error) {
        results[i].error = error.message;
        failed++;
      }
      finished++;
      $("progress").value = finished;
      if (selected < 0 && results[i].payload) select(i); else renderTable();
    }
  }
  await Promise.all(Array.from({ length: Math.min(settingsUsed.workers, files.length) }, worker));
  const done = results.filter((r) => r.payload).length;
  if (stopRequested) results = results.filter((r) => r.payload || r.error);
  renderTable();
  $("progress").hidden = true;
  setBusy(false);
  status(`${done} of ${files.length} files simplified` + (failed ? `, ${failed} failed.` : ".")
    + (stopRequested ? " Stopped." : ""), failed > 0);
});

// --- Downloads ----------------------------------------------------------------------

function stlBytes(payload) {
  const text = atob(payload.stl_base64);
  const bytes = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);
  return bytes;
}

function stlName(name, payload, taken) {
  const stem = `${name.replace(MESH_FILE, "")}_${payload.faces_after}f`;
  let candidate = `${stem}.stl`;
  for (let n = 1; taken.has(candidate.toLowerCase()); n++) candidate = `${stem}_${n}.stl`;
  taken.add(candidate.toLowerCase());
  return candidate;
}

function save(blob, filename) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

$("download-mesh").addEventListener("click", () => {
  const item = results[selected];
  if (!item?.payload) return;
  save(new Blob([stlBytes(item.payload)], { type: "model/stl" }),
    stlName(item.name, item.payload, new Set()).split("/").pop());
});

const quote = (value) => /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
const ascii = (unit) => unit.replace("µ", "u").replace("²", "^2").replace("³", "^3").replace("⁵", "^5");
const csv = (lines) => lines.map((line) => line.map((v) => quote(String(v ?? ""))).join(",")).join("\r\n") + "\r\n";

function summaryCsv(done) {
  const keys = ["volume", "surface_area", "axis_S", "axis_I", "axis_L", "convexity", "sphericity_wadell"];
  const lines = [["source_file", "reduced_file", "faces_before", "faces_after", "kept", "max_collapse_error",
    "correction_residual", "correction_note", "seconds", ...keys.map((k) => `${k}_error`)]];
  for (const { name, payload, file } of done) {
    lines.push([name, file, payload.faces_before, payload.faces_after, payload.preserved.join(" "),
      payload.max_collapse_error, payload.correction_residual, payload.correction_note, payload.seconds,
      ...keys.map((key) => {
        const row = payload.comparison.find((r) => r.key === key);
        return row ? (row.relative !== null ? row.relative : row.difference) : "";
      })]);
  }
  return csv(lines);
}

function comparisonCsv(done) {
  const lines = [["source_file", "parameter", "unit", "full", "reduced", "difference", "relative_error"]];
  for (const { name, payload } of done) {
    for (const row of payload.comparison) {
      lines.push([name, row.key, ascii(row.unit), row.original, row.reduced, row.difference,
        row.relative ?? ""]);
    }
  }
  return csv(lines);
}

function settingsText(done) {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  const stamp = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T`
    + `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  const s = settingsUsed;
  return [`pySHAPE ${done[0].payload.pyshape_version}, mesh simplification (browser), ${stamp}`, "",
    "Files", `  processes: ${s.workers}`, `  files: ${results.length}`, `  simplified: ${done.length}`,
    `  failed: ${results.filter((r) => r.error).length}`, "",
    "Reduction",
    "  method: quadric edge collapse (Garland and Heckbert 1997), pyshape.simplify_mesh",
    `  target number of faces: ${s.target}`,
    `  kept exactly: ${s.preserve.length ? s.preserve.join(", ") : "nothing"}`,
    `  largest collapse error: ${s.maxError === "" ? "no limit" : `${s.maxError} (file units)`}`,
    "  reduced meshes: STL, in the units of each file", "",
    "Comparison",
    `  input units: ${s.units}`, `  output units: ${s.units === "as-is" ? "as-is" : s.outputUnits}`,
    `  principal dimensions (S, I, L): ${s.axes}`, ""].join("\n");
}

$("download-all").addEventListener("click", () => {
  const taken = new Set();
  const done = results.filter((r) => r.payload)
    .map((r) => ({ ...r, file: stlName(r.name, r.payload, taken) }));
  if (!done.length) return;
  const entries = done.map(({ file, payload }) => ({ path: file, data: stlBytes(payload) }));
  entries.push({ path: "simplify_summary.csv", text: summaryCsv(done) },
    { path: "simplify_comparison.csv", text: comparisonCsv(done) },
    { path: "pyshape_settings.txt", text: settingsText(done) });
  save(zip(entries), "pyshape_simplified.zip");
});

// --- Linked previews --------------------------------------------------------------

const camera = { yaw: -0.6, pitch: 0.4, zoom: 1 };
let pointer = null;

function makeView(canvas) {
  const ctx = canvas.getContext("2d");
  let triangles = [];
  function project([x, y, z]) {
    const a = Math.cos(camera.yaw) * x - Math.sin(camera.yaw) * y;
    const b = Math.sin(camera.yaw) * x + Math.cos(camera.yaw) * y;
    const toward = Math.sin(camera.pitch) * z - Math.cos(camera.pitch) * b;
    const vertical = Math.sin(camera.pitch) * b + Math.cos(camera.pitch) * z;
    const scale = Math.min(canvas.width, canvas.height) * 0.72 * camera.zoom;
    return [canvas.width / 2 + a * scale, canvas.height / 2 - vertical * scale, toward];
  }
  function draw() {
    const ratio = window.devicePixelRatio || 1;
    const width = Math.round(canvas.clientWidth * ratio);
    const height = Math.round(canvas.clientHeight * ratio);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const items = triangles.map((t) => {
      const points = t.map(project);
      return { points, depth: (points[0][2] + points[1][2] + points[2][2]) / 3 };
    }).sort((a, b) => a.depth - b.depth);
    ctx.globalAlpha = Number($("opacity").value);
    ctx.lineWidth = 0.4 * ratio;
    for (const { points, depth } of items) {
      const [p0, p1, p2] = points;
      const outside = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0]) <= 0;
      const light = Math.max(40, Math.min(82, 63 + depth * 18));
      ctx.fillStyle = outside ? `hsl(209, 40%, ${light}%)` : `hsl(212, 28%, ${light * 0.6}%)`;
      ctx.strokeStyle = outside ? "#516b86" : "#2f3e50";
      ctx.beginPath();
      ctx.moveTo(p0[0], p0[1]);
      ctx.lineTo(p1[0], p1[1]);
      ctx.lineTo(p2[0], p2[1]);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }
  canvas.addEventListener("pointerdown", (event) => {
    pointer = { x: event.clientX, y: event.clientY };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!pointer) return;
    camera.yaw += (event.clientX - pointer.x) * 0.01;
    camera.pitch = Math.max(-1.5, Math.min(1.5, camera.pitch + (event.clientY - pointer.y) * 0.01));
    pointer = { x: event.clientX, y: event.clientY };
    drawAll();
  });
  const release = () => { pointer = null; };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("wheel", (event) => {
    event.preventDefault();
    camera.zoom = Math.max(0.2, Math.min(5, camera.zoom * Math.exp(-event.deltaY * 0.001)));
    drawAll();
  }, { passive: false });
  return { draw, set(list) { triangles = list; draw(); }, get empty() { return !triangles.length; } };
}

const views = [makeView($("view-original")), makeView($("view-reduced"))];
function drawAll() { views.forEach((view) => view.draw()); }
$("opacity").addEventListener("input", drawAll);
window.addEventListener("resize", drawAll);
let lastFrame = 0;
function animate(time) {
  if (time - lastFrame >= 40) {
    if ($("rotate").checked && !pointer && !document.hidden && views.some((v) => !v.empty)) {
      camera.yaw += 0.01;
      drawAll();
    }
    lastFrame = time;
  }
  requestAnimationFrame(animate);
}
drawAll();
requestAnimationFrame(animate);
