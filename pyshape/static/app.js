"use strict";

const $ = (id) => document.getElementById(id);
const AXES_NAMES = {
  pca: "PCA", min_volume: "minimum-volume box", min_surface_area: "minimum-surface-area box",
  min_sum_edges: "minimum-edge-sum box", aabb: "axis-aligned box",
  inertia_ellipsoid: "inertia-equivalent ellipsoid", fitted_ellipsoid: "fitted ellipsoid",
  geometric_ellipsoid: "geometric ellipsoid fit",
};
let analysisFile = null;
let analysisUnits = "as-is";
let analysisAxes = "pca";
let analysisOutput = "same";
let analysisCavities = "fill";
let analysisHull = false;
let analysisClassification = "angelidakis";
let analysisSmoothing = 0;
// Taubin passes from the "mesh-smoothing" field: an integer from 0 to 1000.
const smoothingPasses = () => Math.min(1000, Math.max(0, Math.round(Number($("mesh-smoothing").value) || 0)));
// Target faces from the "mesh-decimate" field: 0 (off) or an integer of at least 4.
const decimateFaces = () => {
  const value = Math.round(Number($("mesh-decimate").value) || 0);
  return value <= 0 ? 0 : Math.max(4, value);
};
let analysisDecimate = 0;
// Same names as pyshape.form.FORM_CLASSIFICATIONS (checked by the tests).
const CLASSIFICATION_NAMES = { angelidakis: "Angelidakis et al. 2022", zingg: "Zingg 1935" };
let zingg = null;  // the Zingg diagram of the particle (charts.js), after an analysis
// Table and Zingg tabs, as on the Batch and Scan pages; the diagram is drawn when shown.
const resultTabs = resultCharts.tabs($("result-tabs"), () => zingg?.draw());
let busy = false;
let triangles = [];
let cavityTriangles = [];
let cloudPoints = [];  // the points of a point-cloud file
let yaw = -0.6, pitch = 0.4, zoom = 1;
let pointer = null, lastFrame = 0;
const canvas = $("preview");
const ctx = canvas.getContext("2d");

function status(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}

// Readable names of the readers of pyshape.io.load_geometry (result.reader).
function readerText(result) {
  const version = result.reader_version ? ` ${result.reader_version}` : "";
  return {
    "builtin-stl": "built-in STL parser",
    "builtin-volume-mesh": "built-in tetrahedral-mesh reader (boundary of the tetrahedra)",
    "builtin-point-cloud": "built-in point-cloud reader (convex hull of the points)",
    "trimesh": `trimesh${version}`,
    "trimesh-fallback": `trimesh${version} (fallback: the built-in STL parser rejected the file)`,
  }[result.reader] || result.reader || "unknown";
}

function setBusy(value) {
  busy = value;
  $("analyze").disabled = value;
  $("download").disabled = value || !analysisFile;
}

async function post(path, data) {
  const response = await fetch(path, { method: "POST", body: data });
  if (!response.ok) {
    const body = await response.json();
    throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
  }
  return response;
}

function renderResults(metrics) {
  $("results").replaceChildren();
  for (const group of new Set(metrics.map((metric) => metric.group))) {
    const heading = document.createElement("tr");
    heading.className = "group";
    const cell = document.createElement("th");
    cell.colSpan = 4;
    cell.textContent = group;
    cell.dataset.group = group;
    heading.append(cell);
    $("results").append(heading);
    for (const metric of metrics.filter((item) => item.group === group)) {
      const row = document.createElement("tr");
      const selection = document.createElement("td");
      const check = document.createElement("input");
      check.type = "checkbox";
      check.value = metric.key;
      check.setAttribute("aria-label", `Export ${metric.label}`);
      check.disabled = metric.value === null;
      check.checked = !check.disabled && metric.default_selected;
      selection.append(check);
      const label = document.createElement("td");
      const name = document.createElement("button");
      name.type = "button";
      name.className = "metric-name";
      name.dataset.metric = metric.key;  // help is keyed by metric key (pyshape.descriptors)
      name.textContent = metric.label;
      label.append(name);
      const value = document.createElement("td");
      value.textContent = metric.value === null
        ? `n/a (${metric.error || "unavailable"})`
        : Number.isInteger(metric.value) ? String(metric.value) : Number(metric.value).toPrecision(6);
      value.className = metric.value === null ? "value unavailable" : "value";
      const unit = document.createElement("td");
      unit.className = "unit";
      unit.textContent = metric.value === null ? "" : (metric.unit || "");
      row.append(selection, label, value, unit);
      $("results").append(row);
    }
  }
  pyshapeHelp.refresh($("results"));
}

