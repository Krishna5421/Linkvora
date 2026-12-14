/* ==========================================================================
   Dashboard overview — range filters and animated charts
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  const trendCanvas = document.getElementById("trend-chart");
  if (!trendCanvas) return;

  let range = "7d";
  let data = null;
  let loading = false;

  const buttons = LV.$$("[data-range]");
  const summary = document.getElementById("trend-summary");

  function setActive(key) {
    buttons.forEach((button) => {
      const active = button.dataset.range === key;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
  }

  function render() {
    if (!data) return;
    const totals = data.totals || {};
    const series = data.series || [];
    const devices = data.devices || [];
    const browsers = data.browsers || [];
    const hourly = (data.hourly || []).map((row) => ({ label: row.label, value: row.clicks }));

    const hasClicks = series.some((point) => point.clicks > 0);
    LV.toggleChartEmpty("trend-holder", "trend-empty", !hasClicks);
    if (hasClicks) LV.lineChart("trend-chart", series);
    else if (LV.charts["trend-chart"]) {
      LV.charts["trend-chart"].destroy();
      delete LV.charts["trend-chart"];
    }

    const hasDevices = devices.length > 0;
    LV.toggleChartEmpty("devices-holder", "devices-empty", !hasDevices);
    if (hasDevices) LV.doughnutChart("devices-chart", devices);
    else if (LV.charts["devices-chart"]) {
      LV.charts["devices-chart"].destroy();
      delete LV.charts["devices-chart"];
    }

    const hasBrowsers = browsers.length > 0;
    LV.toggleChartEmpty("browsers-holder", "browsers-empty", !hasBrowsers);
    if (hasBrowsers) LV.barChart("browsers-chart", browsers, { horizontal: true, thin: true });
    else if (LV.charts["browsers-chart"]) {
      LV.charts["browsers-chart"].destroy();
      delete LV.charts["browsers-chart"];
    }

    const hasHourly = hourly.some((row) => row.value > 0);
    LV.toggleChartEmpty("hourly-holder", "hourly-empty", !hasHourly);
    if (hasHourly) LV.barChart("hourly-chart", hourly, { label: "Clicks" });
    else if (LV.charts["hourly-chart"]) {
      LV.charts["hourly-chart"].destroy();
      delete LV.charts["hourly-chart"];
    }

    if (summary) {
      const clicks = Number(totals.clicks || 0).toLocaleString();
      const visitors = Number(totals.unique_visitors || 0).toLocaleString();
      let text = clicks + " clicks · " + visitors + " estimated visitors · " + data.range.label;
      if (totals.change_pct !== null && totals.change_pct !== undefined) {
        const sign = totals.change_pct > 0 ? "+" : "";
        text += " · " + sign + totals.change_pct + "% vs previous period";
      }
      summary.textContent = text;
    }
  }

  async function load() {
    if (loading) return;
    loading = true;
    const active = buttons.find((button) => button.classList.contains("is-active")) || null;
    buttons.forEach((button) => (button.disabled = true));
    if (summary) summary.textContent = "Loading…";
    if (active) LV.busy(active, true);
    const trendHolder = document.getElementById("trend-holder");
    LV.setRegionBusy(trendHolder, true, { message: "Updating analytics…" });
    try {
      const result = await LV.api("/api/analytics/overview/?range=" + encodeURIComponent(range));
      data = result.data;
      render();
    } catch (error) {
      if (summary) summary.textContent = "We couldn't load analytics.";
      LV.toast(error.message, "error");
    } finally {
      loading = false;
      buttons.forEach((button) => (button.disabled = false));
      if (active) LV.busy(active, false);
      LV.setRegionBusy(trendHolder, false);
    }
  }

  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      if (button.dataset.range === range && data) return;
      range = button.dataset.range;
      setActive(range);
      load();
    });
  });

  LV.onThemeChange(() => {
    if (data) render();
  });

  setActive(range);
  load();
})();
