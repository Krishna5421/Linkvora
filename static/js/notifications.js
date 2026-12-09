/* ==========================================================================
   Notification centre — filters, read state, delete
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const page = document.getElementById("notifications-page");
  if (!page) return;

  const chips = LV.$$("[data-filter]");
  const empty = document.getElementById("notifications-filter-empty");
  let filter = "all";

  function applyFilter() {
    let visible = 0;
    LV.$$(".notification-card", page).forEach((card) => {
      const show = filter === "all" || card.dataset.unread === "1";
      card.hidden = !show;
      if (show) visible += 1;
    });
    if (empty) empty.hidden = !(filter === "unread" && visible === 0);
  }

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      chips.forEach((other) => other.classList.remove("is-active"));
      chip.classList.add("is-active");
      filter = chip.dataset.filter;
      applyFilter();
    });
  });

  page.addEventListener("click", async (event) => {
    const mark = event.target.closest("[data-mark-read]");
    if (mark) {
      const card = mark.closest(".notification-card");
      try {
        await LV.api("/api/notifications/" + mark.dataset.markRead + "/read/", { method: "POST" });
        card.dataset.unread = "0";
        card.classList.remove("is-unread");
        mark.remove();
        card.querySelector(".badge--accent")?.remove();
        applyFilter();
      } catch (error) {
        LV.toast(error.message, "error");
      }
      return;
    }

    const del = event.target.closest("[data-delete-note]");
    if (del) {
      const card = del.closest(".notification-card");
      try {
        await LV.api("/api/notifications/" + del.dataset.deleteNote + "/", { method: "DELETE" });
        card.classList.add("is-leaving");
        setTimeout(() => {
          card.remove();
          applyFilter();
        }, 180);
      } catch (error) {
        LV.toast(error.message, "error");
      }
    }
  });

  document.getElementById("mark-all")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    LV.busy(button, true);
    try {
      await LV.api("/api/notifications/read-all/", { method: "POST" });
      LV.$$(".notification-card", page).forEach((card) => {
        card.dataset.unread = "0";
        card.classList.remove("is-unread");
        card.querySelector(".badge--accent")?.remove();
        card.querySelector("[data-mark-read]")?.remove();
      });
      LV.toast("All notifications marked as read.", "success");
      applyFilter();
    } catch (error) {
      LV.toast(error.message, "error");
    } finally {
      LV.busy(button, false);
    }
  });
})();