$("analyze-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  const file = $("file").files[0];
  if (!file) return;
  if (file.size > 32 * 1024 * 1024) {
    status("The file exceeds the 32 MiB limit.", true);
    return;
  }
  analysisFile = null;
  triangles = [];
  cavityTriangles = [];
  cloudPoints = [];
  $("results").replaceChildren();
  $("metadata").textContent = "";
  resultTabs.enable(false);
  zingg = null;
  $("preview-info").textContent = "Drag to turn the particle. Scroll to zoom.";
  draw();
  setBusy(true);
  status("Calculating...");
  const units = $("units").value;
  const axes = $("axes").value;
  const data = new FormData();
  data.append("file", file);
  const outputUnits = $("output-units").value;
  data.append("units", units);
  data.append("axes", axes);
  const cavities = $("cavities").value;
  data.append("cavities", cavities);
  const convexHull = $("convex-hull").checked;
  data.append("convex_hull", String(convexHull));
  const classification = $("classification").value;
  data.append("classification", classification);
  data.append("output_units", outputUnits);
  const smoothing = smoothingPasses();
  data.append("smoothing", String(smoothing));
  const decimate = decimateFaces();
  data.append("decimate", String(decimate));
  data.append("include_preview", "true");
  try {
    const result = await (await post("/api/analyze", data)).json();
    renderResults(result.metrics);
    analysisFile = file;
    analysisUnits = units;
    analysisAxes = axes;
    analysisOutput = outputUnits;
    triangles = result.preview.triangles;
    cavityTriangles = result.preview.cavity_triangles || [];
    cloudPoints = result.preview.points || [];
    analysisCavities = cavities;
    analysisHull = convexHull;
    analysisClassification = classification;
    analysisSmoothing = smoothing;
    analysisDecimate = decimate;
    zoom = 1;
    const unitNames = { m: "m", mm: "mm", um: "µm", cm: "cm", inch: "in" };
    const out = unitNames[result.output_units];
    $("metadata").textContent = `${result.source_name} | Input: ${result.input_units}`
      + (out ? ` | Output: ${result.output_units}` : "")
      + ` | Axes: ${(AXES_NAMES[result.axes_method] || result.axes_method)}${result.convex_hull ? " | Convex hull analysed" : ""}`
      + `${result.smoothing ? ` | Taubin smoothing: ${result.smoothing} passes` : ""}`
      + `${result.decimated_from ? ` | Reduced from ${result.decimated_from} to ${result.metrics.find((m) => m.key === "n_faces")?.value} faces` : ""}. `
      + (out ? `Results in ${out} (area: ${out}², volume: ${out}³, inertia: ${out}⁵).`
             : "Results use the input units of the file.");
    const cloud = cloudPoints.length ? `${cloudPoints.length} points of the cloud are shown as dots. ` : "";
    $("preview-info").textContent = cloud + `Showing ${result.preview.shown_faces} of ${result.preview.total_faces} faces. `
      + "Large meshes are simplified for display only; calculations always use the full mesh. "
      + "Drag to turn the particle, scroll to zoom.";
    $("metadata").textContent += ` Read by: ${readerText(result)}.`;
    if (result.form_class) {
      $("metadata").textContent += ` Form class: ${result.form_class} `
        + `(${CLASSIFICATION_NAMES[result.form_classification] || result.form_classification}).`;
    }
    zingg = resultCharts.particleZingg($("result-zingg"), $("result-zingg-readout"), result.metrics);
    resultTabs.enable(true);
    const failed = result.metrics.filter((metric) => metric.error).length;
    status((failed ? `Analysis complete. ${failed} parameters unavailable; see results.` : "Analysis complete.")
      + result.warnings.map((text) => ` Warning: ${text}`).join(""), result.warnings.length > 0);
    draw();
  } catch (error) {
    status(error.message, true);
  } finally {
    setBusy(false);
  }
});

