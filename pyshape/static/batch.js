"use strict";

const $ = (id) => document.getElementById(id);
const AXES_NAMES = {
  pca: "PCA", min_volume: "minimum-volume box", min_surface_area: "minimum-surface-area box",
  min_sum_edges: "minimum-edge-sum box", aabb: "axis-aligned box",
  inertia_ellipsoid: "inertia-equivalent ellipsoid", fitted_ellipsoid: "fitted ellipsoid",
  geometric_ellipsoid: "geometric ellipsoid fit",
};
const MAX_BYTES = 32 * 1024 * 1024;
// Same list as pyshape.web.WEB_EXTENSIONS (checked by the tests).
const EXTENSIONS = [".stl", ".obj", ".ply", ".off", ".glb", ".3mf", ".dae", ".msh", ".inp", ".mesh",
  ".xyz", ".pts"];
const MESH_FILE = new RegExp(`(${EXTENSIONS.map((e) => e.replace(".", "\\.")).join("|")})$`, "i");
let chosen = [];      // { file, path } with path relative to the chosen folder
let outputs = [];     // { path, text } CSVs ready to download
let summaryRows = []; // analysis results, in table order, for the summary CSV
let busy = false;
let stopRequested = false;
let classificationUsed = "angelidakis";  // form classes of the last run
let smoothingUsed = 0;  // Taubin passes of the last run
// Taubin passes from the "mesh-smoothing" field: an integer from 0 to 1000.
const smoothingPasses = () => Math.min(1000, Math.max(0, Math.round(Number($("mesh-smoothing").value) || 0)));
// Target faces from the "mesh-decimate" field: 0 (off) or an integer of at least 4.
const decimateFaces = () => {
  const value = Math.round(Number($("mesh-decimate").value) || 0);
  return value <= 0 ? 0 : Math.max(4, value);
};
let decimateUsed = 0;  // target faces of the last run (0: no reduction)
// Same as pyshape.form.FORM_CLASSIFICATIONS (checked by the tests), for the settings file.
const FORM_CLASSIFICATIONS = {
  angelidakis: "Angelidakis et al. (2022): flatness and elongation (Eq. 5) above 0.2",
  zingg: "Zingg (1935): S/I and I/L below 2/3",
};
// Histograms and Zingg diagram of the results (charts.js), next to the table.
const charts = resultCharts({ noun: "particles", one: "particle",
  classification: () => classificationUsed });

function status(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}

function syncOutputUnits() {
  $("output-units").disabled = $("units").value === "as-is";
}

function setBusy(value) {
  busy = value;
  for (const id of ["run", "folder", "files", "recursive", "units", "output-units", "axes", "cavities", "convex-hull", "classification", "mesh-smoothing", "mesh-decimate", "workers", "suffix", "csv-output"]) {
    $(id).disabled = value;
  }
  if (!value) {
    syncOutputUnits();
    $("run").disabled = !meshFiles().length;
  }
  $("stop").hidden = !value;
  $("download-all").disabled = value || !outputs.length;
}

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

