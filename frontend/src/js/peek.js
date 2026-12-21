/*
 * Quick look from change lists: a button next to each row's change link opens a
 * side panel (native modal <dialog>: focus trapped, Escape closes, focus goes
 * back to the button) with the object's fields, fetched as JSON. Values are
 * untrusted data: always inserted with textContent; the image URL (checked by the
 * server, ADR 0019) is set as a property, never as HTML.
 */
import { icon } from "./icons.js";

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/* The object id (quoted as in admin URLs) of a change link of this list, or "". */
export function objectId(href, listPath, origin) {
  const url = new URL(href, origin);
  if (url.origin !== origin || !url.pathname.startsWith(listPath) || !url.pathname.endsWith("/change/")) return "";
  const id = url.pathname.slice(listPath.length, -"/change/".length);
  return id && !id.includes("/") ? id : "";
}

/* The object's image; decorative (the title names the object), hidden if it fails. */
function image(src) {
  const img = element("img", "kora-peek__image");
  img.alt = "";
  img.decoding = "async";
  img.addEventListener("error", () => img.remove());
  img.src = src;
  return img;
}

class PeekPanel {
  constructor(data, model) {
    this.data = data;
    this.model = model;
    this.t = data.strings;
    this.controller = null;
    this.dialog = element("dialog", "kora-peek");
    this.dialog.id = "kora-peek";
    this.dialog.setAttribute("aria-labelledby", "kora-peek-title");
    const head = element("div", "kora-peek__head");
    this.title = element("h2", "kora-peek__title", this.t.title);
    this.title.id = "kora-peek-title";
    const close = element("button", "kora-peek__close");
    close.type = "button";
    close.setAttribute("aria-label", this.t.close);
    close.append(icon("x"));
    close.addEventListener("click", () => this.dialog.close());
    head.append(this.title, close);
    this.body = element("div", "kora-peek__body");
    this.open = element("a", "button kora-peek__open", this.t.open);
    this.dialog.append(head, this.body, this.open);
    this.dialog.addEventListener("click", (event) => {
      if (event.target === this.dialog) this.dialog.close();
    });
    this.dialog.addEventListener("close", () => this.controller?.abort());
    document.body.append(this.dialog);
  }

  async show(id, href, name) {
    this.controller?.abort();
    this.controller = new AbortController();
    this.title.textContent = name;
    this.open.href = href;
    this.body.replaceChildren(element("p", "kora-peek__status", this.t.loading));
    if (!this.dialog.open) this.dialog.showModal();
    const url = new URL(this.data.url, window.location.href);
    url.searchParams.set("model", this.model);
    url.searchParams.set("id", id);
    try {
      const response = await fetch(url, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        signal: this.controller.signal,
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      this.render(await response.json());
    } catch (error) {
      if (error.name === "AbortError") return;
      console.error("[kora]", error);
      this.body.replaceChildren(element("p", "kora-peek__status", this.t.error));
    }
  }

  render(result) {
    this.title.textContent = result.title;
    if (result.url) this.open.href = result.url;
    const parts = [];
    if (result.image) parts.push(image(result.image));
    if (!result.fields.length) {
      parts.push(element("p", "kora-peek__status", this.t.empty));
      this.body.replaceChildren(...parts);
      return;
    }
    const list = element("dl", "kora-peek__fields");
    for (const field of result.fields) {
      const item = element("div", "kora-peek__field");
      item.append(element("dt", "", field.label), element("dd", "", field.value));
      list.append(item);
    }
    this.body.replaceChildren(...parts, list);
  }
}

export function initPeek() {
  const marker = document.querySelector("[data-kora-peek]");
  const source = document.getElementById("kora-peek-data");
  const table = document.getElementById("result_list");
  if (!marker || !source || !table?.tBodies[0] || typeof HTMLDialogElement !== "function") return;
  const data = JSON.parse(source.textContent);
  let panel = null;
  const listPath = window.location.pathname;
  for (const tr of table.tBodies[0].rows) {
    const links = [...tr.querySelectorAll("a[href]")].filter((a) => objectId(a.href, listPath, window.location.origin));
    // The link that names the object: a thumbnail (ADR 0019) also links to it, without text.
    const link = links.find((a) => a.textContent.trim()) ?? links[0];
    if (!link) continue;
    const id = objectId(link.href, listPath, window.location.origin);
    const name = link.textContent.trim();
    const button = element("button", "kora-peek-button");
    button.type = "button";
    button.setAttribute("aria-label", data.strings.button.replace("%(name)s", name));
    button.title = button.getAttribute("aria-label");
    button.append(icon("eye"));
    button.addEventListener("click", () => {
      panel ??= new PeekPanel(data, marker.dataset.model);
      panel.show(id, link.href, name);
    });
    link.after(button);
  }
}
