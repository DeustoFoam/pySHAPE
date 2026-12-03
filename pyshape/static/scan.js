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
let meshes = [];         // STL names of the last analysis, fetched from the server
let sourceLabel = "";    // the loaded scan as the user chose it, for pyshape_settings.txt
let chosenLabel = "";    // the same for the scan chosen but not loaded yet
const SETTINGS_FILE = "pyshape_settings.txt";
let busy = false;
// Writing to a folder needs the File System Access API (Edge, Chrome). The scan folder is
// then opened through it too, so that its pySHAPE subfolder can be the default working folder.
const CAN_WRITE = "showDirectoryPicker" in window;
const WORK_DEFAULT = "pySHAPE";
let scanDir = null;      // handle of the scan folder (null: chosen through a file input)
let workDir = null;      // working folder chosen with "Change…" (null: scanDir/pySHAPE)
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
    $("export-meshes").disabled = !segmented;
  }
  $("download-all").disabled = value || !outputs.length;
}

// --- choosing and uploading --------------------------------------------------------

const natural = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true });

function folderChosen(files, dir = null) {
  chosen = files.filter((file) => /\.tiff?$/i.test(file.name)).sort(natural);
  scanDir = dir;
  $("single").value = "";
  const range = chosen.length
    ? `${chosen.length} TIFF slices, ${chosen[0].name} … ${chosen[chosen.length - 1].name}` : "";
  $("selection").textContent = range ? `${range}.` : "No .tif or .tiff files in that folder.";
  const name = dir ? dir.name : (chosen[0]?.webkitRelativePath || "").split("/")[0];
  chosenLabel = name ? `folder ${name}: ${range}` : range;
  $("folder-name").textContent = name ? `${name} (${chosen.length} TIFF slices)` : "No folder chosen";
  $("load").disabled = !chosen.length;
  showWorkFolder();
}

$("folder").addEventListener("change", () => folderChosen([...$("folder").files]));

// Back to the plain folder input (no default working folder) if the picker cannot be used;
// it replaces the picker's button, so that one "Choose folder" button is shown.
function classicFolderInput(message) {
  $("folder").hidden = false;
  $("choose-folder-row").hidden = true;
  status(`${message} Choose the folder again with Choose folder; the working folder is then `
    + "picked with Change… in step 8.", true);
  console.error("showDirectoryPicker:", message);
}

if (CAN_WRITE) {  // a folder handle instead of a list of files
  $("folder").hidden = true;
  $("choose-folder-row").hidden = false;
  document.querySelector("label[for=folder]").htmlFor = "choose-folder";
  $("choose-folder").addEventListener("click", async () => {
    let dir;
    status("Choose the folder in the dialog. Edge may then ask whether this page may view "
      + "its files: allow it.");
    try {
      dir = await window.showDirectoryPicker({ id: "pyshape-scan", mode: "read" });
    } catch (error) {
      if (error.name === "AbortError") {  // dialog closed, or viewing the files not allowed
        status("No folder was chosen: the dialog was closed, or viewing the files was not "
          + "allowed. Choose the folder again.", true);
      } else {
        classicFolderInput(`The folder picker failed (${error.name}: ${error.message}).`);
      }
      return;
    }
    status(`Listing ${dir.name}...`);
    try {
      const files = [];
      for await (const handle of dir.values()) {
        if (handle.kind === "file" && /\.tiff?$/i.test(handle.name)) files.push(await handle.getFile());
      }
      folderChosen(files, dir);
      status(chosen.length ? `Folder ${dir.name} chosen; load the scan.`
        : `No .tif or .tiff files in ${dir.name}.`, !chosen.length);
    } catch (error) {
      classicFolderInput(`Could not read ${dir.name} (${error.name}: ${error.message}).`);
    }
  });
}

$("single").addEventListener("change", () => {
  chosen = [...$("single").files];
  scanDir = null;
  $("folder-name").textContent = "No folder chosen";
  $("folder").value = "";
  $("selection").textContent = chosen.length ? `${chosen[0].name}.` : "";
  chosenLabel = chosen.length ? `file ${chosen[0].name}` : "";
  $("load").disabled = !chosen.length;
  showWorkFolder();
});

