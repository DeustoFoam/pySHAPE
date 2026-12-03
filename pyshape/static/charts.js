"use strict";

// Charts of the results, shared by the Batch and Scan pages: the distribution of one result
// over the analysed particles (a histogram, split by grain class, and its cumulative curve
// with D10, D50 and D90) and the Zingg diagram (S/I across, I/L up, as in Angelidakis et al., 2022, Fig. 6) with the form classes of
// Angelidakis et al. (2022) or Zingg (1935). Plain <canvas>, no libraries, so the pages also
// work offline; every chart can be saved as a PNG image. resultCharts.particleZingg draws the
// diagram of one particle (Single particle page). resultCharts.tabs runs the tab bar of the
// results, the same on all three pages.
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
  let exportScale = null;  // pixels per CSS pixel while a chart is drawn for a PNG file

  // --- form classes on the Zingg diagram (x = S/I across, y = I/L up) ------------------

  // Zingg's (1935) four classes, in his order, with light tints for their regions.
  const CLASSES = [
    { key: "flat", name: "Flat", tint: "#e4f3e4" },
    { key: "compact", name: "Compact", tint: "#f8e2e2" },
    { key: "bladed", name: "Bladed", tint: "#faf3cf" },
    { key: "elongated", name: "Elongated", tint: "#e5e6f8" },
  ];
  const SCHEMES = { angelidakis: "Angelidakis et al. (2022)", zingg: "Zingg (1935)" };
  const LIMIT = 0.2;  // Angelidakis et al. (2022): flatness or elongation above it

  // Their flatness and elongation (Eq. 5) at x = S/I, y = I/L (with L = 1: I = y, S = xy).
  function indices(x, y) {
    if (x + y <= 0) return { flatness: 1, elongation: 1 };
    const xy = x * y;
    return { flatness: y / (x + y) - xy / (1 + xy), elongation: x / (x + y) - xy / (1 + xy) };
  }

  // As pyshape.form.form_class: a value on a boundary counts as compact.
  function classify(x, y, scheme) {
    let flat, elongated;
    if (scheme === "zingg") { flat = x < ZINGG; elongated = y < ZINGG; } else {
      const i = indices(x, y);
      flat = i.flatness > LIMIT; elongated = i.elongation > LIMIT;
    }
    return flat && elongated ? "bladed" : flat ? "flat" : elongated ? "elongated" : "compact";
  }

  // Where the elongation of Angelidakis et al. is 0.2: for each S/I, the I/L at which it falls
  // to 0.2 (it decreases as I/L grows). The flatness line is its mirror image in the diagonal.
  const FLAT_LINE = (() => {
    const line = [[0, 0]];
    for (let k = 1; k <= 200; k++) {
      const x = k / 200;
      let lo = 0, hi = 1;
      for (let n = 0; n < 40; n++) {
        const mid = (lo + hi) / 2;
        if (indices(x, mid).elongation > LIMIT) lo = mid; else hi = mid;
      }
      line.push([x, (lo + hi) / 2]);
    }
    return line;
  })();

  // Where each class is named: Angelidakis' bladed region is the lens along the diagonal.
  const labelSpot = (key, scheme) => ({
    flat: [0, 1], compact: [1, 1], elongated: [1, 0],
    bladed: scheme === "zingg" ? [0, 0] : [0.33, 0.33],
  }[key]);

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

  // --- cumulative curve ----------------------------------------------------------------

  // (value, cumulative share) of `rows` sorted by the result, weighted by number or volume.
  // Each particle sits at the middle of its own step (Hazen's plotting position): the share
  // below it plus half its own weight. By number, D50 is then the median (the middle value,
  // or the mean of the two middle values), and the curve through these points passes through
  // every D value it marks.
  function cumulative(rows, key, byVolume) {
    const pairs = rows.map((p) => [p.values[key], byVolume ? p.values.volume : 1])
      .filter(([v, w]) => Number.isFinite(v) && Number.isFinite(w) && w > 0)
      .sort((a, b) => a[0] - b[0]);
    const total = pairs.reduce((sum, [, w]) => sum + w, 0);
    let below = 0;
    return pairs.map(([v, w]) => {
      const share = (below + w / 2) / total;
      below += w;
      return [v, share];
    });
  }

  // The value below which a share `q` lies, interpolated along the curve (D10: q = 0.1);
  // the smallest or largest value outside the first and last points.
  function percentile(curve, q) {
    if (!curve.length) return NaN;
    if (q <= curve[0][1]) return curve[0][0];
    for (let i = 1; i < curve.length; i++) {
      if (curve[i][1] >= q) {
        const [v0, f0] = curve[i - 1], [v1, f1] = curve[i];
        return v0 + ((q - f0) / (f1 - f0)) * (v1 - v0);
      }
    }
    return curve[curve.length - 1][0];
  }

  // --- drawing helpers -----------------------------------------------------------------

  // The canvas sized for its CSS box and the screen; null while it is hidden.
  function prepare(canvas) {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return null;
    const ratio = exportScale || window.devicePixelRatio || 1;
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
    ctx.lineWidth = 4;
    ctx.lineJoin = "round";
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

  // The Zingg diagram on a prepared canvas: the regions of `scheme` (tinted), its class
  // boundaries, with `both` also the other scheme's (dashed), and `points` ({ x, y, color,
  // shape }). `counts` (class -> number) adds the counts to the region names. Returns the
  // geometry, for the pointer.
  function zinggDiagram(ctx, w, h, { scheme, both = false, points = [], counts = null,
    countText = (n) => String(n), hover = null, radius = 4 }) {
    const left = 58, bottom = 48, top = 14, right = 16;
    const size = Math.min(w - left - right, h - top - bottom);
    const plot = { x0: left, x1: left + size, y0: top, y1: top + size };
    const X = (v) => plot.x0 + v * size, Y = (v) => plot.y1 - v * size;
    const tint = Object.fromEntries(CLASSES.map((c) => [c.key, c.tint]));
    const cells = 100, cell = size / cells;
    for (let i = 0; i < cells; i++) {
      for (let j = 0; j < cells; j++) {
        ctx.fillStyle = tint[classify((i + 0.5) / cells, (j + 0.5) / cells, scheme)];
        ctx.fillRect(plot.x0 + i * cell, plot.y1 - (j + 1) * cell, cell + 0.6, cell + 0.6);
      }
    }
    ctx.lineWidth = 1;
    ctx.strokeStyle = "rgba(32, 51, 74, 0.08)";
    for (const v of [0.2, 0.4, 0.6, 0.8]) {
      ctx.beginPath();
      ctx.moveTo(Math.round(X(v)) + 0.5, plot.y0); ctx.lineTo(Math.round(X(v)) + 0.5, plot.y1);
      ctx.moveTo(plot.x0, Math.round(Y(v)) + 0.5); ctx.lineTo(plot.x1, Math.round(Y(v)) + 0.5);
      ctx.stroke();
    }
    ctx.strokeStyle = AXIS;
    ctx.strokeRect(plot.x0 + 0.5, plot.y0 + 0.5, size - 1, size - 1);
    const lines = (which) => {
      ctx.beginPath();
      if (which === "zingg") {
        ctx.moveTo(X(ZINGG), plot.y0); ctx.lineTo(X(ZINGG), plot.y1);
        ctx.moveTo(plot.x0, Y(ZINGG)); ctx.lineTo(plot.x1, Y(ZINGG));
      } else {
        FLAT_LINE.forEach(([x, y], k) => (k ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))));
        FLAT_LINE.forEach(([x, y], k) => (k ? ctx.lineTo(X(y), Y(x)) : ctx.moveTo(X(y), Y(x))));
      }
      ctx.stroke();
    };
    ctx.lineWidth = 1.75;
    ctx.strokeStyle = INK;
    lines(scheme);
    if (both) {
      ctx.lineWidth = 1.25;
      ctx.strokeStyle = MUTED;
      ctx.setLineDash([5, 4]);
      lines(scheme === "zingg" ? "angelidakis" : "zingg");
      ctx.setLineDash([]);
    }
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
    if (scheme === "zingg" || both) {
      ctx.font = BOLD;
      ctx.fillStyle = INK;
      ctx.fillText("⅔", plot.x0 - 7, Y(ZINGG));
      ctx.textAlign = "center";
      ctx.textBaseline = "alphabetic";
      ctx.fillText("⅔", X(ZINGG), plot.y1 + 17);
      ctx.font = FONT;
    }
    ctx.fillStyle = INK;
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.fillText("S/I (short / intermediate)", (plot.x0 + plot.x1) / 2, h - 8);
    ctx.save();
    ctx.translate(14, (plot.y0 + plot.y1) / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillText("I/L (intermediate / long)", 0, 0);
    ctx.restore();
    ctx.font = FONT;
    for (const q of points) point(ctx, q.shape || "circle", X(q.x), Y(q.y), radius, q.color || SERIES);
    // the classes, named in their regions with their counts, over the points (halo keeps them legible)
    for (const c of CLASSES) {
      const [sx, sy] = labelSpot(c.key, scheme);
      const x = sx === 1 ? plot.x1 - 6 : sx === 0 ? plot.x0 + 6 : X(sx);
      const y = sy === 1 ? plot.y0 + 16 : sy === 0 ? plot.y1 - (counts ? 22 : 8) : Y(sy);
      ctx.textAlign = sx === 1 ? "right" : sx === 0 ? "left" : "center";
      ctx.textBaseline = "alphabetic";
      ctx.font = BOLD;
      ctx.fillStyle = INK;
      haloText(ctx, c.name, x, y);
      if (counts) {
        ctx.font = FONT;
        ctx.fillStyle = MUTED;
        haloText(ctx, countText(counts[c.key] || 0), x, y + 14);
      }
    }
    ctx.font = FONT;
    if (hover !== null && points[hover]) {
      const q = points[hover];
      markPath(ctx, q.shape || "circle", X(q.x), Y(q.y), radius + 3.5);
      ctx.lineWidth = 2;
      ctx.strokeStyle = INK;
      ctx.stroke();
    }
    return { X, Y, plot };
  }

  // A chart drawn again at 3 pixels per CSS pixel on white, saved as a PNG file.
  function savePng(canvas, drawChart, name) {
    exportScale = 3;
    drawChart();
    const out = document.createElement("canvas");
    out.width = canvas.width; out.height = canvas.height;
    const c = out.getContext("2d");
    c.fillStyle = SURFACE;
    c.fillRect(0, 0, out.width, out.height);
    c.drawImage(canvas, 0, 0);
    exportScale = null;
    drawChart();
    out.toBlob((blob) => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `${name}.png`;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    }, "image/png");
  }

  // The Zingg diagram of one particle (Single particle page): both classifications.
  function particleZingg(canvas, readout, metrics) {
    // Unavailable values (null, e.g. a failed ellipsoid fit) are left out: Number(null) is 0,
    // which would draw the particle at S/I = I/L = 0.
    const values = Object.fromEntries((metrics || [])
      .filter((m) => m.value !== null && m.value !== undefined).map((m) => [m.key, m.value]));
    const drawIt = () => {
      const view = prepare(canvas);
      if (!view) return;
      const { ctx, w, h } = view;
      const x = Number(values.zingg_SI), y = Number(values.zingg_IL);
      if (!Number.isFinite(x) || !Number.isFinite(y)) {
        message(ctx, w, h, "No principal dimensions S, I, L.");
        return;
      }
      zinggDiagram(ctx, w, h, { scheme: "angelidakis", both: true, radius: 6,
        points: [{ x: Math.max(0, Math.min(1, x)), y: Math.max(0, Math.min(1, y)) }] });
    };
    drawIt();
    const x = Number(values.zingg_SI), y = Number(values.zingg_IL);
    const name = (scheme) => CLASSES.find((c) => c.key === classify(x, y, scheme)).name.toLowerCase();
    const text = Number.isFinite(x) && Number.isFinite(y)
      ? `S/I ${fmt(x, 3)}, I/L ${fmt(y, 3)}: ${name("angelidakis")} by ${SCHEMES.angelidakis} `
        + `(solid lines, tinted regions), ${name("zingg")} by ${SCHEMES.zingg} (dashed lines).`
      : "";
    readout.textContent = text;
    canvas.setAttribute("aria-label", `Zingg diagram of the particle. ${text}`);
    return { draw: drawIt, save: () => savePng(canvas, drawIt, "pyshape_zingg_particle") };
  }

  // The tab bar of the results (role=tablist), the same on every page: each tab's
  // aria-controls names its panel. The first tab (the table) is always usable; enable(false)
  // disables the others and goes back to the first. onSelect(tab) runs after a tab is shown.
  function tabs(container, onSelect = () => {}) {
    const all = [...container.querySelectorAll("[role=tab]")];
    const panel = (tab) => document.getElementById(tab.getAttribute("aria-controls"));

    function select(tab, focus = false) {
      for (const t of all) {
        const on = t === tab;
        t.setAttribute("aria-selected", String(on));
        t.tabIndex = on ? 0 : -1;
        panel(t).hidden = !on;
      }
      if (focus) tab.focus();
      onSelect(tab);
    }

    function enable(has) {
      for (const tab of all.slice(1)) tab.disabled = !has;
      if (!has && all[0].getAttribute("aria-selected") !== "true") select(all[0]);
    }

    for (const tab of all) {
      tab.addEventListener("click", () => select(tab));
      tab.addEventListener("keydown", (event) => {
        const usable = all.filter((t) => !t.disabled);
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
    return { select, enable };
  }

  function make({ noun = "particles", one = "particle", color = () => SERIES,
    order = (names) => names, classification = () => "angelidakis" } = {}) {
    const $ = (id) => document.getElementById(id);
    const resultTabs = tabs($("result-tabs"), () => draw());
    const metricSelect = $("result-metric");
    const binsSelect = $("result-bins");
    const histogramCanvas = $("result-histogram");
    const cumulativeCanvas = $("result-cumulative");
    const weightSelect = $("result-weight");
    const zinggCanvas = $("result-zingg");
    const schemeSelect = $("result-classification");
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

    // --- data ----------------------------------------------------------------------------

    function update(list) {
      const known = new Map();
      particles = list.map((particle) => {
        const values = {};
        for (const m of particle.metrics || []) {
          if (SKIP.has(m.key)) continue;
          // "input_units" (as-is units, CSV-safe in the API) reads as "input units" in the charts
          const unit = (m.unit || "").replace(/input_units/g, "input units");
          if (!known.has(m.key)) known.set(m.key, { key: m.key, label: m.label, unit, group: m.group || "" });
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
      if (schemeSelect) schemeSelect.value = classification();
      colors = groups.map((g, i) => (groups.length > 1 || g ? color(g, i) : SERIES));
      hoverBin = hoverPoint = null;
      fillMetrics();
      resultTabs.enable(particles.length > 0);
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
      const byVolume = weightSelect && weightSelect.value === "volume";
      caption.textContent += `; D10, D50, D90 by ${byVolume ? "volume" : "number"}`;
      const head = ["", "n", "Mean", "SD", "Min", "D10", "D50", "D90", "Max"];
      const line = (name, list) => {
        const s = summary(list.map((p) => p.values[meta.key]));
        const curve = cumulative(list, meta.key, byVolume);
        return cellRow([name, String(s.n), fmt(s.mean), fmt(s.sd), fmt(s.min),
          ...[0.1, 0.5, 0.9].map((q) => fmt(percentile(curve, q))), fmt(s.max)]);
      };
      const body = groups.length > 1
        ? [...groups.map((g) => line(g || "no class", rows.filter((p) => p.group === g))), line("All", rows)]
        : [line(`All ${noun}`, rows)];
      const thead = document.createElement("thead");
      thead.append(cellRow(head, true));
      const tbody = document.createElement("tbody");
      tbody.append(...body.filter((row) => row.cells[1].textContent !== "0"));
      table.replaceChildren(caption, thead, tbody);
      renderCumulativeText(data);
      const top = totals.indexOf(Math.max(...totals));
      const missing = particles.length - rows.length;
      histogramCanvas.setAttribute("aria-label", `Histogram of ${caption.textContent}: ${rows.length} `
        + `${plural(rows.length)} in ${bins.count} bins of ${fmt(bins.step)}${unitText(meta.unit)} from `
        + `${fmt(bins.start)} to ${fmt(bins.end)}; the fullest bin is ${binText(data, top)}`);
      $("result-histogram-readout").textContent = `${bins.count} bins of ${fmt(bins.step)}${unitText(meta.unit)}`
        + (missing ? `; ${missing} ${plural(missing)} without this result left out` : "")
        + ". Hover over a bar, or focus the chart and use the arrow keys, for its range and count.";
    }

    // --- cumulative curve --------------------------------------------------------------------

    function cumulativeData() {
      const data = histogramData();
      if (!data) return null;
      const byVolume = weightSelect && weightSelect.value === "volume";
      const all = cumulative(data.rows, data.meta.key, byVolume);
      const series = groups.length > 1
        ? groups.map((g) => cumulative(data.rows.filter((p) => p.group === g), data.meta.key, byVolume)) : [];
      const d = [0.1, 0.5, 0.9].map((q) => percentile(all, q));
      return { ...data, all, series, byVolume, d };
    }

    function renderCumulativeText(data) {
      if (!cumulativeCanvas) return;
      const c = cumulativeData();
      if (!c || !c.all.length) {
        cumulativeCanvas.setAttribute("aria-label", "Cumulative curve: no results.");
        $("result-cumulative-readout").textContent = c ? "No particle has a volume to weight by." : "";
        return;
      }
      const u = unitText(data.meta.unit);
      const text = `D10 ${fmt(c.d[0])}${u}, D50 ${fmt(c.d[1])}${u}, D90 ${fmt(c.d[2])}${u} `
        + `(by ${c.byVolume ? "volume" : "number"}, ${c.all.length} ${plural(c.all.length)})`;
      cumulativeCanvas.setAttribute("aria-label", `Cumulative curve of ${data.meta.label}: ${text}.`);
      $("result-cumulative-readout").textContent = `Share of the ${noun} below each value, by `
        + `${c.byVolume ? "volume (mass for one density, as in a sieve analysis)" : "number"}: ${text}.`;
    }

    function drawCumulative() {
      if (!cumulativeCanvas) return;
      const view = prepare(cumulativeCanvas);
      if (!view) return;
      const { ctx, w, h } = view;
      const c = cumulativeData();
      if (!c || !c.all.length) { message(ctx, w, h, c ? "No volume to weight by." : `No ${one} has this result.`); return; }
      const { meta, bins } = c;
      const left = 52;
      const plot = { x0: left, x1: w - 16, y0: 14, y1: h - 48 };
      const X = (v) => plot.x0 + ((v - bins.start) / (bins.end - bins.start)) * (plot.x1 - plot.x0);
      const Y = (f) => plot.y1 - f * (plot.y1 - plot.y0);
      ctx.lineWidth = 1;
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      for (let k = 0; k <= 5; k++) {
        const py = Math.round(Y(k / 5)) + 0.5;
        ctx.strokeStyle = k ? GRID : AXIS;
        ctx.beginPath(); ctx.moveTo(plot.x0, py); ctx.lineTo(plot.x1, py); ctx.stroke();
        ctx.fillStyle = MUTED;
        ctx.fillText(`${k * 20} %`, plot.x0 - 6, py);
      }
      // Straight lines through the points, from 0 % at the smallest value to 100 % at the
      // largest: the line that percentile() reads the D values from.
      const curveLine = (curve, colorOf, width) => {
        ctx.beginPath();
        ctx.moveTo(X(curve[0][0]), Y(0));
        for (const [v, f] of curve) ctx.lineTo(X(v), Y(f));
        ctx.lineTo(X(curve[curve.length - 1][0]), Y(1));
        ctx.lineWidth = width;
        ctx.strokeStyle = colorOf;
        ctx.stroke();
      };
      c.series.forEach((curve, i) => curveLine(curve, colors[i], 1.5));
      curveLine(c.all, c.series.length ? INK : SERIES, 2);
      // D10, D50, D90 of all the particles
      ctx.setLineDash([4, 3]);
      ctx.lineWidth = 1;
      ctx.font = FONT;
      ["D10", "D50", "D90"].forEach((name, i) => {
        const v = c.d[i], f = [0.1, 0.5, 0.9][i];
        if (!Number.isFinite(v)) return;
        ctx.strokeStyle = MUTED;
        ctx.beginPath();
        ctx.moveTo(plot.x0, Y(f)); ctx.lineTo(X(v), Y(f)); ctx.lineTo(X(v), plot.y1);
        ctx.stroke();
        ctx.fillStyle = INK;
        ctx.textAlign = X(v) > (plot.x0 + plot.x1) / 2 ? "right" : "left";
        ctx.textBaseline = "bottom";
        haloText(ctx, `${name} ${fmt(v, 3)}`, X(v) + (ctx.textAlign === "left" ? 4 : -4), Y(f) - 2);
      });
      ctx.setLineDash([]);
      // value axis, as the histogram's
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
      ctx.fillText(`Cumulative share by ${c.byVolume ? "volume" : "number"}`, 0, 0);
      ctx.restore();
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
    for (const control of [metricSelect, binsSelect, weightSelect].filter(Boolean)) {
      control.addEventListener("change", () => {
        hoverBin = null; renderHistogramText(); drawHistogram(); drawCumulative();
      });
    }

    // --- Zingg diagram -------------------------------------------------------------------

    const scheme = () => (schemeSelect && schemeSelect.value) || classification();
    const className = (key) => CLASSES.find((c) => c.key === key).name;

    function zinggPoints() {
      return particles.filter((p) => p.values.zingg_IL !== undefined && p.values.zingg_SI !== undefined)
        .map((p) => {
          const x = Math.max(0, Math.min(1, p.values.zingg_SI)), y = Math.max(0, Math.min(1, p.values.zingg_IL));
          return { p, x, y, cls: classify(p.values.zingg_SI, p.values.zingg_IL, scheme()) };
        });
    }

    function pointText({ p, x, y, cls }) {
      return `${p.name}${p.group ? ` (${p.group})` : ""}: S/I ${fmt(x, 3)}, I/L ${fmt(y, 3)}, `
        + `${className(cls).toLowerCase()} (${SCHEMES[scheme()]}).`;
    }

    function renderZinggText() {
      legend($("result-zingg-legend"), (i) => shapeOf(i));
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
      caption.textContent = `${noun[0].toUpperCase()}${noun.slice(1)} per form class, ${SCHEMES[scheme()]}`;
      const several = groups.length > 1;
      const thead = document.createElement("thead");
      thead.append(cellRow(["Form class", "Number", "Share", ...(several ? groups.map((g) => g || "no class") : [])], true));
      const tbody = document.createElement("tbody");
      for (const c of CLASSES) {
        const inClass = points.filter((q) => q.cls === c.key);
        tbody.append(cellRow([c.name, String(inClass.length),
          `${Math.round((100 * inClass.length) / points.length)} %`,
          ...(several ? groups.map((g) => String(inClass.filter((q) => q.p.group === g).length)) : [])]));
      }
      table.replaceChildren(caption, thead, tbody);
      const counts = CLASSES.map((c) => `${points.filter((q) => q.cls === c.key).length} ${c.name.toLowerCase()}`);
      zinggCanvas.setAttribute("aria-label", `Zingg diagram of ${points.length} ${plural(points.length)}, `
        + `S/I across and I/L up, form classes of ${SCHEMES[scheme()]}: ${counts.join(", ")}.`);
      const missing = particles.length - points.length;
      $("result-zingg-readout").textContent = (missing ? `${missing} ${plural(missing)} without principal `
        + "dimensions left out. " : "") + "Hover over a point, or focus the chart and use the arrow keys, "
        + `for the ${one}, its ratios and its class.`;
    }

    function drawZingg() {
      const view = prepare(zinggCanvas);
      if (!view) return;
      const { ctx, w, h } = view;
      const points = zinggPoints();
      if (!points.length) { message(ctx, w, h, `No ${one} has the principal dimensions S, I, L.`); return; }
      const counts = Object.fromEntries(CLASSES.map((c) => [c.key, points.filter((q) => q.cls === c.key).length]));
      const marks = points.map((q) => ({ x: q.x, y: q.y, color: colors[groupIndex(q.p)], shape: shapeOf(groupIndex(q.p)) }));
      const geometry = zinggDiagram(ctx, w, h, { scheme: scheme(), points: marks, counts,
        countText: (n) => `${n} ${plural(n)}`, hover: hoverPoint, radius: points.length > 500 ? 3 : 4 });
      zinggGeometry = { ...geometry, points };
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
      if (!$("result-panel-histogram").hidden) { drawHistogram(); drawCumulative(); }
      if (!$("result-panel-zingg").hidden) drawZingg();
    }

    if (schemeSelect) {
      schemeSelect.addEventListener("change", () => { hoverPoint = null; renderZinggText(); drawZingg(); });
    }
    // PNG buttons: <button data-save="result-histogram"> etc.
    const savers = {
      "result-histogram": [drawHistogram, () => `pyshape_histogram_${metricSelect.value}`],
      "result-cumulative": [drawCumulative, () => `pyshape_cumulative_${metricSelect.value}`],
      "result-zingg": [drawZingg, () => `pyshape_zingg_${scheme()}`],
    };
    for (const button of document.querySelectorAll("[data-save]")) {
      const [drawChart, name] = savers[button.dataset.save] || [];
      if (drawChart) button.addEventListener("click", () => savePng($(button.dataset.save), drawChart, name()));
    }

    if (window.ResizeObserver) {  // also when a tab shows its panel
      const observer = new ResizeObserver(draw);
      for (const canvas of [histogramCanvas, cumulativeCanvas, zinggCanvas]) if (canvas) observer.observe(canvas);
    } else window.addEventListener("resize", draw);

    update([]);
    return { update };
  }

  make.particleZingg = particleZingg;
  make.tabs = tabs;
  // For tests (tests/charts_test.html): the functions the charts use.
  make.classify = classify;
  make.cumulative = cumulative;
  make.percentile = percentile;
  return make;
})();
