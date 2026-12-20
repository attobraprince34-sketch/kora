/*
 * Dashboard figures, drawn without a chart library: stacked columns for the
 * period's series, a solid ring for distributions, a filled area for KPI trends.
 * Bars are HTML elements sized through the CSSOM (CSP-safe), so their rounded
 * ends stay crisp at any width. Colours come from the --kora-chart-* tokens (the
 * accent, green, red and accent shades, by series position, never cycled); text
 * never wears a series colour, identity is carried by keys and legends. Every
 * mark is focusable and announces its value; a read-out line above the plot
 * shows the hovered or focused one. Labels are untrusted data: always inserted with textContent.
 */
import { formatCompact, formatDay, formatNumber } from "./format.js";

const SVG_NS = "http://www.w3.org/2000/svg";
export const MAX_SERIES = 5;
const MAX_COLUMNS = 12;
const RING_GAP = 0.6; /* share of the ring left empty between two segments */

export function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function svg(tag, attributes = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, String(value));
  return node;
}

/* Series i uses slot i + 1; beyond the slots the caller folds into "other". */
export function seriesClass(index) {
  return index < MAX_SERIES ? `kora-series-${index + 1}` : "kora-series-other";
}

/* A line key (short stroke of the series colour) followed by text. */
export function keyed(index, text, className = "kora-key-row") {
  const row = element("span", className);
  row.append(element("span", `kora-line-key ${seriesClass(index)}`), element("span", "", text));
  return row;
}

function focusable(node, label) {
  node.tabIndex = 0;
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", label);
  return node;
}

/* The KPI trend as a soft filled area under a smooth edge: daily means over at most 12 spans. */
export function area(series, label) {
  const size = Math.max(Math.ceil(series.length / MAX_COLUMNS), 1);
  const values = [];
  for (let start = 0; start < series.length; start += size) {
    const chunk = series.slice(start, start + size);
    values.push(chunk.reduce((sum, v) => sum + v, 0) / chunk.length);
  }
  const width = 100;
  const height = 32;
  const max = Math.max(...values, 0);
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const points = values.map((value, i) => [i * step, height - (max ? (value / max) * (height - 3) : 0) - 1]);
  if (points.length === 1) points.push([width, points[0][1]]);
  let edge = `M${points[0][0]},${points[0][1]}`;
  for (let i = 1; i < points.length; i += 1) {
    const [x0, y0] = points[i - 1];
    const [x1, y1] = points[i];
    const middle = (x0 + x1) / 2;
    edge += ` C${middle},${y0} ${middle},${y1} ${x1},${y1}`;
  }
  const figure = svg("svg", { class: "kora-area", viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: "none" });
  figure.setAttribute("role", "img");
  figure.setAttribute("aria-label", label);
  figure.append(
    svg("path", { class: "kora-area__fill", d: `${edge} L${width},${height} L0,${height} Z` }),
    svg("path", { class: "kora-area__edge", d: edge, "vector-effect": "non-scaling-stroke" }),
  );
  return figure;
}

/* Sums consecutive days into at most `limit` buckets; each keeps its first and last date. */
export function bucket(dates, series, limit = MAX_COLUMNS) {
  const size = Math.max(Math.ceil(dates.length / limit), 1);
  const buckets = [];
  for (let start = 0; start < dates.length; start += size) {
    const end = Math.min(start + size, dates.length);
    buckets.push({
      from: dates[start],
      to: dates[end - 1],
      values: series.map((s) => s.values.slice(start, end).reduce((sum, v) => sum + v, 0)),
    });
  }
  return buckets;
}

function bucketLabel(entry) {
  return entry.from === entry.to ? formatDay(entry.from, true) : `${formatDay(entry.from)} – ${formatDay(entry.to, true)}`;
}

/* Round steps for the value axis: 0, step, 2 step… up to the first one above max. */
function scale(max) {
  if (max <= 0) return { top: 1, steps: [0, 1] };
  const rough = max / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= rough);
  const top = Math.ceil(max / step) * step;
  const steps = [];
  for (let value = 0; value <= top + step / 2; value += step) steps.push(value);
  return { top, steps };
}

/*
 * Stacked columns: one solid bar per bucket of days, split by series (first
 * series at the bottom), over a light value grid. The read-out shows the total,
 * or the hovered bucket's values.
 */
