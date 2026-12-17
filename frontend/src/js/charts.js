/*
 * Thin layer over uPlot (line charts) plus two small SVG figures (sparkline,
 * donut). Colours come from the --kora-chart-* tokens: a validated categorical
 * order, assigned by series position and never cycled. Text never wears a series
 * colour; series identity is carried by keys and legends. Labels are untrusted
 * data: they are always inserted with textContent.
 */
import uPlot from "uplot";
import { formatCompact, formatDate, formatNumber } from "./format.js";

const SVG_NS = "http://www.w3.org/2000/svg";
export const MAX_SERIES = 6;
const LINE_HEIGHT = 260;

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

function token(name, scope) {
  return getComputedStyle(scope).getPropertyValue(name).trim();
}

/* Series i uses slot i + 1; beyond the validated slots the caller folds into "other". */
export function seriesClass(index) {
  return index < MAX_SERIES ? `kora-series-${index + 1}` : "kora-series-other";
}

function withAlpha(hex, alpha) {
  const digits = hex.replace("#", "");
  const full = digits.length === 3 ? [...digits].map((d) => d + d).join("") : digits;
  const [r, g, b] = [0, 2, 4].map((i) => Number.parseInt(full.slice(i, i + 2), 16));
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/* A line key (short stroke of the series colour) followed by text. */
export function keyed(index, text, className = "kora-key-row") {
  const row = element("span", className);
  row.append(element("span", `kora-line-key ${seriesClass(index)}`), element("span", "", text));
  return row;
}

export function sparkline(values, label) {
  const max = Math.max(...values, 0);
  const step = values.length > 1 ? 100 / (values.length - 1) : 100;
  const points = values.map((v, i) => `${(i * step).toFixed(2)},${(30 - (max ? (v / max) * 28 : 0)).toFixed(2)}`);
  const figure = svg("svg", {
    class: "kora-sparkline",
    viewBox: "0 0 100 32",
    preserveAspectRatio: "none",
    role: "img",
    "aria-label": label,
  });
  figure.append(
    svg("polyline", { points: points.join(" "), fill: "none", "vector-effect": "non-scaling-stroke" }),
  );
  return figure;
}

/* Donut of segments [{label, value}], 2-unit surface gap between segments. */
export function donut(segments, total, centerLabel) {
  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const gap = segments.length > 1 ? 1.5 : 0;
  const figure = svg("svg", { class: "kora-donut", viewBox: "0 0 120 120" });
  const ring = svg("g", { transform: "rotate(-90 60 60)" });
  const center = svg("text", { x: 60, y: 58, "text-anchor": "middle", class: "kora-donut-value" });
  const caption = svg("text", { x: 60, y: 74, "text-anchor": "middle", class: "kora-donut-caption" });
  const reset = () => {
    center.textContent = formatCompact(total);
    caption.textContent = centerLabel;
  };
  let offset = 0;
  segments.forEach((segment, index) => {
    const length = total ? (segment.value / total) * circumference : 0;
    if (length <= 0) return;
    const arc = svg("circle", {
      cx: 60,
      cy: 60,
      r: radius,
      class: `kora-donut-segment ${segment.other ? "kora-series-other" : seriesClass(index)}`,
      "stroke-dasharray": `${Math.max(length - gap, 0.5)} ${circumference}`,
      "stroke-dashoffset": -offset,
      tabindex: 0,
      role: "img",
      "aria-label": `${segment.label}: ${formatNumber(segment.value)}`,
    });
    const show = () => {
      center.textContent = formatCompact(segment.value);
      caption.textContent = segment.label;
    };
    arc.addEventListener("pointerenter", show);
    arc.addEventListener("focus", show);
    arc.addEventListener("pointerleave", reset);
    arc.addEventListener("blur", reset);
    ring.append(arc);
    offset += length;
  });
  reset();
  figure.append(ring, center, caption);
  return figure;
}

function tooltipContent(tooltip, chart, series, index) {
  const header = element("div", "kora-chart-tooltip-date", formatDate(new Date(chart.data[0][index] * 1000), true));
  const rows = series.map((s, i) => {
    const row = keyed(i, s.label, "kora-chart-tooltip-row");
    row.prepend(element("strong", "", formatNumber(chart.data[i + 1][index])));
    return row;
  });
  tooltip.replaceChildren(header, ...rows);
}

function placeTooltip(tooltip, chart, frame) {
  const { left, top, idx } = chart.cursor;
  if (idx == null || left < 0) {
    tooltip.hidden = true;
    return;
  }
  tooltip.hidden = false;
  const plotLeft = chart.over.offsetLeft;
  const x = plotLeft + left + 12;
  const flip = x + tooltip.offsetWidth > frame.clientWidth;
  tooltip.style.left = `${flip ? plotLeft + left - tooltip.offsetWidth - 12 : x}px`;
  tooltip.style.top = `${Math.max(chart.over.offsetTop + top - tooltip.offsetHeight / 2, 0)}px`;
}

function axis(scope, format) {
  return {
    stroke: token("--kora-muted", scope),
    grid: { stroke: token("--kora-chart-grid", scope), width: 1 },
    ticks: { show: false },
    font: `12px ${getComputedStyle(scope).fontFamily}`,
    values: (_chart, splits) => splits.map(format),
  };
}

/* Multi-series line chart: 2px lines, x-only crosshair, one tooltip for every series. */
export function lineChart(frame, dates, series) {
  const scope = frame;
  const tooltip = element("div", "kora-chart-tooltip");
  tooltip.hidden = true;
  tooltip.setAttribute("aria-hidden", "true");
  const x = dates.map((iso) => {
    const [year, month, day] = iso.split("-").map(Number);
    return new Date(year, month - 1, day).getTime() / 1000;
  });
  const options = {
    width: frame.clientWidth || 600,
    height: LINE_HEIGHT,
    legend: { show: false },
    padding: [8, 24, 0, 0], // room for the last date label
    cursor: {
      y: false,
      drag: { x: false, y: false },
      points: { size: 8, width: 2, stroke: token("--kora-surface", scope) },
    },
    scales: { x: { time: true }, y: { range: (_c, _min, max) => [0, max > 0 ? max * 1.1 : 1] } },
    axes: [
      axis(scope, (seconds) => formatDate(new Date(seconds * 1000))),
      { ...axis(scope, formatCompact), size: 48 },
    ],
    series: [
      {},
      ...series.map((s, i) => {
        const color = token(`--kora-chart-${i + 1}`, scope);
        return {
          label: s.label,
          stroke: color,
          width: 2,
          fill: series.length === 1 ? withAlpha(color, 0.1) : undefined,
          points: { show: false },
        };
      }),
    ],
    hooks: {
      setCursor: [
        (chart) => {
          if (chart.cursor.idx != null) tooltipContent(tooltip, chart, series, chart.cursor.idx);
          placeTooltip(tooltip, chart, frame);
        },
      ],
    },
  };
  const chart = new uPlot(options, [x, ...series.map((s) => s.values)], frame);
  frame.append(tooltip);
  const observer = new ResizeObserver(() => {
    if (frame.clientWidth) chart.setSize({ width: frame.clientWidth, height: LINE_HEIGHT });
  });
  observer.observe(frame);
  return {
    destroy() {
      observer.disconnect();
      chart.destroy();
      tooltip.remove();
    },
  };
}
