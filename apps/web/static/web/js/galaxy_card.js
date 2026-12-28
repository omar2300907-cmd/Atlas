/**
 * ATLAS Chamfered Cosmic Galaxy & Octagonal Refractive Rim Engine
 * - Powers twinkling cool-steel & ice-blue starfields with subtle mouse parallax
 *   on .galaxy-card shortcut tiles and .atlas-3d-card octagonal hero cards
 * - Keeps 1px SVG inner chamfer bevels razor-sharp via ResizeObserver
 * - Zero dripping skirts, paused when tab hidden, reduced-motion compliant
 */
(function () {
  const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const starSystems = [];
  let rafStarted = false;
  let tabVisible = !document.hidden;
  let lastDraw = 0;
  let bevelUid = 0;

  function buildInnerBevelSvg(chamfer) {
    const gid = `atlasBevelGrad_${++bevelUid}`;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "inner-bevel-svg");
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = `<defs>
      <linearGradient id="${gid}" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="rgba(226,238,252,0.26)" />
        <stop offset="38%" stop-color="rgba(148,163,184,0.08)" />
        <stop offset="72%" stop-color="rgba(114,178,224,0.08)" />
        <stop offset="100%" stop-color="rgba(226,238,252,0.16)" />
      </linearGradient>
    </defs>
    <path fill="none" stroke="url(#${gid})" stroke-width="1" />`;
    return { svg, path: svg.querySelector("path"), chamfer };
  }

  function bindBevelObserver(host, svg, path, c) {
    if (!host || !svg || !path) return;
    const update = () => {
      const r = host.getBoundingClientRect();
      const w = Math.max(80, Math.round(r.width));
      const h = Math.max(80, Math.round(r.height));
      svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
      path.setAttribute(
        "d",
        `M ${c} 0.5 L ${w - c} 0.5 L ${w - 0.5} ${c} L ${w - 0.5} ${h - c} L ${w - c} ${h - 0.5} L ${c} ${h - 0.5} L 0.5 ${h - c} L 0.5 ${c} Z`
      );
    };
    update();
    if (window.ResizeObserver) {
      new ResizeObserver(update).observe(host);
    } else {
      window.addEventListener("resize", update, { passive: true });
    }
  }

  function registerStarfield(host, canvas, count) {
    if (!host || !canvas || canvas.dataset.starsReady === "1") return;
    canvas.dataset.starsReady = "1";
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const stars = [];
    for (let i = 0; i < count; i++) {
      const r = Math.random();
      let color = "240, 245, 252";
      if (r > 0.70) color = "186, 230, 253";
      else if (r > 0.45) color = "148, 184, 220";
      stars.push({
        x: Math.random(),
        y: Math.random(),
        r: 0.55 + Math.random() * 1.1,
        phase: Math.random() * Math.PI * 2,
        speed: 0.7 + Math.random() * 1.6,
        depth: 0.4 + Math.random() * 0.9,
        color,
      });
    }

    const sys = { host, canvas, ctx, stars, targetPx: 0, targetPy: 0, px: 0, py: 0, w: 240, h: 120 };
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const rect = host.getBoundingClientRect();
      sys.w = Math.max(100, rect.width || 240);
      sys.h = Math.max(80, rect.height || 120);
      canvas.width = Math.floor(sys.w * dpr);
      canvas.height = Math.floor(sys.h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      drawSingle(sys, performance.now() * 0.001);
    };

    host.addEventListener("pointermove", (e) => {
      const rect = host.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      sys.targetPx = ((e.clientX - rect.left) / rect.width - 0.5) * 14;
      sys.targetPy = ((e.clientY - rect.top) / rect.height - 0.5) * 10;
    }, { passive: true });

    host.addEventListener("pointerleave", () => {
      sys.targetPx = 0;
      sys.targetPy = 0;
    }, { passive: true });

    if (window.ResizeObserver) {
      new ResizeObserver(resize).observe(host);
    } else {
      window.addEventListener("resize", resize, { passive: true });
    }
    starSystems.push(sys);
    resize();
  }

  function drawSingle(sys, t) {
    sys.px += (sys.targetPx - sys.px) * 0.08;
    sys.py += (sys.targetPy - sys.py) * 0.08;
    const { ctx, w, h, stars, px, py } = sys;
    ctx.clearRect(0, 0, w, h);
    for (let i = 0; i < stars.length; i++) {
      const s = stars[i];
      const sx = (s.x * w - px * s.depth + w) % w;
      const sy = (s.y * h - py * s.depth + h) % h;
      const tw = reducedMotion ? 0.65 : 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * s.speed + s.phase));
      ctx.beginPath();
      ctx.arc(sx, sy, s.r, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(${s.color}, ${tw.toFixed(3)})`;
      ctx.fill();
    }
  }

  function loop(now) {
    if (!tabVisible) return;
    requestAnimationFrame(loop);
    if (now - lastDraw < 33) return;
    lastDraw = now;
    const t = now * 0.001;
    for (let i = 0; i < starSystems.length; i++) {
      drawSingle(starSystems[i], t);
    }
  }

  function startLoop() {
    if (rafStarted || reducedMotion || !starSystems.length) return;
    rafStarted = true;
    document.addEventListener("visibilitychange", () => {
      tabVisible = !document.hidden;
      if (tabVisible) requestAnimationFrame(loop);
    });
    requestAnimationFrame(loop);
  }

  function enhanceStage(stage) {
    if (stage.dataset.galaxyReady === "1") return;
    const card = stage.querySelector(".atlas-3d-card");
    if (!card) return;
    stage.dataset.galaxyReady = "1";

    let chassis = card.querySelector(".card-chassis");
    if (!chassis) {
      chassis = document.createElement("div");
      chassis.className = "card-chassis";
      chassis.innerHTML = '<canvas class="galaxy-canvas"></canvas><div class="card-sheen"></div>';
      card.insertBefore(chassis, card.firstChild);
    }
    const canvas = chassis.querySelector(".galaxy-canvas");
    registerStarfield(card, canvas, 52);

    if (!chassis.querySelector(".inner-bevel-svg")) {
      const { svg, path, chamfer } = buildInnerBevelSvg(19);
      chassis.appendChild(svg);
      bindBevelObserver(chassis, svg, path, chamfer);
    }

    stage.addEventListener("pointermove", (e) => {
      const r = card.getBoundingClientRect();
      if (!r.width || !r.height) return;
      stage.style.setProperty("--mx", `${(((e.clientX - r.left) / r.width) * 100).toFixed(1)}%`);
      stage.style.setProperty("--my", `${(((e.clientY - r.top) / r.height) * 100).toFixed(1)}%`);
    }, { passive: true });
  }

  function enhanceOctagonalBodies() {
    document.querySelectorAll(".card-glass-body").forEach((body) => {
      if (body.dataset.bevelReady === "1") return;
      body.dataset.bevelReady = "1";
      let svg = body.querySelector(".inner-bevel-svg");
      let path = svg ? svg.querySelector("path") : null;
      if (!svg || !path) {
        const built = buildInnerBevelSvg(19);
        svg = built.svg;
        path = built.path;
        body.insertBefore(svg, body.firstChild);
      }
      bindBevelObserver(body, svg, path, 19);
    });

    document.querySelectorAll(".galaxy-card").forEach((card) => {
      let canvas = card.querySelector(".starfield-canvas");
      if (!canvas) {
        canvas = document.createElement("canvas");
        canvas.className = "starfield-canvas";
        canvas.setAttribute("aria-hidden", "true");
        card.insertBefore(canvas, card.firstChild);
      }
      registerStarfield(card, canvas, 34);
    });
  }

  function bootAll() {
    document.querySelectorAll(".atlas-3d-stage").forEach(enhanceStage);
    enhanceOctagonalBodies();
    startLoop();
  }

  window.ATLAS_GALAXY = { bootAll, enhanceStage };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootAll);
  } else {
    bootAll();
  }
})();
