/*
 * Customisable dashboard: the user reorders widgets (pointer or arrow keys on a
 * handle) and hides them. The layout lives in the browser (localStorage), per
 * admin site and user; it only holds widget ids, checked on every read: unknown
 * ids are ignored, so a widget the user may no longer see never comes back.
 */
import { element } from "./charts.js";
import { icon } from "./icons.js";

const MAX_IDS = 100;
const ID = /^[a-z0-9_.]{1,404}$/;

function interpolate(text, values) {
  return text.replace(/%\((\w+)\)s/g, (match, name) => (name in values ? String(values[name]) : match));
}

function ids(value) {
  return Array.isArray(value) ? value.filter((id) => typeof id === "string" && ID.test(id)).slice(0, MAX_IDS) : [];
}

export function loadLayout(key) {
  try {
    const raw = JSON.parse(window.localStorage.getItem(key) || "null");
    if (!raw || typeof raw !== "object") return null;
    return { order: ids(raw.order), hidden: ids(raw.hidden) };
  } catch {
    return null;
  }
}

function storeLayout(key, layout) {
  try {
    if (layout) window.localStorage.setItem(key, JSON.stringify(layout));
    else window.localStorage.removeItem(key);
    return true;
  } catch {
    return false;
  }
}

/* Put the widgets of each container in the stored order; new widgets keep their place at the end. */
export function applyLayout(containers, layout) {
  if (!layout) return;
  const rank = new Map(layout.order.map((id, index) => [id, index]));
  for (const container of containers) {
    const nodes = [...container.children].filter((node) => node.dataset.koraWidgetId);
    const sorted = nodes
      .map((node, index) => ({ node, key: rank.has(node.dataset.koraWidgetId) ? rank.get(node.dataset.koraWidgetId) : MAX_IDS + index }))
      .sort((a, b) => a.key - b.key);
    for (const { node } of sorted) container.append(node);
  }
  const hidden = new Set(layout.hidden);
  for (const container of containers) {
    for (const node of container.children) if (hidden.has(node.dataset.koraWidgetId)) node.hidden = true;
  }
}

function titleOf(node) {
  return node.querySelector("[data-kora-title]")?.textContent.trim() || "";
}

export class Customizer {
  constructor(root, key, t, onShow) {
    this.root = root;
    this.key = key;
    this.t = t;
    this.onShow = onShow;
    this.containers = [...root.querySelectorAll("[data-kora-widgets]")];
    this.initial = this.containers.map((container) => [...container.children]);
    this.editing = false;
  }

  get nodes() {
    return this.containers.flatMap((container) => [...container.children].filter((node) => node.dataset.koraWidgetId));
  }

  start() {
    applyLayout(this.containers, loadLayout(this.key));
    const t = this.t;
    this.button = element("button", "kora-customize-toggle");
    this.button.type = "button";
    this.button.setAttribute("aria-pressed", "false");
    this.button.setAttribute("aria-controls", "kora-customize-panel");
    this.button.append(icon("sliders-horizontal"), element("span", "", t.customize));
    this.button.addEventListener("click", () => this.toggle());
    this.root.querySelector(".kora-dashboard-actions")?.prepend(this.button);
    this.panel = this.buildPanel();
    this.root.querySelector(".kora-dashboard-header")?.after(this.panel);
    for (const node of this.nodes) this.addTools(node);
  }

  buildPanel() {
    const t = this.t;
    const panel = element("div", "kora-customize");
    panel.id = "kora-customize-panel";
    panel.hidden = true;
    const help = element("p", "kora-customize__help", t.help);
    help.id = "kora-customize-help";
    this.tray = element("ul", "kora-customize__tray");
    const tray = element("div", "kora-customize__hidden");
    tray.append(element("h2", "kora-customize__title", t.hiddenTitle), this.tray);
    const reset = element("button", "kora-link-button", t.reset);
    reset.type = "button";
    reset.addEventListener("click", () => this.reset());
    const done = element("button", "kora-button kora-customize__done");
    done.type = "button";
    done.append(icon("check"), element("span", "", t.done));
    done.addEventListener("click", () => this.toggle(false));
    const actions = element("div", "kora-customize__actions");
    actions.append(reset, done);
    this.status = element("p", "kora-sr-only");
    this.status.setAttribute("role", "status");
    panel.append(help, tray, actions, this.status);
    return panel;
  }

  addTools(node) {
    const t = this.t;
    const title = titleOf(node);
    const tools = element("div", "kora-widget-tools");
    tools.hidden = true;
    const handle = element("button", "kora-widget-handle");
    handle.type = "button";
    handle.setAttribute("aria-label", interpolate(t.move, { title }));
    handle.setAttribute("aria-describedby", "kora-customize-help");
    handle.append(icon("grip-vertical"));
    handle.addEventListener("keydown", (event) => this.onKey(event, node, handle));
    handle.addEventListener("pointerdown", (event) => this.drag(event, node, handle));
    const hide = element("button", "kora-widget-hide");
    hide.type = "button";
    hide.setAttribute("aria-label", interpolate(t.hide, { title }));
    hide.append(icon("eye-off"));
    hide.addEventListener("click", () => this.hide(node));
    tools.append(handle, hide);
    node.querySelector(".kora-widget-head")?.append(tools);
  }

