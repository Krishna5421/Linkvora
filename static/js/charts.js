/* ==========================================================================
   Chart.js helpers — theming, gradients, safe empty states
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  LV.charts = {};
  // Re-theming rebuilds charts; skipping their entrance animation keeps a
  // theme switch responsive instead of animating six charts at once.
  LV.chartsAnimate = true;

  function chartAnimation(duration, easing) {
    if (!LV.animationsEnabled() || !LV.chartsAnimate) return false;
    return easing ? { duration, easing } : { duration };
  }

  LV.chartReady = function () {
    return typeof window.Chart !== "undefined";
  };

  LV.applyChartDefaults = function () {
    if (!LV.chartReady()) return;
    const colors = LV.chartTheme();
    window.Chart.defaults.color = colors.text;
    window.Chart.defaults.borderColor = colors.grid;
    window.Chart.defaults.font.family =
      getComputedStyle(document.body).fontFamily || "Inter, sans-serif";
    window.Chart.defaults.font.size = 11;
    window.Chart.defaults.plugins.legend.labels.usePointStyle = true;
    window.Chart.defaults.plugins.legend.labels.boxWidth = 6;
    window.Chart.defaults.plugins.legend.labels.boxHeight = 6;
    window.Chart.defaults.plugins.legend.labels.padding = 14;
  };

  LV.gradient = function (ctx, topColor, bottomColor) {
    const gradient = ctx.createLinearGradient(0, 0, 0, ctx.canvas.clientHeight || 240);
    gradient.addColorStop(0, topColor);
    gradient.addColorStop(1, bottomColor);
    return gradient;
  };

  LV.createChart = function (id, config) {
    if (!LV.chartReady()) return null;
    const canvas = document.getElementById(id);
    if (!canvas) return null;
    LV.applyChartDefaults();
    if (LV.charts[id]) {
      LV.charts[id].destroy();
      delete LV.charts[id];
    }
    try {
      LV.charts[id] = new window.Chart(canvas.getContext("2d"), config);
      return LV.charts[id];
    } catch (error) {
      return null;
    }
  };

  LV.destroyCharts = function () {
    Object.keys(LV.charts).forEach((id) => {
      try {
        LV.charts[id].destroy();
      } catch (error) {
        /* ignore */
      }
      delete LV.charts[id];
    });
  };

  LV.toggleChartEmpty = function (holderId, emptyId, isEmpty) {
    const holder = document.getElementById(holderId);
    const empty = document.getElementById(emptyId);
    if (holder) holder.hidden = isEmpty;
    if (empty) empty.hidden = !isEmpty;
  };

  LV.tooltipStyle = function () {
    const colors = LV.chartTheme();
    return {
      backgroundColor: colors.card,
      titleColor: colors.textStrong,
      bodyColor: colors.text,
      borderColor: colors.grid,
      borderWidth: 1,
      padding: 10,
      cornerRadius: 8,
      displayColors: false,
    };
  };

  LV.lineChart = function (id, series, options) {
    const opts = options || {};
    const colors = LV.chartTheme();
    const labels = series.map((point) => point.label);
    const clicks = series.map((point) => point.clicks);
    const visitors = series.map((point) => point.visitors);
    const canvas = document.getElementById(id);
    if (!canvas) return null;

    return LV.createChart(id, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Clicks",
            data: clicks,
            borderColor: colors.accent,
            borderWidth: 2.2,
            pointRadius: 0,
            pointHoverRadius: 4,
            pointHoverBackgroundColor: colors.accent,
            tension: 0.35,
            fill: true,
            backgroundColor: (context) => {
              const chart = context.chart;
              const area = chart.chartArea;
              if (!area) return "transparent";
              const gradient = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
              gradient.addColorStop(0, "rgba(128,103,255,0.28)");
              gradient.addColorStop(1, "rgba(128,103,255,0)");
              return gradient;
            },
          },
          {
            label: "Est. visitors",
            data: visitors,
            borderColor: colors.accent2,
            borderWidth: 1.6,
            borderDash: [4, 4],
            pointRadius: 0,
            tension: 0.35,
            fill: false,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        animation: chartAnimation(700, "easeOutQuart"),
        plugins: {
          legend: { position: "top", align: "end" },
          tooltip: LV.tooltipStyle(),
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              maxTicksLimit: opts.maxTicks || 8,
              maxRotation: 0,
              autoSkip: true,
            },
          },
          y: {
            beginAtZero: true,
            grid: { color: colors.grid, drawTicks: false },
            border: { display: false },
            ticks: { precision: 0, maxTicksLimit: 5 },
          },
        },
      },
    });
  };

  LV.doughnutChart = function (id, rows, options) {
    const opts = options || {};
    const colors = LV.chartTheme();
    const palette = [colors.accent, colors.accent2, colors.success, colors.warning, colors.error, "#8b93a7"];
    const labels = rows.map((row) => LV.titleCase(row.label));
    const values = rows.map((row) => row.value);

    return LV.createChart(id, {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: values,
            backgroundColor: palette.slice(0, Math.max(labels.length, 1)),
            borderWidth: 0,
            hoverOffset: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: opts.cutout || "64%",
        animation: chartAnimation(700),
        plugins: {
          legend: {
            position: opts.legendPosition || "bottom",
            labels: { padding: 12, boxWidth: 8, boxHeight: 8, usePointStyle: true, pointStyle: "circle" },
          },
          tooltip: Object.assign(LV.tooltipStyle(), { displayColors: true }),
        },
      },
    });
  };

  LV.barChart = function (id, rows, options) {
    const opts = options || {};
    const colors = LV.chartTheme();
    const labels = rows.map((row) => LV.titleCase(row.label));
    const values = rows.map((row) => row.value ?? row.clicks ?? 0);

    return LV.createChart(id, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: opts.label || "Clicks",
            data: values,
            backgroundColor: opts.horizontal ? colors.accent : "rgba(128,103,255,0.55)",
            hoverBackgroundColor: colors.accent,
            borderRadius: 5,
            borderSkipped: false,
            barThickness: opts.thin ? 10 : undefined,
            maxBarThickness: 26,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: opts.horizontal ? "y" : "x",
        animation: chartAnimation(650),
        plugins: {
          legend: { display: false },
          tooltip: LV.tooltipStyle(),
        },
        scales: {
          x: {
            beginAtZero: true,
            grid: { color: colors.grid, drawTicks: false },
            border: { display: false },
            ticks: { precision: 0, maxTicksLimit: 5 },
          },
          y: {
            beginAtZero: true,
            grid: { display: opts.horizontal ? false : true, color: colors.grid },
            border: { display: false },
            ticks: { precision: 0, maxTicksLimit: 6 },
          },
        },
      },
    });
  };

  LV.titleCase = function (value) {
    if (!value) return "Unknown";
    const text = String(value);
    return text.charAt(0).toUpperCase() + text.slice(1);
  };

  // Re-render after the lightning ends, so chart redraws never compete with
  // the theme animation for main-thread time.
  LV.onThemeChange = function (handler) {
    window.addEventListener("themesettled", () => {
      LV.applyChartDefaults();
      LV.chartsAnimate = false;
      try {
        handler();
      } finally {
        LV.chartsAnimate = true;
      }
    });
  };

  window.addEventListener("pagehide", LV.destroyCharts);
})();
