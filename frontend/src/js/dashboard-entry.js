/* Entry point of kora-dashboard.js (widgets and charts), loaded only by the dashboard. */
import { initDashboard } from "./dashboard.js";
import { initSpotlight } from "./effects.js";

function start() {
  for (const init of [initDashboard, initSpotlight]) {
    try {
      init();
    } catch (error) {
      console.error("[kora]", error);
    }
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", start);
} else {
  start();
}
