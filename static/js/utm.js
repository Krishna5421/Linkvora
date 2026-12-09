/* ==========================================================================
   UTM builder — works on the public tools page and the dashboard
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const form = document.getElementById("utm-form");
  if (!form) return;

  const destination = document.getElementById("utm-url");
  const preview = document.getElementById("utm-preview");
  const display = document.getElementById("utm-preview-display");
  const errorBox = document.getElementById("utm-error");
  const copyBtn = document.getElementById("utm-copy");
  const shortenBtn = document.getElementById("utm-shorten");
  const resetBtn = document.getElementById("utm-reset");
  const shortResult = document.getElementById("utm-short-result");

  const field = (key) => form.querySelector('[data-utm="' + key + '"]');
  const KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"];

  let currentUrl = "";

  function normalise(raw) {
    let value = (raw || "").trim();
    if (!value) return null;
    if (!/^https?:\/\//i.test(value)) {
      if (/^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(value)) value = "https://" + value;
      else return null;
    }
    try {
      const url = new URL(value);
      if (!["http:", "https:"].includes(url.protocol)) return null;
      return url;
    } catch (error) {
      return null;
    }
  }

  function buildUrl() {
    const base = normalise(destination.value);
    if (!base) return null;
    KEYS.forEach((key) => {
      const input = field(key);
      const value = input ? input.value.trim() : "";
      if (value) base.searchParams.set(key, value);
      else base.searchParams.delete(key);
    });
    return base.toString().replace(/\+/g, "%20");
  }

  function updatePreview() {
    currentUrl = buildUrl() || "";
    if (errorBox) errorBox.hidden = true;

    if (preview) {
      preview.textContent = currentUrl || "Fill in the fields to build your campaign URL.";
      preview.classList.toggle("is-ready", Boolean(currentUrl));
    }
    if (display) {
      display.textContent = currentUrl || "Your campaign URL appears here as you type.";
      display.classList.toggle("is-ready", Boolean(currentUrl));
    }

    const map = {
      "preview-source": "utm_source",
      "preview-medium": "utm_medium",
      "preview-campaign": "utm_campaign",
      "preview-term": "utm_term",
      "preview-content": "utm_content",
    };
    Object.entries(map).forEach(([id, key]) => {
      const node = document.getElementById(id);
      const input = field(key);
      if (node) node.textContent = (input && input.value.trim()) || "—";
    });
  }

  form.addEventListener("input", updatePreview);
  form.addEventListener("change", updatePreview);

  if (copyBtn) {
    copyBtn.addEventListener("click", () => {
      if (!currentUrl) {
        showError("Add a valid destination URL and at least the campaign source, medium and name.");
        return;
      }
      LV.copy(currentUrl, copyBtn);
    });
  }

  function showError(message) {
    if (!errorBox) {
      LV.toast(message, "warning");
      return;
    }
    errorBox.querySelector("span").textContent = message;
    errorBox.hidden = false;
  }

  if (shortenBtn) {
    shortenBtn.addEventListener("click", async () => {
      if (!currentUrl) {
        showError("Add a valid destination URL first.");
        return;
      }
      const source = field("utm_source");
      const medium = field("utm_medium");
      const name = field("utm_campaign");
      if (!source.value.trim() || !medium.value.trim() || !name.value.trim()) {
        showError("Campaign source, medium and name are required before shortening.");
        return;
      }

      LV.busy(shortenBtn, true);
      try {
        const result = await LV.api("/api/links/", {
          method: "POST",
          body: { url: currentUrl, description: "UTM: " + name.value.trim() },
        });
        const data = result.data || {};
        if (shortResult) shortResult.hidden = false;
        const link = document.getElementById("utm-short-url");
        if (link) {
          link.textContent = data.short_url;
          link.href = data.short_url;
        }
        const detail = document.getElementById("utm-short-detail");
        if (detail && data.alias) detail.href = "/links/" + encodeURIComponent(data.alias) + "/";
        const copyShort = document.getElementById("utm-short-copy");
        if (copyShort) {
          copyShort.onclick = () => LV.copy(data.short_url, copyShort);
        }
        LV.toast("Campaign URL shortened.", "success");
      } catch (error) {
        showError(error.message);
      } finally {
        LV.busy(shortenBtn, false);
      }
    });
  }

  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      form.reset();
      if (shortResult) shortResult.hidden = true;
      updatePreview();
    });
  }

  // Prefill from ?url= (used by the "UTM" action on shortened links)
  const params = new URLSearchParams(window.location.search);
  const preset = params.get("url");
  if (preset && destination) {
    destination.value = preset;
  }
  updatePreview();
})();
