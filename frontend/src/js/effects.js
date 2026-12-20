/*
 * Motion helpers. Every effect is decorative and skipped when the user asks for
 * reduced motion. Styles are set through the CSSOM (CSP-safe, no inline style).
 */
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)");

export function prefersReducedMotion() {
  return REDUCED.matches;
}

/* A soft light that follows the pointer over [data-kora-spotlight] cards. */
export function initSpotlight(root = document) {
  if (prefersReducedMotion()) return;
  root.addEventListener("pointermove", (event) => {
    const card = event.target instanceof Element ? event.target.closest("[data-kora-spotlight]") : null;
    if (!card) return;
    const box = card.getBoundingClientRect();
    card.style.setProperty("--kora-mx", `${event.clientX - box.left}px`);
    card.style.setProperty("--kora-my", `${event.clientY - box.top}px`);
  });
}

/*
 * Counts a number up to its value, writing format(value) into node. The final
 * text is exact; screen readers get it through the caller's accessible label.
 */
export function countUp(node, value, format, duration = 900, from = 0) {
  if (prefersReducedMotion() || !Number.isFinite(value) || value === from) {
    node.textContent = format(value);
    return;
  }
  const origin = Number.isFinite(from) ? from : 0;
  const start = performance.now();
  const step = (now) => {
    const progress = Math.min((now - start) / duration, 1);
    const eased = 1 - (1 - progress) ** 4;
    node.textContent = progress < 1 ? format(Math.round(origin + (value - origin) * eased)) : format(value);
    if (progress < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
