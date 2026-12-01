"use strict";

// Charts of the results, shared by the Batch and Scan pages: the distribution of one result
// over the analysed particles (a histogram, split by grain class) and the Zingg diagram
// (I/L across, S/I up). Plain <canvas>, no libraries, so the pages also work offline.
// The tabs and panels are in the page (ids result-…); the page calls resultCharts(options)
// once, then update(particles) after an analysis and update([]) to clear the charts.
// A particle is { name, group, metrics }: metrics as the API gives them ({ key, label,
// value, unit, group }), group its grain class ("" when there is none).
const resultCharts = (() => {
  const INK = "#20334a", MUTED = "#526478", AXIS = "#8a9aab", GRID = "#e8eef4";
  const SURFACE = "#ffffff", HOVER = "#eef5fc";
  const SERIES = "#2a78d6";  // a single series: the first class colour of the Scan page
  const FONT = "12px system-ui, sans-serif";
  const BOLD = "600 12px system-ui, sans-serif";
  // Mesh counts and positions are not distributions of shape or size.
  const SKIP = new Set(["n_vertices", "n_faces", "centroid_x", "centroid_y", "centroid_z"]);
  const SHAPES = ["circle", "square", "triangle", "diamond", "down"];  // one per class
  const EQUIVALENT = "equivalent_diameter";
  const ZINGG = 2 / 3;
  // Zingg (1935): x = I/L, y = S/I, both divided at 2/3; `high` says on which side.
  const FIELDS = [
    { name: "Spheres", one: "sphere", alias: "equant", highX: true, highY: true },
    { name: "Discs", one: "disc", alias: "oblate", highX: true, highY: false },
    { name: "Rods", one: "rod", alias: "prolate", highX: false, highY: true },
    { name: "Blades", one: "blade", alias: "bladed", highX: false, highY: false },
  ];
  const fieldOf = (x, y) => FIELDS.find((f) => f.highX === (x >= ZINGG) && f.highY === (y >= ZINGG));

  // --- numbers -------------------------------------------------------------------------

  function fmt(value, digits = 4) {
    if (!Number.isFinite(value)) return "–";
    if (value === 0) return "0";
    const size = Math.abs(value);
    if (size >= 1e-3 && size < 1e6) return String(Number(value.toPrecision(digits)));
    return value.toExponential(digits - 1).replace(/\.?0+e/, "e").replace("e+", "e");
  }

  // A round step (1, 2, 2.5 or 5 × 10^k): the first at least `raw`, or the nearest one.
  function niceStep(raw, nearest = false) {
    const power = 10 ** Math.floor(Math.log10(raw));
    const steps = [1, 2, 2.5, 5, 10].map((m) => m * power);
    if (!nearest) return steps.find((s) => s >= raw * (1 - 1e-9));
    return steps.reduce((a, b) => (Math.abs(Math.log(b / raw)) < Math.abs(Math.log(a / raw)) ? b : a));
  }

  function ticks(lo, hi, count, minStep = 0, integer = false) {
    let step = Math.max(minStep, niceStep((hi - lo) / Math.max(1, count)));
    if (integer && !Number.isInteger(step)) step = niceStep(step * 1.001);  // 2.5 -> 5
    const values = [];
    for (let i = Math.ceil(lo / step - 1e-9); i * step <= hi + step * 1e-9; i++) values.push(i * step);
    return { step, values };
  }

  // Tick labels with as many digits as the step needs; exponents for very small or large values.
  function tickFormat(step, largest) {
    const exponent = (v) => Math.floor(Math.log10(Math.abs(v)) + 1e-9);
    const extra = Math.abs(step / 10 ** exponent(step) - 2.5) < 1e-9 ? 1 : 0;
    if (largest < 1e6 && step >= 1e-4) {
      const decimals = Math.max(0, -exponent(step) + extra);
      return (v) => (Math.abs(v) < step / 2 ? "0" : v.toFixed(decimals));
    }
    const digits = Math.max(0, exponent(largest || step) - exponent(step) + extra);
    return (v) => (Math.abs(v) < step / 2 ? "0" : v.toExponential(digits).replace("e+", "e"));
  }

  function quantile(sorted, p) {
    const at = p * (sorted.length - 1), i = Math.floor(at);
    return i + 1 < sorted.length ? sorted[i] + (at - i) * (sorted[i + 1] - sorted[i]) : sorted[i];
  }

  function summary(values) {
    const sorted = [...values].sort((a, b) => a - b);
    const n = sorted.length;
    const mean = sorted.reduce((s, v) => s + v, 0) / n;
    const sd = n > 1 ? Math.sqrt(sorted.reduce((s, v) => s + (v - mean) ** 2, 0) / (n - 1)) : NaN;
    return { n, mean, sd, median: quantile(sorted, 0.5), min: sorted[0], max: sorted[n - 1] };
  }

  // Bins of a round width starting at a multiple of it. "auto": the larger of Sturges' and
  // Freedman–Diaconis' bin counts (as numpy's "auto"), between 5 and 40.
  function binning(values, choice) {
    const sorted = [...values].sort((a, b) => a - b);
    const n = sorted.length;
    let lo = sorted[0], hi = sorted[n - 1];
    let target = Number(choice);
    if (choice === "auto") {
      const iqr = quantile(sorted, 0.75) - quantile(sorted, 0.25);
      const sturges = Math.ceil(Math.log2(n)) + 1;
      const fd = iqr > 0 ? (hi - lo) / (2 * iqr / Math.cbrt(n)) : 0;
      target = Math.max(5, Math.min(40, Math.round(Math.max(sturges, fd))));
    }
    if (hi === lo) {  // one value: a bin around it
      const pad = lo === 0 ? 0.5 : Math.abs(lo) * 0.05;
      lo -= pad; hi += pad;
    }
    const step = niceStep((hi - lo) / target, true);
    const start = Math.floor(lo / step + 1e-9) * step;
    const count = Math.max(1, Math.ceil((hi - start) / step - 1e-9));
    return {
      start, step, count, end: start + count * step,
      edge: (k) => start + k * step,
      // [edge k, edge k+1); the largest value, on the last edge, goes into the last bin
      index: (v) => Math.max(0, Math.min(count - 1, Math.floor((v - start) / step + 1e-9))),
    };
  }

  // --- drawing helpers -----------------------------------------------------------------

  // The canvas sized for its CSS box and the screen; null while it is hidden.
  function prepare(canvas) {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return null;
    const ratio = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
      canvas.width = Math.round(w * ratio);
      canvas.height = Math.round(h * ratio);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.font = FONT;
    ctx.lineJoin = "round";
    return { ctx, w, h };
  }

  function message(ctx, w, h, text) {
    ctx.fillStyle = MUTED;
    ctx.textAlign = "center";
    ctx.fillText(text, w / 2, h / 2);
  }

  // A column from `bottom` up to `top`, its top corners rounded (4 px) when `round`.
  function column(ctx, x, top, width, bottom, round) {
    const r = round ? Math.max(0, Math.min(4, width / 2, bottom - top)) : 0;
    ctx.beginPath();
    ctx.moveTo(x, bottom);
    ctx.lineTo(x, top + r);
    if (r) ctx.arcTo(x, top, x + r, top, r);
    ctx.lineTo(x + width - r, top);
    if (r) ctx.arcTo(x + width, top, x + width, top + r, r);
    ctx.lineTo(x + width, bottom);
    ctx.closePath();
    ctx.fill();
  }

  function markPath(ctx, shape, x, y, r) {
    ctx.beginPath();
    if (shape === "square") ctx.rect(x - 0.9 * r, y - 0.9 * r, 1.8 * r, 1.8 * r);
    else if (shape === "triangle" || shape === "down") {
      const s = shape === "down" ? -1 : 1;
      ctx.moveTo(x, y - 1.25 * r * s);
      ctx.lineTo(x + 1.15 * r, y + 0.85 * r * s);
      ctx.lineTo(x - 1.15 * r, y + 0.85 * r * s);
      ctx.closePath();
    } else if (shape === "diamond") {
      ctx.moveTo(x, y - 1.3 * r); ctx.lineTo(x + 1.1 * r, y);
      ctx.lineTo(x, y + 1.3 * r); ctx.lineTo(x - 1.1 * r, y);
      ctx.closePath();
    } else ctx.arc(x, y, r, 0, 2 * Math.PI);
  }

  // A point with a 1.5 px ring of the surface colour, so that overlapping points stay apart.
  function point(ctx, shape, x, y, r, color) {
    markPath(ctx, shape, x, y, r);
    ctx.lineWidth = 3;
    ctx.strokeStyle = SURFACE;
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.fill();
  }

  // Text with a halo of the surface colour, readable over points and lines.
  function haloText(ctx, text, x, y) {
    ctx.lineWidth = 3;
    ctx.strokeStyle = SURFACE;
    ctx.strokeText(text, x, y);
    ctx.fillText(text, x, y);
  }

  // A small legend key: a square for bars, the class shape for points.
  function key(color, shape) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 12 12");
    svg.setAttribute("aria-hidden", "true");
    svg.classList.add("chart-key");
    const r = 4;
    let element;
    if (shape === "circle") {
      element = document.createElementNS(svg.namespaceURI, "circle");
      element.setAttribute("cx", 6); element.setAttribute("cy", 6); element.setAttribute("r", r + 1);
    } else {
      element = document.createElementNS(svg.namespaceURI, "path");
      const d = {
        bar: "M1 1h10v10H1z",
        square: "M2 2h8v8H2z",
        triangle: "M6 1L11.5 10H0.5z",
        down: "M6 11L11.5 2H0.5z",
        diamond: "M6 0.5L11 6L6 11.5L1 6z",
      }[shape];
      element.setAttribute("d", d);
    }
    element.setAttribute("fill", color);
    svg.append(element);
    return svg;
  }

  function cellRow(cells, header = false) {
    const tr = document.createElement("tr");
    cells.forEach((text, i) => {
      const td = document.createElement(header || (i === 0 && cells.length > 1) ? "th" : "td");
      if (header) td.scope = "col"; else if (i === 0) td.scope = "row";
      td.textContent = text;
      if (i > 0 && !header) td.className = "value";
      tr.append(td);
    });
    return tr;
  }

  return function resultCharts({ noun = "particles", one = "particle",
    color = () => SERIES, order = (names) => names } = {}) {
    const $ = (id) => document.getElementById(id);
    const tabs = [...$("result-tabs").querySelectorAll("[role=tab]")];
    const metricSelect = $("result-metric");
    const binsSelect = $("result-bins");
    const histogramCanvas = $("result-histogram");
    const zinggCanvas = $("result-zingg");
    let particles = [];   // { name, group, values: { key: number } }
    let metrics = [];     // { key, label, unit, group } offered for the histogram, in order
    let groups = [];      // class names in legend order ([""]: one series)
    let colors = [];
    let hoverBin = null;  // bin under the pointer or chosen with the keys
    let hoverPoint = null;
    let histogramGeometry = null, zinggGeometry = null;  // of the last drawing, for the pointer

    const plural = (n) => (n === 1 ? one : noun);
    const groupIndex = (p) => groups.indexOf(p.group);
    const shapeOf = (i) => (groups.length > 1 ? SHAPES[i % SHAPES.length] : "circle");

    // --- tabs ----------------------------------------------------------------------------

    function select(tab, focus = false) {
      for (const t of tabs) {
        const on = t === tab;
        t.setAttribute("aria-selected", String(on));
        t.tabIndex = on ? 0 : -1;
        $(t.getAttribute("aria-controls")).hidden = !on;
      }
      if (focus) tab.focus();
      draw();
    }

    for (const tab of tabs) {
      tab.addEventListener("click", () => select(tab));
      tab.addEventListener("keydown", (event) => {
        const usable = tabs.filter((t) => !t.disabled);
        let i = usable.indexOf(tab);
        if (event.key === "ArrowRight") i = (i + 1) % usable.length;
        else if (event.key === "ArrowLeft") i = (i - 1 + usable.length) % usable.length;
        else if (event.key === "Home") i = 0;
        else if (event.key === "End") i = usable.length - 1;
        else return;
        event.preventDefault();
        select(usable[i], true);
      });
    }

    // --- data ----------------------------------------------------------------------------

    function update(list) {
      const known = new Map();
      particles = list.map((particle) => {
        const values = {};
        for (const m of particle.metrics || []) {
          if (SKIP.has(m.key)) continue;
          if (!known.has(m.key)) known.set(m.key, { key: m.key, label: m.label, unit: m.unit || "", group: m.group || "" });
          if (m.value !== null && m.value !== undefined && Number.isFinite(Number(m.value))) values[m.key] = Number(m.value);
        }
        if (values.volume !== undefined && values[EQUIVALENT] === undefined) {
          values[EQUIVALENT] = Math.cbrt((6 * values.volume) / Math.PI);
        }
        return { name: particle.name, group: particle.group || "", values };
      }).filter((p) => Object.keys(p.values).length);
      metrics = [];
      for (const m of known.values()) {
        if (m.key === "volume" && !known.has(EQUIVALENT)) {  // derived from the volume
          metrics.push({ key: EQUIVALENT, label: "Equivalent diameter (sphere of equal volume)",
            unit: m.unit.replace(/³$/, ""), group: m.group });
        }
        if (particles.some((p) => p.values[m.key] !== undefined)) metrics.push(m);
      }
      groups = order([...new Set(particles.map((p) => p.group))]);
      colors = groups.map((g, i) => (groups.length > 1 || g ? color(g, i) : SERIES));
      hoverBin = hoverPoint = null;
      fillMetrics();
      const has = particles.length > 0;
      for (const tab of tabs.slice(1)) tab.disabled = !has;
      if (!has && tabs[0].getAttribute("aria-selected") !== "true") select(tabs[0]);
      renderHistogramText();
      renderZinggText();
      draw();
    }

    function fillMetrics() {
      const previous = metricSelect.value;
      const groupsOf = new Map();
      for (const m of metrics) {
        if (!groupsOf.has(m.group)) {
          const optgroup = document.createElement("optgroup");
          optgroup.label = m.group || "Other";
          groupsOf.set(m.group, optgroup);
        }
        groupsOf.get(m.group).append(new Option(m.unit ? `${m.label} (${m.unit})` : m.label, m.key));
      }
      metricSelect.replaceChildren(...groupsOf.values());
      const keys = metrics.map((m) => m.key);
      metricSelect.value = keys.includes(previous) ? previous
        : keys.includes(EQUIVALENT) ? EQUIVALENT : keys[0] || "";
    }

    function histogramData() {
      const meta = metrics.find((m) => m.key === metricSelect.value);
      if (!meta) return null;
      const rows = particles.filter((p) => p.values[meta.key] !== undefined);
      if (!rows.length) return null;
      const bins = binning(rows.map((p) => p.values[meta.key]), binsSelect.value);
      const counts = groups.map(() => new Array(bins.count).fill(0));
      for (const p of rows) counts[groupIndex(p)][bins.index(p.values[meta.key])]++;
      const totals = counts[0].map((_, k) => counts.reduce((s, c) => s + c[k], 0));
      return { meta, rows, bins, counts, totals };
    }

    const unitText = (unit) => (unit ? ` ${unit}` : "");

    function binText(data, k) {
      const { meta, bins, counts, totals } = data;
      const last = k === bins.count - 1;
      let text = `${fmt(bins.edge(k))} to ${last ? "" : "under "}${fmt(bins.edge(k + 1))}`
        + `${unitText(meta.unit)}: ${totals[k]} ${plural(totals[k])}`;
      if (groups.length > 1) text += ` (${groups.map((g, i) => `${g || "no class"} ${counts[i][k]}`).join(", ")})`;
      return `${text}.`;
    }

    function legend(element, shapeFor) {
      element.replaceChildren();
      if (groups.length < 2) return;
      groups.forEach((g, i) => {
        const item = document.createElement("span");
        const n = particles.filter((p) => p.group === g).length;
        item.append(key(colors[i], shapeFor(i)), `${g || "no class"} (${n})`);
        element.append(item);
      });
    }

    function renderHistogramText() {
      legend($("result-histogram-legend"), () => "bar");
      const table = $("result-histogram-stats");
      const data = particles.length ? histogramData() : null;
      if (!data) {
        table.replaceChildren();
        histogramCanvas.setAttribute("aria-label", "Histogram: no results.");
        $("result-histogram-readout").textContent = "";
        return;
      }
      const { meta, rows, bins, totals } = data;
      const caption = document.createElement("caption");
      caption.textContent = `${meta.label}${meta.unit ? ` (${meta.unit})` : ""}`;
      const head = ["", "n", "Mean", "SD", "Median", "Min", "Max"];
      const line = (name, values) => {
        const s = summary(values);
        return cellRow([name, String(s.n), fmt(s.mean), fmt(s.sd), fmt(s.median), fmt(s.min), fmt(s.max)]);
      };
      const body = groups.length > 1
        ? [...groups.map((g) => line(g || "no class", rows.filter((p) => p.group === g).map((p) => p.values[meta.key]))),
          line("All", rows.map((p) => p.values[meta.key]))]
        : [line(`All ${noun}`, rows.map((p) => p.values[meta.key]))];
      const thead = document.createElement("thead");
      thead.append(cellRow(head, true));
      const tbody = document.createElement("tbody");
      tbody.append(...body.filter((row) => row.cells[1].textContent !== "0"));
      table.replaceChildren(caption, thead, tbody);
      const top = totals.indexOf(Math.max(...totals));
      const missing = particles.length - rows.length;
      histogramCanvas.setAttribute("aria-label", `Histogram of ${caption.textContent}: ${rows.length} `
        + `${plural(rows.length)} in ${bins.count} bins of ${fmt(bins.step)}${unitText(meta.unit)} from `
        + `${fmt(bins.start)} to ${fmt(bins.end)}; the fullest bin is ${binText(data, top)}`);
      $("result-histogram-readout").textContent = `${bins.count} bins of ${fmt(bins.step)}${unitText(meta.unit)}`
        + (missing ? `; ${missing} ${plural(missing)} without this result left out` : "")
        + ". Hover over a bar, or focus the chart and use the arrow keys, for its range and count.";
    }

    // --- histogram -------------------------------------------------------------------------

    function drawHistogram() {
      const view = prepare(histogramCanvas);
      if (!view) return;
      const { ctx, w, h } = view;
      const data = histogramData();
      if (!data) { message(ctx, w, h, `No ${one} has this result.`); return; }
      const { meta, bins, counts, totals } = data;
      const max = Math.max(...totals);
      const { step } = ticks(0, max, Math.max(2, Math.floor((h - 70) / 45)), 1, true);
      const yTop = Math.ceil(max / step) * step;  // the axis ends on a tick
      const y = ticks(0, yTop, yTop / step, step, true);
      const yLabel = (v) => String(Math.round(v));
      const left = 28 + Math.max(...y.values.map((v) => ctx.measureText(yLabel(v)).width)) + 8;
      const plot = { x0: left, x1: w - 16, y0: 12, y1: h - 48 };
      const X = (v) => plot.x0 + ((v - bins.start) / (bins.end - bins.start)) * (plot.x1 - plot.x0);
      const Y = (n) => plot.y1 - (n / yTop) * (plot.y1 - plot.y0);
      // grid and counts axis
      ctx.lineWidth = 1;
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      for (const v of y.values) {
        const py = Math.round(Y(v)) + 0.5;
        ctx.strokeStyle = v === 0 ? AXIS : GRID;
        ctx.beginPath(); ctx.moveTo(plot.x0, py); ctx.lineTo(plot.x1, py); ctx.stroke();
        ctx.fillStyle = MUTED;
        ctx.fillText(yLabel(v), plot.x0 - 6, py);
      }
      // the bin under the pointer
      if (hoverBin !== null && hoverBin < bins.count) {
        ctx.fillStyle = HOVER;
        ctx.fillRect(X(bins.edge(hoverBin)), plot.y0, X(bins.edge(hoverBin + 1)) - X(bins.edge(hoverBin)), plot.y1 - plot.y0);
      }
      // bars: classes stacked from the baseline, 2 px apart, rounded on top
      for (let k = 0; k < bins.count; k++) {
        const xa = X(bins.edge(k)) + 1, width = Math.max(1, X(bins.edge(k + 1)) - X(bins.edge(k)) - 2);
        const parts = [];
        let below = 0;
        groups.forEach((_, i) => {
          if (counts[i][k]) { parts.push([i, below, below + counts[i][k]]); below += counts[i][k]; }
        });
        parts.forEach(([i, from, to], j) => {
          const bottom = Y(from) - (j ? 1 : 0), top = Y(to) + (j < parts.length - 1 ? 1 : 0);
          ctx.fillStyle = colors[i];
          column(ctx, xa, Math.min(top, bottom - 1), width, bottom, j === parts.length - 1);
        });
      }
      // value axis
      const x = ticks(bins.start, bins.end, Math.max(2, Math.floor((plot.x1 - plot.x0) / 80)), bins.step);
      const label = tickFormat(x.step, Math.max(Math.abs(bins.start), Math.abs(bins.end)));
      ctx.strokeStyle = AXIS;
      ctx.fillStyle = MUTED;
      ctx.textAlign = "center";
      ctx.textBaseline = "alphabetic";
      for (const v of x.values) {
        const px = Math.round(X(v)) + 0.5;
        ctx.beginPath(); ctx.moveTo(px, plot.y1); ctx.lineTo(px, plot.y1 + 4); ctx.stroke();
        const text = label(v);
        const half = ctx.measureText(text).width / 2;
        ctx.fillText(text, Math.max(half, Math.min(w - half, px)), plot.y1 + 17);
      }
      ctx.fillStyle = INK;
      ctx.fillText(`${meta.label}${meta.unit ? ` (${meta.unit})` : ""}`, (plot.x0 + plot.x1) / 2, h - 8);
      ctx.save();
      ctx.translate(13, (plot.y0 + plot.y1) / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.fillText(`Number of ${noun}`, 0, 0);
      ctx.restore();
      histogramGeometry = { plot, bins };
    }

    function binAt(event) {
      const g = histogramGeometry;
      if (!g || !histogramData()) return null;
      const box = histogramCanvas.getBoundingClientRect();
      const px = event.clientX - box.left, py = event.clientY - box.top;
      if (px < g.plot.x0 || px > g.plot.x1 || py < g.plot.y0 || py > g.plot.y1 + 20) return null;
      const value = g.bins.start + ((px - g.plot.x0) / (g.plot.x1 - g.plot.x0)) * (g.bins.end - g.bins.start);
      return Math.max(0, Math.min(g.bins.count - 1, Math.floor((value - g.bins.start) / g.bins.step)));
    }

    function showBin(k) {
      hoverBin = k;
      drawHistogram();
      const data = histogramData();
      if (data && k !== null) $("result-histogram-readout").textContent = binText(data, k);
    }

    histogramCanvas.addEventListener("pointermove", (event) => {
      const k = binAt(event);
      if (k !== hoverBin) showBin(k);
    });
    histogramCanvas.addEventListener("pointerleave", () => {
      if (document.activeElement !== histogramCanvas) { hoverBin = null; renderHistogramText(); drawHistogram(); }
    });
    histogramCanvas.addEventListener("focus", () => {
      const data = histogramData();
      if (data && hoverBin === null) showBin(data.totals.indexOf(Math.max(...data.totals)));
    });
    histogramCanvas.addEventListener("blur", () => { hoverBin = null; renderHistogramText(); drawHistogram(); });
    histogramCanvas.addEventListener("keydown", (event) => {
      const data = histogramData();
      if (!data) return;
      const n = data.bins.count;
      const k = { ArrowRight: (hoverBin ?? -1) + 1, ArrowLeft: (hoverBin ?? n) - 1, Home: 0, End: n - 1 }[event.key];
      if (k === undefined) return;
      event.preventDefault();
      showBin(Math.max(0, Math.min(n - 1, k)));
    });
    for (const control of [metricSelect, binsSelect]) {
      control.addEventListener("change", () => { hoverBin = null; renderHistogramText(); drawHistogram(); });
    }

    // --- Zingg diagram -------------------------------------------------------------------

    function zinggPoints() {
      return particles.filter((p) => p.values.zingg_IL !== undefined && p.values.zingg_SI !== undefined)
        .map((p) => {
          const x = Math.max(0, Math.min(1, p.values.zingg_IL)), y = Math.max(0, Math.min(1, p.values.zingg_SI));
          return { p, x, y, field: fieldOf(x, y) };
        });
    }

    function pointText({ p, x, y, field }) {
      return `${p.name}${p.group ? ` (${p.group})` : ""}: I/L ${fmt(x, 3)}, S/I ${fmt(y, 3)}, `
        + `${field.one} (${field.alias}).`;
    }

    function renderZinggText() {
      const marks = (i) => shapeOf(i);
      legend($("result-zingg-legend"), marks);
      const table = $("result-zingg-stats");
      const points = zinggPoints();
      if (!points.length) {
        table.replaceChildren();
        zinggCanvas.setAttribute("aria-label", "Zingg diagram: no results.");
        $("result-zingg-readout").textContent = particles.length
          ? `No ${one} has the principal dimensions S, I, L.` : "";
        return;
      }
      const caption = document.createElement("caption");
      caption.textContent = `${noun[0].toUpperCase()}${noun.slice(1)} per Zingg class`;
      const several = groups.length > 1;
      const thead = document.createElement("thead");
      thead.append(cellRow(["Zingg class", "Number", "Share", ...(several ? groups.map((g) => g || "no class") : [])], true));
      const tbody = document.createElement("tbody");
      for (const f of FIELDS) {
        const inField = points.filter((q) => q.field === f);
        tbody.append(cellRow([`${f.name} (${f.alias})`, String(inField.length),
          `${Math.round((100 * inField.length) / points.length)} %`,
          ...(several ? groups.map((g) => String(inField.filter((q) => q.p.group === g).length)) : [])]));
      }
      table.replaceChildren(caption, thead, tbody);
      const counts = FIELDS.map((f) => {
        const n = points.filter((q) => q.field === f).length;
        return `${n} ${n === 1 ? f.one : f.name.toLowerCase()}`;
      });
      zinggCanvas.setAttribute("aria-label", `Zingg diagram of ${points.length} ${plural(points.length)}, `
        + `I/L across and S/I up, divided at 2/3: ${counts.join(", ")}.`);
      const missing = particles.length - points.length;
      $("result-zingg-readout").textContent = (missing ? `${missing} ${plural(missing)} without principal `
        + "dimensions left out. " : "") + "Hover over a point, or focus the chart and use the arrow keys, "
        + `for the ${one} and its ratios.`;
    }

    function drawZingg() {
      const view = prepare(zinggCanvas);
      if (!view) return;
      const { ctx, w, h } = view;
      const points = zinggPoints();
      if (!points.length) { message(ctx, w, h, `No ${one} has the principal dimensions S, I, L.`); return; }
      const left = 58, bottom = 48, top = 14, right = 16;
      const size = Math.min(w - left - right, h - top - bottom);
      const plot = { x0: left, x1: left + size, y0: top, y1: top + size };
      const X = (v) => plot.x0 + v * size, Y = (v) => plot.y1 - v * size;
      // grid, frame and the class boundaries at 2/3
      ctx.lineWidth = 1;
      ctx.strokeStyle = GRID;
      for (const v of [0.2, 0.4, 0.6, 0.8]) {
        ctx.beginPath();
        ctx.moveTo(Math.round(X(v)) + 0.5, plot.y0); ctx.lineTo(Math.round(X(v)) + 0.5, plot.y1);
        ctx.moveTo(plot.x0, Math.round(Y(v)) + 0.5); ctx.lineTo(plot.x1, Math.round(Y(v)) + 0.5);
        ctx.stroke();
      }
      ctx.strokeStyle = AXIS;
      ctx.strokeRect(plot.x0 + 0.5, plot.y0 + 0.5, size - 1, size - 1);
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = MUTED;
      ctx.beginPath();
      ctx.moveTo(X(ZINGG), plot.y0); ctx.lineTo(X(ZINGG), plot.y1);
      ctx.moveTo(plot.x0, Y(ZINGG)); ctx.lineTo(plot.x1, Y(ZINGG));
      ctx.stroke();
      // ticks
      ctx.lineWidth = 1;
      ctx.strokeStyle = AXIS;
      ctx.fillStyle = MUTED;
      const tickValues = [0, 0.2, 0.4, 0.6, 0.8, 1];
      ctx.textAlign = "center";
      ctx.textBaseline = "alphabetic";
      for (const v of tickValues) {
        ctx.beginPath(); ctx.moveTo(X(v), plot.y1); ctx.lineTo(X(v), plot.y1 + 4); ctx.stroke();
        ctx.fillText(String(v), X(v), plot.y1 + 17);
      }
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      for (const v of tickValues) {
        ctx.beginPath(); ctx.moveTo(plot.x0 - 4, Y(v)); ctx.lineTo(plot.x0, Y(v)); ctx.stroke();
        ctx.fillText(String(v), plot.x0 - 7, Y(v));
      }
      ctx.font = BOLD;
      ctx.fillStyle = INK;
      ctx.fillText("⅔", plot.x0 - 7, Y(ZINGG));
      ctx.textAlign = "center";
      ctx.textBaseline = "alphabetic";
      ctx.fillText("⅔", X(ZINGG), plot.y1 + 17);
      ctx.font = FONT;
      ctx.fillText("I/L (intermediate / long)", (plot.x0 + plot.x1) / 2, h - 8);
      ctx.save();
      ctx.translate(14, (plot.y0 + plot.y1) / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.fillText("S/I (short / intermediate)", 0, 0);
      ctx.restore();
      // points, class by class
      const r = points.length > 500 ? 3 : 4;
      groups.forEach((g, i) => {
        for (const q of points) if (q.p.group === g) point(ctx, shapeOf(i), X(q.x), Y(q.y), r, colors[i]);
      });
      if (hoverPoint !== null && points[hoverPoint]) {
        const q = points[hoverPoint];
        markPath(ctx, shapeOf(groupIndex(q.p)), X(q.x), Y(q.y), r + 3.5);
        ctx.lineWidth = 2;
        ctx.strokeStyle = INK;
        ctx.stroke();
      }
      // the four fields, named in their outer corners, with their counts
      ctx.textBaseline = "alphabetic";
      for (const f of FIELDS) {
        const n = points.filter((q) => q.field === f).length;
        const width = (f.highX ? 1 - ZINGG : ZINGG) * size - 12;
        const full = `${f.name} (${f.alias})`;
        ctx.font = BOLD;
        const name = ctx.measureText(full).width <= width ? full : f.name;
        const x = f.highX ? plot.x1 - 6 : plot.x0 + 6;
        const y = f.highY ? plot.y0 + 16 : plot.y1 - 22;
        ctx.textAlign = f.highX ? "right" : "left";
        ctx.fillStyle = INK;
        haloText(ctx, name, x, y);
        ctx.font = FONT;
        ctx.fillStyle = MUTED;
        haloText(ctx, `${n} ${plural(n)}`, x, y + 14);
      }
      zinggGeometry = { X, Y, points };
    }

    function pointAt(event) {
      const g = zinggGeometry;
      if (!g || !zinggPoints().length) return null;
      const box = zinggCanvas.getBoundingClientRect();
      const px = event.clientX - box.left, py = event.clientY - box.top;
      let best = null, distance = 14;  // pixels: the target is larger than the mark
      g.points.forEach((q, i) => {
        const d = Math.hypot(g.X(q.x) - px, g.Y(q.y) - py);
        if (d < distance) { best = i; distance = d; }
      });
      return best;
    }

    function showPoint(i) {
      hoverPoint = i;
      drawZingg();
      const points = zinggPoints();
      if (i !== null && points[i]) $("result-zingg-readout").textContent = pointText(points[i]);
    }

    zinggCanvas.addEventListener("pointermove", (event) => {
      const i = pointAt(event);
      if (i === hoverPoint) return;
      if (i !== null) showPoint(i);
      else if (document.activeElement !== zinggCanvas) { hoverPoint = null; renderZinggText(); drawZingg(); }
    });
    zinggCanvas.addEventListener("pointerleave", () => {
      if (document.activeElement !== zinggCanvas) { hoverPoint = null; renderZinggText(); drawZingg(); }
    });
    zinggCanvas.addEventListener("focus", () => { if (hoverPoint === null && zinggPoints().length) showPoint(0); });
    zinggCanvas.addEventListener("blur", () => { hoverPoint = null; renderZinggText(); drawZingg(); });
    zinggCanvas.addEventListener("keydown", (event) => {
      const n = zinggPoints().length;
      if (!n) return;
      const i = { ArrowRight: (hoverPoint ?? -1) + 1, ArrowDown: (hoverPoint ?? -1) + 1,
        ArrowLeft: (hoverPoint ?? n) - 1, ArrowUp: (hoverPoint ?? n) - 1, Home: 0, End: n - 1 }[event.key];
      if (i === undefined) return;
      event.preventDefault();
      showPoint((i + n) % n);
    });

    // --- redraw ----------------------------------------------------------------------------

    function draw() {
      if (!$("result-panel-histogram").hidden) drawHistogram();
      if (!$("result-panel-zingg").hidden) drawZingg();
    }

    if (window.ResizeObserver) {  // also when a tab shows its panel
      const observer = new ResizeObserver(draw);
      observer.observe(histogramCanvas);
      observer.observe(zinggCanvas);
    } else window.addEventListener("resize", draw);

    update([]);
    return { update };
  };
})();