// --- working folder ------------------------------------------------------------------

function showWorkFolder() {
  $("work-step").hidden = !CAN_WRITE;
  const keep = $("keep-stl").checked;
  if (!CAN_WRITE) {
    $("work-hint").textContent = "This browser cannot write to a folder (Edge and Chrome can): "
      + `download the results as a zip${keep ? ", STL files included" : ""}.`;
    return;
  }
  const save = $("save-folder").checked;
  $("work-folder").textContent = workDir ? workDir.name
    : scanDir ? `${scanDir.name}/${WORK_DEFAULT}` : "none: choose one";
  $("work-folder").classList.toggle("missing", save && !workDir && !scanDir);
  $("work-hint").textContent = !save
    ? `Results stay on this page; download them as a zip${keep ? " (STL files included)" : ""}.`
    : "The chosen CSV files, pyshape_settings.txt" + (keep ? " and the STL files (in the voxel-size units)" : "")
      + " are written there after the analysis; files of the same name are replaced."
      + (workDir || scanDir ? "" : " The scan was not chosen as a folder, so choose the working folder.");
}

$("choose-work").addEventListener("click", async () => {
  try {
    workDir = await window.showDirectoryPicker({ id: "pyshape-work", mode: "readwrite",
      ...(scanDir ? { startIn: scanDir } : {}) });
    $("save-folder").checked = true;
  } catch { /* cancelled */ }
  showWorkFolder();
});
for (const id of ["keep-stl", "save-folder", "csv-output"]) $(id).addEventListener("change", showWorkFolder);
showWorkFolder();

// The working folder, with permission to write (asked here, on the click on Analyse).
async function writableWorkFolder() {
  const base = workDir || scanDir;
  if (!base) throw new Error("choose the working folder, or clear “Save the results in a working folder”");
  if (await base.requestPermission({ mode: "readwrite" }) !== "granted") {
    throw new Error(`no permission to write in ${base.name}`);
  }
  return workDir || base.getDirectoryHandle(WORK_DEFAULT, { create: true });
}

async function writeFile(dir, name, data) {
  const writable = await (await dir.getFileHandle(name, { create: true })).createWritable();
  await writable.write(data);
  await writable.close();
}

async function fetchMesh(name) {
  return new Uint8Array(await (await api(`/api/scan/jobs/${job}/stl/${name}`)).arrayBuffer());
}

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
  info = null; segmented = false; grains = null; outputs = []; meshes = [];
  sourceLabel = chosenLabel;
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
    const range = document.createElement("div");
    range.className = "range";
    const from = document.createElement("span"); from.textContent = "from";
    const to = document.createElement("span"); to.textContent = "to";
    range.append(from, low, to, high);
    row.append(pick, swatch, name, role, remove, range);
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
    const response = await fetch(`/api/scan/jobs/${job}/section?${query}`);
    if (response.status === 202) {  // the reduced copy for Y and X sections is being read
      const detail = (await response.json()).detail;
      if (token === sectionToken) {
        $("readout").textContent = `${detail} The section appears when it is ready.`;
        setTimeout(() => { if (token === sectionToken) loadSection(); }, 1000);
      }
      return;
    }
    if (!response.ok) throw new Error((await response.json()).detail || response.statusText);
    const data = new Float32Array(await response.arrayBuffer());
    let labels = null;
    if (segmented) {
      const labelled = await api(`/api/scan/jobs/${job}/labels-section?${query}`);
      labels = new Uint32Array(await labelled.arrayBuffer());
    }
    if (token !== sectionToken) return;  // a newer request is on its way
    section = { axis, index: Number(response.headers.get("X-Index")), data,
      w: Number(response.headers.get("X-Width")), h: Number(response.headers.get("X-Height")),
      step: Number(response.headers.get("X-Step")) };
    grains = labels;
    draw();
  } catch (error) {
    status(`Could not read the section: ${error.message}`, true);
  }
}

