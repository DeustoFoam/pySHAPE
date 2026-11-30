"use strict";

// Scan page: upload a µCT scan (or a labelled image) slice by slice, preview it, choose
// what is a particle by grey-level classes, segment a region and analyse its grains.
const $ = (id) => document.getElementById(id);
const COLORS = ["#2a78d6", "#eda100", "#1baf7a", "#e87ba4", "#8f6bd6", "#c94f3d"];
const IGNORE_COLOR = "#8a8f96";
const MAX_SECTION = 800;
const UPLOADS_AT_ONCE = 4;

let job = null;          // job id on the server
let info = null;         // shape, kind, histogram, ... from /open
let chosen = [];         // files to upload, in slice order
let classes = [];        // { name, low, high, role } (high null = no upper bound)
let active = 0;          // class edited by clicks on the histogram
let section = null;      // { axis, index, w, h, step, data: Float32Array }
let grains = null;       // Uint32Array on the grid of section, after segmentation
let segmented = false;
let outputs = [];        // { path, text } for the zip
let busy = false;
let sectionToken = 0;

function status(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = response.statusText;
    try { detail = (await response.json()).detail; } catch { /* not JSON */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response;
}

function setBusy(value) {
  busy = value;
  for (const element of document.querySelectorAll("#scan-form input, #scan-form select, #scan-form button")) {
    element.disabled = value;
  }
  if (!value) {
    $("load").disabled = !chosen.length;
    $("segment").disabled = !info;
    $("analyse").disabled = !segmented;
  }
  $("download-all").disabled = value || !outputs.length;
}

// --- choosing and uploading --------------------------------------------------------

const natural = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true });

$("folder").addEventListener("change", () => {
  chosen = [...$("folder").files].filter((file) => /\.tiff?$/i.test(file.name)).sort(natural);
  $("single").value = "";
  $("selection").textContent = chosen.length
    ? `${chosen.length} TIFF slices, ${chosen[0].name} … ${chosen[chosen.length - 1].name}.`
    : "No .tif or .tiff files in that folder.";
  $("load").disabled = !chosen.length;
});

$("single").addEventListener("change", () => {
  chosen = [...$("single").files];
  $("folder").value = "";
  $("selection").textContent = chosen.length ? `${chosen[0].name}.` : "";
  $("load").disabled = !chosen.length;
});

async function dropJob() {
  if (!job) return;
  const old = job;
  job = null;
  try { await fetch(`/api/scan/jobs/${old}`, { method: "DELETE" }); } catch { /* gone */ }
}

$("load").addEventListener("click", async () => {
  if (busy || !chosen.length) return;
  const tooLarge = chosen.find((file) => file.size > 32 * 1024 * 1024);
  if (tooLarge) {
    status(`${tooLarge.name} is larger than 32 MiB; save the scan as one file per slice.`, true);
    return;
  }
  setBusy(true);
  await dropJob();
  info = null; segmented = false; grains = null; outputs = [];
  $("results").replaceChildren();
  try {
    job = (await (await api("/api/scan/jobs", { method: "POST" })).json()).job_id;
    const bar = $("upload-progress");
    bar.hidden = false; bar.max = chosen.length; bar.value = 0;
    let next = 0;
    const worker = async () => {
      while (next < chosen.length) {
        const index = next++;
        const data = new FormData();
        data.append("index", String(index));
        data.append("file", chosen[index]);
        await api(`/api/scan/jobs/${job}/files`, { method: "POST", body: data });
        bar.value += 1;
        status(`Uploading ${bar.value} of ${chosen.length} files...`);
      }
    };
    await Promise.all(Array.from({ length: Math.min(UPLOADS_AT_ONCE, chosen.length) }, worker));
    status("Reading the scan...");
    info = await (await api(`/api/scan/jobs/${job}/open`, { method: "POST" })).json();
    bar.hidden = true;
    opened();
  } catch (error) {
    status(`Could not load the scan: ${error.message}`, true);
  }
  setBusy(false);
});

