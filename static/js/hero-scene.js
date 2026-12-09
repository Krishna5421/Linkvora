/* ==========================================================================
   Hero 3D scene — lazily loaded Three.js, paused when offscreen
   ========================================================================== */

(async function () {
  "use strict";

  const canvas = document.getElementById("hero-canvas");
  if (!canvas) return;

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (reduced.matches) return;

  // Keep low-powered devices on the lightweight CSS fallback.
  const lowPower =
    (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 2) ||
    (navigator.deviceMemory && navigator.deviceMemory <= 2);
  if (lowPower) return;

  let THREE;
  try {
    THREE = await import("https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js");
  } catch (error) {
    return; // CSS rings and cards remain as the fallback visual.
  }

  const stage = canvas.parentElement;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
  } catch (error) {
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
  renderer.setClearColor(0x000000, 0);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.set(0, 0, 7.4);

  const group = new THREE.Group();
  scene.add(group);

  const styles = getComputedStyle(document.documentElement);
  const readColor = (name, fallback) => {
    const value = (styles.getPropertyValue(name) || "").trim();
    try {
      return new THREE.Color(value || fallback);
    } catch (error) {
      return new THREE.Color(fallback);
    }
  };

  let accent = readColor("--accent", "#8067ff");
  let accent2 = readColor("--accent-2", "#27d9f2");
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  const baseOpacity = isLight ? 0.36 : 0.5;

  // Central wireframe solid
  const coreGeometry = new THREE.IcosahedronGeometry(1.62, 1);
  const coreMaterial = new THREE.MeshBasicMaterial({
    color: accent,
    wireframe: true,
    transparent: true,
    opacity: baseOpacity * 0.7,
  });
  const core = new THREE.Mesh(coreGeometry, coreMaterial);
  group.add(core);

  // Inner softly glowing solid
  const innerGeometry = new THREE.IcosahedronGeometry(1.12, 1);
  const innerMaterial = new THREE.MeshBasicMaterial({
    color: accent2,
    transparent: true,
    opacity: 0.08,
    wireframe: true,
  });
  const inner = new THREE.Mesh(innerGeometry, innerMaterial);
  group.add(inner);

  // Orbital rings
  const rings = [];
  const ringConfig = [
    { radius: 2.65, tube: 0.007, color: accent2, tilt: [1.35, 0.2, 0.1], speed: 0.11 },
    { radius: 3.1, tube: 0.005, color: accent, tilt: [1.05, -0.5, 0.5], speed: -0.07 },
    { radius: 2.15, tube: 0.004, color: accent2, tilt: [1.7, 0.6, -0.3], speed: 0.16 },
  ];

  ringConfig.forEach((config) => {
    const geometry = new THREE.TorusGeometry(config.radius, config.tube, 6, 180);
    const material = new THREE.MeshBasicMaterial({
      color: config.color,
      transparent: true,
      opacity: isLight ? 0.28 : 0.42,
    });
    const ring = new THREE.Mesh(geometry, material);
    ring.rotation.set(config.tilt[0], config.tilt[1], config.tilt[2]);
    ring.userData.speed = config.speed;
    group.add(ring);
    rings.push(ring);
  });

  // Ambient particles
  const particleCount = window.innerWidth < 768 ? 70 : 150;
  const positions = new Float32Array(particleCount * 3);
  for (let i = 0; i < particleCount; i += 1) {
    const radius = 2.6 + Math.random() * 2.6;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    positions[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
    positions[i * 3 + 1] = radius * Math.cos(phi) * 0.8;
    positions[i * 3 + 2] = radius * Math.sin(phi) * Math.sin(theta);
  }
  const particleGeometry = new THREE.BufferGeometry();
  particleGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const particleMaterial = new THREE.PointsMaterial({
    color: accent2,
    size: 0.032,
    transparent: true,
    opacity: isLight ? 0.5 : 0.7,
    depthWrite: false,
  });
  const particles = new THREE.Points(particleGeometry, particleMaterial);
  group.add(particles);

  // Mouse responsiveness — the stage rect is cached and refreshed by resize /
  // scroll instead of being measured (forcing layout) on every pointer event.
  const pointer = { x: 0, y: 0 };
  const target = { x: 0, y: 0 };
  const stageRect = { left: 0, top: 0, width: 1, height: 1 };

  function measureStage() {
    const rect = stage.getBoundingClientRect();
    stageRect.left = rect.left;
    stageRect.top = rect.top;
    stageRect.width = rect.width || 1;
    stageRect.height = rect.height || 1;
  }

  let measureFrame = 0;
  window.addEventListener(
    "scroll",
    () => {
      if (measureFrame) return;
      measureFrame = requestAnimationFrame(() => {
        measureFrame = 0;
        measureStage();
      });
    },
    { passive: true }
  );

  const onPointerMove = (event) => {
    target.x = ((event.clientX - stageRect.left) / stageRect.width - 0.5) * 2;
    target.y = ((event.clientY - stageRect.top) / stageRect.height - 0.5) * 2;
  };
  stage.addEventListener("pointermove", onPointerMove, { passive: true });

  // Sizing
  function resize() {
    const width = stage.clientWidth;
    const height = stage.clientHeight;
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    measureStage();
  }

  if ("ResizeObserver" in window) {
    new ResizeObserver(resize).observe(stage);
  } else {
    window.addEventListener("resize", resize);
  }
  resize();

  // Pause when offscreen or tab hidden. The render loop is stopped entirely so
  // a scrolled-away or hidden hero costs no GPU/CPU time at all.
  const clock = new THREE.Clock();
  let visible = true;
  let enabled = !reduced.matches;
  let looping = false;

  function syncLoop() {
    const shouldRun = enabled && visible && !document.hidden;
    if (shouldRun === looping) return;
    looping = shouldRun;
    if (shouldRun) {
      clock.getDelta(); // discard the paused interval so motion does not jump
      renderer.setAnimationLoop(animate);
    } else {
      renderer.setAnimationLoop(null);
    }
  }

  if ("IntersectionObserver" in window) {
    new IntersectionObserver(
      (entries) => {
        visible = entries.some((entry) => entry.isIntersecting);
        // Pause the hero's CSS-driven rings / cards / pulse while offscreen so
        // the rest of the page scrolls without them ticking every frame.
        const hero = document.getElementById("hero");
        if (hero) hero.classList.toggle("is-offscreen", !visible);
        syncLoop();
      },
      { threshold: 0.02 }
    ).observe(stage);
  }

  document.addEventListener("visibilitychange", syncLoop);

  reduced.addEventListener?.("change", () => {
    enabled = !reduced.matches;
    syncLoop();
  });

  window.addEventListener("themechange", () => {
    const fresh = getComputedStyle(document.documentElement);
    const toColor = (name, fallback) => {
      try {
        return new THREE.Color((fresh.getPropertyValue(name) || fallback).trim());
      } catch (error) {
        return new THREE.Color(fallback);
      }
    };
    accent = toColor("--accent", "#8067ff");
    accent2 = toColor("--accent-2", "#27d9f2");
    const light = document.documentElement.getAttribute("data-theme") === "light";
    coreMaterial.color = accent;
    innerMaterial.color = accent2;
    particleMaterial.color = accent2;
    particleMaterial.opacity = light ? 0.5 : 0.7;
    rings.forEach((ring, index) => {
      ring.material.color = index % 2 === 0 ? accent2 : accent;
    });
  });

  function animate() {
    const delta = clock.getDelta();
    const elapsed = clock.elapsedTime;

    pointer.x += (target.x - pointer.x) * 0.045;
    pointer.y += (target.y - pointer.y) * 0.045;

    group.rotation.y = elapsed * 0.12 + pointer.x * 0.32;
    group.rotation.x = Math.sin(elapsed * 0.18) * 0.12 + pointer.y * 0.22;

    core.rotation.y += delta * 0.18;
    core.rotation.x += delta * 0.06;
    inner.rotation.y -= delta * 0.3;

    rings.forEach((ring) => {
      ring.rotation.z += delta * ring.userData.speed;
    });

    particles.rotation.y -= delta * 0.045;

    renderer.render(scene, camera);
  }

  syncLoop();
})();