export function columns(series, dates) {
  const buckets = bucket(dates, series);
  const sums = buckets.map((entry) => entry.values.reduce((sum, v) => sum + v, 0));
  const max = Math.max(...sums, 0);
  const { top, steps } = scale(max);
  const total = series.reduce((sum, s) => sum + s.values.reduce((a, v) => a + v, 0), 0);
  const readout = element("p", "kora-readout");
  readout.setAttribute("aria-hidden", "true");
  const resting = () => {
    readout.replaceChildren(element("strong", "", formatNumber(total)), element("span", "", ""));
  };
  resting();

  const grid = element("div", "kora-columns__grid");
  grid.setAttribute("aria-hidden", "true");
  for (const value of [...steps].reverse()) {
    const line = element("div", "kora-columns__line");
    line.append(element("span", "", formatCompact(value)));
    grid.append(line);
  }
  const plot = element("div", "kora-columns");
  buckets.forEach((entry, position) => {
    const column = element("div", "kora-columns__col");
    const parts = series.map((s, i) => `${s.label} ${formatNumber(entry.values[i])}`).join(", ");
    focusable(column, `${bucketLabel(entry)}: ${parts}`);
    const stack = element("span", "kora-columns__stack");
    stack.style.blockSize = `${top ? Math.max((sums[position] / top) * 100, 1) : 1}%`;
    entry.values.forEach((value, i) => {
      if (!value) return;
      const part = element("span", `kora-columns__part ${seriesClass(i)}`);
      part.style.flexGrow = String(value);
      stack.append(part);
    });
    column.append(stack);
    const show = () => {
      column.classList.add("is-active");
      readout.replaceChildren(element("strong", "", parts), element("span", "", bucketLabel(entry)));
    };
    const hide = () => {
      column.classList.remove("is-active");
      resting();
    };
    column.addEventListener("pointerenter", show);
    column.addEventListener("focus", show);
    column.addEventListener("pointerleave", hide);
    column.addEventListener("blur", hide);
    plot.append(column);
  });
  const axis = element("div", "kora-columns__axis");
  axis.setAttribute("aria-hidden", "true");
  const labelled = new Set([0, Math.floor((buckets.length - 1) / 2), buckets.length - 1]);
  buckets.forEach((entry, index) => axis.append(element("span", "", labelled.has(index) ? formatDay(entry.from) : "")));

  const frame = element("div", "kora-columns__frame");
  frame.append(grid, plot);
  const figure = element("div", "kora-columns-figure");
  figure.append(readout, frame, axis);
  return figure;
}

/*
 * A solid ring: one thick arc per segment, by its share of the total, with a
 * small gap between arcs; the total sits in the middle. Hovering or focusing a
 * legend row brings its arc forward and dims the others.
 */
export function donut(segments, total) {
  const figure = svg("svg", { class: "kora-donut", viewBox: "0 0 120 120" });
  figure.setAttribute("role", "img");
  figure.setAttribute("aria-label", segments.map((s) => `${s.label}: ${formatNumber(s.value)}`).join(", "));
  figure.append(svg("circle", { class: "kora-donut__track", cx: 60, cy: 60, r: 48, pathLength: 100 }));
  const shown = segments.filter((segment) => segment.value > 0).length;
  let offset = 0;
  segments.forEach((segment, index) => {
    if (!segment.value) return;
    const share = (segment.value / total) * 100;
    const length = shown > 1 ? Math.max(share - RING_GAP, 0.4) : 100;
    const cls = segment.other ? "kora-series-other" : seriesClass(index);
    const arc = svg("circle", {
      class: `kora-donut__arc ${cls}`,
      cx: 60,
      cy: 60,
      r: 48,
      pathLength: 100,
      "stroke-dasharray": `${length.toFixed(2)} ${(100 - length).toFixed(2)}`,
      "stroke-dashoffset": (25 - offset).toFixed(2),
    });
    arc.dataset.segment = String(index);
    figure.append(arc);
    offset += share;
  });
  const value = svg("text", { x: 60, y: 60, "text-anchor": "middle", "dominant-baseline": "central", class: "kora-donut__value" });
  value.textContent = formatCompact(total);
  // Long units ("17,9 Mio.") get a smaller size so the value stays inside the ring.
  const size = value.textContent.length;
  if (size > 5) value.classList.add(size > 7 ? "kora-donut__value--s" : "kora-donut__value--m");
  figure.append(value);
  return figure;
}

/* Brings one segment's arc forward (index), or all of them back (null). */
export function highlightSegment(figure, index) {
  figure.classList.toggle("is-focused", index !== null);
  for (const arc of figure.querySelectorAll("[data-segment]")) {
    arc.classList.toggle("is-lit", arc.dataset.segment === String(index));
  }
}