// Display size of the preview: true to scale (voxel size), fitting the width and 75 % of
// the window height.
function fitSection() {
  const canvas = $("section");
  if (!section) return;
  const [dx, dy, dz] = voxelSize() || [1, 1, 1];
  const [across, down] = { z: [dx, dy], y: [dx, dz], x: [dy, dz] }[section.axis];
  const width = section.w * across, height = section.h * down;  // physical size
  const parent = getComputedStyle(canvas.parentElement);
  const available = canvas.parentElement.clientWidth - parseFloat(parent.paddingLeft)
    - parseFloat(parent.paddingRight);
  const scale = Math.min(available / width, (0.75 * window.innerHeight) / height);
  canvas.style.width = `${Math.floor(width * scale)}px`;
  canvas.style.height = `${Math.floor(height * scale)}px`;
}
window.addEventListener("resize", fitSection);
for (const id of ["voxel-xy", "voxel-z"]) $(id).addEventListener("input", fitSection);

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
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  fitSection();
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
  // The area being dragged, or the last sampled area of this section.
  const shown = drag ? dragRect() : sample && sample.axis === section.axis && sample.index === section.index
    ? sample.rect : null;
  if (shown) {
    const [c0, r0, c1, r1] = shown;
    context.setLineDash([]);
    context.lineWidth = Math.max(1, w / 500);
    context.strokeStyle = "#35d0ff";
    context.strokeRect(c0, r0, c1 - c0 + 1, r1 - r0 + 1);
  }
}

// --- picking grey values on the preview ------------------------------------------------

let sample = null;  // { min, max, n, rect: [c0, r0, c1, r1], axis, index } (preview pixels)
let drag = null;    // { start: [col, row], end: [col, row] } while the button is down

function pixelAt(event) {
  const box = $("section").getBoundingClientRect();
  const col = Math.floor((event.clientX - box.left) * section.w / box.width);
  const row = Math.floor((event.clientY - box.top) * section.h / box.height);
  return [Math.max(0, Math.min(section.w - 1, col)), Math.max(0, Math.min(section.h - 1, row))];
}

function dragRect() {
  const [a, b] = drag.start, [c, d] = drag.end;
  if (Math.abs(c - a) < 2 && Math.abs(d - b) < 2) {  // a click: a square around the point
    const half = Math.floor(Math.max(1, Number($("pick-size").value) || 7) / 2);
    return [Math.max(0, a - half), Math.max(0, b - half),
      Math.min(section.w - 1, a + half), Math.min(section.h - 1, b + half)];
  }
  return [Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d)];
}

function sampleArea([c0, r0, c1, r1]) {
  let min = Infinity, max = -Infinity, sum = 0, squares = 0, n = 0;
  for (let row = r0; row <= r1; row++) {
    for (let col = c0; col <= c1; col++) {
      const value = section.data[row * section.w + col];
      if (value < min) min = value;
      if (value > max) max = value;
      sum += value; squares += value * value; n++;
    }
  }
  const mean = sum / n;
  return { min, max, mean, std: Math.sqrt(Math.max(0, squares / n - mean * mean)), n };
}

// The range an area gives to a class: min … max, or average ± 2 standard deviations.
function sampleRange(s) {
  return $("pick").value === "meanstd" ? [s.mean - 2 * s.std, s.mean + 2 * s.std] : [s.min, s.max];
}

$("section").addEventListener("mousedown", (event) => {
  if (!section || event.button !== 0) return;
  event.preventDefault();
  const at = pixelAt(event);
  drag = { start: at, end: at };
  draw();
});

window.addEventListener("mouseup", (event) => {
  if (!drag) return;
  const rect = dragRect();
  drag = null;
  sample = { ...sampleArea(rect), rect, axis: section.axis, index: section.index };
  const voxels = sample.n * section.step * section.step;
  let text = `Area of ${sample.n} preview pixels (${voxels} voxels of this section): grey values `
    + `${round(sample.min)} … ${round(sample.max)}, average ${round(sample.mean)}, `
    + `standard deviation ${round(sample.std)}.`;
  if ($("pick").value !== "off" && info.kind === "scan") {
    if (!classes.length) {
      classes.push({ name: "particle", low: 0, high: null, role: "particle" });
      active = 0;
    }
    const c = classes[active];
    const [low, high] = sampleRange(sample);
    if (event.shiftKey) {  // widen the class to include the area
      c.low = round(Math.min(c.low, low));
      c.high = c.high === null ? null : round(Math.max(c.high, high));
      text += ` "${c.name}" widened to ${c.low} … ${c.high === null ? "max" : c.high}.`;
    } else {
      c.low = round(low);
      c.high = round(high);
      text += ` "${c.name}" set to ${c.low} … ${c.high}.`;
    }
    renderClasses(); changed();
  } else {
    draw(); drawHistogram();
  }
  status(text);
});

