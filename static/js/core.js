/* ==========================================================================
   Linkvora core — theme system, toasts, modals, API client, UI helpers
   ========================================================================== */

(function () {
  "use strict";

  const LV = (window.LV = window.LV || {});
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const root = document.documentElement;

  LV.prefersReducedMotion = () => reducedMotion.matches;
  LV.animationsEnabled = () =>
    !reducedMotion.matches && root.dataset.animations !== "off";

  /* ------------------------------------------------------------------------
     Tiny DOM helpers
     ------------------------------------------------------------------------ */
  LV.$ = (selector, scope) => (scope || document).querySelector(selector);
  LV.$$ = (selector, scope) => Array.from((scope || document).querySelectorAll(selector));

  LV.el = function (tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.entries(attrs).forEach(([key, value]) => {
        if (value === null || value === undefined || value === false) return;
        if (key === "class") node.className = value;
        else if (key === "text") node.textContent = value;
        else if (key === "html") node.innerHTML = value;
        else if (key.startsWith("on") && typeof value === "function") {
          node.addEventListener(key.slice(2).toLowerCase(), value);
        } else if (key === "dataset") {
          Object.entries(value).forEach(([k, v]) => (node.dataset[k] = v));
        } else {
          node.setAttribute(key, value);
        }
      });
    }
    (children || []).forEach((child) => {
      if (child === null || child === undefined) return;
      node.append(child.nodeType ? child : document.createTextNode(String(child)));
    });
    return node;
  };

  /* ------------------------------------------------------------------------
     CSRF + API client
     ------------------------------------------------------------------------ */
  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^|;\\s*)" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  LV.csrfToken = () => {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return (meta && meta.content) || getCookie("csrftoken");
  };

  const FRIENDLY = {
    400: "We couldn't process that request. Please check the details and try again.",
    401: "Please sign in to access this feature.",
    403: "You don't have permission to do that.",
    404: "We couldn't find what you were looking for.",
    429: "You're making requests too quickly. Please wait a moment.",
    500: "Something went wrong on our side. Please try again shortly.",
  };

  LV.api = async function (url, options) {
    const opts = Object.assign({ method: "GET", credentials: "same-origin" }, options || {});
    const headers = Object.assign(
      { Accept: "application/json", "X-Requested-With": "XMLHttpRequest" },
      opts.headers || {}
    );

    if (opts.body && !(opts.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    if (!["GET", "HEAD", "OPTIONS"].includes((opts.method || "GET").toUpperCase())) {
      headers["X-CSRFToken"] = LV.csrfToken();
    }
    opts.headers = headers;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 25000);
    opts.signal = controller.signal;

    let response;
    try {
      response = await fetch(url, opts);
    } catch (error) {
      clearTimeout(timer);
      const failure = new Error(
        error && error.name === "AbortError"
          ? "That request took too long. Please try again."
          : "We couldn't connect to the server. Please check your connection and try again."
      );
      failure.network = true;
      throw failure;
    }
    clearTimeout(timer);

    let payload = null;
    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }

    if (!response.ok || (payload && payload.success === false)) {
      const failure = new Error(
        (payload && payload.message) || FRIENDLY[response.status] || "That action could not be completed."
      );
      failure.status = response.status;
      failure.data = payload;
      failure.errors = (payload && payload.errors) || {};
      throw failure;
    }
    return payload;
  };

  /* ------------------------------------------------------------------------
     Toasts
     ------------------------------------------------------------------------ */
  const ICONS = {
    success: '<path d="M20 6 9 17l-5-5"/>',
    error: '<path d="M18 6 6 18M6 6l12 12"/>',
    warning: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
    close: '<path d="M18 6 6 18M6 6l12 12"/>',
  };

  function icon(name, size) {
    return (
      `<svg viewBox="0 0 24 24" width="${size || 16}" height="${size || 16}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`
    );
  }

  function toastStack() {
    let stack = document.querySelector(".toast-stack");
    if (!stack) {
      stack = LV.el("div", { class: "toast-stack", role: "status", "aria-live": "polite" });
      document.body.appendChild(stack);
    }
    return stack;
  }

  LV.toast = function (message, type, options) {
    const kind = ["success", "error", "warning", "info"].includes(type) ? type : "info";
    const opts = options || {};
    const stack = toastStack();

    const toast = LV.el("div", { class: "toast toast--" + kind });
    toast.innerHTML = `
      <span class="toast__icon">${icon(kind)}</span>
      <div class="toast__body">
        ${opts.title ? `<div class="toast__title"></div>` : ""}
        <div class="toast__msg"></div>
        ${opts.actionLabel ? `<button type="button" class="toast__action"></button>` : ""}
      </div>
      <button type="button" class="toast__close" aria-label="Dismiss notification">${icon("close", 13)}</button>`;

    if (opts.title) toast.querySelector(".toast__title").textContent = opts.title;
    toast.querySelector(".toast__msg").textContent = message;

    const dismiss = () => {
      toast.classList.add("is-leaving");
      setTimeout(() => toast.remove(), 220);
    };

    toast.querySelector(".toast__close").addEventListener("click", dismiss);

    if (opts.actionLabel) {
      const action = toast.querySelector(".toast__action");
      action.textContent = opts.actionLabel;
      action.addEventListener("click", () => {
        dismiss();
        if (typeof opts.onAction === "function") opts.onAction();
      });
    }

    stack.appendChild(toast);
    while (stack.children.length > 4) stack.firstElementChild.remove();

    const timeout = opts.duration || (kind === "error" ? 7000 : 4600);
    setTimeout(dismiss, timeout);
    return toast;
  };

  /* ------------------------------------------------------------------------
     Copy to clipboard
     ------------------------------------------------------------------------ */
  LV.copy = async function (text, button) {
    let copied = false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        copied = true;
      }
    } catch (error) {
      copied = false;
    }

    if (!copied) {
      try {
        const area = LV.el("textarea", {
          style: "position:fixed;top:-1000px;left:-1000px;opacity:0",
        });
        area.value = text;
        document.body.appendChild(area);
        area.select();
        copied = document.execCommand("copy");
        area.remove();
      } catch (error) {
        copied = false;
      }
    }

    if (copied) {
      LV.toast("Copied to clipboard.", "success");
      if (button) {
        button.classList.add("is-copied");
        setTimeout(() => button.classList.remove("is-copied"), 1800);
      }
    } else {
      LV.toast(
        "Your browser blocked clipboard access. Select the link and copy it manually.",
        "warning"
      );
    }
    return copied;
  };

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-copy]");
    if (!trigger) return;
    const value =
      trigger.dataset.copy ||
      (trigger.dataset.copyTarget && document.querySelector(trigger.dataset.copyTarget)?.value) ||
      "";
    event.preventDefault();
    LV.copy(value, trigger);
  });

  /* ------------------------------------------------------------------------
     Modals
     ------------------------------------------------------------------------ */
  let lastFocused = null;

  LV.openModal = function (modal) {
    if (!modal) return;
    lastFocused = document.activeElement;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("modal-open");
    const focusable = modal.querySelector(
      "input:not([type=hidden]), textarea, select, button.btn, [href]"
    );
    if (focusable) setTimeout(() => focusable.focus({ preventScroll: true }), 120);
  };

  LV.closeModal = function (modal) {
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    if (!document.querySelector(".modal.is-open")) document.body.classList.remove("modal-open");
    if (lastFocused && lastFocused.focus) lastFocused.focus({ preventScroll: true });
  };

  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-modal-open]");
    if (opener) {
      const modal = document.querySelector(opener.dataset.modalOpen);
      if (modal) {
        event.preventDefault();
        LV.openModal(modal);
      }
      return;
    }
    const closer = event.target.closest("[data-modal-close]");
    if (closer) {
      const modal = closer.closest(".modal");
      if (modal) {
        event.preventDefault();
        LV.closeModal(modal);
      }
      return;
    }
    if (event.target.classList.contains("modal__backdrop")) {
      LV.closeModal(event.target.closest(".modal"));
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      const open = document.querySelector(".modal.is-open");
      if (open) LV.closeModal(open);
      document.querySelectorAll(".dropdown.is-open").forEach((node) => node.classList.remove("is-open"));
    }
  });

  LV.confirm = function (options) {
    const opts = Object.assign(
      {
        title: "Are you sure?",
        message: "This action cannot be undone.",
        confirmText: "Confirm",
        cancelText: "Cancel",
        danger: false,
      },
      options || {}
    );

    return new Promise((resolve) => {
      const modal = LV.el("div", {
        class: "modal is-open",
        role: "dialog",
        "aria-modal": "true",
        "aria-hidden": "false",
      });
      modal.innerHTML = `
        <div class="modal__backdrop"></div>
        <div class="modal__panel" style="max-width:460px">
          <div class="modal__head">
            <div>
              <h3></h3>
              <p class="small muted" style="margin-top:6px"></p>
            </div>
          </div>
          <div class="modal__footer">
            <button type="button" class="btn btn--outline" data-act="cancel"></button>
            <button type="button" class="btn ${opts.danger ? "btn--danger" : "btn--primary"}" data-act="ok"></button>
          </div>
        </div>`;
      modal.querySelector("h3").textContent = opts.title;
      modal.querySelector("p").textContent = opts.message;
      modal.querySelector('[data-act="cancel"]').textContent = opts.cancelText;
      modal.querySelector('[data-act="ok"]').textContent = opts.confirmText;

      const finish = (value) => {
        modal.remove();
        document.body.classList.remove("modal-open");
        resolve(value);
      };

      modal.querySelector('[data-act="cancel"]').addEventListener("click", () => finish(false));
      modal.querySelector('[data-act="ok"]').addEventListener("click", () => finish(true));
      modal.querySelector(".modal__backdrop").addEventListener("click", () => finish(false));
      modal.addEventListener("keydown", (event) => {
        if (event.key === "Escape") finish(false);
      });

      document.body.appendChild(modal);
      document.body.classList.add("modal-open");
      setTimeout(() => modal.querySelector('[data-act="ok"]').focus({ preventScroll: true }), 80);
    });
  };

  /* ------------------------------------------------------------------------
     Theme system with lightning transition
     ------------------------------------------------------------------------ */
  const theme = {
    busy: false,
    current() {
      return root.getAttribute("data-theme") === "light" ? "light" : "dark";
    },
    preference() {
      return localStorage.getItem("lv-theme") || root.dataset.themePref || "dark";
    },
    resolve(pref) {
      if (pref === "system") {
        return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
      }
      return pref === "light" ? "light" : "dark";
    },
  };

  LV.resolveTheme = theme.resolve;
  LV.currentTheme = theme.current;

  LV.chartTheme = function () {
    const styles = getComputedStyle(root);
    const read = (name, fallback) => (styles.getPropertyValue(name) || fallback).trim();
    return {
      text: read("--text-2", "#929db0"),
      textStrong: read("--text", "#f4f6fc"),
      grid: read("--border", "rgba(255,255,255,0.09)"),
      accent: read("--accent", "#8067ff"),
      accent2: read("--accent-2", "#27d9f2"),
      card: read("--card", "#141f30"),
      success: read("--success", "#22c995"),
      warning: read("--warning", "#f2b84b"),
      error: read("--error", "#f05d72"),
    };
  };

  const THEME_COLORS = {
    light: { glow: "#8FF3FF", spark: "#D5F4FF", hot: "#FFFFFF" },
    dark: { glow: "#9B7BFF", spark: "#D9C4FF", hot: "#FFFFFF" },
  };

  function applyTheme(resolved, preference) {
    root.setAttribute("data-theme", resolved);
    root.dataset.themePref = preference || resolved;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = resolved === "light" ? "#F7F8FC" : "#080D19";
    LV.$$("[data-theme-toggle]").forEach((toggle) => {
      toggle.setAttribute(
        "aria-label",
        resolved === "light" ? "Switch to dark theme" : "Switch to light theme"
      );
    });
    window.dispatchEvent(new CustomEvent("themechange", { detail: { theme: resolved } }));
  }

  /* --- Lightning geometry ------------------------------------------------ */

  function boltPoints(w, h) {
    const ax = -w * 0.08;
    const ay = -h * 0.06;
    const bx = w * 1.08;
    const by = h * 1.06;
    const dx = (bx - ax) / 11;
    const dy = (by - ay) / 11;
    const len = Math.hypot(bx - ax, by - ay) || 1;
    const nx = -(by - ay) / len;
    const ny = (bx - ax) / len;
    const amp = Math.min(w, h);
    const points = [[ax, ay]];
    for (let i = 1; i < 13; i += 1) {
      const t = i / 13;
      const swing = Math.sin(t * Math.PI) * amp * 0.085;
      const bite = (0.3 + Math.random() * 0.7) * swing * (i % 2 === 0 ? 1 : -1);
      const rare = Math.random() < 0.22 ? (Math.random() < 0.5 ? 1 : -1) * amp * 0.055 : 0;
      points.push([
        ax + dx * i + nx * (bite + rare) + (Math.random() * 2 - 1) * amp * 0.014,
        ay + dy * i + ny * (bite + rare) + (Math.random() * 2 - 1) * amp * 0.014,
      ]);
    }
    points.push([bx, by]);
    return points;
  }

  function pointsToPath(points) {
    return points
      .map((point, index) => `${index ? "L" : "M"}${point[0].toFixed(1)} ${point[1].toFixed(1)}`)
      .join(" ");
  }

  function branchPath(from, w, h) {
    const diagonal = Math.atan2(h, w);
    let angle = diagonal + (Math.random() < 0.5 ? -1 : 1) * (0.45 + Math.random() * 0.75);
    const total = Math.min(w, h) * (0.10 + Math.random() * 0.22);
    let x = from[0];
    let y = from[1];
    let path = `M${x.toFixed(1)} ${y.toFixed(1)}`;
    for (let step = 1; step <= 3; step += 1) {
      angle += (Math.random() - 0.5) * 0.8;
      x += Math.cos(angle) * (total / 3);
      y += Math.sin(angle) * (total / 3);
      path += ` L${x.toFixed(1)} ${y.toFixed(1)}`;
    }
    return path;
  }

  function bandPolygon(w, h, width, frame) {
    const ax = -w * 0.1;
    const ay = -h * 0.1;
    const bx = w * 1.1;
    const by = h * 1.1;
    const dx = bx - ax;
    const dy = by - ay;
    const len = Math.hypot(dx, dy) || 1;
    const nx = -dy / len;
    const ny = dx / len;
    const scale = Math.min(w, h) * 0.03 * (0.16 + Math.min(1, width / (Math.min(w, h) * 0.3)));
    const steps = 17;

    const edge = (side) => {
      const pts = [];
      for (let i = 0; i <= steps; i += 1) {
        const t = i / steps;
        const wave = Math.sin(t * 11 + frame * 1.9 + side * 2.4) * 0.45;
        const grain = Math.sin((i + 1) * (frame * 2.7 + side * 4.3)) * 0.55;
        const jag = (wave + grain) * scale;
        const offset = width * side + jag;
        pts.push(
          `${(ax + dx * t + nx * offset).toFixed(1)}px ${(ay + dy * t + ny * offset).toFixed(1)}px`
        );
      }
      return pts;
    };

    const first = edge(1);
    const second = edge(-1).reverse();
    return first.concat(second).join(", ");
  }

  // Keyframes depend only on the viewport size, so expensive clip-path
  // polygons are generated once per size instead of on every toggle.
  const infectionCache = { key: "", style: null };

  function installInfectionStyle(w, h) {
    const key = w + "x" + h;
    if (infectionCache.style && infectionCache.key === key) {
      if (!infectionCache.style.isConnected) document.head.appendChild(infectionCache.style);
      return infectionCache.style;
    }

    const min = Math.min(w, h);
    const max = Math.max(w, h);
    const frames = [
      [0, Math.max(10, min * 0.018)],
      [18, min * 0.09],
      [40, min * 0.26],
      [64, min * 0.5 + max * 0.12],
      [84, max * 0.72],
      [100, (w + h) * 1.25],
    ];
    const keyframes = frames
      .map(([at, width], index) => {
        return `${at}%{clip-path:polygon(${bandPolygon(w, h, width, index + 1)})}`;
      })
      .join("\n");
    const style = infectionCache.style || document.createElement("style");
    style.id = "lv-infection-keyframes";
    style.textContent = `@keyframes lv-theme-infection{\n${keyframes}\n}`;
    if (!style.isConnected) document.head.appendChild(style);
    infectionCache.style = style;
    infectionCache.key = key;
    return style;
  }

  // The overlay skeleton (SVG, blur filters, paths, sparks) is built once and
  // reused; each transition only refreshes geometry attributes. Re-creating the
  // filtered SVG forced a new render surface on every theme switch.
  const SVG_NS = "http://www.w3.org/2000/svg";
  const BRANCH_INDEXES = [2, 3, 5, 6, 8, 9, 11];
  const SPARK_COUNT = 22;
  let lightningCache = null;

  function createLightningSkeleton() {
    const overlay = document.createElement("div");
    overlay.className = "theme-transition";
    overlay.setAttribute("aria-hidden", "true");
    overlay.innerHTML = `
      <div class="tt-flash"></div>
      <div class="tt-vignette"></div>
      <svg class="tt-svg" aria-hidden="true">
        <defs>
          <filter id="lv-tt-soft" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="3.5" />
          </filter>
          <filter id="lv-tt-halo" x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="18" />
          </filter>
        </defs>
        <g class="tt-branches"></g>
        <g class="tt-main">
          <path class="tt-bolt-halo" pathLength="1" />
          <path class="tt-bolt-glow" pathLength="1" />
          <path class="tt-bolt-mid" pathLength="1" />
          <path class="tt-bolt-core" pathLength="1" />
        </g>
        <g class="tt-sparks"></g>
      </svg>`;

    const branchGroup = overlay.querySelector(".tt-branches");
    for (let i = 0; i < BRANCH_INDEXES.length; i += 1) {
      const path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("class", "tt-branch");
      path.setAttribute("pathLength", "1");
      branchGroup.appendChild(path);
    }

    const sparkGroup = overlay.querySelector(".tt-sparks");
    for (let i = 0; i < SPARK_COUNT; i += 1) {
      const spark = document.createElementNS(SVG_NS, "circle");
      spark.setAttribute("class", "tt-spark");
      sparkGroup.appendChild(spark);
    }

    return {
      el: overlay,
      svg: overlay.querySelector(".tt-svg"),
      flash: overlay.querySelector(".tt-flash"),
      vignette: overlay.querySelector(".tt-vignette"),
      main: Array.from(overlay.querySelectorAll(".tt-main path")),
      branches: Array.from(branchGroup.children),
      sparks: Array.from(sparkGroup.children),
      width: 0,
      height: 0,
      colors: null,
    };
  }

  function buildLightning(colors) {
    const w = window.innerWidth;
    const h = window.innerHeight;
    const cache = lightningCache || (lightningCache = createLightningSkeleton());
    const overlay = cache.el;

    if (cache.width !== w || cache.height !== h) {
      cache.svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
      cache.svg.setAttribute("width", String(w));
      cache.svg.setAttribute("height", String(h));
      cache.width = w;
      cache.height = h;
    }

    if (cache.colors !== colors) {
      overlay.style.setProperty("--tt-glow", colors.glow);
      overlay.style.setProperty("--tt-spark", colors.spark);
      cache.colors = colors;
    }

    const points = boltPoints(w, h);
    const main = pointsToPath(points);
    cache.main.forEach((path) => path.setAttribute("d", main));

    cache.branches.forEach((path, index) => {
      const start = points[BRANCH_INDEXES[index]];
      path.setAttribute("d", start ? branchPath(start, w, h) : main);
    });

    cache.sparks.forEach((spark) => {
      const point = points[Math.min(points.length - 1, Math.round(Math.random() * (points.length - 1)))];
      const spread = Math.min(w, h) * (0.01 + Math.random() * 0.03);
      const x = point[0] + (Math.random() * 2 - 1) * spread;
      const y = point[1] + (Math.random() * 2 - 1) * spread;
      const angle = Math.random() * Math.PI * 2;
      const distance = Math.min(w, h) * (0.025 + Math.random() * 0.1);
      spark.setAttribute("cx", x.toFixed(1));
      spark.setAttribute("cy", y.toFixed(1));
      spark.setAttribute("r", (1.1 + Math.random() * 1.8).toFixed(2));
      spark.dataset.dx = (Math.cos(angle) * distance).toFixed(1);
      spark.dataset.dy = (Math.sin(angle) * distance).toFixed(1);
    });

    document.body.appendChild(overlay);
    return overlay;
  }

  // GSAP is only needed for the lightning transition, so it is fetched the
  // first time a theme change actually animates instead of on every page load
  // (~70 KB plus a third-party origin on each navigation).
  const GSAP_URL = "https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js";
  let gsapPromise = null;

  function ensureGsap() {
    if (window.gsap) return Promise.resolve(window.gsap);
    if (gsapPromise) return gsapPromise;
    gsapPromise = new Promise((resolve) => {
      const script = document.createElement("script");
      script.src = GSAP_URL;
      script.async = true;
      script.onload = () => resolve(window.gsap || null);
      script.onerror = () => resolve(null);
      document.head.appendChild(script);
      // A slow CDN must never stall the theme switch.
      setTimeout(() => resolve(window.gsap || null), 1600);
    });
    return gsapPromise;
  }

  function playLightning(overlay) {
    if (window.gsap) return runLightning(overlay, window.gsap);
    return ensureGsap().then((gsap) =>
      gsap ? runLightning(overlay, gsap) : new Promise((resolve) => setTimeout(resolve, 260))
    );
  }

  function runLightning(overlay, gsap) {
    const drawPaths = overlay.querySelectorAll(".tt-main path, .tt-branch");
    const sparks = overlay.querySelectorAll(".tt-spark");

    drawPaths.forEach((path) => {
      path.style.strokeDasharray = "1";
      path.style.strokeDashoffset = "1";
    });

    const flash = overlay.querySelector(".tt-flash");
    const vignette = overlay.querySelector(".tt-vignette");
    const mainPaths = overlay.querySelectorAll(".tt-main path");
    const branches = overlay.querySelectorAll(".tt-branch");

    // The overlay is reused between transitions; reset the state the previous
    // timeline left behind so every run starts from the same frame.
    gsap.set(overlay, { opacity: 1, clearProps: "transform" });
    gsap.set([flash, vignette], { opacity: 0, clearProps: "transform" });
    gsap.set(sparks, { opacity: 1 });

    return new Promise((resolve) => {
      const timeline = gsap.timeline({ defaults: { overwrite: "auto" }, onComplete: resolve });
      timeline.lvTheme = true;

      timeline
        .set([mainPaths, branches], { opacity: 1 })
        .fromTo(
          flash,
          { opacity: 0, scale: 1.12 },
          { opacity: 0.62, scale: 1, duration: 0.055, ease: "power4.out" },
          0
        )
        .to(flash, { opacity: 0, duration: 0.22, ease: "power2.out" }, 0.06)
        .fromTo(vignette, { opacity: 0 }, { opacity: 0.55, duration: 0.14 }, 0)
        .to(vignette, { opacity: 0, duration: 0.55, ease: "power2.out" }, 0.36)
        .to(mainPaths, { strokeDashoffset: 0, duration: 0.14, ease: "none", stagger: 0.012 }, 0)
        .to(branches, { strokeDashoffset: 0, duration: 0.2, ease: "none", stagger: 0.02 }, 0.02)
        .to(mainPaths, { opacity: 0, duration: 0.42, ease: "power2.in" }, 0.52)
        .to(branches, { opacity: 0, duration: 0.36 }, 0.44)
        .to(overlay, { opacity: 0, duration: 0.14, ease: "none" }, 0.86);

      sparks.forEach((spark, index) => {
        const x = Number(spark.getAttribute("cx")) + Number(spark.dataset.dx || 0);
        const y = Number(spark.getAttribute("cy")) + Number(spark.dataset.dy || 0);
        timeline.to(
          spark,
          {
            attr: { cx: x, cy: y },
            opacity: 0,
            duration: 0.45 + Math.random() * 0.3,
            ease: "power3.out",
          },
          0.03 + index * 0.007
        );
      });

      const content = document.querySelector("#main");
      if (content) {
        timeline.fromTo(
          content,
          { x: 0, y: 0 },
          { x: 1.6, y: -1, duration: 0.045, repeat: 3, yoyo: true, clearProps: "transform" },
          0
        );
      }
    });
  }

  let themeRunId = 0;

  LV.setTheme = function (preference, options) {
    const opts = options || {};
    const pref = ["dark", "light", "system"].includes(preference) ? preference : "dark";
    const resolved = theme.resolve(pref);

    if (theme.busy) {
      // Queue the latest choice so rapid clicks still land on what was picked.
      if (theme.busyAt && Date.now() - theme.busyAt < 1600) {
        theme.pending = pref;
        return;
      }
      theme.busy = false;
      document.querySelectorAll(".theme-transition").forEach((node) => node.remove());
      root.classList.remove("theme-switching");
    }

    localStorage.setItem("lv-theme", pref);

    if (window.LV_USER_AUTHED) {
      LV.api("/api/accounts/preferences/", { method: "POST", body: { theme: pref } }).catch(
        () => {}
      );
    }

    if (!opts.animate || !LV.animationsEnabled() || resolved === theme.current()) {
      applyTheme(resolved, pref);
      return;
    }

    theme.busy = true;
    theme.busyAt = Date.now();
    const runId = ++themeRunId;
    const colors = THEME_COLORS[resolved] || THEME_COLORS.dark;
    const w = window.innerWidth;
    const h = window.innerHeight;

    root.classList.add("theme-switching");
    root.style.setProperty("--tt-glow", colors.glow);
    root.style.setProperty("--tt-duration", "1000ms");

    let overlay = null;
    let transition = null;
    let safety = null;

    const cleanup = () => {
      if (runId !== themeRunId) return;
      if (overlay && overlay.parentNode) overlay.remove();
      root.classList.remove("theme-switching");
      root.style.removeProperty("--tt-glow");
      root.style.removeProperty("--tt-duration");
      clearTimeout(safety);
      theme.busy = false;
      theme.busyAt = 0;

      const queued = theme.pending;
      theme.pending = null;
      if (queued) {
        const queuedTheme = theme.resolve(queued);
        localStorage.setItem("lv-theme", queued);
        if (window.LV_USER_AUTHED) {
          LV.api("/api/accounts/preferences/", { method: "POST", body: { theme: queued } }).catch(
            () => {}
          );
        }
        if (queuedTheme === theme.current()) {
          applyTheme(queuedTheme, queued);
        } else {
          setTimeout(() => LV.setTheme(queued, { animate: true }), 30);
        }
      }
    };

    // Hard stop: a background tab or skipped transition must never wedge the UI.
    safety = setTimeout(cleanup, 1900);

    // Browsers without View Transitions (or a hidden tab, where Chrome skips
    // them entirely) still get the slash, then the theme.
    if (typeof document.startViewTransition !== "function" || document.visibilityState === "hidden") {
      applyTheme(resolved, pref);
      overlay = buildLightning(colors);
      playLightning(overlay).then(cleanup);
      return;
    }

    installInfectionStyle(w, h);

    try {
      transition = document.startViewTransition(() => applyTheme(resolved, pref));
    } catch (error) {
      applyTheme(resolved, pref);
      cleanup();
      return;
    }

    transition.ready
      .then(() => {
        if (runId !== themeRunId) return;
        overlay = buildLightning(colors);
        playLightning(overlay).then(() => {
          if (overlay && overlay.parentNode) overlay.remove();
        });
      })
      .catch(() => {});

    transition.finished.finally(cleanup);
  };

  LV.toggleTheme = function () {
    LV.setTheme(theme.current() === "dark" ? "light" : "dark", { animate: true });
  };

  document.addEventListener("click", (event) => {
    const toggle = event.target.closest("[data-theme-toggle]");
    if (toggle) {
      event.preventDefault();
      LV.toggleTheme();
    }
  });

  // Follow OS changes while the "system" preference is active.
  try {
    window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
      if (theme.preference() === "system") {
        const resolved = theme.resolve("system");
        if (resolved !== theme.current()) applyTheme(resolved, "system");
      }
    });
  } catch (error) {
    /* older browsers: ignore */
  }

  /* ------------------------------------------------------------------------
     Reveal on scroll
     ------------------------------------------------------------------------ */
  LV.initReveals = function (scope) {
    const nodes = LV.$$("[data-reveal]", scope);
    if (!nodes.length) return;

    if (!("IntersectionObserver" in window) || !LV.animationsEnabled()) {
      nodes.forEach((node) => node.classList.add("is-revealed"));
      return;
    }

    nodes.forEach((node, index) => {
      if (!node.style.getPropertyValue("--delay")) {
        node.style.setProperty("--delay", (index % 6) * 55 + "ms");
      }
    });

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-revealed");
            observer.unobserve(entry.target);
          }
        });
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.08 }
    );
    nodes.forEach((node) => observer.observe(node));
  };

  /* ------------------------------------------------------------------------
     Header, drawers, dropdowns
     ------------------------------------------------------------------------ */
  function initHeader() {
    const header = document.querySelector(".site-header");
    if (header) {
      let stuck = false;
      let scheduled = false;
      const applyScroll = () => {
        scheduled = false;
        const next = window.scrollY > 12;
        if (next === stuck) return;
        stuck = next;
        header.classList.toggle("is-stuck", next);
      };
      applyScroll();
      window.addEventListener(
        "scroll",
        () => {
          if (scheduled) return;
          scheduled = true;
          requestAnimationFrame(applyScroll);
        },
        { passive: true }
      );
    }

    const drawer = document.querySelector(".nav-drawer");
    const openBtn = document.querySelector("[data-nav-open]");
    if (drawer && openBtn) {
      const open = () => {
        drawer.classList.add("is-open");
        openBtn.setAttribute("aria-expanded", "true");
        document.body.style.overflow = "hidden";
        const first = drawer.querySelector("a, button");
        if (first) setTimeout(() => first.focus({ preventScroll: true }), 220);
      };
      const close = () => {
        drawer.classList.remove("is-open");
        openBtn.setAttribute("aria-expanded", "false");
        document.body.style.overflow = "";
        openBtn.focus({ preventScroll: true });
      };
      openBtn.addEventListener("click", open);
      drawer
        .querySelectorAll("[data-nav-close], .nav-drawer__backdrop, .nav-drawer__link")
        .forEach((node) => node.addEventListener("click", close));
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && drawer.classList.contains("is-open")) close();
      });
    }

    // Dropdowns (notifications, account menus)
    document.addEventListener("click", (event) => {
      const trigger = event.target.closest("[data-dropdown-toggle]");
      document.querySelectorAll(".dropdown.is-open").forEach((node) => {
        if (!trigger || node !== trigger.closest(".dropdown")) node.classList.remove("is-open");
      });
      if (trigger) {
        event.preventDefault();
        const dropdown = trigger.closest(".dropdown");
        if (dropdown) {
          dropdown.classList.toggle("is-open");
          const expanded = dropdown.classList.contains("is-open");
          trigger.setAttribute("aria-expanded", String(expanded));
          if (expanded && dropdown.dataset.loadNotifications !== undefined) {
            LV.loadNotifications();
          }
        }
      }
    });
  }

  /* ------------------------------------------------------------------------
     Sidebar
     ------------------------------------------------------------------------ */
  function initSidebar() {
    const shell = document.querySelector(".app-shell");
    if (!shell) return;

    const collapseBtn = shell.querySelector("[data-sidebar-collapse]");
    const scrollArea = shell.querySelector(".sidebar__scroll");
    if (scrollArea) {
      const savedScroll = Number(sessionStorage.getItem("lv-sidebar-scroll") || 0);
      if (savedScroll > 0) scrollArea.scrollTop = savedScroll;
      // One storage write per animation frame (and on unload) instead of a
      // synchronous write for every scroll event the browser fires.
      let frame = 0;
      let lastSaved = savedScroll;
      const persist = () => {
        frame = 0;
        if (scrollArea.scrollTop === lastSaved) return;
        lastSaved = scrollArea.scrollTop;
        try {
          sessionStorage.setItem("lv-sidebar-scroll", String(lastSaved));
        } catch (error) {
          /* storage can be unavailable */
        }
      };
      scrollArea.addEventListener(
        "scroll",
        () => {
          if (!frame) frame = requestAnimationFrame(persist);
        },
        { passive: true }
      );
      window.addEventListener("pagehide", persist);
    }
    const stored = localStorage.getItem("lv-sidebar");
    if (stored === "collapsed" && window.innerWidth > 1024) shell.classList.add("is-collapsed");

    if (collapseBtn) {
      collapseBtn.addEventListener("click", () => {
        shell.classList.toggle("is-collapsed");
        localStorage.setItem(
          "lv-sidebar",
          shell.classList.contains("is-collapsed") ? "collapsed" : "open"
        );
      });
    }

    const menuBtn = shell.querySelector("[data-sidebar-open]");
    const backdrop = shell.querySelector(".sidebar-backdrop");
    const closeDrawer = () => shell.classList.remove("is-drawer-open");
    if (menuBtn) {
      menuBtn.addEventListener("click", () => shell.classList.toggle("is-drawer-open"));
    }
    if (backdrop) backdrop.addEventListener("click", closeDrawer);
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeDrawer();
    });
    LV.$$(".sidebar__link", shell).forEach((link) => link.addEventListener("click", closeDrawer));
  }

  /* ------------------------------------------------------------------------
     Counters
     ------------------------------------------------------------------------ */
  const numberFormat = new Intl.NumberFormat();

  LV.count = function (node, target, options) {
    const opts = options || {};
    const end = Number(target) || 0;
    if (!LV.animationsEnabled() || end === 0) {
      node.textContent = numberFormat.format(end);
      return;
    }
    const duration = opts.duration || 900;
    const start = performance.now();
    let lastValue = -1;

    function frame(now) {
      // Stop writing to nodes that navigation has already removed.
      if (!node.isConnected) return;
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = Math.round(end * eased);
      if (value !== lastValue) {
        lastValue = value;
        node.textContent = numberFormat.format(value);
      }
      if (progress < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  };

  LV.initCounters = function (scope) {
    LV.$$("[data-count]", scope).forEach((node) => {
      const target = Number(node.dataset.count || 0);
      LV.count(node, target);
    });
  };

  /* ------------------------------------------------------------------------
     Buttons / forms
     ------------------------------------------------------------------------ */
  LV.busy = function (button, isBusy, busyLabel) {
    if (!button) return;
    if (isBusy) {
      if (!button.dataset.originalLabel) button.dataset.originalLabel = button.innerHTML;
      button.classList.add("is-loading");
      button.disabled = true;
      if (busyLabel) button.textContent = busyLabel;
    } else {
      button.classList.remove("is-loading");
      button.disabled = false;
      if (button.dataset.originalLabel) {
        button.innerHTML = button.dataset.originalLabel;
        delete button.dataset.originalLabel;
      }
    }
  };

  function initPasswordToggles() {
    document.addEventListener("click", (event) => {
      const toggle = event.target.closest(".password-toggle");
      if (!toggle) return;
      const wrapper = toggle.closest(".input-wrap");
      const input = wrapper && wrapper.querySelector("input");
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      toggle.setAttribute("aria-label", show ? "Hide password" : "Show password");
      toggle.innerHTML = show
        ? '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/><path d="M1 1l22 22"/></svg>'
        : '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8Z"/><circle cx="12" cy="12" r="3"/></svg>';
    });
  }

  function initMessages() {
    const node = document.getElementById("django-messages");
    if (!node) return;
    let messages = [];
    try {
      messages = JSON.parse(node.textContent || "[]");
    } catch (error) {
      messages = [];
    }
    messages.forEach((message, index) => {
      setTimeout(() => {
        LV.toast(message.text, message.level || "info");
      }, index * 450);
    });
  }

  function initNotificationBell() {
    const bell = document.querySelector("[data-notifications]");
    if (!bell) return;
    const badge = bell.querySelector("[data-unread-badge]");
    const setUnread = (count) => {
      if (!badge) return;
      if (count > 0) {
        badge.textContent = count > 9 ? "9+" : String(count);
        badge.hidden = false;
      } else {
        badge.hidden = true;
      }
    };

    LV.loadNotifications = async function () {
      const panel = document.querySelector("[data-notifications-panel]");
      if (!panel) return;
      panel.innerHTML =
        '<div style="padding:14px"><div class="skeleton" style="height:14px;margin-bottom:8px"></div><div class="skeleton" style="height:14px;width:70%"></div></div>';
      try {
        const result = await LV.api("/api/notifications/");
        const items = result.data.items || [];
        setUnread(result.data.unread || 0);
        if (!items.length) {
          panel.innerHTML =
            '<div class="empty" style="padding:24px 12px"><p class="small muted" style="margin:0">You\'re all caught up.</p></div>';
          return;
        }
        panel.innerHTML = "";
        items.slice(0, 6).forEach((item) => {
          const anchor = LV.el("a", { class: "notif-item", href: item.url || "/notifications/" });
          anchor.innerHTML = `<span class="notif-item__dot ${item.is_read ? "is-read" : ""}"></span>
            <span><span class="notif-item__title"></span><span class="notif-item__msg"></span>
            <span class="notif-item__time"></span></span>`;
          anchor.querySelector(".notif-item__title").textContent = item.title;
          anchor.querySelector(".notif-item__msg").textContent = item.message || "";
          anchor.querySelector(".notif-item__time").textContent = LV.timeAgo(item.created_at);
          panel.appendChild(anchor);
        });
        const footer = LV.el("a", {
          class: "dropdown__item",
          href: "/notifications/",
          style: "justify-content:center;font-weight:600;color:var(--accent-2)",
          text: "View all notifications",
        });
        panel.appendChild(footer);

        const markAll = panel.querySelector("[data-mark-all-read]");
        if (markAll) markAll.remove();
      } catch (error) {
        panel.innerHTML =
          '<div class="empty" style="padding:24px 12px"><p class="small muted" style="margin:0">Notifications are unavailable right now.</p></div>';
      }
    };

    if (bell.dataset.notifications === "load") LV.loadNotifications();

    const readAll = document.querySelector("[data-mark-all-read]");
    if (readAll) {
      readAll.addEventListener("click", async (event) => {
        event.preventDefault();
        try {
          await LV.api("/api/notifications/read-all/", { method: "POST" });
          setUnread(0);
          LV.$$(".notif-item__dot").forEach((dot) => dot.classList.add("is-read"));
          LV.toast("All notifications marked as read.", "success");
        } catch (error) {
          LV.toast(error.message, "error");
        }
      });
    }
  }

  /* ------------------------------------------------------------------------
     Time formatting
     ------------------------------------------------------------------------ */
  LV.timeAgo = function (iso) {
    if (!iso) return "";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    const seconds = Math.round((Date.now() - date.getTime()) / 1000);
    if (seconds < 60) return "Just now";
    if (seconds < 3600) return Math.floor(seconds / 60) + " min ago";
    if (seconds < 86400) return Math.floor(seconds / 3600) + " hr ago";
    if (seconds < 604800) return Math.floor(seconds / 86400) + " d ago";
    return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  };

  LV.formatDate = function (iso, withTime) {
    if (!iso) return "—";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "—";
    const options = { day: "numeric", month: "short", year: "numeric" };
    if (withTime) {
      options.hour = "2-digit";
      options.minute = "2-digit";
    }
    return date.toLocaleString(undefined, options);
  };

  /* ------------------------------------------------------------------------
     Boot
     ------------------------------------------------------------------------ */
  function initKeyboardSearch() {
    document.addEventListener("keydown", (event) => {
      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;
      const tag = (event.target.tagName || "").toLowerCase();
      if (["input", "textarea", "select"].includes(tag) || event.target.isContentEditable) return;
      const search = document.querySelector("[data-global-search]");
      if (search) {
        event.preventDefault();
        search.focus();
      }
    });
  }

  function initLucide() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      try {
        window.lucide.createIcons({ attrs: { "stroke-width": 1.8 } });
      } catch (error) {
        /* icons are decorative; ignore failures */
      }
    }
  }

  function initScrollPosition() {
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";

    if (location.hash) {
      const target = document.getElementById(location.hash.slice(1));
      if (target) {
        requestAnimationFrame(() => target.scrollIntoView({ block: "start", behavior: "auto" }));
      }
      return;
    }

    // The workspace scrolls the document itself; reset it before anything paints.
    window.scrollTo(0, 0);
    LV.$$(".page, .app-main, .admin-main").forEach((node) => {
      node.scrollTop = 0;
    });
  }

  window.addEventListener("pageshow", (event) => {
    // bfcache restores its own snapshot; any other navigation starts at the top.
    if (event.persisted) return;
    if (!location.hash) window.scrollTo(0, 0);
  });

  /* ------------------------------------------------------------------------
     Navigation: prefetch on intent, guard against double submits
     ------------------------------------------------------------------------ */
  function initPrefetch() {
    const conn = navigator.connection;
    if (conn && (conn.saveData || /(^|-)2g$/.test(conn.effectiveType || ""))) return;

    const seen = new Set();
    const isPrefetchable = (anchor) => {
      if (!anchor || anchor.target === "_blank" || anchor.hasAttribute("download")) return null;
      if (anchor.dataset.noPrefetch !== undefined) return null;
      if (anchor.getAttribute("rel") === "external" || anchor.getAttribute("href") === "#") return null;
      const url = new URL(anchor.href, location.href);
      if (url.origin !== location.origin) return null;
      if (url.pathname + url.search === location.pathname + location.search) return null;
      // Never warm POST-only endpoints.
      if (/\/(logout|delete|resend)(\/|$)/.test(url.pathname)) return null;
      return url.href;
    };

    const prefetch = (href) => {
      if (!href || seen.has(href) || seen.size >= 12) return;
      seen.add(href);
      const link = document.createElement("link");
      link.rel = "prefetch";
      link.as = "document";
      link.href = href;
      document.head.appendChild(link);
    };

    const onIntent = (event) => {
      const anchor = event.target.closest && event.target.closest("a[href]");
      prefetch(isPrefetchable(anchor));
    };

    document.addEventListener(
      "pointerover",
      (event) => {
        if (event.pointerType === "mouse") onIntent(event);
      },
      { passive: true }
    );
    document.addEventListener("focusin", onIntent, { passive: true });
    document.addEventListener("touchstart", onIntent, { passive: true });
  }

  function initFormGuards() {
    document.addEventListener("submit", (event) => {
      const form = event.target;
      if (!form || form.tagName !== "FORM") return;
      // A JS handler that submits through the API has already taken over.
      if (event.defaultPrevented || form.dataset.noSubmitGuard !== undefined) return;
      if (form.dataset.submitting === "1") {
        event.preventDefault();
        return;
      }
      form.dataset.submitting = "1";
      const submitter = event.submitter || form.querySelector('[type="submit"]');
      if (submitter) {
        submitter.setAttribute("aria-disabled", "true");
        submitter.classList.add("is-loading");
      }
    });

    // Returning through the bfcache must leave the form usable again.
    window.addEventListener("pageshow", () => {
      LV.$$('form[data-submitting="1"]').forEach((form) => {
        delete form.dataset.submitting;
        LV.$$('[type="submit"]', form).forEach((button) => {
          button.removeAttribute("aria-disabled");
          button.classList.remove("is-loading");
        });
      });
    });
  }

  function boot() {
    initScrollPosition();
    initHeader();
    initSidebar();
    initPasswordToggles();
    initMessages();
    initNotificationBell();
    initKeyboardSearch();
    initPrefetch();
    initFormGuards();
    LV.initReveals();
    LV.initCounters();
    initLucide();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
