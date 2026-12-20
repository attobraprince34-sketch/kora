/* Entry point of kora.js (loaded with defer): initialise each module. */
import { initCopy } from "./copy.js";
import { initLogin } from "./login.js";
import { initMessages } from "./messages.js";
import { initPalette } from "./palette.js";
import { initSidebar } from "./sidebar.js";
import { initViews } from "./views.js";

function start() {
  for (const init of [initSidebar, initMessages, initPalette, initLogin, initCopy, initViews]) {
    try {
      init();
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