$("section").addEventListener("mousemove", (event) => {
  if (!section) return;
  if (drag) {
    drag.end = pixelAt(event);
    draw();
  }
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
// Grey-value axis below, logarithmic counts. Class edges and the display-range lines are
// handles that can be dragged; a click elsewhere moves the nearest edge of the selected class.

const PLOT = { left: 10, right: 10, top: 18, bottom: 30 };
const GRAB = 6;          // pixels within which a handle is grabbed
let histDrag = null;     // the handle being dragged

function histGeometry() {
  const canvas = $("histogram");
  const ratio = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
    canvas.width = Math.round(w * ratio); canvas.height = Math.round(h * ratio);
  }
  const { edges, integer } = info.histogram;
  // Whole grey values (8- and 16-bit scans): bin k holds edges[k] … edges[k+1] − 1, and each
  // value is drawn over its own unit width centred on it, so a bin of one value sits on its tick.
  const half = integer ? 0.5 : 0;
  const lo = edges[0] - half, hi = edges[edges.length - 1] - half;
  const x0 = PLOT.left, x1 = w - PLOT.right, y0 = PLOT.top, y1 = h - PLOT.bottom;
  return { canvas, ratio, w, h, lo, hi, x0, x1, y0, y1, half,
    toX: (value) => x0 + ((value - lo) / (hi - lo)) * (x1 - x0),
    toValue: (px) => lo + ((px - x0) / (x1 - x0)) * (hi - lo) };
}

// Grey values set on the histogram: whole numbers for an integer scan.
const snap = (value) => (info.histogram.integer ? Math.round(value) : round(value));

function niceTicks(lo, hi, count = 7, minStep = 0) {
  const raw = (hi - lo) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = Math.max(minStep, [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw));
  const ticks = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) ticks.push(t);
  return ticks;
}

// Every draggable line: class edges (selected class first, so it wins ties) and the
// two display-range lines.
function histHandles() {
  const handles = [];
  const order = classes.map((_, k) => k).sort((a, b) => (b === active) - (a === active));
  for (const k of order) {
    handles.push({ kind: "low", k, value: classes[k].low });
    if (classes[k].high !== null) handles.push({ kind: "high", k, value: classes[k].high });
  }
  handles.push({ kind: "window-low", value: Number($("window-low").value) });
  handles.push({ kind: "window-high", value: Number($("window-high").value) });
  return handles;
}

function handleAt(px, g) {
  let best = null, distance = GRAB;
  for (const handle of histHandles()) {
    const d = Math.abs(Math.max(g.x0, Math.min(g.x1, g.toX(handle.value))) - px);
    if (d < distance || (d === distance && best === null)) { best = handle; distance = d; }
  }
  return best;
}