  toggle(force) {
    this.editing = force ?? !this.editing;
    this.root.classList.toggle("kora-is-customizing", this.editing);
    this.button.setAttribute("aria-pressed", String(this.editing));
    this.panel.hidden = !this.editing;
    for (const tools of this.root.querySelectorAll(".kora-widget-tools")) tools.hidden = !this.editing;
    this.renderTray();
    if (!this.editing) this.button.focus();
  }

  renderTray() {
    const t = this.t;
    const hidden = this.nodes.filter((node) => node.hidden);
    if (!hidden.length) {
      this.tray.replaceChildren(element("li", "kora-customize__none", t.noneHidden));
      return;
    }
    this.tray.replaceChildren(
      ...hidden.map((node) => {
        const item = element("li");
        const button = element("button", "kora-customize__show");
        button.type = "button";
        button.append(icon("plus"), element("span", "", titleOf(node)));
        button.setAttribute("aria-label", interpolate(t.show, { title: titleOf(node) }));
        button.addEventListener("click", () => this.show(node));
        item.append(button);
        return item;
      }),
    );
  }

  save() {
    const nodes = this.nodes;
    const layout = {
      order: nodes.map((node) => node.dataset.koraWidgetId),
      hidden: nodes.filter((node) => node.hidden).map((node) => node.dataset.koraWidgetId),
    };
    if (!storeLayout(this.key, layout)) this.announce(this.t.unsaved);
  }

  announce(text) {
    this.status.textContent = "";
    window.setTimeout(() => {
      this.status.textContent = text;
    }, 50);
  }

  hide(node) {
    const next = this.siblings(node).find((other) => other !== node && !other.hidden);
    node.hidden = true;
    this.save();
    this.renderTray();
    this.announce(interpolate(this.t.hidden, { title: titleOf(node) }));
    (next?.querySelector(".kora-widget-handle") || this.tray.querySelector("button"))?.focus();
  }

  show(node) {
    node.hidden = false;
    this.save();
    this.renderTray();
    this.onShow(node);
    this.announce(interpolate(this.t.shown, { title: titleOf(node) }));
    node.querySelector(".kora-widget-handle")?.focus();
  }

  reset() {
    storeLayout(this.key, null);
    this.containers.forEach((container, index) => {
      for (const node of this.initial[index]) container.append(node);
    });
    for (const node of this.nodes) {
      if (node.hidden) {
        node.hidden = false;
        this.onShow(node);
      }
    }
    this.renderTray();
    this.announce(this.t.restored);
  }

  siblings(node) {
    return [...node.parentElement.children].filter((other) => other.dataset.koraWidgetId);
  }

  moved(node) {
    const visible = this.siblings(node).filter((other) => !other.hidden);
    this.save();
    this.announce(interpolate(this.t.moved, { title: titleOf(node), position: visible.indexOf(node) + 1, total: visible.length }));
  }

  onKey(event, node, handle) {
    const visible = this.siblings(node).filter((other) => !other.hidden);
    const index = visible.indexOf(node);
    const targets = {
      ArrowLeft: index - 1,
      ArrowUp: index - 1,
      ArrowRight: index + 1,
      ArrowDown: index + 1,
      Home: 0,
      End: visible.length - 1,
    };
    if (!(event.key in targets)) return;
    event.preventDefault();
    const target = Math.max(0, Math.min(visible.length - 1, targets[event.key]));
    if (target === index) return;
    const reference = visible[target];
    reference.parentElement.insertBefore(node, target > index ? reference.nextSibling : reference);
    handle.focus();
    this.moved(node);
  }

  /* Pointer drag. Listeners sit on the document: moving the card in the DOM drops any pointer capture. */
  drag(event, node, handle) {
    if (event.button !== 0) return;
    event.preventDefault();
    node.classList.add("kora-is-dragging");
    const start = [...node.parentElement.children].indexOf(node);
    const move = (moveEvent) => {
      const over = document.elementFromPoint(moveEvent.clientX, moveEvent.clientY)?.closest("[data-kora-widget-id]");
      if (!over || over === node || over.parentElement !== node.parentElement) return;
      const box = over.getBoundingClientRect();
      const before = (moveEvent.clientX - box.left) / box.width + (moveEvent.clientY - box.top) / box.height < 1;
      const reference = before ? over : over.nextElementSibling;
      if (reference !== node && reference !== node.nextElementSibling) over.parentElement.insertBefore(node, reference);
    };
    const end = () => {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", end);
      document.removeEventListener("pointercancel", end);
      node.classList.remove("kora-is-dragging");
      if ([...node.parentElement.children].indexOf(node) !== start) this.moved(node);
      handle.focus();
    };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", end);
    document.addEventListener("pointercancel", end);
  }
}
