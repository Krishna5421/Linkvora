/* ==========================================================================
   Create link page — alias availability + submit feedback
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const form = document.getElementById("create-link-form");
  if (!form) return;

  const alias = document.getElementById("create-alias");
  const hint = document.getElementById("create-alias-hint");
  const submit = document.getElementById("create-submit");
  const url = document.getElementById("create-url");
  let timer = null;

  const originalHint = hint ? hint.textContent : "";

  if (alias && hint) {
    alias.addEventListener("input", () => {
      clearTimeout(timer);
      const value = alias.value.trim();
      if (!value) {
        hint.textContent = originalHint;
        hint.style.color = "";
        return;
      }
      timer = setTimeout(async () => {
        try {
          const result = await LV.api("/api/links/availability/?alias=" + encodeURIComponent(value));
          const data = result.data || {};
          hint.textContent = data.message || "";
          hint.style.color = data.available ? "var(--success)" : "var(--error)";
        } catch (error) {
          hint.textContent = originalHint;
          hint.style.color = "";
        }
      }, 400);
    });
  }

  form.addEventListener("submit", (event) => {
    const value = (url.value || "").trim();
    if (!value) {
      event.preventDefault();
      LV.toast("Enter the URL you want to shorten.", "error");
      url.focus();
      return;
    }
    if (!/^https?:\/\//i.test(value) && !/^[a-z0-9.-]+\.[a-z]{2,}/i.test(value)) {
      event.preventDefault();
      LV.toast("Please enter a valid URL, for example https://example.com.", "error");
      url.focus();
      return;
    }
    if (submit) LV.busy(submit, true, "Creating link…");
  });
})();
