/*
 * Image fields of change forms (ADR 0019): preview a newly chosen image before the
 * form is saved, dim the preview when "Clear" is ticked, hide a preview that cannot
 * load. The file never leaves the browser: it is shown through an object URL (a
 * strict CSP without `img-src blob:` only hides the preview). Event delegation
 * covers inline rows added later with "Add another".
 */

const BOX = "[data-kora-image-input]";
const PREVIEW = ".kora-image-preview";
const objectUrls = new WeakMap();

function show(img, src) {
  if (src) {
    img.src = src;
    img.hidden = false;
  } else {
    img.removeAttribute("src");
    img.hidden = true;
  }
}

function forget(img) {
  const url = objectUrls.get(img);
  if (url) URL.revokeObjectURL(url);
  objectUrls.delete(img);
}

function onChange(event) {
  const input = event.target;
  if (!(input instanceof HTMLInputElement)) return;
  const box = input.closest(BOX);
  const img = box?.querySelector(PREVIEW);
  if (!img) return;
  if (!("koraInitial" in img.dataset)) img.dataset.koraInitial = img.getAttribute("src") ?? "";
  if (input.type === "checkbox") {
    box.classList.toggle("is-cleared", input.checked);
    return;
  }
  if (input.type !== "file") return;
  forget(img);
  const file = input.files?.[0];
  if (file?.type.startsWith("image/")) {
    const url = URL.createObjectURL(file);
    objectUrls.set(img, url);
    show(img, url);
  } else {
    show(img, img.dataset.koraInitial);
  }
}

function onError(event) {
  const img = event.target;
  if (img instanceof HTMLImageElement && img.matches(PREVIEW)) img.hidden = true;
}

export function initImageInputs() {
  if (!document.querySelector(BOX)) return;
  document.addEventListener("change", onChange);
  // Image errors do not bubble: listen during the capture phase.
  document.addEventListener("error", onError, true);
  for (const img of document.querySelectorAll(`${BOX} ${PREVIEW}`)) {
    if (img.complete && img.getAttribute("src") && img.naturalWidth === 0) img.hidden = true;
  }
}
