/* Icons from Kora's SVG sprite (Lucide, ISC), whose URL the page gives in a meta tag. */
const SVG_NS = "http://www.w3.org/2000/svg";

function spriteUrl() {
  const meta = document.querySelector('meta[name="kora-icons"]');
  return meta ? meta.content : "";
}

export function icon(name, className = "") {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", `kora-icon ${className}`.trim());
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", `${spriteUrl()}#${name}`);
  svg.append(use);
  return svg;
}
