/* ==========================================================================
   Link detail — edit modal, duplicate, archive, permanent delete, QR
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const root = document.getElementById("link-detail");
  if (!root) return;

  const linkId = root.dataset.id;
  const alias = root.dataset.alias;
  const shortUrl = root.dataset.shortUrl;

  function flashAndGo(message, url) {
    try {
      sessionStorage.setItem("lv-flash", message);
    } catch (error) {
      /* ignore */
    }
    window.location.href = url;
  }

  if (new URLSearchParams(window.location.search).get("edit") === "1") {
    const modal = document.getElementById("edit-modal");
    if (modal) LV.openModal(modal);
  }

  const form = document.getElementById("edit-link-form");
  const errorBox = document.getElementById("edit-error");
  const submit = document.getElementById("edit-submit");

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (errorBox) errorBox.hidden = true;

    const payload = {
      url: document.getElementById("edit-url").value.trim(),
      alias: document.getElementById("edit-alias").value.trim(),
      description: document.getElementById("edit-description").value,
      expires_at: document.getElementById("edit-expires").value || null,
      status: document.getElementById("edit-status").value,
      folder_id: document.getElementById("edit-folder").value || null,
      campaign_id: document.getElementById("edit-campaign").value || null,
    };

    const password = document.getElementById("edit-password");
    const removePassword = document.getElementById("edit-remove-password");
    if (removePassword && removePassword.checked) payload.password = "";
    else if (password && password.value) payload.password = password.value;

    LV.busy(submit, true);
    try {
      await LV.api("/api/links/" + linkId + "/", { method: "PATCH", body: payload });
      flashAndGo("Link updated.", "/links/" + encodeURIComponent(alias) + "/");
    } catch (error) {
      if (errorBox) {
        const message = error.errors && Object.keys(error.errors).length
          ? Object.values(error.errors)[0][0]
          : error.message;
        errorBox.querySelector("span").textContent = message;
        errorBox.hidden = false;
      } else {
        LV.toast(error.message, "error");
      }
    } finally {
      LV.busy(submit, false);
    }
  });

  document.getElementById("create-qr")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    LV.busy(button, true);
    try {
      await LV.api("/api/qr/", { method: "POST", body: { link_id: Number(linkId), name: "QR for /" + alias + "/", size: 420 } });
      flashAndGo("QR code generated.", "/links/" + encodeURIComponent(alias) + "/");
    } catch (error) {
      LV.toast(error.message, "error");
      LV.busy(button, false);
    }
  });

  document.getElementById("duplicate-link")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    LV.busy(button, true);
    try {
      const result = await LV.api("/api/links/" + linkId + "/duplicate/", { method: "POST" });
      flashAndGo("Duplicated as /" + result.data.alias + "/", "/links/" + encodeURIComponent(result.data.alias) + "/");
    } catch (error) {
      LV.toast(error.message, "error");
      LV.busy(button, false);
    }
  });

  document.getElementById("archive-link")?.addEventListener("click", async () => {
    const confirmed = await LV.confirm({
      title: "Archive this link?",
      message: "The link stops redirecting but keeps its click history. You can restore it any time.",
      confirmText: "Archive link",
    });
    if (!confirmed) return;
    try {
      await LV.api("/api/links/" + linkId + "/", { method: "DELETE" });
      flashAndGo("Link archived.", "/links/?status=archived");
    } catch (error) {
      LV.toast(error.message, "error");
    }
  });

  document.getElementById("restore-link")?.addEventListener("click", async () => {
    try {
      await LV.api("/api/links/" + linkId + "/restore/", { method: "POST" });
      flashAndGo("Link restored.", "/links/" + encodeURIComponent(alias) + "/");
    } catch (error) {
      LV.toast(error.message, "error");
    }
  });

  document.getElementById("delete-link")?.addEventListener("click", async () => {
    const confirmed = await LV.confirm({
      title: "Delete /" + alias + "/ permanently?",
      message:
        "The short link and all of its click history are removed. This cannot be undone. Consider archiving instead.",
      confirmText: "Delete permanently",
      danger: true,
    });
    if (!confirmed) return;
    try {
      await LV.api("/api/links/" + linkId + "/?permanent=true", { method: "DELETE" });
      flashAndGo("Link deleted permanently.", "/links/");
    } catch (error) {
      LV.toast(error.message, "error");
    }
  });
})();
