/* ==========================================================================
   Settings — live theme cards and animation preference
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const cards = LV.$$(".theme-card");

  cards.forEach((card) => {
    const input = card.querySelector("input[type=radio]");
    if (!input) return;

    input.addEventListener("change", () => {
      cards.forEach((other) => other.classList.toggle("is-active", other === card));
      LV.setTheme(input.value, { animate: true });
    });
  });

  function syncCards() {
    const pref = document.documentElement.dataset.themePref || document.documentElement.dataset.theme;
    cards.forEach((card) => {
      const input = card.querySelector("input[type=radio]");
      if (!input) return;
      const active = input.value === pref;
      input.checked = active;
      card.classList.toggle("is-active", active);
    });
  }

  window.addEventListener("themechange", syncCards);
  syncCards();

  const animations = document.getElementById("animations-enabled");
  if (animations) {
    animations.addEventListener("change", () => {
      document.documentElement.dataset.animations = animations.checked ? "on" : "off";
      try {
        localStorage.setItem("lv-animations", animations.checked ? "on" : "off");
      } catch (error) {
        /* ignore */
      }
      if (!animations.checked) LV.toast("Animations are now off.", "info");
    });
  }
})();
