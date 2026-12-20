/*
 * Copy buttons (Kora Doctor's fixes): [data-kora-copy] names the element whose
 * text is copied. The "Copied" label comes from data-copied on an ancestor
 * (translated by the template); the button's own text comes back after a moment.
 */
const RESET_DELAY = 1600;

export function initCopy() {
  for (const button of document.querySelectorAll("[data-kora-copy]")) {
    const source = document.getElementById(button.dataset.koraCopy);
    if (!source || !navigator.clipboard) {
      button.hidden = true;
      continue;
    }
    const label = button.textContent;
    const copied = button.closest("[data-copied]")?.dataset.copied ?? label;
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(source.textContent);
        button.textContent = copied;
        setTimeout(() => {
          button.textContent = label;
        }, RESET_DELAY);
      } catch (error) {
        console.error("[kora]", error);
      }
    });
  }
}

/* Kora Doctor's advice banner: its close button only works (and shows) with JavaScript. */
export function initDismiss() {
  for (const button of document.querySelectorAll("[data-kora-dismiss]")) {
    const target = button.closest("[data-kora-dismissible]");
    if (!target) continue;
    button.hidden = false;
    button.addEventListener("click", () => {
      target.hidden = true;
    });
  }
}
