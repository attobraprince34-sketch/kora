/*
 * Django messages displayed as toasts: announced politely to screen readers,
 * dismissible, success messages auto-hidden after a delay (never errors).
 */
import { icon } from "./icons.js";

const AUTO_HIDE_MS = 6000;

function closeButton(item, label) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "kora-toast-close";
  button.setAttribute("aria-label", label);
  button.append(icon("x"));
  button.addEventListener("click", () => item.remove());
  return button;
}

export function initMessages() {
  const list = document.querySelector("ul.messagelist");
  if (!list) return;
  list.setAttribute("role", "status");
  list.setAttribute("aria-live", "polite");
  const label = document.querySelector('meta[name="kora-close-label"]')?.content || "Close";
  for (const item of list.querySelectorAll("li")) {
    item.append(closeButton(item, label));
    if (item.classList.contains("success")) {
      window.setTimeout(() => item.remove(), AUTO_HIDE_MS);
    }
  }
}
