/* ==========================================================================
   QR studio — generate, preview, list, rename and delete QR codes
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const page = document.getElementById("qr-page");
  if (!page) return;

  const form = document.getElementById("qr-form");
  const linkSelect = document.getElementById("qr-link");
  const urlInput = document.getElementById("qr-url");
  const nameInput = document.getElementById("qr-name");
  const fgInput = document.getElementById("qr-fg");
  const bgInput = document.getElementById("qr-bg");
  const sizeInput = document.getElementById("qr-size");
  const sizeValue = document.getElementById("qr-size-value");
  const eccInput = document.getElementById("qr-ecc");
  const errorBox = document.getElementById("qr-error");
  const submit = document.getElementById("qr-submit");
  const previewBtn = document.getElementById("qr-preview-btn");
  const image = document.getElementById("qr-image");
  const placeholder = document.getElementById("qr-placeholder");
  const pngLink = document.getElementById("qr-png");
  const svgLink = document.getElementById("qr-svg");
  const targetLabel = document.getElementById("qr-target");
  const grid = document.getElementById("qr-grid");
  const empty = document.getElementById("qr-empty");
  const count = document.getElementById("qr-count");
  const renameModal = document.getElementById("qr-rename-modal");
  const renameForm = document.getElementById("qr-rename-form");
  const renameInput = document.getElementById("qr-rename-input");
  let renameId = null;

  function showError(message) {
    errorBox.querySelector("span").textContent = message;
    errorBox.hidden = false;
  }

  function showPreview(src, target, downloads) {
    image.src = src;
    image.hidden = false;
    placeholder.hidden = true;
    if (targetLabel) targetLabel.textContent = target || "";
    if (downloads) {
      pngLink.href = downloads.png;
      svgLink.href = downloads.svg;
      pngLink.hidden = false;
      svgLink.hidden = false;
    } else {
      pngLink.hidden = true;
      svgLink.hidden = true;
    }
  }

  function payload() {
    const data = {
      name: nameInput.value.trim() || "QR code",
      fg_color: fgInput.value,
      bg_color: bgInput.value,
      size: Number(sizeInput.value),
      error_correction: eccInput.value,
    };
    const linkId = linkSelect.value;
    if (linkId) data.link_id = Number(linkId);
    else data.url = urlInput.value.trim();
    return data;
  }

  function ensureTarget() {
    if (linkSelect.value) return true;
    if (!urlInput.value.trim()) {
      showError("Choose one of your links or enter a URL to encode.");
      urlInput.focus();
      return false;
    }
    return true;
  }

  sizeInput.addEventListener("input", () => {
    sizeValue.textContent = sizeInput.value;
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submit.dataset.lvBusy === "1") return;
    errorBox.hidden = true;
    if (!ensureTarget()) return;
    LV.busy(submit, true, "Generating…");
    try {
      const result = await LV.api("/api/qr/", { method: "POST", body: payload() });
      const data = result.data || {};
      showPreview(data.image_url, data.target_url, { png: data.png_url, svg: data.svg_url });
      LV.toast("QR code saved.", "success");
      loadCodes();
    } catch (error) {
      showError(error.message);
    } finally {
      LV.busy(submit, false);
    }
  });

  previewBtn.addEventListener("click", async () => {
    errorBox.hidden = true;
    if (!ensureTarget()) return;
    const data = payload();
    if (!data.url && !data.link_id) return;
    LV.busy(previewBtn, true, "Previewing…");
    try {
      const selected = linkSelect.selectedOptions[0];
      const body = {
        fg_color: data.fg_color,
        bg_color: data.bg_color,
        size: data.size,
        error_correction: data.error_correction,
        url: data.link_id ? selected && selected.dataset.url : data.url,
      };
      if (!body.url) {
        showError("That link doesn't have a public URL yet.");
        return;
      }
      const result = await LV.api("/api/qr/preview/", { method: "POST", body });
      showPreview(result.data.data_uri, result.data.target_url, null);
    } catch (error) {
      showError(error.message);
    } finally {
      LV.busy(previewBtn, false);
    }
  });

  function card(item) {
    const node = LV.el("article", { class: "qr-card", "data-qr-id": item.id });
    const frame = LV.el("a", { href: item.image_url, target: "_blank", rel: "noopener", class: "qr-card__frame" });
    const img = LV.el("img", { src: item.image_url, alt: "QR code " + item.name, loading: "lazy" });
    frame.appendChild(img);

    const body = LV.el("div", { class: "qr-card__body" });
    body.append(
      LV.el("strong", { text: item.name }),
      LV.el("span", { class: "tiny muted truncate", text: item.target_url })
    );

    const actions = LV.el("div", { class: "qr-card__actions" });
    const make = (label, attrs) => {
      const button = LV.el("button", Object.assign({ type: "button", class: "icon-btn", title: label, "aria-label": label }, attrs));
      button.innerHTML = '<i data-lucide="' + attrs.icon + '"></i>';
      return button;
    };

    actions.append(
      make("Download PNG", { icon: "download", "data-qr-download": item.png_url, "data-qr-name": item.name }),
      make("Download SVG", { icon: "file-code", "data-qr-download": item.svg_url, "data-qr-name": item.name }),
      make("Copy target", { icon: "copy", "data-qr-copy": item.target_url }),
      make("Rename", { icon: "pencil", "data-qr-rename": item.id, "data-qr-title": item.name }),
      make("Delete", { icon: "trash-2", "data-qr-delete": item.id, "data-qr-title": item.name })
    );

    node.append(frame, body, actions);
    return node;
  }

  async function loadCodes() {
    grid.setAttribute("aria-busy", "true");
    if (!grid.children.length) {
      grid.innerHTML = Array.from({ length: 3 })
        .map(
          () => '<div class="qr-tile"><div class="skeleton" style="aspect-ratio:1;width:100%"></div><div class="skeleton" style="height:14px;width:60%"></div><div class="skeleton" style="height:12px;width:80%"></div></div>'
        )
        .join("");
    }
    try {
      const result = await LV.api("/api/qr/");
      const items = (result.data && result.data.items) || [];
      grid.innerHTML = "";
      empty.hidden = items.length > 0;
      count.textContent = items.length;
      if (!items.length) return;
      items.forEach((item) => grid.appendChild(card(item)));
      if (window.lucide && window.lucide.createIcons) {
        try {
          window.lucide.createIcons({ attrs: { "stroke-width": 1.8 } });
        } catch (error) {
          /* noop */
        }
      }
    } catch (error) {
      grid.innerHTML = "";
      empty.hidden = false;
    } finally {
      grid.removeAttribute("aria-busy");
    }
  }

  page.addEventListener("click", async (event) => {
    const download = event.target.closest("[data-qr-download]");
    if (download) {
      const anchor = LV.el("a", {
        href: download.dataset.qrDownload,
        download: (download.dataset.qrName || "linkvora-qr") + (download.dataset.qrDownload.includes("svg") ? ".svg" : ".png"),
      });
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      LV.toast("Download started.", "success");
      return;
    }

    const copy = event.target.closest("[data-qr-copy]");
    if (copy) {
      LV.copy(copy.dataset.qrCopy, copy);
      return;
    }

    const rename = event.target.closest("[data-qr-rename]");
    if (rename) {
      renameId = rename.dataset.qrRename;
      renameInput.value = rename.dataset.qrTitle;
      LV.openModal(renameModal);
      return;
    }

    const del = event.target.closest("[data-qr-delete]");
    if (del) {
      const confirmed = await LV.confirm({
        title: 'Delete “' + del.dataset.qrTitle + '”?',
        message: "The saved QR code is removed. Any PNG or SVG you already downloaded keeps working.",
        confirmText: "Delete QR code",
        danger: true,
      });
      if (!confirmed) return;
      const result = await LV.runAction(del, () =>
        LV.api("/api/qr/" + del.dataset.qrDelete + "/", { method: "DELETE" })
      );
      if (!result.ok) return;
      LV.toast("QR code deleted.", "success");
      loadCodes();
    }
  });

  renameForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const value = renameInput.value.trim();
    if (!value) {
      LV.toast("Give the QR code a name.", "warning");
      return;
    }
    const submit = renameForm.querySelector('button[type="submit"]');
    const result = await LV.runAction(submit, () =>
      LV.api("/api/qr/" + renameId + "/", { method: "PATCH", body: { name: value } })
    );
    if (!result.ok) return;
    LV.closeModal(renameModal);
    LV.toast("QR code renamed.", "success");
    loadCodes();
  });

  linkSelect.addEventListener("change", () => {
    if (linkSelect.value) urlInput.value = "";
  });

  loadCodes();
})();
