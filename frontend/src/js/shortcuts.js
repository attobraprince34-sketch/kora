/*
 * Keyboard shortcuts. Single keys only act when no field has the focus and no
 * dialog is open, and never with Ctrl, Cmd or Alt, so they cannot get in the way
 * of typing nor of the browser's own shortcuts. On change lists, rows are moved
 * through by focusing their link: Enter then opens it natively. "?" opens the
 * help, a native modal <dialog>.
 */
import { icon } from "./icons.js";

const SEQUENCE_MS = 1500;
const isMac = () => /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export function isTyping(target) {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName))
  );
}

function rows() {
  const body = document.getElementById("result_list")?.tBodies[0];
  return body ? [...body.rows] : [];
}

function rowLink(row) {
  return row.querySelector("th a[href], td a[href]");
}

function currentRow() {
  return document.activeElement?.closest?.("#result_list tbody tr") || null;
}

/* Focus the next (1) or previous (-1) row's link; the first row when none is. */
export function moveRow(step) {
  const all = rows().filter(rowLink);
  if (!all.length) return;
  const index = all.indexOf(currentRow());
  const next = index < 0 ? 0 : Math.min(Math.max(index + step, 0), all.length - 1);
  const link = rowLink(all[next]);
  link.focus();
  link.scrollIntoView({ block: "nearest" });
}

function saveForm() {
  if (!document.body.classList.contains("change-form")) return false;
  const form = document.querySelector("#content-main form[method='post' i]");
  const button = form?.querySelector('[name="_continue"]') || form?.querySelector('[type="submit"][name="_save"]');
  if (!button) return false;
  button.click();
  return true;
}

class Help {
  constructor(t) {
    this.t = t;
    this.dialog = null;
  }

  build() {
    const t = this.t;
    const ctrl = isMac() ? "⌘" : "Ctrl";
    const entries = [
      [[`${ctrl} K`], t.palette],
      [["/"], t.search],
      [["j", "k"], t.rows],
      [["Enter", "o"], t.open],
      [["x"], t.select],
      [["p"], t.peek],
      [["n"], t.add],
      [["g", t.then, "h"], t.home],
      [[`${ctrl} S`], t.save],
      [["?"], t.help],
    ];
    const dialog = element("dialog", "kora-shortcuts");
    dialog.setAttribute("aria-labelledby", "kora-shortcuts-title");
    const head = element("div", "kora-shortcuts__head");
    const title = element("h2", "kora-shortcuts__title", t.title);
    title.id = "kora-shortcuts-title";
    const close = element("button", "kora-shortcuts__close");
    close.type = "button";
    close.setAttribute("aria-label", t.close);
    close.append(icon("x"));
    close.addEventListener("click", () => dialog.close());
    head.append(title, close);
    const list = element("dl", "kora-shortcuts__list");
    for (const [keys, text] of entries) {
      const item = element("div", "kora-shortcuts__item");
      const combo = element("dt", "kora-shortcuts__keys");
      for (const key of keys) {
        combo.append(key === t.then ? element("span", "", key) : element("kbd", "", key));
      }
      item.append(combo, element("dd", "", text));
      list.append(item);
    }
    dialog.append(head, list);
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close();
    });
    document.body.append(dialog);
    return dialog;
  }

  open() {
    this.dialog ??= this.build();
    if (!this.dialog.open) this.dialog.showModal();
  }
}

export function initShortcuts() {
  const source = document.getElementById("kora-shortcuts-data");
  if (!source) return;
  const data = JSON.parse(source.textContent);
  const help = new Help(data.strings);
  let sequence = "";
  let timer = 0;
  document.addEventListener("kora:shortcuts", () => help.open());

  const actions = {
    "/": () => {
      const search = document.getElementById("searchbar");
      if (search) search.focus();
      else document.querySelector("[data-kora-palette-open]")?.click();
      return Boolean(search) || Boolean(document.querySelector("[data-kora-palette-open]"));
    },
    "?": () => {
      help.open();
      return true;
    },
    j: () => (moveRow(1), rows().length > 0),
    k: () => (moveRow(-1), rows().length > 0),
    o: () => {
      const link = currentRow() && rowLink(currentRow());
      link?.click();
      return Boolean(link);
    },
    x: () => {
      const box = currentRow()?.querySelector("input.action-select");
      box?.click();
      return Boolean(box);
    },
    p: () => {
      const button = currentRow()?.querySelector(".kora-peek-button");
      button?.click();
      return Boolean(button);
    },
    n: () => {
      const add = document.querySelector(".object-tools a.addlink");
      add?.click();
      return Boolean(add);
    },
  };
  const sequences = data.home ? { gh: () => window.location.assign(data.home) } : {};

  document.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.isComposing) return;
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "s") {
      if (saveForm()) event.preventDefault();
      return;
    }
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (isTyping(event.target) || document.querySelector("dialog[open]")) return;
    if (sequence) {
      const run = sequences[sequence + event.key];
      sequence = "";
      window.clearTimeout(timer);
      if (run) {
        event.preventDefault();
        run();
      }
      return;
    }
    if (event.key === "g") {
      sequence = "g";
      timer = window.setTimeout(() => (sequence = ""), SEQUENCE_MS);
      return;
    }
    const action = actions[event.key];
    if (action && action()) event.preventDefault();
  });
}