window.addEventListener("pagehide", () => {
  if (job) fetch(`/api/scan/jobs/${job}`, { method: "DELETE", keepalive: true });
});

function opened() {
  const [nz, ny, nx] = info.shape;
  const isScan = info.kind === "scan";
  $("classes-step").hidden = !isScan;
  $("segment-step").hidden = !isScan;
  $("segment").textContent = isScan ? "Segment" : "Read the labels";
  $("voxel-notes").replaceChildren();
  for (const note of info.notes) {
    const line = document.createElement("span");
    line.textContent = `From the files: ${note}. `;
    $("voxel-notes").append(line);
  }
  $("window-low").value = round(info.window[0]);
  $("window-high").value = round(info.window[1]);
  if (isScan) {
    const t = info.suggested_threshold;
    classes = [{ name: "particle", low: t === null ? info.window[0] : round(t), high: null, role: "particle" }];
    active = 0;
    renderClasses();
  } else {
    classes = [];
  }
  setRegion([[0, nz], [0, ny], [0, nx]]);
  $("axis").value = "z";
  setAxisRange();
  $("position").value = $("position-number").value = Math.floor(nz / 2);
  status(`${isScan ? "Greyscale scan" : "Labelled image"}: ${nx} × ${ny} × ${nz} voxels (x, y, z), `
    + `${info.dtype}, ${info.files} file${info.files > 1 ? "s" : ""}. `
    + (isScan ? "Set the classes, the region and the voxel size, then segment." :
      "Set the region and the voxel size, then read the labels."));
  drawHistogram();
  loadSection();
}

const round = (value) => Number(Number(value).toPrecision(6));

// --- classes -------------------------------------------------------------------------

function classColor(index) {
  return classes[index].role === "ignore" ? IGNORE_COLOR : COLORS[index % COLORS.length];
}

function renderClasses() {
  const rows = classes.map((c, index) => {
    const row = document.createElement("div");
    row.className = "class-row" + (index === active ? " active" : "");
    const pick = document.createElement("input");
    pick.type = "radio"; pick.name = "active-class"; pick.checked = index === active;
    pick.title = "Clicks on the histogram set this class";
    pick.addEventListener("change", () => { active = index; renderClasses(); drawHistogram(); });
    const swatch = document.createElement("span");
    swatch.className = "swatch"; swatch.style.background = classColor(index);
    const name = document.createElement("input");
    name.value = c.name; name.setAttribute("aria-label", "Class name");
    name.addEventListener("change", () => { c.name = name.value.trim() || `class ${index + 1}`; });
    const low = document.createElement("input");
    low.type = "number"; low.step = "any"; low.value = c.low; low.setAttribute("aria-label", "Lowest grey value");
    low.addEventListener("input", () => { c.low = Number(low.value); changed(); });
    const high = document.createElement("input");
    high.type = "number"; high.step = "any"; high.placeholder = "max"; high.value = c.high ?? "";
    high.setAttribute("aria-label", "Highest grey value (empty: no limit)");
    high.addEventListener("input", () => { c.high = high.value === "" ? null : Number(high.value); changed(); });
    const role = document.createElement("select");
    role.setAttribute("aria-label", "Role");
    for (const value of ["particle", "ignore"]) role.add(new Option(value, value, false, c.role === value));
    role.addEventListener("change", () => { c.role = role.value; renderClasses(); changed(); });
    const remove = document.createElement("button");
    remove.type = "button"; remove.className = "secondary small"; remove.textContent = "×";
    remove.setAttribute("aria-label", "Remove the class");
    remove.addEventListener("click", () => {
      classes.splice(index, 1); active = Math.max(0, Math.min(active, classes.length - 1));
      renderClasses(); changed();
    });
    row.append(pick, swatch, name, low, high, role, remove);
    return row;
  });
  $("classes").replaceChildren(...rows);
}