function drawHistogram() {
  if (!info) return;
  const g = histGeometry();
  const context = g.canvas.getContext("2d");
  context.setTransform(g.ratio, 0, 0, g.ratio, 0, 0);
  context.clearRect(0, 0, g.w, g.h);
  const { counts } = info.histogram;
  const clampX = (px) => Math.max(g.x0, Math.min(g.x1, px));
  // class ranges
  classes.forEach((c, k) => {
    const a = clampX(g.toX(c.low)), b = clampX(c.high === null ? g.x1 : g.toX(c.high));
    context.fillStyle = classColor(k) + (k === active ? "40" : "26");
    if (b > a) context.fillRect(a, g.y0, b - a, g.y1 - g.y0);
  });
  // counts (log scale): separate bars when they are wide, else one outline (no seams)
  const top = Math.log10(Math.max(...counts) + 1);
  const bar = (g.x1 - g.x0) / counts.length;
  const heightOf = (count) => (Math.log10(count + 1) / top) * (g.y1 - g.y0);
  context.fillStyle = "#3a4a5c";
  if (bar >= 4) {
    counts.forEach((count, i) => {
      const height = heightOf(count);
      context.fillRect(g.x0 + i * bar, g.y1 - height, bar - 1, height);
    });
  } else {
    context.beginPath();
    context.moveTo(g.x0, g.y1);
    counts.forEach((count, i) => {
      const y = g.y1 - heightOf(count);
      context.lineTo(g.x0 + i * bar, y);
      context.lineTo(g.x0 + (i + 1) * bar, y);
    });
    context.lineTo(g.x1, g.y1);
    context.closePath();
    context.fill();
  }
  // last area picked on the image (its grey values, at least 2 px wide)
  if (sample) {
    const [low, high] = sampleRange(sample);
    const a = clampX(g.toX(low - g.half)), b = clampX(g.toX(high + g.half));
    context.fillStyle = "#35d0ff40";
    if (b > a || (a > g.x0 && a < g.x1)) context.fillRect(a, g.y0, Math.max(b - a, 2), g.y1 - g.y0);
  }
  // display range: dashed amber lines
  context.setLineDash([4, 3]);
  context.strokeStyle = "#d48a00";
  context.lineWidth = 1.5;
  for (const id of ["window-low", "window-high"]) {
    const px = g.toX(Number($(id).value));
    if (px < g.x0 || px > g.x1) continue;
    context.beginPath(); context.moveTo(px, g.y0); context.lineTo(px, g.y1); context.stroke();
  }
  context.setLineDash([]);
  // class edges, with a grip and the class name
  context.font = "11px system-ui, sans-serif";
  classes.forEach((c, k) => {
    const color = classColor(k);
    context.strokeStyle = color;
    context.fillStyle = color;
    context.lineWidth = k === active ? 3 : 1.5;
    for (const value of c.high === null ? [c.low] : [c.low, c.high]) {
      const raw = g.toX(value);
      const px = Math.max(g.x0, Math.min(g.x1, raw));
      const outside = raw !== px;  // beyond the plotted range: pinned at its border
      context.setLineDash(outside ? [3, 3] : []);
      context.beginPath(); context.moveTo(px, g.y0); context.lineTo(px, g.y1); context.stroke();
      context.setLineDash([]);
      context.beginPath();
      if (outside) {  // an arrow pointing out of the plot
        const dir = raw > px ? 1 : -1;
        context.moveTo(px - 6 * dir, g.y0 - 11); context.lineTo(px - 6 * dir, g.y0 - 1);
        context.lineTo(px + 2 * dir, g.y0 - 6);
      } else {
        context.moveTo(px - 5, g.y0 - 7); context.lineTo(px + 5, g.y0 - 7); context.lineTo(px, g.y0);
      }
      context.closePath(); context.fill();
    }
    const start = clampX(g.toX(c.low));
    context.fillText(c.name, Math.min(start + 4, g.x1 - context.measureText(c.name).width), g.y0 + 12);
  });
  // grey-value axis
  context.strokeStyle = "#52514e"; context.fillStyle = "#52514e"; context.lineWidth = 1;
  context.beginPath(); context.moveTo(g.x0, g.y1 + 0.5); context.lineTo(g.x1, g.y1 + 0.5); context.stroke();
  context.textAlign = "center";
  const count = Math.max(3, Math.min(9, Math.floor((g.x1 - g.x0) / 80)));
  for (const tick of niceTicks(g.lo, g.hi, count, info.histogram.integer ? 1 : 0)) {
    const px = g.toX(tick);
    context.beginPath(); context.moveTo(px, g.y1); context.lineTo(px, g.y1 + 4); context.stroke();
    const label = String(round(tick));
    const half = context.measureText(label).width / 2;  // kept inside the canvas
    context.fillText(label, Math.max(half, Math.min(g.w - half, px)), g.y1 + 15);
  }
  context.textAlign = "right";
  context.fillText("grey value", g.x1, g.h - 2);
  context.textAlign = "left";
  context.fillText("count (log)", g.x0, 11);
}

