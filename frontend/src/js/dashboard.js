/*
 * Dashboard on the admin index. The page is rendered with skeletons; each widget
 * then fetches its JSON from its own URL (data-kora-widget). The period selector
 * scopes every period-dependent widget; on change, widgets keep their previous
 * render, dimmed, until the new data arrives (no layout jump). Strings come from
 * the server (json_script), already translated.
 */
import { area, columns, donut, element, highlightSegment, keyed, seriesClass } from "./charts.js";
import { Customizer } from "./dashboard-layout.js";
import { countUp } from "./effects.js";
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

/* Green pill when the count rises, red when it falls; the sign says it too. */
function deltaPill(change, t) {
  const direction = change > 0 ? "up" : change < 0 ? "down" : "flat";
  const pill = element("span", `kora-delta kora-delta--${direction}`);
  pill.textContent = formatPercent(change);
  pill.setAttribute("aria-hidden", "true");
  pill.title = t.vsPrevious;
  return pill;
}

function renderKpi(body, data, t, widget) {
  const value = element("p", "kora-kpi-value");
  const number = element("span", "kora-kpi-number");
  number.setAttribute("aria-hidden", "true");
  countUp(number, data.value, formatCompact, 900, widget.shownValue);
  widget.shownValue = data.value;
  value.append(number, element("span", "kora-sr-only", formatCompact(data.value)));
  if (data.approximate) {
    const badge = element("span", "kora-badge", "≈");
    badge.title = t.estimated;
    value.prepend(badge);
  }
  const head = element("div", "kora-kpi-main");
  head.append(value);
  const parts = [head];
  if (data.change !== null && data.change !== undefined) {
    head.append(deltaPill(data.change, t));
    head.append(element("span", "kora-sr-only", ` ${formatPercent(data.change)} ${t.vsPrevious}`));
  }
  if (data.series) parts.push(area(data.series, `${t.trend}: ${formatNumber(data.current)}`));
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
  const button = element("button", "kora-link-button kora-table-toggle", t.showTable);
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

function renderTimeseries(body, data, t) {
  const hasRows = data.series.some((s) => s.values.some((v) => v > 0));
  if (!hasRows) {
    body.replaceChildren(emptyState(t.empty));
    return;
  }
  const legend = element("div", "kora-legend");
  if (data.series.length > 1) legend.append(...data.series.map((s, i) => keyed(i, s.label)));
  const table = chartTable(data.dates, data.series, t);
  body.replaceChildren(legend, columns(data.series, data.dates), tableToggle(table, t), table);
}

function segmentClass(segment, index) {
  return segment.other ? "kora-series-other" : seriesClass(index);
}

function distributionLegend(data, figure) {
  const legend = element("ul", "kora-donut-legend");
  data.segments.forEach((segment, index) => {
    const item = element("li");
    item.tabIndex = 0;
    const key = element("span", `kora-swatch ${segmentClass(segment, index)}`);
    item.append(key, element("span", "kora-legend-label", segment.label));
    item.append(element("strong", "", formatNumber(segment.value)));
    const light = () => highlightSegment(figure, index);
    const reset = () => highlightSegment(figure, null);
    item.addEventListener("pointerenter", light);
    item.addEventListener("focus", light);
    item.addEventListener("pointerleave", reset);
    item.addEventListener("blur", reset);
    legend.append(item);
  });
  return legend;
}

function renderDistribution(body, data, t) {
  if (!data.total) {
    body.replaceChildren(emptyState(t.empty));
    return;
  }
  const figure = donut(data.segments, data.total);
  const wrap = element("div", "kora-donut-wrap");
  wrap.append(figure, distributionLegend(data, figure));
  body.replaceChildren(wrap);
}

/* Ranked rows: position, label, value and share of the listed total. */
function renderTop(body, data, t) {
  if (!data.rows.length) {
    body.replaceChildren(emptyState(t.empty));
    return;
  }
  const max = Math.max(...data.rows.map((row) => row.value));
  const list = element("ol", "kora-top-list");
  data.rows.forEach((row, index) => {
    const item = element("li");
    const bar = element("span", "kora-top-bar");
    bar.style.inlineSize = `${max ? Math.max((row.value / max) * 100, 2) : 2}%`;
    const track = element("span", "kora-top-track");
    track.append(bar);
    item.append(element("span", "kora-top-rank", String(index + 1)), link(row.label, row.url, "kora-top-label"));
    item.append(element("strong", "", formatNumber(row.value)), track);
    list.append(item);
  });
  body.replaceChildren(list);
}

/* Recent changes: the object (its action read out to screen readers) and when. */
function activityTable(entries, t) {
  const table = element("table", "kora-activity-table");
  table.append(element("tbody"));
  for (const entry of entries) {
    const row = element("tr", `kora-activity--${entry.action}`);
    const what = element("td", "kora-activity-table__object");
    what.append(element("span", "kora-activity-dot"), element("span", "kora-sr-only", `${t[entry.action]}: `), link(entry.object, entry.url));
    const time = element("time", "", formatRelative(entry.time));
    time.dateTime = entry.time;
    time.title = formatDateTime(entry.time);
    const when = element("td", "kora-activity-table__time");
    when.append(time);
    what.title = `${entry.model} · ${entry.user}`;
    row.append(what, when);
    table.tBodies[0].append(row);
  }
  return table;
}

function renderActivity(body, data, t) {
  if (!data.entries.length) {
    body.replaceChildren(emptyState(t.noActivity));
    return;
  }
  body.replaceChildren(activityTable(data.entries, t));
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
  widget.range = range;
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

export function initDashboard() {
  const root = document.querySelector("[data-kora-dashboard]");
  if (!root) return;
  const t = readStrings();
  const buttons = [...root.querySelectorAll("[data-kora-range]")];
  const allowed = buttons.map((button) => Number(button.dataset.koraRange));
  const widgets = [...root.querySelectorAll("[data-kora-widget]")].map((node) => ({ node }));
  const byNode = new Map(widgets.map((widget) => [widget.node, widget]));
  if (root.dataset.koraLayoutKey) {
    const customizer = new Customizer(root, root.dataset.koraLayoutKey, t, (node) => {
      const widget = byNode.get(node);
      const stale = widget?.node.dataset.koraRanged === "true" && widget.range !== range;
      if (widget && (widget.token === undefined || stale)) load(widget, t, range);
    });
    customizer.start();
  }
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
      for (const widget of widgets) {
        if (widget.node.dataset.koraRanged === "true" && !widget.node.hidden) load(widget, t, range);
      }
    });
  }
  select(range);
  for (const widget of widgets) if (!widget.node.hidden) load(widget, t, range);
}
