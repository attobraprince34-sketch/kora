/* Entry point of kora.js (loaded with defer): initialise each module. */
import { initDashboard } from "./dashboard.js";
import { initMessages } from "./messages.js";
import { initSidebar } from "./sidebar.js";

function start() {
  for (const init of [initSidebar, initMessages, initDashboard]) {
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
