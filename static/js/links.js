/* ==========================================================================
   Link management — search, filters, pagination, actions, undo
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const body = document.getElementById("links-body");
  const cards = document.getElementById("links-cards");
  if (!body && !cards) return;

  const state = {
    q: new URLSearchParams(window.location.search).get("q") || "",
    status: new URLSearchParams(window.location.search).get("status") || "",
    sort: new URLSearchParams(window.location.search).get("sort") || "newest",
    folder: new URLSearchParams(window.location.search).get("folder") || "",
    campaign: new URLSearchParams(window.location.search).get("campaign") || "",
    extra: "",
    from: "",
    to: "",
    page: 1,
    pages: 1,
    loading: false,
  };

  const searchInput = document.getElementById("link-search");
  const sortSelect = document.getElementById("link-sort");
  const countLabel = document.getElementById("links-count");
  const prevBtn = document.getElementById("prev-page");
  const nextBtn = document.getElementById("next-page");
  const emptyBox = document.getElementById("links-empty");
  const tableWrap = document.getElementById("links-table-wrap");
  const chips = LV.$$("#status-chips [data-status]");

  const ICONS = {
    copy: '<i data-lucide="copy"></i>',
    open: '<i data-lucide="external-link"></i>',
    edit: '<i data-lucide="pencil"></i>',
    qr: '<i data-lucide="qr-code"></i>',
    chart: '<i data-lucide="chart-no-axes-combined"></i>',
    duplicate: '<i data-lucide="copy-plus"></i>',
    archive: '<i data-lucide="archive"></i>',
    trash: '<i data-lucide="trash-2"></i>',
    restore: '<i data-lucide="rotate-ccw"></i>',
  };

  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      try {
        window.lucide.createIcons({ attrs: { "stroke-width": 1.8 } });
      } catch (error) {
        /* noop */
      }
    }
  }

  function skeleton() {
    body.innerHTML = Array.from({ length: 5 })
      .map(
        () => `<tr>
          <td><div class="skeleton" style="height:16px;width:82%"></div></td>
          <td><div class="skeleton" style="height:16px;width:68%"></div></td>
          <td><div class="skeleton" style="height:16px;width:58%"></div></td>
          <td><div class="skeleton" style="height:16px;width:36%"></div></td>
          <td><div class="skeleton" style="height:16px;width:52%"></div></td>
          <td><div class="skeleton" style="height:16px;width:62%"></div></td>
          <td></td>
        </tr>`
      )
      .join("");
    if (cards) {
      cards.innerHTML = Array.from({ length: 3 })
        .map(
          () => `<div class="link-card"><div class="skeleton" style="height:18px;width:70%"></div>
          <div class="skeleton" style="height:14px;width:45%"></div>
          <div class="skeleton" style="height:14px;width:60%"></div></div>`
        )
        .join("");
    }
  }

  function actionButtons(link) {
    const wrapper = document.createElement("div");
    wrapper.className = "row-actions";

    const make = (action, label, icon) => {
      const button = LV.el("button", {
        class: "icon-btn",
        type: "button",
        title: label,
        "aria-label": label,
        "data-action": action,
        "data-id": link.id,
        "data-alias": link.alias,
        "data-url": link.short_url,
      });
      button.innerHTML = icon;
      return button;
    };

    wrapper.append(
      make("copy", "Copy short link", ICONS.copy),
      make("open", "Open link", ICONS.open),
      make("edit", "Edit link", ICONS.edit),
      make("qr", "QR code", ICONS.qr),
      make("analytics", "Analytics", ICONS.chart),
      make("duplicate", "Duplicate", ICONS.duplicate)
    );

    if (link.effective_status === "archived") {
      // Archived rows can only leave the archive by restore or real deletion.
      const permanent = make("delete", "Delete permanently", ICONS.trash);
      permanent.dataset.permanent = "1";
      wrapper.append(make("restore", "Restore link", ICONS.restore), permanent);
    } else {
      wrapper.append(
        make("archive", "Archive link", ICONS.archive),
        make("delete", "Delete link", ICONS.trash)
      );
    }
    return wrapper;
  }

  function statusBadge(link) {
    const map = {
      active: "badge--active",
      expired: "badge--warning",
      disabled: "badge--error",
      archived: "badge--archived",
    };
    const badge = LV.el("span", {
      class: "badge badge--dot " + (map[link.effective_status] || ""),
      text: link.status_label,
    });
    return badge;
  }

  function render(link) {
    const parts = { row: null, card: null };

    if (body) {
      const row = document.createElement("tr");

      const linkCell = document.createElement("td");
      const main = LV.el("div", { class: "link-main" });
      const favicon = LV.el("span", {
        class: "link-favicon",
        text: (link.domain || "?").slice(0, 2),
      });
      const bodyEl = LV.el("div", { class: "link-main__body" });
      const title = LV.el("div", {
        class: "link-main__title",
        text: link.description || link.alias,
      });
      const url = LV.el("div", { class: "link-main__url", text: link.original_url });
      bodyEl.append(title, url);
      main.append(favicon, bodyEl);
      linkCell.appendChild(main);

      const shortCell = document.createElement("td");
      const aliasLink = LV.el("a", {
        class: "alias-pill",
        href: link.short_url,
        target: "_blank",
        rel: "noopener",
        text: "/" + link.alias + "/",
      });
      shortCell.appendChild(aliasLink);
      if (link.has_password) {
        const lock = LV.el("span", {
          class: "badge",
          style: "margin-left:6px",
          text: "Protected",
        });
        shortCell.appendChild(lock);
      }

      const orgCell = document.createElement("td");
      const tags = LV.el("div", { class: "cluster", style: "--gap:4px" });
      if (link.folder) tags.appendChild(LV.el("span", { class: "tag", text: link.folder.name }));
      if (link.campaign) tags.appendChild(LV.el("span", { class: "tag", text: link.campaign.name }));
      if (!tags.children.length) tags.appendChild(LV.el("span", { class: "tiny muted", text: "—" }));
      orgCell.appendChild(tags);

      const clicksCell = LV.el("td", { class: "num", text: Number(link.clicks).toLocaleString() });

      const statusCell = document.createElement("td");
      statusCell.appendChild(statusBadge(link));

      const createdCell = LV.el("td", {
        class: "small muted",
        text: LV.formatDate(link.created_at),
      });

      const actionsCell = document.createElement("td");
      actionsCell.appendChild(actionButtons(link));

      row.append(linkCell, shortCell, orgCell, clicksCell, statusCell, createdCell, actionsCell);
      parts.row = row;
    }

    if (cards) {
      const card = LV.el("article", { class: "link-card" });
      const top = LV.el("div", { class: "link-card__top" });
      const info = LV.el("div", { style: "min-width:0" });
      info.append(
        LV.el("div", { class: "link-main__title", text: link.description || link.alias }),
        LV.el("div", { class: "link-main__url", text: link.original_url })
      );
      top.append(info, statusBadge(link));

      const short = LV.el("a", {
        class: "alias-pill",
        href: link.short_url,
        target: "_blank",
        rel: "noopener",
        text: "/" + link.alias + "/",
      });

      const meta = LV.el("div", { class: "link-card__meta" });
      meta.append(
        LV.el("span", { text: Number(link.clicks).toLocaleString() + " clicks" }),
        LV.el("span", { text: LV.formatDate(link.created_at) })
      );
      if (link.folder) meta.append(LV.el("span", { class: "tag", text: link.folder.name }));
      if (link.campaign) meta.append(LV.el("span", { class: "tag", text: link.campaign.name }));

      card.append(top, short, meta, actionButtons(link));
      parts.card = card;
    }

    return parts;
  }

  function renderAll(items) {
    if (body) body.innerHTML = "";
    if (cards) cards.innerHTML = "";
    if (!items.length) {
      if (tableWrap) tableWrap.hidden = true;
      emptyBox.hidden = false;
      if (state.q) {
        document.getElementById("links-empty-text").textContent =
          'No links match “' + state.q + '”. Try a different search term.';
      } else {
        document.getElementById("links-empty-text").textContent =
          "Try a different filter, or create a link to get started.";
      }
      return;
    }
    if (tableWrap) tableWrap.hidden = false;
    emptyBox.hidden = true;

    items.forEach((link) => {
      const parts = render(link);
      if (body && parts.row) body.appendChild(parts.row);
      if (cards && parts.card) cards.appendChild(parts.card);
    });
    refreshIcons();
  }

  function updateCounts(counts) {
    if (!counts) return;
    const map = { "": counts.all, active: counts.active, expired: counts.expired, disabled: counts.disabled, archived: counts.archived };
    chips.forEach((chip) => {
      const badge = chip.querySelector(".n");
      if (badge && map[chip.dataset.status] !== undefined) {
        badge.textContent = map[chip.dataset.status];
      }
    });
  }

  function buildQuery() {
    const params = new URLSearchParams();
    if (state.q) params.set("q", state.q);
    if (state.status) params.set("status", state.status);
    if (state.folder) params.set("folder", state.folder);
    if (state.campaign) params.set("campaign", state.campaign);
    if (state.extra === "protected") params.set("protected", "1");
    if (state.extra === "custom") params.set("custom", "1");
    if (state.from) params.set("from", state.from);
    if (state.to) params.set("to", state.to);
    params.set("sort", state.sort);
    params.set("page", String(state.page));
    params.set("per_page", "15");
    return params.toString();
  }

  async function load() {
    if (state.loading) return;
    state.loading = true;
    skeleton();
    emptyBox.hidden = true;
    if (tableWrap) {
      tableWrap.hidden = false;
      tableWrap.setAttribute("aria-busy", "true");
    }

    try {
      const result = await LV.api("/api/links/?" + buildQuery());
      const data = result.data || {};
      renderAll(data.items || []);
      updateCounts(data.counts);
      state.pages = data.pages || 1;
      state.page = data.page || 1;

      if (countLabel) {
        const total = data.total || 0;
        countLabel.textContent =
          total === 0
            ? "No links"
            : "Showing " +
              ((state.page - 1) * 15 + 1) +
              "–" +
              Math.min(state.page * 15, total) +
              " of " +
              total +
              " links";
      }
      if (prevBtn) prevBtn.disabled = !data.has_previous;
      if (nextBtn) nextBtn.disabled = !data.has_next;

      const url = new URL(window.location.href);
      if (state.status) url.searchParams.set("status", state.status);
      else url.searchParams.delete("status");
      if (state.q) url.searchParams.set("q", state.q);
      else url.searchParams.delete("q");
      window.history.replaceState({}, "", url);
    } catch (error) {
      if (body) body.innerHTML = "";
      if (cards) cards.innerHTML = "";
      emptyBox.hidden = false;
      document.getElementById("links-empty-text").textContent = "We couldn't load your links.";
      LV.toast(error.message, "error");
    } finally {
      state.loading = false;
      if (tableWrap) tableWrap.removeAttribute("aria-busy");
    }
  }

  /* Search (debounced) ----------------------------------------------------- */
  if (searchInput) {
    searchInput.value = state.q;
    let timer = null;
    searchInput.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        state.q = searchInput.value.trim();
        state.page = 1;
        load();
      }, 320);
    });
  }

  if (sortSelect) {
    sortSelect.value = state.sort;
    sortSelect.addEventListener("change", () => {
      state.sort = sortSelect.value;
      state.page = 1;
      load();
    });
  }

  chips.forEach((chip) => {
    if (chip.dataset.status === state.status) {
      chips.forEach((other) => other.classList.remove("is-active"));
      chip.classList.add("is-active");
    }
    chip.addEventListener("click", () => {
      chips.forEach((other) => other.classList.remove("is-active"));
      chip.classList.add("is-active");
      state.status = chip.dataset.status;
      state.page = 1;
      load();
    });
  });

  /* Filters ---------------------------------------------------------------- */
  const filterToggle = document.getElementById("toggle-filters");
  const filterPanel = document.getElementById("filter-panel");
  filterToggle?.addEventListener("click", () => {
    const open = filterPanel.classList.toggle("is-open");
    filterToggle.setAttribute("aria-expanded", String(open));
  });

  document.getElementById("apply-filters")?.addEventListener("click", () => {
    state.folder = document.getElementById("filter-folder").value;
    state.campaign = document.getElementById("filter-campaign").value;
    state.extra = document.getElementById("filter-extra").value;
    state.from = document.getElementById("filter-from").value;
    state.to = document.getElementById("filter-to").value;
    state.page = 1;
    filterPanel.classList.remove("is-open");
    filterToggle.setAttribute("aria-expanded", "false");
    load();
  });

  function resetFilters() {
    ["filter-folder", "filter-campaign", "filter-extra", "filter-from", "filter-to"].forEach((id) => {
      const field = document.getElementById(id);
      if (field) field.value = "";
    });
    state.folder = state.campaign = state.extra = state.from = state.to = "";
    state.q = "";
    state.status = "";
    state.sort = "newest";
    state.page = 1;
    if (searchInput) searchInput.value = "";
    if (sortSelect) sortSelect.value = "newest";
    chips.forEach((chip) => chip.classList.toggle("is-active", chip.dataset.status === ""));
  }

  document.getElementById("reset-filters")?.addEventListener("click", () => {
    resetFilters();
    load();
  });
  document.getElementById("clear-view")?.addEventListener("click", () => {
    resetFilters();
    load();
  });

  prevBtn?.addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      load();
    }
  });
  nextBtn?.addEventListener("click", () => {
    if (state.page < state.pages) {
      state.page += 1;
      load();
    }
  });

  /* Row actions ------------------------------------------------------------ */
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    event.preventDefault();

    const action = button.dataset.action;
    const id = button.dataset.id;
    const alias = button.dataset.alias;
    const url = button.dataset.url;

    if (action === "copy") {
      LV.copy(url, button);
      return;
    }
    if (action === "open") {
      window.open(url, "_blank", "noopener");
      return;
    }
    if (action === "analytics") {
      window.location.href = "/analytics/link/" + encodeURIComponent(alias) + "/";
      return;
    }
    if (action === "edit") {
      window.location.href = "/links/" + encodeURIComponent(alias) + "/?edit=1";
      return;
    }
    if (action === "qr") {
      const result = await LV.runAction(button, () =>
        LV.api("/api/qr/", {
          method: "POST",
          body: { link_id: Number(id), name: "QR for /" + alias + "/", size: 420 },
        })
      );
      if (!result.ok) return;
      const modal = document.getElementById("qr-modal");
      document.getElementById("qr-image").src = result.value.data.image_url;
      const download = document.getElementById("qr-download");
      download.href = result.value.data.png_url;
      download.setAttribute("download", "linkvora-" + alias + ".png");
      LV.openModal(modal);
      return;
    }
    if (action === "duplicate") {
      const result = await LV.runAction(button, () =>
        LV.api("/api/links/" + id + "/duplicate/", { method: "POST" })
      );
      if (!result.ok) return;
      LV.toast("Duplicated as /" + result.value.data.alias + "/", "success");
      load();
      return;
    }
    if (action === "archive") {
      const result = await LV.runAction(button, () =>
        LV.api("/api/links/" + id + "/", { method: "DELETE" })
      );
      if (!result.ok) return;
      LV.toast("Link archived. You can restore it from Archived.", "success", {
        actionLabel: "Undo",
        onAction: async () => {
          try {
            await LV.api("/api/links/" + id + "/restore/", { method: "POST" });
            LV.toast("Link restored.", "success");
            load();
          } catch (error) {
            LV.toast(error.message, "error");
          }
        },
      });
      load();
      return;
    }
    if (action === "restore") {
      const result = await LV.runAction(button, () =>
        LV.api("/api/links/" + id + "/restore/", { method: "POST" })
      );
      if (!result.ok) return;
      LV.toast("Link restored.", "success");
      load();
      return;
    }
    if (action === "delete") {
      const permanent = button.dataset.permanent === "1";
      const confirmed = await LV.confirm({
        title: permanent ? "Delete /" + alias + "/ permanently?" : "Delete /" + alias + "/ ?",
        message: permanent
          ? "The short link and all of its click history are removed. This cannot be undone."
          : "The link is archived immediately and stops redirecting. You can restore it later from the Archived tab.",
        confirmText: permanent ? "Delete permanently" : "Move to Archived",
        danger: permanent,
      });
      if (!confirmed) return;

      const endpoint = "/api/links/" + id + "/" + (permanent ? "?permanent=true" : "");
      const result = await LV.runAction(button, () => LV.api(endpoint, { method: "DELETE" }));
      if (!result.ok) return;

      if (permanent) {
        LV.toast("Link deleted permanently.", "success");
        load();
        return;
      }

      LV.toast("Link archived. You can restore it from Archived.", "success", {
        actionLabel: "Undo",
        onAction: async () => {
          try {
            await LV.api("/api/links/" + id + "/restore/", { method: "POST" });
            LV.toast("Link restored.", "success");
            load();
          } catch (error) {
            LV.toast(error.message, "error");
          }
        },
      });
      load();
    }
  });

  load();
  refreshIcons();
})();
