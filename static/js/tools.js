/* ==========================================================================
   Public tools page — shorten, QR generator, tab switching
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const tabs = LV.$$("[data-tab]");
  const panels = LV.$$("[data-panel]");
  if (!tabs.length) return;

  function activate(name, updateHash) {
    tabs.forEach((tab) => {
      const active = tab.dataset.tab === name;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    panels.forEach((panel) => {
      panel.hidden = panel.dataset.panel !== name;
    });
    if (updateHash !== false) {
      history.replaceState({}, "", window.location.pathname + window.location.search + "#" + name);
    }
  }

  tabs.forEach((tab) => {
    tab.addEventListener("click", () => activate(tab.dataset.tab));
  });

  /* ---------------- Shorten ---------------- */
  const shortenForm = document.getElementById("tool-shorten-form");
  const shortResult = document.getElementById("tool-result-shorten");
  const emptyResult = document.getElementById("tool-result-empty");
  const shortUrlLink = document.getElementById("tool-short-url");
  const shortOriginal = document.getElementById("tool-short-original");
  const errorBox = document.getElementById("tool-shorten-error");
  const aliasInput = document.getElementById("tool-alias");
  const aliasHint = document.getElementById("tool-alias-hint");
  const aliasPrefix = document.getElementById("tool-alias-prefix");

  if (aliasPrefix) {
    const origin = (aliasPrefix.dataset.origin || window.location.host)
      .replace(/^https?:\/\//, "")
      .replace(/\/$/, "");
    aliasPrefix.textContent = origin + "/";
  }
  if (aliasHint) aliasHint.textContent = "Letters, numbers, hyphens and underscores.";

  let lastShortUrl = "";
  let aliasTimer = null;

  aliasInput?.addEventListener("input", () => {
    clearTimeout(aliasTimer);
    const value = aliasInput.value.trim();
    if (!value) {
      aliasHint.textContent = "Letters, numbers, hyphens and underscores.";
      aliasHint.style.color = "";
      return;
    }
    aliasTimer = setTimeout(async () => {
      try {
        const result = await LV.api("/api/links/availability/?alias=" + encodeURIComponent(value));
        aliasHint.textContent = result.data.message || "";
        aliasHint.style.color = result.data.available ? "var(--success)" : "var(--error)";
      } catch (error) {
        aliasHint.textContent = "We couldn't check that alias.";
        aliasHint.style.color = "var(--warning)";
      }
    }, 380);
  });

  shortenForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorBox.hidden = true;
    const url = document.getElementById("tool-url").value.trim();
    const alias = aliasInput.value.trim();
    if (!url) {
      errorBox.querySelector("span").textContent = "Please enter the URL you want to shorten.";
      errorBox.hidden = false;
      return;
    }
    const submit = document.getElementById("tool-shorten-submit");
    if (submit.dataset.lvBusy === "1") return;
    LV.busy(submit, true, "Shortening…");
    try {
      const result = await LV.api("/api/links/", { method: "POST", body: { url, alias } });
      const data = result.data || {};
      lastShortUrl = data.short_url;
      shortUrlLink.textContent = data.short_url;
      shortUrlLink.href = data.short_url;
      shortOriginal.textContent = data.original_url;
      const open = document.getElementById("tool-short-open");
      if (open) open.href = data.short_url;

      const utm = document.getElementById("tool-short-utm");
      if (utm) {
        utm.href = "/tools/?url=" + encodeURIComponent(data.original_url) + "#utm";
      }

      emptyResult.hidden = true;
      shortResult.hidden = false;
      document.getElementById("tool-short-copy").onclick = (copyEvent) =>
        LV.copy(data.short_url, copyEvent.currentTarget);
      if (window.lucide) {
        try {
          window.lucide.createIcons({ attrs: { "stroke-width": 1.8 } });
        } catch (iconError) {
          /* noop */
        }
      }
      shortenForm.reset();
      aliasHint.textContent = "Letters, numbers, hyphens and underscores.";
      aliasHint.style.color = "";
      LV.toast("Short link ready.", "success");
    } catch (error) {
      errorBox.querySelector("span").textContent = error.message;
      errorBox.hidden = false;
    } finally {
      LV.busy(submit, false);
    }
  });

  /* ---------------- QR ---------------- */
  const qrForm = document.getElementById("tool-qr-form");
  const qrImage = document.getElementById("tool-qr-image");
  const qrResult = document.getElementById("tool-result-qr");
  const qrError = document.getElementById("tool-qr-error");
  const qrSize = document.getElementById("qr-size");
  const qrSizeLabel = document.getElementById("qr-size-label");

  qrSize?.addEventListener("input", () => {
    qrSizeLabel.textContent = qrSize.value + " px";
  });

  function qrPayload() {
    return {
      url: document.getElementById("qr-url").value.trim(),
      name: document.getElementById("qr-name").value.trim() || "QR code",
      fg_color: document.getElementById("qr-fg").value,
      bg_color: document.getElementById("qr-bg").value,
      size: Number(qrSize.value),
      error_correction: document.getElementById("qr-ecc").value,
    };
  }

  qrForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    qrError.hidden = true;
    const payload = qrPayload();
    if (!payload.url) {
      qrError.querySelector("span").textContent = "Enter the URL to encode.";
      qrError.hidden = false;
      return;
    }
    const submit = document.getElementById("tool-qr-submit");
    if (submit.dataset.lvBusy === "1") return;
    LV.busy(submit, true, "Generating…");
    try {
      const result = await LV.api("/api/qr/", { method: "POST", body: payload });
      const data = result.data;
      qrImage.src = data.image_url;
      const png = document.getElementById("tool-qr-png");
      const svg = document.getElementById("tool-qr-svg");
      png.hidden = false;
      svg.hidden = false;
      png.href = data.png_url;
      png.setAttribute("download", "linkvora-qr.png");
      svg.href = data.svg_url;
      svg.setAttribute("download", "linkvora-qr.svg");
      emptyResult.hidden = true;
      shortResult.hidden = true;
      qrResult.hidden = false;
      document.getElementById("tool-qr-note").textContent = "Encoded: " + data.target_url;
      LV.toast("QR code generated.", "success");
    } catch (error) {
      qrError.querySelector("span").textContent = error.message;
      qrError.hidden = false;
    } finally {
      LV.busy(submit, false);
    }
  });

  document.getElementById("tool-qr-preview")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const payload = qrPayload();
    if (!payload.url) {
      qrError.querySelector("span").textContent = "Enter the URL to preview.";
      qrError.hidden = false;
      return;
    }
    qrError.hidden = true;
    LV.busy(button, true);
    try {
      const result = await LV.api("/api/qr/preview/", { method: "POST", body: payload });
      qrImage.src = result.data.data_uri;
      emptyResult.hidden = true;
      shortResult.hidden = true;
      qrResult.hidden = false;
      document.getElementById("tool-qr-png").hidden = true;
      document.getElementById("tool-qr-svg").hidden = true;
      document.getElementById("tool-qr-note").textContent =
        "Preview only — press “Generate QR code” to save and download.";
    } catch (error) {
      qrError.querySelector("span").textContent = error.message;
      qrError.hidden = false;
    } finally {
      LV.busy(button, false);
    }
  });

  document.getElementById("tool-short-qr")?.addEventListener("click", async (event) => {
    if (!lastShortUrl) return;
    const button = event.currentTarget;
    LV.busy(button, true);
    try {
      const result = await LV.api("/api/qr/", {
        method: "POST",
        body: { url: lastShortUrl, name: "QR for short link" },
      });
      const data = result.data;
      qrImage.src = data.image_url;
      const png = document.getElementById("tool-qr-png");
      const svg = document.getElementById("tool-qr-svg");
      png.hidden = false;
      svg.hidden = false;
      png.href = data.png_url;
      svg.href = data.svg_url;
      document.getElementById("tool-qr-note").textContent = "Encoded: " + data.target_url;
      emptyResult.hidden = true;
      shortResult.hidden = true;
      qrResult.hidden = false;
    } catch (error) {
      LV.toast(error.message, "error");
    } finally {
      LV.busy(button, false);
    }
  });

  // Deep link support: /tools/?url=…#utm or #qr
  const params = new URLSearchParams(window.location.search);
  const preset = params.get("url");
  if (preset) {
    const utmUrl = document.getElementById("utm-url");
    const qrUrl = document.getElementById("qr-url");
    const toolUrl = document.getElementById("tool-url");
    [utmUrl, qrUrl, toolUrl].forEach((input) => {
      if (input) input.value = preset;
    });
  }
  const requestedTab = params.get("tab") || window.location.hash.replace("#", "");
  if (["shorten", "qr", "utm"].includes(requestedTab)) activate(requestedTab);
})();
