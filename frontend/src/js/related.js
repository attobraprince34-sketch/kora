/*
 * "Related objects" panel of change pages: loaded after the page, one row per
 * relation pointing to the object (count, link to the filtered list, add link).
 * Hidden when nothing points to the object. Labels are untrusted data: always
 * inserted with textContent; URLs come from the server (admin reverse()).
 */
import { formatNumber } from "./format.js";
import { icon } from "./icons.js";

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function row(group, t) {
  const item = element("li", "kora-related__item");
  const link = element("a", "kora-related__link");
  link.href = group.url;
  link.append(element("span", "kora-related__label", group.label), element("span", "kora-related__count", formatNumber(group.count)));
  item.append(link);
  if (group.addUrl) {
    const add = element("a", "kora-related__add");
    add.href = group.addUrl;
    add.setAttribute("aria-label", t.addTo.replace("%(name)s", group.label));
    add.title = add.getAttribute("aria-label");
    add.append(icon("plus"), element("span", "", t.add));
    item.append(add);
  }
  return item;
}

export async function initRelated() {
  const panel = document.querySelector("[data-kora-related]");
  const source = document.getElementById("kora-related-data");
  if (!panel || !source) return;
  const data = JSON.parse(source.textContent);
  const url = new URL(data.url, window.location.href);
  url.searchParams.set("model", panel.dataset.model);
  url.searchParams.set("id", panel.dataset.id);
  const status = panel.querySelector(".kora-related__status");
  try {
    const response = await fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const { groups } = await response.json();
    if (!groups.length) return;
    panel.querySelector(".kora-related__list").replaceChildren(...groups.map((group) => row(group, data.strings)));
  } catch (error) {
    console.error("[kora]", error);
    status.textContent = data.strings.error;
  }
  panel.hidden = false;
}
