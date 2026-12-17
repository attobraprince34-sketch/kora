/* Locale-aware formatting of numbers and dates (the page's <html lang>). */
const locale = () => document.documentElement.lang || undefined;

export function formatNumber(value) {
  return new Intl.NumberFormat(locale(), { maximumFractionDigits: 2 }).format(value);
}

/* 1,284 / 12.9K / 4.2M: big standalone numbers stay readable. */
export function formatCompact(value) {
  if (Math.abs(value) < 10000) return formatNumber(value);
  return new Intl.NumberFormat(locale(), { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

export function formatPercent(value) {
  return new Intl.NumberFormat(locale(), {
    style: "percent",
    maximumFractionDigits: 1,
    signDisplay: "exceptZero",
  }).format(value / 100);
}

/* ISO dates ("2026-12-17") are calendar days: format them without time zone shifts. */
export function parseDay(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function formatDate(date, long = false) {
  const options = long
    ? { weekday: "short", day: "numeric", month: "short", year: "numeric" }
    : { day: "numeric", month: "short" };
  return new Intl.DateTimeFormat(locale(), options).format(date);
}

export function formatDay(iso, long = false) {
  return formatDate(parseDay(iso), long);
}

const UNITS = [
  ["year", 31536000],
  ["month", 2592000],
  ["day", 86400],
  ["hour", 3600],
  ["minute", 60],
];

export function formatRelative(isoDateTime) {
  const seconds = (new Date(isoDateTime).getTime() - Date.now()) / 1000;
  const format = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return format.format(Math.round(seconds / size), unit);
  }
  return format.format(0, "minute");
}

export function formatDateTime(isoDateTime) {
  return new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(isoDateTime),
  );
}