for (const [id, selected] of [["select-all", true], ["select-none", false]]) {
  $(id).addEventListener("click", () => {
    for (const check of $("results").querySelectorAll("input:not(:disabled)")) {
      check.checked = selected;
    }
  });
}

$("download").addEventListener("click", async () => {
  if (busy || !analysisFile) return;
  const keys = [...$("results").querySelectorAll("input:checked")].map((check) => check.value);
  if (!keys.length) {
    status("Select at least one available result to export.", true);
    return;
  }
  const data = new FormData();
  data.append("file", analysisFile);
  data.append("units", analysisUnits);
  data.append("axes", analysisAxes);
  data.append("cavities", analysisCavities);
  data.append("convex_hull", String(analysisHull));
  data.append("classification", analysisClassification);
  data.append("smoothing", String(analysisSmoothing));
  data.append("decimate", String(analysisDecimate));
  data.append("output_units", analysisOutput);
  data.append("keys", keys.join(","));
  setBusy(true);
  status("Preparing CSV...");
  try {
    const response = await post("/api/export", data);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    const suffix = $("suffix").value.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_");
    link.download = analysisFile.name.replace(/\.[^./\\]+$/, "") + suffix + ".csv";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    status("CSV download ready.");
  } catch (error) {
    status(error.message, true);
  } finally {
    setBusy(false);
  }
});

function project(point) {
  // Right-handed camera: screen right, screen up and the direction towards the
  // viewer form a right-handed frame, so the particle is not mirrored. The third
  // value grows towards the viewer (used for depth sorting and shading).
  const [x, y, z] = point;
  const a = Math.cos(yaw) * x - Math.sin(yaw) * y;
  const b = Math.sin(yaw) * x + Math.cos(yaw) * y;
  const toward = Math.sin(pitch) * z - Math.cos(pitch) * b;
  const vertical = Math.sin(pitch) * b + Math.cos(pitch) * z;
  const scale = Math.min(canvas.width, canvas.height) * 0.72 * zoom;
  return [canvas.width / 2 + a * scale, canvas.height / 2 - vertical * scale, toward];
}

const AXES = [["X", "#b22525", [1, 0, 0]], ["Y", "#237538", [0, 1, 0]], ["Z", "#235cb0", [0, 0, 1]]];
const AXIS_LENGTH = 0.7, AXIS_SEGMENTS = 24;

