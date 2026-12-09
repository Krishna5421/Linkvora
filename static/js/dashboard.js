/* ==========================================================================
   Shared dashboard behaviour
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  // Post-redirect feedback (used after server-side form submissions).
  try {
    const flash = sessionStorage.getItem("lv-flash");
    if (flash) {
      sessionStorage.removeItem("lv-flash");
      LV.toast(flash, "success");
    }
  } catch (error) {
    /* storage may be blocked */
  }

  if (window.Chart && LV.applyChartDefaults) LV.applyChartDefaults();
})();
