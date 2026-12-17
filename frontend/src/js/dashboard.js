/*
 * Dashboard on the admin index. The page is rendered with skeletons; each widget
 * then fetches its JSON from its own URL (data-kora-widget). The period selector
 * scopes every period-dependent widget; on change, widgets keep their previous
 * render, dimmed, until the new data arrives (no layout jump). Strings come from
 * the server (json_script), already translated.
 */
import { donut, element, keyed, lineChart, seriesClass, sparkline } from "./charts.js";
import {
  formatCompact,
  formatDateTime,
  formatDay,
  formatNumber,
  formatPercent,
  formatRelative,
} from "./format.js";

const STORAGE_KEY = "kora.dashboard.range";

function readStrings() {
  const node = document.getElementById("kora-dashboard-strings");
  return node ? JSON.parse(node.textContent) : {};
}

function link(text, url, className = "") {
  if (!url) return element("span", className, text);
  const anchor = element("a", className, text);
  anchor.href = url;
  return anchor;
}

function emptyState(text) {
  return element("p", "kora-widget-empty", text);
}

function renderKpi(body, data, t) {
  const value = element("p", "kora-kpi-value", formatCompact(data.value));
  if (data.approximate) {
    const badge = element("span", "kora-badge", "≈");
    badge.title = t.estimated;
    value.prepend(badge);
  }
  const parts = [value];
  if (data.series) {
    const delta = element("p", "kora-kpi-delta");
    delta.append(element("span", "kora-kpi-period", `${formatNumber(data.current)} ${t.inPeriod}`));
    if (data.change !== null) {
      const direction = data.change > 0 ? "up" : data.change < 0 ? "down" : "flat";
      const arrow = { up: "↑", down: "↓", flat: "→" }[direction];
      const change = element("span", `kora-delta kora-delta--${direction}`);
      change.append(element("span", "", arrow), ` ${formatPercent(data.change)}`);
      change.title = t.vsPrevious;
      delta.append(change, element("span", "kora-sr-only", ` ${t.vsPrevious}`));
    }
    parts.push(delta, sparkline(data.series, t.trend));
  }
  body.replaceChildren(...parts);
}

function chartTable(dates, series, t) {
  const table = element("table", "kora-chart-table");
  const head = element("tr");
  head.append(element("th", "", t.date), ...series.map((s) => element("th", "", s.label)));
  table.append(element("thead"), element("tbody"));
  table.tHead.append(head);
  dates.forEach((iso, row) => {
    const tr = element("tr");
    tr.append(element("th", "", formatDay(iso, true)));
    tr.append(...series.map((s) => element("td", "", formatNumber(s.values[row]))));
    table.tBodies[0].append(tr);
  });
  return table;
}

function tableToggle(table, t) {
  const button = element("button", "kora-link-button", t.showTable);
  button.type = "button";
  button.setAttribute("aria-expanded", "false");
  table.hidden = true;
  button.addEventListener("click", () => {
    table.hidden = !table.hidden;
    button.setAttribute("aria-expanded", String(!table.hidden));
    button.textContent = table.hidden ? t.showTable : t.hideTable;
  });
  return button;
}

function renderTimeseries(body, data, t, widget) {
  widget.chart?.destroy();
  widget.chart = null;
  const hasRows = data.series.some((s) => s.values.some((v) => v > 0));
  if (!hasRows) {
    body.replaceChildren(emptyState(t.empty));
    return;
  }
  const legend = element("div", "kora-legend");
  if (data.series.length > 1) legend.append(...data.series.map((s, i) => keyed(i, s.label)));
  const frame = element("div", "kora-chart-frame");
  const table = chartTable(data.dates, data.series, t);
  body.replaceChildren(legend, frame, tableToggle(table, t), table);
  widget.chart = lineChart(frame, data.dates, data.series);
}

function renderDistribution(body, data, t) {
  if (!data.total) {
    body.replaceChildren(emptyState(t.empty));
    return;
  }
  const { segments } = data;
  const legend = element("ul", "kora-donut-legend");
  segments.forEach((segment, index) => {
    const item = element("li");
    const key = element("span", `kora-swatch ${segment.other ? "kora-series-other" : seriesClass(index)}`);
    const share = formatPercent((segment.value / data.total) * 100).replace(/^\+/, "");
    item.append(key, element("span", "kora-legend-label", segment.label));
    item.append(element("strong", "", formatNumber(segment.value)), element("span", "kora-legend-share", share));
    legend.append(item);
  });
  const figure = element("div", "kora-donut-wrap");
  figure.append(donut(segments, data.total, t.total), legend);
  body.replaceChildren(figure);
}

function renderTop(body, data, t) {
  if (!data.rows.length) {
    body.replaceChildren(emptyState(t.empty));
    return;
  }
  const max = Math.max(...data.rows.map((row) => row.value));
  const list = element("ol", "kora-top-list");
  for (const row of data.rows) {
    const item = element("li");
    const bar = element("span", "kora-top-bar kora-series-1");
    bar.style.inlineSize = `${Math.max((row.value / max) * 100, 2)}%`;
    const track = element("span", "kora-top-track");
    track.append(bar);
    item.append(link(row.label, row.url, "kora-top-label"), element("strong", "", formatNumber(row.value)), track);
    list.append(item);
  }
  body.replaceChildren(list);
}

