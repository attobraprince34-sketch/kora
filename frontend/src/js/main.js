/* Entry point of kora.js (loaded with defer): initialise each module. */
import { initCopy, initDismiss } from "./copy.js";
import { initImageInputs } from "./image-input.js";
import { initLogin } from "./login.js";
import { initMessages } from "./messages.js";
import { initPalette } from "./palette.js";
import { initPeek } from "./peek.js";
import { initRecent } from "./recent.js";
import { initRelated } from "./related.js";
import { initShortcuts } from "./shortcuts.js";
import { initSidebar } from "./sidebar.js";
import { initViews } from "./views.js";

function start() {
  for (const init of [initSidebar, initMessages, initPalette, initLogin, initCopy, initDismiss, initViews, initPeek, initRelated, initRecent, initShortcuts, initImageInputs]) {
    try {
      // A module may be async: its late errors are logged too.
      Promise.resolve(init()).catch((error) => console.error("[kora]", error));
    } catch (error) {
      // One broken module must not break the others nor the admin.
      console.error("[kora]", error);
    }
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", start);
} else {
  start();
}
