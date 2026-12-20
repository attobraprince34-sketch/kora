/*
 * Saved views bar of change lists: one link per view of this list, a button to
 * save the current filters, search and ordering under a name, and a delete
 * button per view. Names are untrusted data: always inserted with textContent.
 */
import { icon } from "./icons.js";
import { MAX_NAME, MAX_VIEWS, loadViews, storeViews, viewQuery, viewUrl } from "./views-store.js";

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(className, text) {
  const node = element("button", className, text);
  node.type = "button";
  return node;
}

class ViewsBar {
  constructor(bar, data) {
    this.bar = bar;
    this.key = data.key;
    this.t = data.strings;
    this.title = bar.dataset.koraViewsTitle || "";
    this.path = window.location.pathname;
    this.query = viewQuery(window.location.search);
    this.status = element("p", "kora-views__status");
    this.status.setAttribute("role", "status");
  }

  own() {
    return loadViews(this.key).filter((view) => view.path === this.path);
  }

  chip(view) {
    const item = element("li", "kora-view");
    const link = element("a", "kora-view__link", view.name);
    link.href = viewUrl(view);
    if (view.query === this.query) link.setAttribute("aria-current", "page");
    const remove = button("kora-view__delete");
    remove.setAttribute("aria-label", this.t.delete.replace("%(name)s", view.name));
    remove.title = remove.getAttribute("aria-label");
    remove.append(icon("x"));
    remove.addEventListener("click", () => this.remove(view.name));
    item.append(link, remove);
    return item;
  }

  render(focus) {
    const views = this.own();
    const list = element("ul", "kora-views__list");
    list.append(...views.map((view) => this.chip(view)));
    const save = button("kora-views__save");
    save.append(icon("plus"), element("span", "", this.t.save));
    if (!this.query) {
      save.disabled = true;
      save.title = this.t.saveHint;
    }
    save.addEventListener("click", () => this.showForm(save));
    this.bar.replaceChildren(list, save, this.status);
    if (focus === "save") save.focus();
    else if (focus) {
      const target = [...list.querySelectorAll(".kora-view__link")].find((a) => a.textContent === focus);
      target?.focus();
    }
  }

  showForm(save) {
    const form = element("form", "kora-views__form");
    const input = element("input", "kora-views__input");
    Object.assign(input, { type: "text", required: true, maxLength: MAX_NAME, placeholder: this.t.name });
    input.setAttribute("aria-label", this.t.name);
    const confirm = element("button", "button kora-views__confirm", this.t.confirm);
    confirm.type = "submit";
    const cancel = button("kora-views__cancel", this.t.cancel);
    cancel.addEventListener("click", () => this.render("save"));
    form.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        this.render("save");
      }
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      this.save(input.value.trim());
    });
    form.append(input, confirm, cancel);
    save.replaceWith(form);
    input.focus();
  }

  save(name) {
    if (!name) return;
    const others = loadViews(this.key).filter((view) => !(view.path === this.path && view.name === name));
    if (others.filter((view) => view.path === this.path).length >= MAX_VIEWS) {
      this.status.textContent = this.t.full.replace("%(count)s", String(MAX_VIEWS));
      return;
    }
    others.push({ name, title: this.title, path: this.path, query: this.query });
    this.status.textContent = storeViews(this.key, others) ? "" : this.t.storage;
    this.render(name);
  }

  remove(name) {
    const kept = loadViews(this.key).filter((view) => !(view.path === this.path && view.name === name));
    this.status.textContent = storeViews(this.key, kept) ? "" : this.t.storage;
    this.render("save");
  }
}

/* The range form of date filters: an empty date is left out of the URL. */
function initDateRanges() {
  for (const form of document.querySelectorAll("[data-kora-date-range]")) {
    form.addEventListener("submit", () => {
      for (const input of form.querySelectorAll('input[type="date"]')) {
        if (!input.value) input.disabled = true;
      }
    });
  }
}

export function initViews() {
  initDateRanges();
  const bar = document.querySelector("[data-kora-views]");
  const source = document.getElementById("kora-views-data");
  if (!bar || !source) return;
  new ViewsBar(bar, JSON.parse(source.textContent)).render();
}