function activityItem(entry, t) {
  const item = element("li", `kora-activity-item kora-activity--${entry.action}`);
  item.append(element("span", "kora-activity-icon", { addition: "+", change: "✎", deletion: "×" }[entry.action]));
  item.lastChild.setAttribute("aria-hidden", "true");
  const text = element("div", "kora-activity-text");
  const title = element("p", "kora-activity-title");
  title.append(element("span", "kora-sr-only", `${t[entry.action]}: `), link(entry.object, entry.url));
  const meta = element("p", "kora-activity-meta", `${entry.model} · ${entry.user} · `);
  const time = element("time", "", formatRelative(entry.time));
  time.dateTime = entry.time;
  time.title = formatDateTime(entry.time);
  meta.append(time);
  text.append(title, meta);
  if (entry.message) text.append(element("p", "kora-activity-message", entry.message));
  item.append(text);
  return item;
}

function renderActivity(body, data, t) {
  if (!data.entries.length) {
    body.replaceChildren(emptyState(t.noActivity));
    return;
  }
  const list = element("ul", "kora-activity");
  list.append(...data.entries.map((entry) => activityItem(entry, t)));
  body.replaceChildren(list);
}

const RENDERERS = {
  kpi: renderKpi,
  timeseries: renderTimeseries,
  distribution: renderDistribution,
  top: renderTop,
  activity: renderActivity,
};

function render(widget, t) {
  const { node, payload } = widget;
  const body = node.querySelector("[data-kora-body]");
  const heading = node.querySelector("[data-kora-title]");
  if (heading && payload.data.url) heading.replaceChildren(link(payload.title, payload.data.url));
  RENDERERS[payload.kind](body, payload.data, t, widget);
  const note = node.querySelector("[data-kora-note]");
  if (note) note.hidden = payload.data.ranged !== false;
}

function renderError(widget, t, retry) {
  widget.chart?.destroy();
  widget.chart = null;
  const body = widget.node.querySelector("[data-kora-body]");
  const button = element("button", "kora-link-button", t.retry);
  button.type = "button";
  button.addEventListener("click", retry);
  const message = element("div", "kora-widget-error");
  message.setAttribute("role", "alert");
  message.append(element("p", "", t.error), button);
  body.replaceChildren(message);
}

async function load(widget, t, range) {
  const { node } = widget;
  const token = {};
  widget.token = token;
  node.setAttribute("aria-busy", "true");
  node.classList.toggle("kora-is-refreshing", Boolean(widget.payload));
  const url = new URL(node.dataset.koraWidget, window.location.href);
  if (node.dataset.koraRanged === "true") url.searchParams.set("range", String(range));
  try {
    const response = await fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`HTTP ${response.status} for ${url.pathname}`);
    const payload = await response.json();
    if (widget.token !== token) return;
    widget.payload = payload;
    render(widget, t);
  } catch (error) {
    if (widget.token !== token) return;
    console.error("[kora]", error);
    widget.payload = null;
    renderError(widget, t, () => load(widget, t, range));
  } finally {
    if (widget.token === token) {
      node.setAttribute("aria-busy", "false");
      node.classList.remove("kora-is-refreshing");
    }
  }
}

function storedRange(allowed, fallback) {
  try {
    const value = Number(window.localStorage.getItem(STORAGE_KEY));
    return allowed.includes(value) ? value : fallback;
  } catch {
    return fallback;
  }
}

function onThemeChange(callback) {
  new MutationObserver(callback).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", callback);
}

export function initDashboard() {
  const root = document.querySelector("[data-kora-dashboard]");
  if (!root) return;
  const t = readStrings();
  const buttons = [...root.querySelectorAll("[data-kora-range]")];
  const allowed = buttons.map((button) => Number(button.dataset.koraRange));
  const widgets = [...root.querySelectorAll("[data-kora-widget]")].map((node) => ({ node }));
  let range = storedRange(allowed, Number(root.dataset.koraDefaultRange));
  const select = (value) => {
    range = value;
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.koraRange) === value));
    }
  };
  for (const button of buttons) {
    button.addEventListener("click", () => {
      const value = Number(button.dataset.koraRange);
      if (value === range) return;
      select(value);
      try {
        window.localStorage.setItem(STORAGE_KEY, String(value));
      } catch {
        // Storage may be disabled (private mode): the choice simply is not kept.
      }
      for (const widget of widgets) if (widget.node.dataset.koraRanged === "true") load(widget, t, range);
    });
  }
  select(range);
  for (const widget of widgets) load(widget, t, range);
  onThemeChange(() => {
    for (const widget of widgets) if (widget.chart && widget.payload) render(widget, t);
  });
}
