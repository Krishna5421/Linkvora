/* ==========================================================================
   Landing page — shorten flow, guest history, success panel, QR preview
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const form = document.getElementById("shorten-form");
  const stage = document.getElementById("hero-stage");
  const HISTORY_KEY = "lv-links";
  const MAX_HISTORY = 10;

  /* ------------------------------------------------------------------------
     Scroll parallax (GSAP ScrollTrigger, optional)
     ------------------------------------------------------------------------ */
  if (stage && window.gsap && window.ScrollTrigger && LV.animationsEnabled()) {
    try {
      window.gsap.registerPlugin(window.ScrollTrigger);
      window.gsap.to(".stage__rings", {
        yPercent: 10,
        ease: "none",
        scrollTrigger: { trigger: "#hero", start: "top top", end: "bottom top", scrub: true },
      });
      // The floating cards are already animated by their CSS `floatCard`
      // keyframes, which override inline transforms; a scrub tween on the same
      // property only cost work without changing a pixel.
    } catch (error) {
      /* parallax is progressive enhancement */
    }
  }

  /* ------------------------------------------------------------------------
     Guest history (localStorage, seeded from the server session)
     ------------------------------------------------------------------------ */
  function readHistory() {
    try {
      const value = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
      return Array.isArray(value) ? value : [];
    } catch (error) {
      return [];
    }
  }

  function writeHistory(items) {
    try {
      localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(0, MAX_HISTORY)));
    } catch (error) {
      /* storage may be unavailable in private mode */
    }
  }

  function seedFromServer() {
    const node = document.getElementById("guest-recent");
    if (!node) return;
    let serverItems = [];
    try {
      serverItems = JSON.parse(node.textContent || "[]");
    } catch (error) {
      serverItems = [];
    }
    if (!serverItems.length) return;
    const current = readHistory();
    const seen = new Set(current.map((item) => item.id));
    const merged = current.concat(serverItems.filter((item) => !seen.has(item.id)));
    if (merged.length !== current.length) writeHistory(merged);
  }

  const ICONS = {
    copy: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>',
    open: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><path d="M15 3h6v6M10 14 21 3"/></svg>',
    trash: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/></svg>',
  };

  function renderHistory() {
    const section = document.getElementById("recent");
    const list = document.getElementById("recent-list");
    if (!section || !list) return;

    const items = readHistory();
    section.hidden = items.length === 0;
    list.innerHTML = "";

    items.forEach((item) => {
      const row = LV.el("div", { class: "recent-item" });

      const wrap = LV.el("div", { class: "recent-item__url" });
      const short = LV.el("a", {
        class: "recent-item__short",
        href: item.short,
        target: "_blank",
        rel: "noopener",
        text: item.short,
      });
      const original = LV.el("span", { class: "recent-item__orig", text: item.url });
      wrap.append(short, original);

      const actions = LV.el("div", { class: "recent-item__actions" });

      const copyBtn = LV.el("button", {
        class: "icon-btn",
        type: "button",
        "aria-label": "Copy short link",
        title: "Copy",
      });
      copyBtn.innerHTML = ICONS.copy;
      copyBtn.addEventListener("click", () => LV.copy(item.short, copyBtn));

      const openLink = LV.el("a", {
        class: "icon-btn",
        href: item.short,
        target: "_blank",
        rel: "noopener",
        "aria-label": "Open short link",
        title: "Open",
      });
      openLink.innerHTML = ICONS.open;

      const removeBtn = LV.el("button", {
        class: "icon-btn",
        type: "button",
        "aria-label": "Remove from history",
        title: "Remove",
      });
      removeBtn.innerHTML = ICONS.trash;
      removeBtn.addEventListener("click", () => {
        writeHistory(readHistory().filter((entry) => entry.id !== item.id));
        renderHistory();
      });

      actions.append(copyBtn, openLink, removeBtn);
      row.append(wrap, actions);
      list.appendChild(row);
    });
  }

  function pushHistory(payload) {
    const item = {
      id: payload.id,
      alias: payload.alias,
      short: payload.short_url,
      url: payload.original_url,
      date: payload.created_at || new Date().toISOString(),
    };
    const rest = readHistory().filter((entry) => entry.id !== item.id);
    writeHistory([item].concat(rest));
    renderHistory();
  }

  const clearBtn = document.getElementById("clear-history");
  if (clearBtn) {
    clearBtn.addEventListener("click", async () => {
      const ok = await LV.confirm({
        title: "Clear your local history?",
        message:
          "This removes the recent links list from this browser. The links themselves keep working.",
        confirmText: "Clear history",
        danger: true,
      });
      if (!ok) return;
      writeHistory([]);
      renderHistory();
      LV.toast("Local history cleared.", "success");
    });
  }

  seedFromServer();
  renderHistory();

  /* ------------------------------------------------------------------------
     Hero form
     ------------------------------------------------------------------------ */
  if (!form) return;

  const urlInput = document.getElementById("hero-url");
  const aliasRow = document.getElementById("alias-row");
  const aliasToggle = document.getElementById("alias-toggle");
  const aliasInput = document.getElementById("hero-alias");
  const aliasStatus = document.getElementById("alias-status");
  const aliasPrefix = document.getElementById("alias-prefix");
  const errorBox = document.getElementById("hero-error");
  const submitBtn = document.getElementById("hero-submit");

  if (aliasPrefix) aliasPrefix.textContent = window.location.host + "/";

  let aliasAvailable = null;
  let aliasTimer = null;
  let submitting = false;

  function showError(message, field) {
    if (!errorBox) return;
    const span = errorBox.querySelector("span");
    if (span) span.textContent = message;
    errorBox.hidden = !message;
    if (urlInput) urlInput.setAttribute("aria-invalid", field === "url" ? "true" : "false");
    if (aliasInput) aliasInput.setAttribute("aria-invalid", field === "alias" ? "true" : "false");
  }

  function validateUrl(raw) {
    const value = (raw || "").trim();
    if (!value) return { ok: false, message: "Paste a link first — we can't shorten an empty box." };
    const candidate = /^[a-z][a-z0-9+.-]*:/i.test(value) ? value : "https://" + value;
    let parsed;
    try {
      parsed = new URL(candidate);
    } catch (error) {
      return { ok: false, message: "That doesn't look like a valid URL. Please check the address." };
    }
    if (!["http:", "https:"].includes(parsed.protocol)) {
      return {
        ok: false,
        message: "Only http:// and https:// links can be shortened.",
      };
    }
    if (!parsed.hostname || !parsed.hostname.includes(".")) {
      return { ok: false, message: "That URL is missing a valid domain name." };
    }
    return { ok: true, value: parsed.toString() };
  }

  aliasToggle?.addEventListener("click", () => {
    const expanded = aliasToggle.getAttribute("aria-expanded") === "true";
    aliasToggle.setAttribute("aria-expanded", String(!expanded));
    aliasRow.hidden = expanded;
    if (!expanded) aliasInput.focus();
  });

  function setAliasStatus(text, state) {
    if (!aliasStatus) return;
    aliasStatus.textContent = text || "";
    aliasStatus.classList.remove("is-free", "is-taken");
    if (state) aliasStatus.classList.add(state);
  }

  function checkAlias() {
    const alias = (aliasInput?.value || "").trim();
    aliasAvailable = null;
    if (!alias) {
      setAliasStatus("");
      return;
    }
    if (!/^[A-Za-z0-9][A-Za-z0-9_-]{1,38}[A-Za-z0-9]$/.test(alias)) {
      setAliasStatus("3–40 characters", "is-taken");
      return;
    }
    setAliasStatus("Checking…", null);
    LV.api("/api/links/availability/?alias=" + encodeURIComponent(alias))
      .then((result) => {
        const data = result.data || {};
        aliasAvailable = Boolean(data.available);
        setAliasStatus(data.available ? "Available" : "Taken", data.available ? "is-free" : "is-taken");
      })
      .catch(() => {
        setAliasStatus("");
        aliasAvailable = null;
      });
  }

  aliasInput?.addEventListener("input", () => {
    clearTimeout(aliasTimer);
    aliasTimer = setTimeout(checkAlias, 420);
  });

  urlInput?.addEventListener("input", () => {
    if (errorBox && !errorBox.hidden) showError("");
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submitting) return;
    showError("");

    const check = validateUrl(urlInput.value);
    if (!check.ok) {
      showError(check.message, "url");
      urlInput.focus();
      urlInput.setAttribute("aria-invalid", "true");
      return;
    }

    const alias = (aliasInput?.value || "").trim();
    if (alias && aliasAvailable === false) {
      showError("This alias is already taken. Try another one.", "alias");
      aliasInput.focus();
      return;
    }

    submitting = true;
    LV.busy(submitBtn, true, "Shortening…");

    try {
      const payload = await LV.api("/api/links/", {
        method: "POST",
        body: { url: check.value, alias: alias || undefined },
      });
      const data = payload.data || {};
      pushHistory(data);
      showResult(data);
      form.reset();
      if (aliasRow) aliasRow.hidden = true;
      if (aliasToggle) aliasToggle.setAttribute("aria-expanded", "false");
      setAliasStatus("");
      LV.toast("Short link created.", "success");
    } catch (error) {
      const errors = error.errors || {};
      const fieldError = errors.alias?.[0] || errors.url?.[0];
      showError(fieldError || error.message, errors.alias ? "alias" : "url");
      if (!fieldError && error.status !== 400) {
        LV.toast(error.message, "error");
      }
    } finally {
      submitting = false;
      LV.busy(submitBtn, false);
    }
  });

  /* ------------------------------------------------------------------------
     Success result panel
     ------------------------------------------------------------------------ */
  let lastResult = null;

  function showResult(data) {
    lastResult = data;
    const modal = document.getElementById("link-result");
    if (!modal) return;

    const shortLink = document.getElementById("result-short");
    shortLink.textContent = data.short_url;
    shortLink.href = data.short_url;
    document.getElementById("result-original").textContent = data.original_url;
    document.getElementById("result-open").href = data.short_url;
    document.getElementById("result-alias-note").textContent = data.is_custom_alias
      ? "Custom alias locked in."
      : "Tip: give it a branded alias next time.";

    const guestPrompt = document.getElementById("result-guest-prompt");
    const memberActions = document.getElementById("result-member-actions");
    if (guestPrompt) guestPrompt.hidden = Boolean(window.LV_USER_AUTHED);
    if (memberActions) memberActions.hidden = !window.LV_USER_AUTHED;

    const utm = document.getElementById("result-utm");
    if (utm) {
      utm.href = "/tools/?url=" + encodeURIComponent(data.original_url || data.short_url) + "&tab=utm";
    }

    LV.openModal(modal);
  }

  document.getElementById("result-copy")?.addEventListener("click", (event) => {
    if (lastResult) LV.copy(lastResult.short_url, event.currentTarget);
  });

  document.getElementById("result-share")?.addEventListener("click", async () => {
    if (!lastResult) return;
    const shareData = {
      title: "Linkvora short link",
      text: "Here's a short link:",
      url: lastResult.short_url,
    };
    if (navigator.share) {
      try {
        await navigator.share(shareData);
        return;
      } catch (error) {
        if (error && error.name === "AbortError") return;
      }
    }
    await LV.copy(lastResult.short_url);
  });

  document.getElementById("result-qr")?.addEventListener("click", async (event) => {
    if (!lastResult) return;
    const button = event.currentTarget;
    LV.busy(button, true);
    try {
      const result = await LV.api("/api/qr/", {
        method: "POST",
        body: {
          link_id: lastResult.id,
          name: "QR for /" + lastResult.alias + "/",
          size: 420,
        },
      });
      const image = document.getElementById("qr-image");
      const download = document.getElementById("qr-download");
      image.src = result.data.image_url + "?format=png";
      download.href = result.data.png_url;
      download.setAttribute("download", "linkvora-" + lastResult.alias + ".png");
      LV.closeModal(document.getElementById("link-result"));
      LV.openModal(document.getElementById("qr-modal"));
    } catch (error) {
      LV.toast(error.message, "error");
    } finally {
      LV.busy(button, false);
    }
  });
})();