let redrawTimer = 0;
function changed() {
  clearTimeout(redrawTimer);
  redrawTimer = setTimeout(() => { drawHistogram(); draw(); }, 60);
}

$("add-class").addEventListener("click", () => {
  const top = Math.max(...classes.map((c) => (c.high ?? c.low)), info ? info.window[1] : 0);
  classes.push({ name: `class ${classes.length + 1}`, low: round(top + 1), high: null, role: "particle" });
  active = classes.length - 1;
  renderClasses(); changed();
});

function classOf(value) {
  for (let k = 0; k < classes.length; k++) {
    const c = classes[k];
    if (value >= c.low && (c.high === null || value <= c.high)) return k;
  }
  return -1;
}

// --- region ------------------------------------------------------------------------

function region() {
  const value = (id) => Number($(id).value);
  return [[value("z0"), value("z1")], [value("y0"), value("y1")], [value("x0"), value("x1")]];
}

function setRegion(r) {
  [["z0", "z1"], ["y0", "y1"], ["x0", "x1"]].forEach(([a, b], k) => {
    $(a).value = r[k][0]; $(b).value = r[k][1];
  });
  regionChanged();
}

function regionChanged() {
  if (!info) return;
  const r = region();
  const voxels = r.reduce((product, [a, b]) => product * Math.max(0, b - a), 1);
  const gigabytes = voxels * 18 / 1e9;  // grey, smoothed copy, distances, labels
  $("region-size").textContent = `${(r[2][1] - r[2][0])} × ${(r[1][1] - r[1][0])} × ${(r[0][1] - r[0][0])} voxels `
    + `(${(voxels / 1e6).toFixed(1)} million); segmentation needs roughly ${gigabytes.toFixed(1)} GB of memory.`;
  $("region-size").classList.toggle("error-text", gigabytes > 8);
  draw();
}

for (const id of ["z0", "z1", "y0", "y1", "x0", "x1"]) $(id).addEventListener("change", regionChanged);
$("whole").addEventListener("click", () => {
  if (info) setRegion([[0, info.shape[0]], [0, info.shape[1]], [0, info.shape[2]]]);
});

// --- section preview ---------------------------------------------------------------

function setAxisRange() {
  const axis = $("axis").value;
  const n = info.shape["zyx".indexOf(axis)];
  $("position").max = $("position-number").max = n - 1;
}

$("axis").addEventListener("change", () => {
  if (!info) return;
  setAxisRange();
  const n = info.shape["zyx".indexOf($("axis").value)];
  $("position").value = $("position-number").value = Math.floor(n / 2);
  loadSection();
});

let positionTimer = 0;
$("position").addEventListener("input", () => {
  $("position-number").value = $("position").value;
  clearTimeout(positionTimer);
  positionTimer = setTimeout(loadSection, 120);
});
$("position-number").addEventListener("change", () => {
  $("position").value = $("position-number").value;
  loadSection();
});
for (const id of ["show-classes", "show-grains", "show-region", "window-low", "window-high"]) {
  $(id).addEventListener("input", draw);
}

async function loadSection() {
  if (!info || !job) return;
  const axis = $("axis").value;
  const index = Number($("position").value);
  const token = ++sectionToken;
  const query = `axis=${axis}&index=${index}&max_size=${MAX_SECTION}`;
  try {
    const response = await api(`/api/scan/jobs/${job}/section?${query}`);
    const data = new Float32Array(await response.arrayBuffer());
    let labels = null;
    if (segmented) {
      const labelled = await api(`/api/scan/jobs/${job}/labels-section?${query}`);
      labels = new Uint32Array(await labelled.arrayBuffer());
    }
    if (token !== sectionToken) return;  // a newer request is on its way
    section = { axis, index, data, w: Number(response.headers.get("X-Width")),
      h: Number(response.headers.get("X-Height")), step: Number(response.headers.get("X-Step")) };
    grains = labels;
    draw();
  } catch (error) {
    status(`Could not read the section: ${error.message}`, true);
  }
}

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function labelColor(label) {
  const hue = (label * 137.508) % 360;
  const c = 0.55, x = c * (1 - Math.abs(((hue / 60) % 2) - 1)), m = 0.35;
  const [r, g, b] = hue < 60 ? [c, x, 0] : hue < 120 ? [x, c, 0] : hue < 180 ? [0, c, x]
    : hue < 240 ? [0, x, c] : hue < 300 ? [x, 0, c] : [c, 0, x];
  return [(r + m) * 255, (g + m) * 255, (b + m) * 255];
}

