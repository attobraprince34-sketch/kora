/*
 * Command palette (Ctrl+K / Cmd+K). A native <dialog> (modal: focus trapped,
 * background inert, Escape closes) holding an ARIA combobox: the input keeps the
 * focus and points at the active option with aria-activedescendant.
 * Recently viewed objects and saved views (localStorage), pages (models the user
 * may open, from Django's app list) and actions are filtered locally; objects
 * come from the search endpoint, debounced, previous request aborted.
 * Labels are untrusted data: always inserted with textContent.
 */
import { loadRecent } from "./recent.js";
import { loadViews, viewUrl } from "./views-store.js";

/* Actions of the palette that are not links. */
const COMMANDS = {
  theme: () => document.querySelector(".theme-toggle")?.click(),
  shortcuts: () => document.dispatchEvent(new CustomEvent("kora:shortcuts")),
  logout: () => document.getElementById("logout-form")?.requestSubmit(),
};

const DEBOUNCE_MS = 200;
const MAX_PAGES = 8;
const MIN_TERM = 2;

const isMac = () => /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

function normalise(text) {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

/* Every word of the query must appear; labels starting with the query rank first. */
export function filterPages(items, query) {
  const words = normalise(query).split(/\s+/).filter(Boolean);
  if (!words.length) return items.slice(0, MAX_PAGES);
  const scored = [];
  for (const item of items) {
    const label = normalise(item.label);
    const haystack = `${label} ${normalise(item.group)}`;
    if (words.every((word) => haystack.includes(word))) {
      scored.push({ item, rank: label.startsWith(words[0]) ? 0 : 1 });
    }
  }
  scored.sort((a, b) => a.rank - b.rank);
  return scored.slice(0, MAX_PAGES).map((entry) => entry.item);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

class Palette {
  constructor(dialog, data) {
    this.dialog = dialog;
    this.data = data;
    this.t = data.strings;
    this.input = dialog.querySelector("[data-kora-palette-input]");
    this.list = dialog.querySelector("[data-kora-palette-list]");
    this.status = dialog.querySelector("[data-kora-palette-status]");
    this.options = [];
    this.active = -1;
    this.objects = [];
    this.timer = 0;
    this.controller = null;
    this.bind();
  }

  bind() {
    this.input.addEventListener("input", () => this.update());
    this.input.addEventListener("keydown", (event) => this.onKey(event));
    this.dialog.addEventListener("close", () => this.reset());
    // A click on the backdrop (the dialog itself, outside its content) closes it.
    this.dialog.addEventListener("click", (event) => {
      if (event.target === this.dialog) this.dialog.close();
    });
  }

  open() {
    if (this.dialog.open) return;
    this.dialog.showModal();
    this.input.value = "";
    this.update();
    this.input.focus();
  }

  toggle() {
    if (this.dialog.open) this.dialog.close();
    else this.open();
  }

  reset() {
    window.clearTimeout(this.timer);
    this.controller?.abort();
    this.objects = [];
  }

  update() {
    const query = this.input.value.trim();
    this.objects = [];
    window.clearTimeout(this.timer);
    this.controller?.abort();
    const pending = query.length >= MIN_TERM;
    this.render(query, "", pending);
    if (pending) this.timer = window.setTimeout(() => this.search(query), DEBOUNCE_MS);
  }

  async search(query) {
    this.controller = new AbortController();
    const url = new URL(this.data.searchUrl, window.location.href);
    url.searchParams.set("q", query);
    try {
      const response = await fetch(url, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        signal: this.controller.signal,
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload = await response.json();
      this.objects = payload.results;
      this.render(query, payload.truncated ? this.t.truncated : "", false);
    } catch (error) {
      if (error.name === "AbortError") return;
      console.error("[kora]", error);
      this.render(query, this.t.error, false);
    }
  }

  group(title, entries, describe) {
    if (!entries.length) return;
    const heading = element("li", "kora-palette__group", title);
    heading.setAttribute("role", "presentation");
    this.list.append(heading);
    for (const entry of entries) {
      const index = this.options.length;
      const option = element("li", "kora-palette__option");
      option.id = `kora-palette-option-${index}`;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.append(element("span", "kora-palette__label", entry.label));
      const detail = describe(entry);
      if (detail) option.append(element("span", "kora-palette__detail", detail));
      option.addEventListener("pointermove", () => this.select(index));
      option.addEventListener("click", () => this.go(index));
      this.list.append(option);
      this.options.push({ node: option, url: entry.url, command: entry.command });
    }
  }

  /* pending: the object search for this query has not answered yet. */
  render(query, note, pending) {
    this.list.replaceChildren();
    this.options = [];
    this.group(this.t.recent, filterPages(this.recent(), query).slice(0, query ? undefined : 5), (item) => item.group);
    this.group(this.t.pages, filterPages(this.data.items, query), (item) => item.group);
    this.group(this.t.views, filterPages(this.views(), query), (view) => view.group);
    this.group(this.t.actions, filterPages(this.commands(), query), () => "");
    this.group(this.t.objects, this.objects, (hit) => hit.model);
    this.select(this.options.length ? 0 : -1);
    if (note) this.status.textContent = note;
    else if (pending) this.status.textContent = this.t.searching;
    else if (!this.options.length) this.status.textContent = this.t.noResults;
    else this.status.textContent = this.t.count.replace("%(count)s", String(this.options.length));
  }

  recent() {
    return loadRecent(this.data.recentKey).map((entry) => ({ label: entry.label, group: entry.model, url: entry.path }));
  }

  commands() {
    return (this.data.commands || [])
      .filter((entry) => entry.url || COMMANDS[entry.command])
      .map((entry) => ({ ...entry, group: "" }));
  }

  views() {
    return loadViews(this.data.viewsKey).map((view) => ({ label: view.name, group: view.title, url: viewUrl(view) }));
  }

  select(index) {
    if (this.active >= 0) this.options[this.active]?.node.setAttribute("aria-selected", "false");
    this.active = index;
    if (index < 0) {
      this.input.removeAttribute("aria-activedescendant");
      return;
    }
    const { node } = this.options[index];
    node.setAttribute("aria-selected", "true");
    this.input.setAttribute("aria-activedescendant", node.id);
    node.scrollIntoView({ block: "nearest" });
  }

  go(index) {
    const option = this.options[index];
    if (!option) return;
    if (option.command) {
      this.dialog.close();
      COMMANDS[option.command]();
    } else {
      window.location.assign(option.url);
    }
  }

  onKey(event) {
    const count = this.options.length;
    const moves = {
      ArrowDown: () => (this.active + 1) % count,
      ArrowUp: () => (this.active - 1 + count) % count,
      Home: () => 0,
      End: () => count - 1,
    };
    if (moves[event.key] && count) {
      event.preventDefault();
      this.select(moves[event.key]());
    } else if (event.key === "Enter" && this.active >= 0) {
      event.preventDefault();
      this.go(this.active);
    }
  }
}

export function initPalette() {
  const dialog = document.querySelector("[data-kora-palette]");
  const source = document.getElementById("kora-palette-data");
  if (!dialog || !source || typeof dialog.showModal !== "function") return;
  const palette = new Palette(dialog, JSON.parse(source.textContent));
  for (const trigger of document.querySelectorAll("[data-kora-palette-open]")) {
    trigger.addEventListener("click", () => palette.open());
  }
  for (const keys of document.querySelectorAll("[data-kora-shortcut]")) {
    keys.textContent = isMac() ? "⌘ K" : "Ctrl K";
  }
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      palette.toggle();
    }
  });
}