function csvPath(path, taken) {
  const suffix = $("suffix").value.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_");
  const stem = path.replace(MESH_FILE, "") + suffix;
  let candidate = `${stem}.csv`;
  for (let n = 1; taken.has(candidate.toLowerCase()); n++) candidate = `${stem}_${n}.csv`;
  taken.add(candidate.toLowerCase());
  return candidate;
}

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function showSelection() {
  const files = meshFiles();
  const skipped = chosen.length - files.length;
  $("files-table").replaceChildren(...files.map(({ path }, i) => {
    const row = document.createElement("tr");
    row.append(cell(String(i + 1)), cell(path), cell("waiting", "pending"), cell(""));
    return row;
  }));
  $("selection").textContent = chosen.length
    ? `${files.length} mesh file${files.length === 1 ? "" : "s"} to analyse`
      + (skipped ? `; ${skipped} other file${skipped === 1 ? "" : "s"} ignored`
        + ($("recursive").checked ? "" : " (subfolders are off)") : "") + "."
    : "No files chosen. Each file may be up to 32 MiB.";
  $("run").disabled = busy || !files.length;
  charts.update([]);
  status(files.length ? "Ready. Press Analyse all particles." : "Choose a folder or files to begin.");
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
$("stop").addEventListener("click", () => {
  stopRequested = true;
  status("Stopping after the current file...");
});

async function analyse(file, parallel = false) {
  const data = new FormData();
  data.append("file", file);
  data.append("units", $("units").value);
  data.append("axes", $("axes").value);
  data.append("cavities", $("cavities").value);
  data.append("convex_hull", String($("convex-hull").checked));
  data.append("classification", classificationUsed);
  data.append("smoothing", String(smoothingUsed));
  data.append("decimate", String(decimateUsed));
  data.append("output_units", $("output-units").value);
  data.append("include_csv", "true");
  if (parallel) data.append("parallel", "true");
  const response = await fetch("/api/analyze", { method: "POST", body: data });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
  }
  return body;
}

function downloadLink(text, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  link.download = name.split("/").pop();
  link.textContent = name;
  return link;
}

$("batch-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  const files = meshFiles();
  if (!files.length) return;
  showSelection();
  for (const link of document.querySelectorAll("#files-table a")) URL.revokeObjectURL(link.href);
  outputs = [];
  summaryRows = [];
  stopRequested = false;
  classificationUsed = $("classification").value;
  smoothingUsed = smoothingPasses();
  decimateUsed = decimateFaces();
  setBusy(true);
  $("progress").hidden = false;
  $("progress").max = files.length;
  $("progress").value = 0;
  $("metadata").textContent = "";
  const taken = new Set();
  let failed = 0;
  const rows = $("files-table").rows;
  const workers = Math.max(1, Math.round(Number($("workers").value)) || 1);
  let next = 0, finished = 0;
  const succeeded = [];  // results by file index, so the summary keeps the order of the files
  async function worker() {
    while (!stopRequested && next < files.length) {
      const i = next++;
      const { file, path } = files[i];
      const [, , state, link] = rows[i].cells;
      state.textContent = "calculating...";
      rows[i].scrollIntoView({ block: "nearest" });
      status(`Analysing ${finished + 1} of ${files.length}: ${path}`);
      try {
        if (file.size > MAX_BYTES) throw new Error("The file exceeds the 32 MiB limit.");
        const result = await analyse(file, workers > 1);
        const name = csvPath(path, taken);
        succeeded[i] = { path, result, name };
        const unavailable = result.metrics.filter((metric) => metric.error).length;
        state.textContent = (unavailable ? `done (${unavailable} parameters unavailable)` : "done")
          + result.warnings.map((text) => `. Warning: ${text}`).join("");
        state.className = result.warnings.length ? "warning" : "ok";
        link.replaceChildren(downloadLink(result.csv, name));
        if (!$("metadata").textContent) {
          $("metadata").textContent = `Input: ${result.input_units} | Output: ${result.output_units}`
            + ` | Axes: ${(AXES_NAMES[result.axes_method] || result.axes_method)}${result.convex_hull ? " | Convex hull analysed" : ""}`
            + `${result.smoothing ? ` | Taubin smoothing: ${result.smoothing} passes` : ""}`
            + `${decimateUsed ? ` | Meshes reduced to ${decimateUsed} faces` : ""}`
            + ` | Form classes: ${(FORM_CLASSIFICATIONS[result.form_classification] || "").split(":")[0] || result.form_classification}.`;
        }
      } catch (error) {
        failed++;
        state.textContent = `failed: ${error.message}`;
        state.className = "failed";
      }
      finished++;
      $("progress").value = finished;
    }
  }
  await Promise.all(Array.from({ length: Math.min(workers, files.length) }, worker));
  for (const item of succeeded) {
    if (!item) continue;
    if ($("csv-output").value !== "summary") outputs.push({ path: item.name, text: item.result.csv });
    summaryRows.push({ path: item.path, result: item.result });
  }
  charts.update(summaryRows.map(({ path, result }) => ({ name: path, group: "", metrics: result.metrics })));
  if ($("csv-output").value !== "particles" && summaryRows.length) {
    outputs.push({ path: "pyshape_summary.csv", text: summaryCsv(summaryRows) });
  }
  if (summaryRows.length) outputs.push({ path: "pyshape_settings.txt", text: settingsText(summaryRows, failed) });
  const done = finished;
  const ok = done - failed;
  const stopped = done < files.length ? ` Stopped after ${done} of ${files.length} files.` : "";
  status(`Finished: ${ok} analysed, ${failed} failed.${stopped}`
    + (ok ? " Download the zip, or single CSVs from the table." : ""), failed > 0 && !ok);
  setBusy(false);
});