function draw() {
  const canvas = $("section");
  if (!section) return;
  const { w, h, data, step } = section;
  canvas.width = w; canvas.height = h;
  const context = canvas.getContext("2d");
  const image = context.createImageData(w, h);
  const low = Number($("window-low").value), high = Number($("window-high").value);
  const scale = 255 / Math.max(high - low, 1e-12);
  const showClasses = $("show-classes").checked && info.kind === "scan" && classes.length;
  const showGrains = $("show-grains").checked && grains;
  const colors = classes.map((_, k) => hexToRgb(classColor(k)));
  for (let i = 0, p = 0; i < data.length; i++, p += 4) {
    let r, g, b;
    r = g = b = Math.max(0, Math.min(255, (data[i] - low) * scale));
    if (showGrains && grains[i]) {
      const label = grains[i];
      const edge = (i % w < w - 1 && grains[i + 1] !== label) || (i + w < data.length && grains[i + w] !== label)
        || (i % w > 0 && grains[i - 1] !== label) || (i >= w && grains[i - w] !== label);
      if (edge) { r = 255; g = 230; b = 60; } else {
        const [cr, cg, cb] = labelColor(label);
        r = r * 0.6 + cr * 0.4; g = g * 0.6 + cg * 0.4; b = b * 0.6 + cb * 0.4;
      }
    } else if (showClasses) {
      const k = classOf(data[i]);
      if (k >= 0) {
        const [cr, cg, cb] = colors[k];
        r = r * 0.6 + cr * 0.4; g = g * 0.6 + cg * 0.4; b = b * 0.6 + cb * 0.4;
      }
    }
    image.data[p] = r; image.data[p + 1] = g; image.data[p + 2] = b; image.data[p + 3] = 255;
  }
  context.putImageData(image, 0, 0);
  if ($("show-region").checked) {
    const [[z0, z1], [y0, y1], [x0, x1]] = region();
    const inside = { z: [z0, z1], y: [y0, y1], x: [x0, x1] }[section.axis];
    const [[r0, r1], [c0, c1]] = { z: [[y0, y1], [x0, x1]], y: [[z0, z1], [x0, x1]],
      x: [[z0, z1], [y0, y1]] }[section.axis];
    context.strokeStyle = section.index >= inside[0] && section.index < inside[1] ? "#e7a52b" : "#9c2525";
    context.lineWidth = Math.max(1, w / 400);
    context.setLineDash([6, 4]);
    context.strokeRect(c0 / step, r0 / step, (c1 - c0) / step, (r1 - r0) / step);
  }
}

$("section").addEventListener("mousemove", (event) => {
  if (!section) return;
  const canvas = $("section");
  const box = canvas.getBoundingClientRect();
  const col = Math.floor((event.clientX - box.left) * section.w / box.width);
  const row = Math.floor((event.clientY - box.top) * section.h / box.height);
  if (col < 0 || row < 0 || col >= section.w || row >= section.h) return;
  const i = row * section.w + col;
  const a = row * section.step, b = col * section.step;
  const [z, y, x] = { z: [section.index, a, b], y: [a, section.index, b], x: [a, b, section.index] }[section.axis];
  const value = section.data[i];
  const k = info.kind === "scan" ? classOf(value) : -1;
  let text = `x ${x}, y ${y}, z ${z}: grey value ${round(value)}`;
  if (k >= 0) text += ` (${classes[k].name})`;
  if (grains && grains[i]) text += `, grain ${grains[i]}`;
  $("readout").textContent = text;
});