function draw() {
  const ratio = window.devicePixelRatio || 1;
  const width = Math.round(canvas.clientWidth * ratio);
  const height = Math.round(canvas.clientHeight * ratio);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const mean = (points) => points.reduce((sum, point) => sum + point[2], 0) / points.length;
  // Painter's algorithm over triangles and axis segments together, far to near, so
  // that the translucent surface veils the parts of the axes inside or behind it.
  const items = triangles.map((triangle) => ({ points: triangle.map(project) }))
    .concat(cavityTriangles.map((triangle) => ({ points: triangle.map(project), cavity: true })))
    .concat(cloudPoints.map((point) => ({ points: [project(point)], dot: true })));
  if (triangles.length) {
    for (const [label, color, direction] of AXES) {
      for (let k = 0; k < AXIS_SEGMENTS; k++) {
        const at = (t) => direction.map((d) => d * AXIS_LENGTH * t);
        const points = [project(at(k / AXIS_SEGMENTS)), project(at((k + 1) / AXIS_SEGMENTS))];
        items.push({ points, axis: color, label: k === AXIS_SEGMENTS - 1 ? label : null });
      }
    }
  }
  for (const item of items) item.depth = mean(item.points);
  items.sort((a, b) => a.depth - b.depth);
  const opacity = Number($("opacity").value);
  for (const item of items) {
    const points = item.points;
    if (item.dot) {
      // A point of the cloud: a small dot, darker when far away.
      ctx.globalAlpha = 1;
      ctx.fillStyle = `hsl(212, 70%, ${Math.max(18, Math.min(45, 32 + item.depth * 14))}%)`;
      ctx.beginPath();
      ctx.arc(points[0][0], points[0][1], 1.6 * ratio, 0, 2 * Math.PI);
      ctx.fill();
      continue;
    }
    if (item.axis) {
      ctx.globalAlpha = 1;
      ctx.strokeStyle = item.axis;
      ctx.fillStyle = item.axis;
      ctx.lineWidth = 2 * ratio;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(points[0][0], points[0][1]);
      ctx.lineTo(points[1][0], points[1][1]);
      ctx.stroke();
      if (item.label) {
        ctx.font = `${14 * ratio}px system-ui`;
        ctx.fillText(item.label, points[1][0] + 4 * ratio, points[1][1]);
      }
      continue;
    }
    ctx.globalAlpha = opacity;
    ctx.lineWidth = 0.4 * ratio;
    const light = Math.max(40, Math.min(82, 63 + item.depth * 18));
    // Seen from outside, an outward-oriented triangle winds counter-clockwise on
    // screen (negative signed area in canvas coordinates, y pointing down);
    // otherwise its inner side is visible.
    const [p0, p1, p2] = points;
    const outside = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0]) <= 0;
    if (item.cavity) {
      // Cavity walls (nested shells) are orange; darker when seen from behind.
      ctx.fillStyle = outside ? `hsl(28, 75%, ${light}%)` : `hsl(25, 50%, ${light * 0.6}%)`;
      ctx.strokeStyle = "#8a5a2b";
    } else {
      // Inner side: a darker shade of the same blue (orange is kept for nested shells).
      ctx.fillStyle = outside ? `hsl(209, 40%, ${light}%)` : `hsl(212, 28%, ${light * 0.6}%)`;
      ctx.strokeStyle = outside ? "#516b86" : "#2f3e50";
    }
    ctx.beginPath();
    points.forEach((point, index) => index ? ctx.lineTo(point[0], point[1]) : ctx.moveTo(point[0], point[1]));
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
}

$("opacity").addEventListener("input", () => draw());

canvas.addEventListener("pointerdown", (event) => {
  pointer = { x: event.clientX, y: event.clientY };
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener("pointermove", (event) => {
  if (!pointer) return;
  // Grab and turn: the surface under the pointer follows it.
  yaw += (event.clientX - pointer.x) * 0.01;
  pitch = Math.max(-1.5, Math.min(1.5, pitch + (event.clientY - pointer.y) * 0.01));
  pointer = { x: event.clientX, y: event.clientY };
  draw();
});
canvas.addEventListener("pointerup", () => { pointer = null; });
canvas.addEventListener("pointercancel", () => { pointer = null; });
canvas.addEventListener("wheel", (event) => {
  event.preventDefault();
  zoom = Math.max(0.2, Math.min(5, zoom * Math.exp(-event.deltaY * 0.001)));
  draw();
}, { passive: false });
window.addEventListener("resize", draw);
$("rotate").addEventListener("change", draw);
function animate(time) {
  if (time - lastFrame >= 40) {
    if (triangles.length && $("rotate").checked && !pointer && !document.hidden) {
      yaw += 0.01;
      draw();
    }
    lastFrame = time;
  }
  requestAnimationFrame(animate);
}
draw();
requestAnimationFrame(animate);

// The Zingg diagram is drawn again when its tab is shown or the page is resized.
if (window.ResizeObserver) new ResizeObserver(() => zingg?.draw()).observe($("result-zingg"));
else window.addEventListener("resize", () => zingg?.draw());
document.querySelector("[data-save=result-zingg]").addEventListener("click", () => zingg?.save());

function syncOutputUnits() {
  $("output-units").disabled = $("units").value === "as-is";
}
$("units").addEventListener("change", syncOutputUnits);
syncOutputUnits();