function histogramPixel(event) {
  return event.clientX - $("histogram").getBoundingClientRect().left;
}

function moveHandle(handle, value) {
  value = snap(value);
  if (handle.kind === "window-low" || handle.kind === "window-high") {
    $(handle.kind).value = value;
  } else {
    const c = classes[handle.k];
    if (handle.kind === "low") c.low = c.high === null ? value : Math.min(value, c.high);
    else c.high = Math.max(value, c.low);
  }
  changed();
}

$("histogram").addEventListener("mousedown", (event) => {
  if (!info || event.button !== 0) return;
  event.preventDefault();
  const g = histGeometry();
  const px = histogramPixel(event);
  const handle = handleAt(px, g);
  const value = snap(g.toValue(px));
  if (handle) {
    histDrag = handle;
    if (handle.k !== undefined && handle.k !== active) { active = handle.k; renderClasses(); }
    return;
  }
  if (!classes.length || info.kind !== "scan") return;
  // A click away from the lines moves the nearest edge of the selected class (shift: its upper edge).
  const c = classes[active];
  const upper = event.shiftKey || (c.high !== null && Math.abs(value - c.high) < Math.abs(value - c.low));
  moveHandle({ kind: upper ? "high" : "low", k: active }, value);
  if (upper && c.high === null) c.high = Math.max(value, c.low);
  renderClasses();
});

window.addEventListener("mousemove", (event) => {
  if (!info) return;
  const g = histGeometry();
  const px = histogramPixel(event);
  if (histDrag) {
    moveHandle(histDrag, g.toValue(Math.max(g.x0, Math.min(g.x1, px))));
    return;
  }
  if (event.target !== $("histogram")) return;
  const handle = handleAt(px, g);
  $("histogram").style.cursor = handle ? "ew-resize" : "crosshair";
  const value = g.toValue(px);
  const { edges, counts, integer } = info.histogram;
  const bin = Math.floor(((value - g.lo) / (g.hi - g.lo)) * counts.length);
  const inside = bin >= 0 && bin < counts.length;
  const count = inside ? counts[bin] : 0;
  const values = !inside || !integer ? `Grey value ${snap(value)}`
    : edges[bin + 1] - edges[bin] === 1 ? `Grey value ${edges[bin]}`
    : `Grey values ${edges[bin]} … ${edges[bin + 1] - 1}`;
  const what = !handle ? "" : handle.kind.startsWith("window") ? " — display-range line (drag to move)"
    : ` — ${handle.kind === "low" ? "lower" : "upper"} edge of "${classes[handle.k].name}" (drag to move)`;
  $("histogram-readout").textContent = `${values}: ${count} voxels in the sample${what}.`;
});

window.addEventListener("mouseup", () => {
  if (!histDrag) return;
  histDrag = null;
  renderClasses();
  drawHistogram();
});