// --- histogram -----------------------------------------------------------------------

function drawHistogram() {
  if (!info) return;
  const canvas = $("histogram");
  const context = canvas.getContext("2d");
  const { edges, counts } = info.histogram;
  const w = canvas.width, h = canvas.height;
  context.clearRect(0, 0, w, h);
  const lo = edges[0], hi = edges[edges.length - 1];
  const x = (value) => ((value - lo) / (hi - lo)) * w;
  classes.forEach((c, k) => {
    context.fillStyle = classColor(k) + (k === active ? "55" : "33");
    const a = Math.max(0, x(c.low)), b = Math.min(w, c.high === null ? w : x(c.high));
    if (b > a) context.fillRect(a, 0, b - a, h);
  });
  const top = Math.log10(Math.max(...counts) + 1);
  context.fillStyle = "#20334a";
  const bar = w / counts.length;
  counts.forEach((count, i) => {
    const height = (Math.log10(count + 1) / top) * (h - 4);
    context.fillRect(i * bar, h - height, Math.max(bar - 0.5, 0.5), height);
  });
  context.strokeStyle = "#e7a52b";
  for (const id of ["window-low", "window-high"]) {
    const position = x(Number($(id).value));
    context.beginPath(); context.moveTo(position, 0); context.lineTo(position, h); context.stroke();
  }
}

function histogramValue(event) {
  const canvas = $("histogram");
  const box = canvas.getBoundingClientRect();
  const { edges } = info.histogram;
  const fraction = (event.clientX - box.left) / box.width;
  return round(edges[0] + fraction * (edges[edges.length - 1] - edges[0]));
}

$("histogram").addEventListener("mousemove", (event) => {
  if (info) $("histogram-readout").textContent = `Grey value ${histogramValue(event)}. `
    + "Click to set the lower bound of the selected class, shift-click its upper bound.";
});

$("histogram").addEventListener("click", (event) => {
  if (!info || !classes.length || info.kind !== "scan") return;
  const value = histogramValue(event);
  if (event.shiftKey) classes[active].high = value; else classes[active].low = value;
  renderClasses(); changed();
});
for (const id of ["window-low", "window-high"]) $(id).addEventListener("change", drawHistogram);

// --- segmentation and analysis -----------------------------------------------------

function voxelSize() {
  const xy = Number($("voxel-xy").value);
  const z = $("voxel-z").value === "" ? xy : Number($("voxel-z").value);
  return xy > 0 && z > 0 ? [xy, xy, z] : null;
}

async function poll(stop) {
  while (!stop.done) {
    await new Promise((resolve) => setTimeout(resolve, 700));
    if (stop.done) break;
    try {
      const p = await (await api(`/api/scan/jobs/${job}/progress`)).json();
      if (p.stage === "analysing" && p.total) {
        $("progress").hidden = false; $("progress").max = p.total; $("progress").value = p.done;
        status(`Analysing grain ${p.done} of ${p.total}...`);
      } else if (p.stage) {
        status(`${p.stage[0].toUpperCase()}${p.stage.slice(1)}... (${Math.round((Date.now() - stop.start) / 1000)} s)`);
      }
    } catch { /* the step itself reports errors */ }
  }
}

