/* ==========================================================================
   Link-in-bio manager — profile, links, ordering and live preview
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const page = document.getElementById("bio-page");
  if (!page) return;

  const frame = document.getElementById("bio-preview");
  let editingId = null;

  function refreshPreview() {
    if (frame) frame.src = frame.src.split("?")[0] + "?t=" + Date.now();
  }

  function saveProfile(event) {
    event.preventDefault();
    const button = document.getElementById("bio-save");
    if (button.dataset.lvBusy === "1") return;
    LV.busy(button, true, "Saving…");
    LV.api("/api/bio/", {
      method: "PATCH",
      body: {
        title: document.getElementById("bio-title").value,
        bio: document.getElementById("bio-bio").value,
        theme: document.getElementById("bio-theme").value,
        button_style: document.getElementById("bio-button-style").value,
        is_published: document.getElementById("bio-published").checked,
        show_branding: document.getElementById("bio-branding").checked,
      },
    })
      .then(() => {
        LV.toast("Bio page saved.", "success");
        refreshPreview();
      })
      .catch((error) => LV.toast(error.message, "error"))
      .finally(() => LV.busy(button, false));
  }

    document.getElementById("bio-page-form").addEventListener("submit", saveProfile);

  const linkForm = document.getElementById("bio-link-form");
  const labelInput = document.getElementById("bio-link-label");
  const urlInput = document.getElementById("bio-link-url");
  const submit = document.getElementById("bio-link-submit");
  const cancel = document.getElementById("bio-link-cancel");

  function resetLinkForm() {
    editingId = null;
    linkForm.reset();
    submit.textContent = "Add link";
    cancel.hidden = true;
  }

  linkForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const payload = { label: labelInput.value.trim(), url: urlInput.value.trim() };
    if (!payload.label || !payload.url) {
      LV.toast("Add both a label and a URL.", "warning");
      return;
    }
    if (submit.dataset.lvBusy === "1") return;
    LV.busy(submit, true, editingId ? "Saving…" : "Adding…");
    const request = editingId
      ? LV.api("/api/bio/links/" + editingId + "/", { method: "PATCH", body: payload })
      : LV.api("/api/bio/links/", { method: "POST", body: payload });

    request
      .then(() => {
        LV.toast(editingId ? "Link updated." : "Link added.", "success");
        window.location.reload();
      })
      .catch((error) => LV.toast(error.message, "error"))
      .finally(() => LV.busy(submit, false));
  });

  cancel.addEventListener("click", resetLinkForm);

  document.getElementById("bio-links").addEventListener("click", async (event) => {
    const row = event.target.closest(".bio-link-row");
    if (!row) return;
    const id = row.dataset.id;

    const edit = event.target.closest("[data-bio-edit]");
    if (edit) {
      editingId = id;
      labelInput.value = row.dataset.label;
      urlInput.value = row.dataset.url;
      submit.textContent = "Save changes";
      cancel.hidden = false;
      labelInput.focus();
      return;
    }

    const toggle = event.target.closest("[data-bio-toggle]");
    if (toggle) {
      const isActive = row.dataset.active === "1";
      const result = await LV.runAction(toggle, () =>
        LV.api("/api/bio/links/" + id + "/", { method: "PATCH", body: { is_active: !isActive } })
      );
      if (!result.ok) return;
      window.location.reload();
      return;
    }

    const remove = event.target.closest("[data-bio-delete]");
    if (remove) {
      const confirmed = await LV.confirm({
        title: "Remove this bio link?",
        message: "“" + row.dataset.label + "” will be removed from your public page.",
        confirmText: "Remove link",
        danger: true,
      });
      if (!confirmed) return;
      const result = await LV.runAction(remove, () =>
        LV.api("/api/bio/links/" + id + "/", { method: "DELETE" })
      );
      if (!result.ok) return;
      window.location.reload();
      return;
    }

    const move = event.target.closest("[data-bio-move]");
    if (move) {
      const direction = move.dataset.bioMove;
      const sibling = direction === "up" ? row.previousElementSibling : row.nextElementSibling;
      if (!sibling || !sibling.classList.contains("bio-link-row")) return;
      if (direction === "up") row.parentNode.insertBefore(row, sibling);
      else row.parentNode.insertBefore(sibling, row);

      const order = Array.from(document.querySelectorAll(".bio-link-row")).map((item) => Number(item.dataset.id));
      const result = await LV.runAction(move, () =>
        LV.api("/api/bio/links/reorder/", { method: "POST", body: { order } })
      );
      if (result.ok) refreshPreview();
      // Put the rows back in server order when the save failed.
      else window.location.reload();
    }
  });

  document.getElementById("bio-refresh").addEventListener("click", refreshPreview);
})();