window.addEventListener("resize", drawHistogram);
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
      if ((p.stage === "analysing" || p.stage === "meshing") && p.total) {
        $("progress").hidden = false; $("progress").max = p.total; $("progress").value = p.done;
        status(`${p.stage === "meshing" ? "Meshing" : "Analysing"} grain ${p.done} of ${p.total}...`);
      } else if (p.stage && p.total > 1) {  // a segmentation in blocks
        $("progress").hidden = false; $("progress").max = p.total; $("progress").value = p.done;
        const seconds = (Date.now() - stop.start) / 1000;
        const left = p.stage === "segmenting" && p.done
          ? `, about ${Math.ceil(seconds / p.done * (p.total - p.done) / 60)} min left` : "";
        status(`${p.stage[0].toUpperCase()}${p.stage.slice(1)}: block ${Math.min(p.done + 1, p.total)} `
          + `of ${p.total} (${Math.round(seconds)} s${left})...${p.detail ? ` Plan: ${p.detail}.` : ""}`);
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
    memory_gb: Number($("memory").value) > 0 ? Number($("memory").value) : null,
    workers: Number($("workers").value) >= 1 ? Math.round(Number($("workers").value)) : 1,
  };
  setBusy(true);
  $("stop-segment").hidden = false; $("stop-segment").disabled = false;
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
    // The server keeps no labels after a failed or stopped segmentation.
    segmented = false;
    grains = null;
    status(`Segmentation failed: ${error.message}`, true);
  }
  $("stop-segment").hidden = true;
  $("progress").hidden = true;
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
  let folder = null;
  if (CAN_WRITE && $("save-folder").checked) {
    try {
      folder = await writableWorkFolder();  // first, while the click still allows a prompt
    } catch (error) {
      status(`Cannot save the results: ${error.message}.`, true);
      return;
    }
  }
  const body = {
    voxel_size: size, units: $("units").value, output_units: $("output-units").value,
    axes: $("axes").value, cavities: $("cavities").value,
    convex_hull: $("convex-hull").checked, classification: $("classification").value,
    meshing: $("meshing").value, smoothing: Math.max(0, Math.round(Number($("mesh-smoothing").value) || 0)),
    exclude_border: $("exclude-border").checked, min_voxels: Number($("seg-min-voxels").value) || 1, stl: $("keep-stl").checked,
    source: sourceLabel,
  };
  setBusy(true);
  outputs = []; meshes = [];
  $("results").replaceChildren();
  const stop = { done: false, start: Date.now() };
  poll(stop);
  try {
    const result = await (await api(`/api/scan/jobs/${job}/analyze`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    })).json();
    stop.done = true;
    const finished = showResults(result);
    if (folder) await saveTo(folder, finished);
  } catch (error) {
    status(`Analysis failed: ${error.message}`, true);
  }
  stop.done = true;
  $("progress").hidden = true;
  setBusy(false);
});

async function saveTo(folder, finished, texts = outputs, names = meshes) {
  const total = texts.length + names.length;
  const bar = $("progress");
  bar.hidden = false; bar.max = total; bar.value = 0;
  const where = workDir ? folder.name : `${scanDir.name}/${folder.name}`;
  try {
    for (const { path, text } of texts) {
      await writeFile(folder, path, text);
      bar.value += 1;
    }
    for (const name of names) {
      status(`Saving to ${where}: ${bar.value + 1} of ${total} files...`);
      await writeFile(folder, name, await fetchMesh(name));
      bar.value += 1;
    }
    status(`${finished} ${total} files saved in ${where}.`);
  } catch (error) {
    status(`${finished} Saving in ${where} failed after ${bar.value} of ${total} files: `
      + `${error.message}`, true);
  }
}

// Form classes of the grains on the chart: those of the analysis shown.
let classificationUsed = "angelidakis";
// Histograms and Zingg diagram of the grains (charts.js), in the colours of their classes;
// cleared whenever the table is.
const charts = resultCharts({
  noun: "grains", one: "grain",
  color: (name, i) => {
    const k = classes.findIndex((c) => c.name === name);
    return k >= 0 ? classColor(k) : COLORS[i % COLORS.length];
  },
  order: (names) => {
    const rank = (name) => {
      const k = classes.findIndex((c) => c.name === name);
      return k < 0 ? Infinity : k;
    };
    return names.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
  },
  classification: () => classificationUsed,
});
new MutationObserver(() => { if (!$("results").rows.length) charts.update([]); })
  .observe($("results"), { childList: true });