$("segment").addEventListener("click", async () => {
  if (busy || !info) return;
  if (info.kind === "scan" && !classes.some((c) => c.role === "particle")) {
    status("Add at least one particle class.", true);
    return;
  }
  const r = region();
  const body = {
    classes: info.kind === "scan" ? classes.map((c) => ({ name: c.name, low: c.low,
      high: c.high === null ? 1e300 : c.high, role: c.role })) : [],
    crop: { z: r[0], y: r[1], x: r[2] },
    voxel_size: voxelSize() || [1, 1, 1],
    smooth_sigma: Number($("smooth").value), min_region: Number($("min-region").value),
    split: $("split").value, h: Number($("h").value),
    min_voxels: Number($("seg-min-voxels").value),
  };
  setBusy(true);
  const stop = { done: false, start: Date.now() };
  poll(stop);
  try {
    const result = await (await api(`/api/scan/jobs/${job}/segment`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    })).json();
    segmented = true;
    const counts = Object.entries(result.counts).filter(([, n]) => n)
      .map(([key, n]) => `${key.replace("_", " ")} ${n}`).join(", ");
    status(`${result.grains} grains in ${result.seconds} s (${counts}). Check them on the preview, `
      + "then analyse.");
  } catch (error) {
    status(`Segmentation failed: ${error.message}`, true);
  }
  stop.done = true;
  setBusy(false);
  loadSection();
});

$("analyse").addEventListener("click", async () => {
  if (busy || !segmented) return;
  const size = voxelSize();
  if (!size) {
    status("Give the voxel size (XY pixel size, and the Z spacing if it differs).", true);
    return;
  }
  const body = {
    voxel_size: size, units: $("units").value, output_units: $("output-units").value,
    axes: $("axes").value, cavities: $("cavities").value,
    convex_hull: $("convex-hull").checked, exclude_border: $("exclude-border").checked,
    min_voxels: Number($("seg-min-voxels").value) || 1,
  };
  setBusy(true);
  outputs = [];
  $("results").replaceChildren();
  const stop = { done: false, start: Date.now() };
  poll(stop);
  try {
    const result = await (await api(`/api/scan/jobs/${job}/analyze`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    })).json();
    showResults(result);
  } catch (error) {
    status(`Analysis failed: ${error.message}`, true);
  }
  stop.done = true;
  $("progress").hidden = true;
  setBusy(false);
});

function cell(text, className = "") {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function showResults(result) {
  const rows = [];
  let analysed = 0, skipped = 0, failed = 0, unit = "";
  for (const grain of result.grains) {
    const tr = document.createElement("tr");
    const values = grain.result ? Object.fromEntries(grain.result.metrics.map((m) => [m.key, m])) : {};
    const number = (key) => values[key] && values[key].value !== null ? Number(values[key].value).toPrecision(4) : "";
    if (values.volume) unit = values.volume.unit;
    const notes = grain.error ? `failed: ${grain.error}` : grain.skipped ? `skipped: ${grain.skipped}`
      : grain.result.warnings.join("; ");
    tr.append(cell(grain.name), cell(grain.class), cell(String(grain.voxels_across), "value"),
      cell(number("volume"), "value"), cell(number("sphericity_wadell"), "value"),
      cell(number("convexity"), "value"),
      cell(notes, grain.error ? "failed" : grain.skipped ? "pending" : notes ? "warning" : ""));
    const link = document.createElement("td");
    if (grain.csv) {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([grain.csv], { type: "text/csv" }));
      a.download = `${grain.name}.csv`;
      a.textContent = "CSV";
      link.append(a);
      outputs.push({ path: `${grain.name}.csv`, text: grain.csv });
      analysed++;
    } else if (grain.error) failed++; else skipped++;
    tr.append(link);
    rows.push(tr);
  }
  if (result.summary_csv) outputs.push({ path: "pyshape_summary.csv", text: result.summary_csv });
  $("results").replaceChildren(...rows);
  $("metadata").textContent = unit ? `Volumes in ${unit}.` : "";
  status(`Finished: ${analysed} grains analysed, ${skipped} skipped, ${failed} failed.`, failed > 0 && !analysed);
}

$("download-all").addEventListener("click", () => {
  if (!outputs.length) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(zip(outputs));
  link.download = "pyshape_scan_results.zip";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
