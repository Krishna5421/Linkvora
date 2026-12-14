/* ==========================================================================
   Workspace organisation — folders and campaigns
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  function flashReload(message) {
    try {
      sessionStorage.setItem("lv-flash", message);
    } catch (error) {
      /* ignore */
    }
    window.location.reload();
  }

  function showError(box, error) {
    if (!box) {
      LV.toast(error.message, "error");
      return;
    }
    const message =
      error.errors && Object.keys(error.errors).length
        ? Object.values(error.errors)[0][0]
        : error.message;
    box.querySelector("span").textContent = message;
    box.hidden = false;
  }

  function icon() {
    if (window.lucide && window.lucide.createIcons) {
      try {
        window.lucide.createIcons({ attrs: { "stroke-width": 1.8 } });
      } catch (error) {
        /* noop */
      }
    }
  }

  /* ---------------- Folders ---------------- */
  const foldersPage = document.getElementById("folders-page");
  if (foldersPage) {
    const modal = document.getElementById("folder-modal");
    const form = document.getElementById("folder-form");
    const title = document.getElementById("folder-modal-title");
    const nameInput = document.getElementById("folder-name");
    const colorInput = document.getElementById("folder-color");
    const errorBox = document.getElementById("folder-error");
    const submit = document.getElementById("folder-submit");
    let editingId = null;

    function openCreate() {
      editingId = null;
      form.reset();
      colorInput.value = "#8067FF";
      title.textContent = "New folder";
      errorBox.hidden = true;
      LV.openModal(modal);
    }

    document.getElementById("new-folder")?.addEventListener("click", openCreate);
    foldersPage.querySelectorAll("[data-modal-open='#folder-modal']").forEach((button) => {
      if (button.id !== "new-folder") button.addEventListener("click", openCreate);
    });

    foldersPage.addEventListener("click", (event) => {
      const edit = event.target.closest("[data-folder-edit]");
      if (edit) {
        editingId = edit.dataset.folderEdit;
        nameInput.value = edit.dataset.folderName;
        colorInput.value = edit.dataset.folderColor || "#8067FF";
        title.textContent = "Rename folder";
        errorBox.hidden = true;
        LV.openModal(modal);
        return;
      }
      const del = event.target.closest("[data-folder-delete]");
      if (del) {
        LV.confirm({
          title: 'Delete folder “' + del.dataset.folderName + '”?',
          message:
            "The folder is removed, but its " +
            del.dataset.folderLinks +
            " links are kept and moved to Unfiled. No links are deleted.",
          confirmText: "Delete folder",
          danger: true,
        }).then(async (confirmed) => {
          if (!confirmed) return;
          const result = await LV.runAction(del, () =>
            LV.api("/api/folders/" + del.dataset.folderDelete + "/", { method: "DELETE" })
          );
          if (!result.ok) return;
          flashReload(result.value.message);
        });
      }
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.hidden = true;
      const payload = { name: nameInput.value.trim(), color: colorInput.value };
      if (!payload.name) {
        showError(errorBox, { message: "Give this folder a name.", errors: {} });
        return;
      }
      if (submit.dataset.lvBusy === "1") return;
      LV.busy(submit, true, "Saving…");
      try {
        if (editingId) {
          const result = await LV.api("/api/folders/" + editingId + "/", { method: "PATCH", body: payload });
          flashReload(result.message || "Folder updated.");
        } else {
          const result = await LV.api("/api/folders/", { method: "POST", body: payload });
          flashReload(result.message || "Folder created.");
        }
      } catch (error) {
        showError(errorBox, error);
        LV.busy(submit, false);
      }
    });
  }

  /* ---------------- Campaigns ---------------- */
  const campaignsPage = document.getElementById("campaigns-page");
  if (campaignsPage) {
    const modal = document.getElementById("campaign-modal");
    const form = document.getElementById("campaign-form");
    const title = document.getElementById("campaign-modal-title");
    const errorBox = document.getElementById("campaign-error");
    const submit = document.getElementById("campaign-submit");
    let editingId = null;

    const fields = {
      name: document.getElementById("campaign-name"),
      description: document.getElementById("campaign-description"),
      start: document.getElementById("campaign-start"),
      end: document.getElementById("campaign-end"),
      status: document.getElementById("campaign-status"),
    };

    function openCreate() {
      editingId = null;
      form.reset();
      fields.status.value = "active";
      title.textContent = "New campaign";
      errorBox.hidden = true;
      LV.openModal(modal);
    }

    document.getElementById("new-campaign")?.addEventListener("click", openCreate);
    campaignsPage.querySelectorAll("[data-modal-open='#campaign-modal']").forEach((button) => {
      if (button.id !== "new-campaign") button.addEventListener("click", openCreate);
    });

    if (window.location.hash === "#new") openCreate();

    campaignsPage.addEventListener("click", (event) => {
      const edit = event.target.closest("[data-campaign-edit]");
      if (edit) {
        let data = {};
        try {
          data = JSON.parse(edit.dataset.campaign || "{}");
        } catch (error) {
          data = {};
        }
        editingId = edit.dataset.campaignEdit;
        fields.name.value = data.name || "";
        fields.description.value = data.description || "";
        fields.start.value = data.start || "";
        fields.end.value = data.end || "";
        fields.status.value = data.status || "active";
        title.textContent = "Edit campaign";
        errorBox.hidden = true;
        LV.openModal(modal);
        return;
      }
      const del = event.target.closest("[data-campaign-delete]");
      if (del) {
        LV.confirm({
          title: 'Delete campaign “' + del.dataset.campaignName + '”?',
          message: "Links stay in your workspace and simply lose their campaign assignment.",
          confirmText: "Delete campaign",
          danger: true,
        }).then(async (confirmed) => {
          if (!confirmed) return;
          const result = await LV.runAction(del, () =>
            LV.api("/api/campaigns/" + del.dataset.campaignDelete + "/", { method: "DELETE" })
          );
          if (!result.ok) return;
          flashReload(result.value.message);
        });
      }
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.hidden = true;
      const payload = {
        name: fields.name.value.trim(),
        description: fields.description.value.trim(),
        start_date: fields.start.value || null,
        end_date: fields.end.value || null,
        status: fields.status.value,
      };
      if (!payload.name) {
        showError(errorBox, { message: "Give this campaign a name.", errors: {} });
        return;
      }
      if (submit.dataset.lvBusy === "1") return;
      LV.busy(submit, true, "Saving…");
      try {
        if (editingId) {
          const result = await LV.api("/api/campaigns/" + editingId + "/", { method: "PATCH", body: payload });
          flashReload(result.message || "Campaign updated.");
        } else {
          const result = await LV.api("/api/campaigns/", { method: "POST", body: payload });
          flashReload(result.message || "Campaign created.");
        }
      } catch (error) {
        showError(errorBox, error);
        LV.busy(submit, false);
      }
    });
  }

  icon();
})();
