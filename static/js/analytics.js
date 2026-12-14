/* ==========================================================================
   Analytics pages — range filters, charts, recent clicks, CSV export
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const root = document.getElementById("analytics-root");
  if (!root) return;

  const isLink = root.dataset.mode === "link";
  const alias = root.dataset.alias || "";
  const state = { range: "7d", start: "", end: "", data: null, loading: false };

  const buttons = LV.$$("#range-bar [data-range]");
  const customBox = document.getElementById("custom-range");
  const rangeLabel = document.getElementById("range-label");
  const exportLink = document.getElementById("export-link");

  function setActive(key) {
    buttons.forEach((button) => {
      const active = button.dataset.range === key;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    if (customBox) customBox.hidden = key !== "custom";
  }

  function params() {
    const query = new URLSearchParams();
    query.set("range", state.range);
    if (state.range === "custom") {
      if (state.start) query.set("start", state.start);
      if (state.end) query.set("end", state.end);
    }
    return query;
  }

  function endpoint() {
    const query = params().toString();
    if (isLink) return "/api/analytics/link/" + encodeURIComponent(alias) + "/?" + query;
    return "/api/analytics/overview/?" + query;
  }

  function setNumber(id, value) {
    const node = document.getElementById(id);
    if (!node) return;
    const number = Number(value || 0);
    node.textContent = number.toLocaleString();
  }

  function empty(id, isEmpty) {
    LV.toggleChartEmpty(id + "-holder", id + "-empty", isEmpty);
    if (isEmpty && LV.charts[id + "-chart"]) {
      LV.charts[id + "-chart"].destroy();
      delete LV.charts[id + "-chart"];
    }
  }

  function renderRecent(recent) {
    const holder = document.getElementById("recent-clicks");
    if (!holder) return;
    holder.innerHTML = "";
    if (!recent || !recent.length) {
      holder.innerHTML =
        '<div class="empty" style="padding:24px 14px;margin:8px"><p class="small muted" style="margin:0">No clicks recorded in this range.</p></div>';
      return;
    }
    recent.forEach((event) => {
      const row = LV.el("div", { class: "click-row" });
      const icon = LV.el("span", { class: "click-row__icon" });
      icon.innerHTML =
        event.device === "mobile"
          ? '<i data-lucide="smartphone"></i>'
          : event.device === "tablet"
            ? '<i data-lucide="tablet"></i>'
            : '<i data-lucide="monitor"></i>';
      const main = LV.el("div", { class: "click-row__main" });
      main.append(
        LV.el("strong", { text: (event.browser || "Unknown") + " on " + (event.os || "unknown") }),
        LV.el("div", { class: "tiny muted", text: event.referrer || "Direct" })
      );
      const time = LV.el("span", { class: "click-row__time", text: LV.timeAgo(event.at) });
      row.append(icon, main, time);
      holder.appendChild(row);
    });
    if (window.lucide) {
      try {
        window.lucide.createIcons({ attrs: { "stroke-width": 1.8 } });
      } catch (error) {
        /* noop */
      }
    }
  }

  function render() {
    if (!state.data) return;
    const data = state.data;
    const totals = data.totals || {};
    const series = data.series || [];

    if (rangeLabel) rangeLabel.textContent = data.range.label || "";
    if (exportLink) {
      const query = params();
      if (isLink) query.set("link", alias);
      exportLink.href = "/analytics/export/?" + query.toString();
    }

    setNumber("kpi-clicks", totals.clicks);
    setNumber("kpi-visitors", totals.unique_visitors);
    setNumber("kpi-lifetime", totals.lifetime_clicks);
    setNumber("kpi-bots", totals.bot_clicks);
    setNumber("kpi-avg", totals.avg_clicks);
    setNumber("kpi-active", totals.active_links);
    setNumber("kpi-expired", totals.expired_links);

    const change = document.getElementById("kpi-change");
    if (change) {
      if (totals.change_pct === null || totals.change_pct === undefined) {
        change.textContent = "No baseline";
        change.style.color = "var(--text-3)";
      } else {
        const sign = totals.change_pct > 0 ? "+" : "";
        change.textContent = sign + totals.change_pct + "%";
        change.style.color =
          totals.change_pct > 0
            ? "var(--success)"
            : totals.change_pct < 0
              ? "var(--error)"
              : "var(--text-3)";
      }
    }

    const hasClicks = series.some((point) => point.clicks > 0);
    empty("trend", !hasClicks);
    if (hasClicks) LV.lineChart("trend-chart", series, { maxTicks: 10 });

    const devices = data.devices || [];
    empty("devices", !devices.length);
    if (devices.length) LV.doughnutChart("devices-chart", devices, { legendPosition: "bottom" });

    const browsers = data.browsers || [];
    empty("browsers", !browsers.length);
    if (browsers.length) LV.doughnutChart("browsers-chart", browsers, { legendPosition: "bottom" });

    const referrers = data.referrers || [];
    empty("referrers", !referrers.length);
    if (referrers.length) LV.doughnutChart("referrers-chart", referrers, { legendPosition: "bottom" });

    const top = data.top_links || [];
    empty("top", !top.length);
    if (top.length) {
      LV.barChart(
        "top-chart",
        top.map((row) => ({ label: row.alias, value: row.clicks })),
        { horizontal: true, label: "Clicks" }
      );
    }

    const hourly = (data.hourly || []).map((row) => ({ label: row.label, value: row.clicks }));
    const hasHourly = hourly.some((row) => row.value > 0);
    empty("hourly", !hasHourly);
    if (hasHourly) LV.barChart("hourly-chart", hourly, { label: "Clicks" });

    if (data.recent) renderRecent(data.recent);

    const note = document.getElementById("unique-note");
    if (note && data.unique_method) {
      note.textContent =
        data.unique_method +
        (data.bot_note ? " " + data.bot_note : "") +
        " Linkvora does not collect country or city data.";
    }
  }

  async function load() {
    if (state.loading) return;
    state.loading = true;
    const active = buttons.find((button) => button.classList.contains("is-active")) || null;
    buttons.forEach((button) => (button.disabled = true));
    root.setAttribute("aria-busy", "true");
    if (active) LV.busy(active, true);
    const trendHolder = document.getElementById("trend-holder");
    LV.setRegionBusy(trendHolder, true, { message: "Updating analytics…" });
    try {
      const result = await LV.api(endpoint());
      state.data = result.data;
      render();
    } catch (error) {
      LV.toast(error.message, "error");
      if (rangeLabel) rangeLabel.textContent = "Analytics unavailable";
    } finally {
      state.loading = false;
      buttons.forEach((button) => (button.disabled = false));
      if (active) LV.busy(active, false);
      LV.setRegionBusy(trendHolder, false);
      root.removeAttribute("aria-busy");
    }
  }

  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      state.range = button.dataset.range;
      setActive(state.range);
      if (state.range !== "custom") {
        load();
      } else if (customBox) {
        customBox.hidden = false;
      }
    });
  });

  document.getElementById("apply-range")?.addEventListener("click", () => {
    const start = document.getElementById("range-start").value;
    const end = document.getElementById("range-end").value;
    if (!start || !end) {
      LV.toast("Choose both a start and end date.", "warning");
      return;
    }
    if (end < start) {
      LV.toast("The end date must be after the start date.", "warning");
      return;
    }
    state.range = "custom";
    state.start = start;
    state.end = end;
    setActive("custom");
    load();
  });

  LV.onThemeChange(() => {
    if (state.data) render();
  });

  setActive(state.range);
  load();
})();