// How the results were computed, as pyshape_settings.txt of pyshape-batch.
function settingsText(rows, failed) {
  const first = rows[0].result;
  const version = (first.csv.match(/^pyshape_version,([^,\r\n]*)/m) || [, "?"])[1];
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  const stamp = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T`
    + `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  const choice = $("csv-output").value;
  const yes = (value) => value ? "yes" : "no";
  return [`pySHAPE ${version}, batch analysis (browser), ${stamp}`, "",
    "Files",
    `  files at the same time: ${$("workers").value}`,
    `  files: ${rows.length + failed}`, `  analysed: ${rows.length}`, `  failed: ${failed}`,
    `  one CSV per particle: ${yes(choice !== "summary")}`, `  summary: ${yes(choice !== "particles")}`, "",
    "Analysis",
    `  input units: ${first.input_units}`, `  output units: ${first.output_units}`,
    `  principal dimensions (S, I, L): ${first.axes_method}`, `  pores (cavities): ${first.cavities}`,
    `  convex hull analysed instead: ${yes(first.convex_hull)}`,
    `  smoothing of the mesh: ${first.smoothing ? `Taubin, ${first.smoothing} passes` : "none"}`,
    `  reduction of the mesh: ${decimateUsed ? `to ${decimateUsed} faces (quadric edge collapse; volume, centroid and inertia kept)` : "none"}`,
    `  form classes (Zingg diagram): ${first.form_classification}: `
      + `${FORM_CLASSIFICATIONS[first.form_classification] || ""}`,
    "  results in the CSV files: standard selection", ""].join("\n");
}

// Same layout as pyshape.batch.summary_csv_text: one row per particle.
function summaryCsv(rows) {
  const ascii = (unit) => unit.replace("µ", "u").replace("²", "^2").replace("³", "^3").replace("⁵", "^5");
  const quote = (value) => /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
  const columns = rows[0].result.metrics.filter((metric) => metric.default_selected);
  const lines = [["source_file", ...columns.map((m) => m.unit ? `${m.key} [${ascii(m.unit)}]` : m.key),
    `form_class [${rows[0].result.form_classification}]`, "reader", "warnings"]];
  for (const { path, result } of rows) {
    const values = Object.fromEntries(result.metrics.map((m) => [m.key, m.value]));
    lines.push([path, ...columns.map((m) => values[m.key] === null || values[m.key] === undefined ? "" : String(values[m.key])),
      result.form_class || "", result.reader || "", result.warnings.join(" | ")]);
  }
  return lines.map((line) => line.map(quote).join(",")).join("\r\n") + "\r\n";
}

$("download-all").addEventListener("click", () => {
  if (!outputs.length) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(zip(outputs));
  const folder = chosen[0]?.file.webkitRelativePath.split("/")[0];
  link.download = `${folder || "pyshape"}_results.zip`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});

syncOutputUnits();