function chartGrains(result) {
  const first = result.grains.find((grain) => grain.result);
  if (first) classificationUsed = first.result.form_classification || "angelidakis";
  return result.grains.filter((grain) => grain.result).map((grain) => ({
    name: grain.name, group: grain.class,
    metrics: [...grain.result.metrics, { key: "voxels_across", value: grain.voxels_across,
      label: "Voxels across (equivalent diameter in voxels)", unit: "", group: "Grain" }],
  }));
}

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
      if ($("csv-output").value !== "summary") outputs.push({ path: `${grain.name}.csv`, text: grain.csv });
      analysed++;
    } else if (grain.error) failed++; else skipped++;
    if (grain.stl) {
      const a = document.createElement("a");
      a.href = `/api/scan/jobs/${job}/stl/${grain.stl}`;
      a.download = grain.stl;
      a.textContent = "STL";
      link.append(" ", a);
      meshes.push(grain.stl);
    }
    tr.append(link);
    rows.push(tr);
  }
  if (result.summary_csv && $("csv-output").value !== "particles") {
    outputs.push({ path: "pyshape_summary.csv", text: result.summary_csv });
  }
  if (result.settings_text) outputs.push({ path: SETTINGS_FILE, text: result.settings_text });
  $("results").replaceChildren(...rows);
  charts.update(chartGrains(result));
  $("metadata").textContent = unit ? `Volumes in ${unit}.` : "";
  const finished = `Finished: ${analysed} grains analysed, ${skipped} skipped, ${failed} failed.`;
  status(finished, failed > 0 && !analysed);
  return finished;
}

// The texts and the STL files (fetched from the server) as one zip download.
async function downloadZip(texts, names, filename) {
  const entries = [...texts];
  for (const [i, name] of names.entries()) {
    status(`Collecting the STL files: ${i + 1} of ${names.length}...`);
    entries.push({ path: name, data: await fetchMesh(name) });
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(zip(entries));
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  return entries.length;
}

$("download-all").addEventListener("click", async () => {
  if (!outputs.length || busy) return;
  setBusy(true);
  try {
    const n = await downloadZip(outputs, meshes, "pyshape_scan_results.zip");
    status(`Zip of ${n} files ready.`);
  } catch (error) {
    status(`Could not collect the STL files: ${error.message}`, true);
  }
  setBusy(false);
});

// Meshes of the segmented grains, before (or without) the analysis.
$("export-meshes").addEventListener("click", async () => {
  if (busy || !segmented) return;
  const size = voxelSize();
  if (!size) {
    status("Give the voxel size (XY pixel size, and the Z spacing if it differs): it is the "
      + "unit of the STL files.", true);
    return;
  }
  let folder = null;
  if (CAN_WRITE && $("save-folder").checked) {
    try {
      folder = await writableWorkFolder();  // first, while the click still allows a prompt
    } catch (error) {
      status(`Cannot save the meshes: ${error.message}.`, true);
      return;
    }
  }
  const body = { voxel_size: size, units: $("units").value, source: sourceLabel,
    min_voxels: Number($("seg-min-voxels").value) || 1, exclude_border: $("exclude-border").checked,
    meshing: $("meshing").value };
  setBusy(true);
  meshes = [];  // the server replaces the meshes of an earlier analysis
  for (const a of document.querySelectorAll("#results a[download$='.stl']")) a.remove();
  const stop = { done: false, start: Date.now() };
  poll(stop);
  try {
    const result = await (await api(`/api/scan/jobs/${job}/meshes`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    })).json();
    stop.done = true;
    const names = result.grains.filter((g) => g.stl).map((g) => g.stl);
    const skipped = result.grains.filter((g) => g.skipped).length;
    const failed = result.grains.filter((g) => g.error).length;
    const made = `${names.length} grain meshes made in ${result.seconds} s`
      + (skipped ? `, ${skipped} left out (border or size, as in steps 5 and 6)` : "")
      + (failed ? `, ${failed} failed` : "") + ".";
    const settings = [{ path: SETTINGS_FILE, text: result.settings_text }];
    if (!names.length) status(made, true);
    else if (folder) await saveTo(folder, made, settings, names);
    else status(`${made} Zip of ${await downloadZip(settings, names, "pyshape_scan_meshes.zip")} files ready.`);
  } catch (error) {
    status(`Export failed: ${error.message}`, true);
  }
  stop.done = true;
  $("progress").hidden = true;
  setBusy(false);
});

// Stops a long segmentation after the block in progress.
$("stop-segment").addEventListener("click", async () => {
  $("stop-segment").disabled = true;
  status("Stopping after the current block...");
  try { await api(`/api/scan/jobs/${job}/stop`, { method: "POST" }); } catch { /* finished */ }
});
