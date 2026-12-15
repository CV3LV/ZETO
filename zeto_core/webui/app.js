(function () {
  "use strict";

  const ICONS = {
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.6"/><rect x="14" y="3" width="7" height="7" rx="1.6"/><rect x="3" y="14" width="7" height="7" rx="1.6"/><rect x="14" y="14" width="7" height="7" rx="1.6"/>',
    list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    sliders: '<path d="M4 7h10M18 7h2M4 12h4M12 12h8M4 17h12M20 17h0"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="17" r="2"/>',
    activity: '<path d="M2.5 12h4l2.7-6.5 4.6 13L16.8 12h4.7"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7.5V12l3 1.8"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09c-.66 0-1.25.4-1.51 1Z"/>',
    refresh: '<path d="M21 12a9 9 0 0 0-15.5-6.3L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 15.5 6.3L21 16"/><path d="M21 21v-5h-5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    folder: '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2h7.5A2.5 2.5 0 0 1 21 9.5v7A2.5 2.5 0 0 1 18.5 19h-13A2.5 2.5 0 0 1 3 16.5Z"/>',
    play: '<polygon points="6.5,4.8 19.2,12 6.5,19.2" fill="currentColor" stroke="none"/>',
    more: '<circle cx="6" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="18" cy="12" r="1.4" fill="currentColor" stroke="none"/>',
    chevron: '<path d="m6 9 6 6 6-6"/>',
    star: '<polygon points="12 3.2 14.75 8.78 20.9 9.67 16.45 14.01 17.5 20.14 12 17.24 6.5 20.14 7.55 14.01 3.1 9.67 9.25 8.78 12 3.2"/>',
    starFill: '<polygon points="12 3.2 14.75 8.78 20.9 9.67 16.45 14.01 17.5 20.14 12 17.24 6.5 20.14 7.55 14.01 3.1 9.67 9.25 8.78 12 3.2" fill="currentColor"/>',
    min: '<path d="M5 12h14"/>',
    max: '<rect x="5" y="5" width="14" height="14" rx="1.6"/>',
    restore: '<rect x="7" y="4.5" width="12.5" height="12.5" rx="1.4"/><path d="M4.5 9.5v8.5a1.5 1.5 0 0 0 1.5 1.5h8.5"/>',
    spark: '<path d="M13 2.5 4.8 13.2h6.1L10.3 21.5l8.9-10.9h-6.1Z" fill="currentColor" stroke="none"/>',
    rotate: '<path d="M3 12a9 9 0 1 0 3.3-7L3 8"/><path d="M3 3v5h5"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v3"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 15-4.5-4.5L7 20"/>',
    check: '<path d="M5 12.5 9.5 17 19 7.5"/>',
    upload: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
    download: '<path d="M12 4v12M7 11l5 5 5-5M4 20h16"/>',
    external: '<path d="M14 4h6v6M10 14 20 4M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/>',
    eye: '<path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12Z"/><circle cx="12" cy="12" r="2.8"/>',
    eyeOff: '<path d="M3 3l18 18M10.6 10.7a2.8 2.8 0 0 0 3.7 3.7M9.9 5.2A10.7 10.7 0 0 1 12 5.5c6.2 0 10 6.5 10 6.5a17 17 0 0 1-4.1 4.6M6.3 6.8A16.8 16.8 0 0 0 2 12s3.8 6.5 10 6.5c1.3 0 2.5-.3 3.6-.7"/>',
    arrowUp: '<path d="m18 15-6-6-6 6"/>',
    arrowDown: '<path d="m6 9 6 6 6-6"/>',
  };

  const FILTERS = [
    { id: "all", label: "Все" },
    { id: "favorites", label: "Избранное" },
    { id: "steam", label: "Steam" },
    { id: "epic", label: "Epic" },
    { id: "other", label: "Другие" },
  ];

  const SORTS = [
    { value: "recent", label: "Недавние" },
    { value: "name", label: "По названию" },
    { value: "plays", label: "По запускам" },
    { value: "time", label: "По времени" },
    { value: "added", label: "Сначала новые" },
  ];

  const TOKEN = (document.querySelector('meta[name="zeto-token"]') || {}).content || "";

  const state = {
    view: "library",
    app: {},
    settings: {},
    restartRequired: false,
    counts: { games: 0, configs: 0, history: 0, telemetry: 0 },
    schema: {},
    displayInfo: {},
    games: [],
    configs: [],
    activeSession: { active: false, log_count: 0 },
    pendingRestore: false,
    monitorState: { enabled: true, game_paused: false, gpu_name: "", latest: null },
    monitorRange: 300,
    monitorPoints: [],
    coverState: { pending: 0, files: 0, bytes: 0, enabled: true, paused: false, rev: 0 },
    previewState: { running: false, crosshair: false, overlay: false },
    scanState: { running: false, found: 0, added: 0, error: "", rev: 0 },
    libSearch: "",
    libFilter: "all",
    libSort: "recent",
    libView: "grid",
    cardWidth: 220,
    cfgSearch: "",
    cfgSelected: "",
    cfgDoc: null,
    cfgDirty: false,
    cfgMode: "visual",
    cfgTab: "display",
    xhZoom: 1,
    xhBackdrop: "dark",
    hudPreviewLive: false,
    historyRows: [],
    historySearch: "",
    modalOnClose: null,
    pollBusy: false,
    zoomSaveTimer: null,
    searchTimer: null,
    libDirty: false,
    gamesReqSeq: 0,
    cfgReqSeq: 0,
    monReqSeq: 0,
    histReqSeq: 0,
    historySig: "",
    mountedViews: {},
  };

  const decodedCovers = new Set();
  const coverPreloads = new Map();
  let coverObserver = null;

  function preloadCover(url) {
    if (!url) return Promise.resolve(false);
    if (decodedCovers.has(url)) return Promise.resolve(true);
    const existing = coverPreloads.get(url);
    if (existing) return existing;
    const p = new Promise((resolve) => {
      const probe = new Image();
      probe.decoding = "async";
      const finish = (ok) => {
        coverPreloads.delete(url);
        if (ok) decodedCovers.add(url);
        resolve(ok);
      };
      probe.onload = () => {
        if (typeof probe.decode === "function") {
          probe.decode().then(() => finish(true)).catch(() => finish(probe.naturalWidth > 0));
        } else {
          finish(probe.naturalWidth > 0);
        }
      };
      probe.onerror = () => finish(false);
      probe.src = url;
      if (probe.complete && probe.naturalWidth > 0) {
        if (typeof probe.decode === "function") {
          probe.decode().then(() => finish(true)).catch(() => finish(true));
        } else {
          finish(true);
        }
      }
    });
    coverPreloads.set(url, p);
    return p;
  }

  function ensureCoverObserver() {
    if (coverObserver || typeof IntersectionObserver === "undefined") return coverObserver;
    coverObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        const box = entry.target;
        coverObserver.unobserve(box);
        const queuedUrl = box.dataset.queuedCover || "";
        const queuedAlt = box.dataset.queuedAlt || "";
        delete box.dataset.queuedCover;
        delete box.dataset.queuedAlt;
        if (queuedUrl) mountCoverDecoded(box, queuedUrl, queuedAlt);
      });
    }, { root: null, rootMargin: "360px 0px" });
    return coverObserver;
  }

  function coverThumbUrl(url, width) {
    const clean = String(url || "");
    if (!clean || !width || !clean.startsWith("/cover?") || clean.includes("&w=")) return clean;
    return `${clean}&w=${width}`;
  }

  function mountCoverDecoded(box, url, alt) {
    if (!url || box.dataset.coverUrl === url || box.dataset.loadingCover === url) return;
    box.dataset.loadingCover = url;
    preloadCover(url).then((ok) => {
      if (box.dataset.loadingCover !== url) return;
      delete box.dataset.loadingCover;
      if (!ok || !box.isConnected) return;
      const oldImgs = Array.from(box.querySelectorAll("img"));
      const img = document.createElement("img");
      img.alt = alt || "";
      img.decoding = "async";
      img.src = url;
      if (oldImgs.length) img.style.zIndex = "1";
      const anchor = box.querySelector(".source-chip, .fav-btn");
      if (anchor) box.insertBefore(img, anchor);
      else box.appendChild(img);
      box.dataset.coverUrl = url;
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          img.classList.add("is-loaded");
        });
      });
      setTimeout(() => {
        if (box.isConnected && box.dataset.coverUrl === url) {
          box.classList.add("has-cover");
        }
        oldImgs.forEach((prev) => { if (prev !== img) prev.remove(); });
      }, 300);
    });
  }

  function syncCoverMedia(box, url, alt, eager) {
    const clean = String(url || "");
    if (!clean) {
      if (coverObserver) coverObserver.unobserve(box);
      delete box.dataset.queuedCover;
      delete box.dataset.queuedAlt;
      delete box.dataset.loadingCover;
      box.classList.remove("has-cover");
      if (box.dataset.coverUrl) {
        delete box.dataset.coverUrl;
        box.querySelectorAll("img").forEach((im) => im.remove());
      }
      return;
    }
    if (box.dataset.coverUrl === clean) return;
    if (decodedCovers.has(clean)) {
      if (coverObserver) coverObserver.unobserve(box);
      delete box.dataset.queuedCover;
      delete box.dataset.queuedAlt;
      delete box.dataset.loadingCover;
      box.querySelectorAll("img").forEach((im) => im.remove());
      const img = document.createElement("img");
      img.alt = alt || "";
      img.decoding = "async";
      img.className = "is-instant";
      img.src = clean;
      const anchor = box.querySelector(".source-chip, .fav-btn");
      if (anchor) box.insertBefore(img, anchor);
      else box.appendChild(img);
      box.dataset.coverUrl = clean;
      box.classList.add("has-cover");
      return;
    }
    if (eager || typeof IntersectionObserver === "undefined") {
      mountCoverDecoded(box, clean, alt);
      return;
    }
    if (box.dataset.queuedCover === clean || box.dataset.loadingCover === clean) return;
    box.dataset.queuedCover = clean;
    box.dataset.queuedAlt = alt || "";
    const obs = ensureCoverObserver();
    if (obs) obs.observe(box);
    else mountCoverDecoded(box, clean, alt);
  }

  function icon(name, size) {
    const s = size || 16;
    const body = ICONS[name] || "";
    return `<svg viewBox="0 0 24 24" width="${s}" height="${s}" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "className") node.className = v;
        else if (k === "text") node.textContent = v;
        else if (k === "html") node.innerHTML = v;
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2).toLowerCase(), v);
        else if (k === "disabled") node.disabled = Boolean(v);
        else node.setAttribute(k, String(v));
      }
    }
    if (children) {
      for (const ch of children) {
        if (ch === null || ch === undefined || ch === false) continue;
        node.appendChild(typeof ch === "string" ? document.createTextNode(ch) : ch);
      }
    }
    return node;
  }

  function toast(message, kind) {
    const layer = document.getElementById("toast-layer");
    const node = el("div", { className: `toast${kind ? " " + kind : ""}` }, [
      el("span", { className: "toast-dot" }),
      el("span", { text: message }),
    ]);
    layer.appendChild(node);
    setTimeout(() => {
      node.classList.add("is-leaving");
      setTimeout(() => node.remove(), 210);
    }, 2800);
  }

  const VIEW_ORDER = { library: 0, configs: 1, monitor: 2, history: 3, settings: 4 };
  let activeViewKey = null;
  let viewAnimSeq = 0;
  const gliderSpecs = new WeakMap();
  const gliderRO = typeof ResizeObserver === "function"
    ? new ResizeObserver((entries) => {
        entries.forEach((en) => {
          const spec = gliderSpecs.get(en.target);
          if (spec) syncGlider(en.target, spec.sel, spec.cls, true);
        });
      })
    : null;

  function syncGlider(container, activeSel, gliderClass, instant) {
    if (!container) return;
    let glider = container.querySelector(`:scope > .${gliderClass}`);
    if (!glider) {
      glider = document.createElement("div");
      glider.className = gliderClass;
      glider.setAttribute("aria-hidden", "true");
      container.prepend(glider);
    }
    if (!gliderSpecs.has(container)) {
      gliderSpecs.set(container, { sel: activeSel, cls: gliderClass });
      if (gliderRO) gliderRO.observe(container);
    }
    const target = container.querySelector(activeSel);
    if (!target || !target.offsetWidth || !target.offsetHeight) {
      glider.style.opacity = "0";
      container.classList.remove("has-glider");
      return;
    }
    container.classList.add("has-glider");
    const useClip = gliderClass !== "nav-glider";
    const snap = Boolean(instant || !glider.dataset.ready || document.body.classList.contains("fx-reduced") || document.body.classList.contains("is-resizing"));
    if (snap) glider.style.transition = "none";
    if (useClip) {
      const cw = Math.max(container.scrollWidth, container.clientWidth);
      const ch = Math.max(container.scrollHeight, container.clientHeight);
      if (glider.dataset.cw !== String(cw)) {
        glider.dataset.cw = String(cw);
        glider.style.width = `${cw}px`;
      }
      if (glider.dataset.ch !== String(ch)) {
        glider.dataset.ch = String(ch);
        glider.style.height = `${ch}px`;
      }
      if (!glider.dataset.rad) {
        glider.dataset.rad = String(parseFloat(getComputedStyle(glider).borderTopLeftRadius) || 7);
      }
      const top = target.offsetTop;
      const left = target.offsetLeft;
      const right = Math.max(0, cw - (left + target.offsetWidth));
      const bottom = Math.max(0, ch - (top + target.offsetHeight));
      glider.style.clipPath = `inset(${top}px ${right}px ${bottom}px ${left}px round ${glider.dataset.rad}px)`;
    } else {
      const tw = `${target.offsetWidth}px`;
      const th = `${target.offsetHeight}px`;
      if (glider.style.width !== tw) glider.style.width = tw;
      if (glider.style.height !== th) glider.style.height = th;
      glider.style.transform = `translate3d(${target.offsetLeft}px, ${target.offsetTop}px, 0)`;
    }
    glider.style.opacity = "1";
    glider.dataset.activeW = String(target.offsetWidth);
    glider.dataset.activeX = String(target.offsetLeft);
    if (snap) {
      glider.dataset.ready = "1";
      requestAnimationFrame(() => {
        if (glider.isConnected) glider.style.transition = "";
      });
    }
  }

  function applyEffectsPref() {
    const enabled = state.settings.ui_effects !== "false";
    document.body.classList.toggle("fx-reduced", !enabled);
    const nav = document.getElementById("sidebar-nav");
    if (nav) syncGlider(nav, ".nav-item.active", "nav-glider", true);
  }

  let fxWired = false;
  function wireInteractiveEffects() {
    if (fxWired) return;
    fxWired = true;
    const shell = document.getElementById("shell");
    if (!shell) return;
    const spotSel = ".game-card, .kpi-card, .live-card, .stats-card, .cfg-item";
    const glow = document.createElement("span");
    glow.className = "spot-glow";
    glow.setAttribute("aria-hidden", "true");
    let spotEl = null;
    let spotRect = null;
    let rafId = 0;
    let resizeTimer = 0;
    let lastX = 0;
    let lastY = 0;
    let nextTarget = null;

    const clearSpot = () => {
      glow.classList.remove("is-visible");
      if (spotEl) {
        delete spotEl.dataset.spot;
        spotEl = null;
        spotRect = null;
      }
      if (glow.parentNode) glow.remove();
    };

    const flushSpot = () => {
      rafId = 0;
      if (document.body.classList.contains("fx-reduced") || document.body.classList.contains("is-resizing")) {
        clearSpot();
        return;
      }
      const hit = nextTarget && nextTarget.closest ? nextTarget.closest(spotSel) : null;
      if (spotEl !== hit) {
        if (spotEl) delete spotEl.dataset.spot;
        spotEl = hit;
        spotRect = spotEl ? spotEl.getBoundingClientRect() : null;
        if (spotEl) {
          spotEl.dataset.spot = "1";
          spotEl.appendChild(glow);
          glow.classList.add("is-visible");
        } else {
          glow.classList.remove("is-visible");
          if (glow.parentNode) glow.remove();
        }
      }
      if (!spotEl) return;
      if (!spotRect) spotRect = spotEl.getBoundingClientRect();
      const gx = Math.round(lastX - spotRect.left);
      const gy = Math.round(lastY - spotRect.top);
      glow.style.transform = `translate3d(${gx}px, ${gy}px, 0)`;
    };

    shell.addEventListener("pointermove", (e) => {
      if (document.body.classList.contains("fx-reduced") || document.body.classList.contains("is-resizing")) return;
      lastX = e.clientX;
      lastY = e.clientY;
      nextTarget = e.target;
      if (!rafId) rafId = requestAnimationFrame(flushSpot);
    }, { passive: true });

    shell.addEventListener("scroll", () => {
      spotRect = null;
    }, { passive: true, capture: true });

    shell.addEventListener("pointerleave", () => {
      nextTarget = null;
      clearSpot();
    }, { passive: true });

    window.addEventListener("resize", () => {
      spotRect = null;
      document.body.classList.add("is-resizing");
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        document.body.classList.remove("is-resizing");
      }, 120);
    }, { passive: true });

    document.addEventListener("pointerdown", (e) => {
      if (document.body.classList.contains("fx-reduced") || e.button !== 0) return;
      const btn = e.target && e.target.closest ? e.target.closest(".btn-accent") : null;
      if (!btn || btn.disabled) return;
      const r = btn.getBoundingClientRect();
      const rip = document.createElement("span");
      rip.className = "btn-ripple";
      rip.style.left = `${Math.round(e.clientX - r.left)}px`;
      rip.style.top = `${Math.round(e.clientY - r.top)}px`;
      btn.appendChild(rip);
      setTimeout(() => rip.remove(), 480);
    }, { passive: true });
  }

  function pulseFavNode(gameId) {
    if (document.body.classList.contains("fx-reduced")) return;
    const key = String(gameId);
    const gEntry = libGridCache.get(key);
    const lEntry = libListCache.get(key);
    [gEntry && gEntry.favBtn, lEntry && lEntry.favBtn].forEach((btn) => {
      if (!btn || !btn.isConnected) return;
      btn.classList.remove("is-fav-pop");
      void btn.offsetWidth;
      btn.classList.add("is-fav-pop");
      setTimeout(() => btn.classList.remove("is-fav-pop"), 380);
    });
  }

  async function api(method, payload, silent) {
    try {
      const resp = await fetch(`/api/${method}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Zeto-Token": TOKEN,
        },
        body: JSON.stringify(payload || {}),
      });
      const json = await resp.json();
      if (!json.ok) {
        if (!silent) toast(json.error || "Ошибка запроса", "err");
        return null;
      }
      return json.data;
    } catch (err) {
      if (!silent) toast("Нет связи с процессом ZETO", "err");
      return null;
    }
  }

  function initialsOf(name) {
    const parts = String(name || "?").replace(/[^0-9A-Za-zА-Яа-яЁё]+/g, " ").trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return "?";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }

  function formatDuration(sec) {
    const s = Math.max(0, Math.round(Number(sec) || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h > 0) return `${h} ч ${m} мин`;
    if (m > 0) return `${m} мин`;
    return `${r} сек`;
  }

  function formatClock(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    const p = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${p(h)}:${p(m)}:${p(r)}` : `${p(m)}:${p(r)}`;
  }

  function formatBytes(bytes) {
    const b = Math.max(0, Number(bytes) || 0);
    if (b < 1024) return `${b} Б`;
    if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} КБ`;
    return `${(b / (1024 * 1024)).toFixed(1)} МБ`;
  }

  function formatLastPlayed(game) {
    const raw = String(game.last_played || "").trim();
    const count = Number(game.play_count || 0);
    const secs = Number(game.play_seconds || 0);
    if (!raw && count === 0) return "Ещё не запускалась";
    const datePart = raw.slice(0, 10).split("-").reverse().join(".");
    const extra = secs >= 60 ? ` · ${formatDuration(secs)}` : count > 0 ? ` · запусков: ${count}` : "";
    return datePart ? `${datePart}${extra}` : `Запусков: ${count}`;
  }

  function fmtMetric(val, suffix, digits) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    return `${Number(val).toFixed(digits || 0)}${suffix}`;
  }

  function closePopover() {
    document.getElementById("popover-layer").innerHTML = "";
  }

  function positionPopup(pop, x, y) {
    const layer = document.getElementById("popover-layer");
    layer.innerHTML = "";
    layer.appendChild(pop);
    const r = pop.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const left = Math.max(8, Math.min(x, vw - r.width - 8));
    const top = Math.max(8, Math.min(y, vh - r.height - 8));
    pop.style.left = `${left}px`;
    pop.style.top = `${top}px`;
  }

  function openContextMenu(x, y, items) {
    const pop = el("div", { className: "menu-pop", role: "menu" });
    items.forEach((it) => {
      if (it.sep) {
        pop.appendChild(el("div", { className: "menu-sep" }));
        return;
      }
      const btn = el("button", {
        type: "button",
        role: "menuitem",
        className: `menu-item${it.danger ? " danger" : ""}${it.selected ? " selected" : ""}`,
        onClick: (e) => {
          e.stopPropagation();
          closePopover();
          if (it.action) it.action();
        },
      }, [
        it.ico ? el("span", { className: "nav-icon", html: icon(it.ico, 14) }) : null,
        el("span", { text: it.label }),
      ]);
      pop.appendChild(btn);
    });
    positionPopup(pop, x, y);
  }

  function openDropdown(anchor, items, currentValue, onPick) {
    const rect = anchor.getBoundingClientRect();
    const pop = el("div", { className: "menu-pop", style: `min-width:${Math.max(150, Math.round(rect.width))}px;` });
    items.forEach((it) => {
      const sel = String(it.value) === String(currentValue);
      pop.appendChild(
        el("button", {
          type: "button",
          className: `menu-item${sel ? " selected" : ""}`,
          onClick: (e) => {
            e.stopPropagation();
            closePopover();
            onPick(it.value);
          },
        }, [
          el("span", { className: "nav-icon", html: sel ? icon("check", 13) : "" }),
          el("span", { text: it.label }),
        ])
      );
    });
    positionPopup(pop, rect.left, rect.bottom + 5);
  }

  let modalSeq = 0;

  function closeModal(immediate) {
    const layer = document.getElementById("modal-layer");
    const seq = ++modalSeq;
    if (state.modalOnClose) {
      const cb = state.modalOnClose;
      state.modalOnClose = null;
      cb();
    }
    const reduced = immediate || document.body.classList.contains("fx-reduced") || !layer.classList.contains("open");
    if (reduced) {
      layer.classList.remove("open", "is-closing");
      layer.innerHTML = "";
      return;
    }
    layer.classList.add("is-closing");
    setTimeout(() => {
      if (seq !== modalSeq) return;
      layer.classList.remove("open", "is-closing");
      layer.innerHTML = "";
    }, 155);
  }

  function openModal(title, bodyNodes, footNodes, opts) {
    closePopover();
    closeModal(true);
    modalSeq += 1;
    const o = opts || {};
    state.modalOnClose = o.onClose || null;
    const layer = document.getElementById("modal-layer");
    const box = el("div", { className: `modal-box${o.wide ? " modal-lg" : ""}`, role: "dialog", "aria-modal": "true" }, [
      el("div", { className: "modal-head" }, [
        el("h3", { text: title }),
        el("button", { type: "button", className: "btn btn-ghost btn-icon-sm", html: icon("x", 15), "aria-label": "Закрыть", onClick: () => closeModal(false) }),
      ]),
      el("div", { className: "modal-body" }, bodyNodes),
      footNodes && footNodes.length ? el("div", { className: "modal-foot" }, footNodes) : null,
    ]);
    layer.appendChild(box);
    layer.classList.remove("is-closing");
    requestAnimationFrame(() => layer.classList.add("open"));
  }

  function confirmModal(title, message, confirmLabel, onConfirm) {
    openModal(title, [el("p", { style: "margin:0;color:var(--text-2);font-size:13px;", text: message })], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Отмена", onClick: closeModal }),
      el("button", { type: "button", className: "btn btn-accent", text: confirmLabel, onClick: async () => { closeModal(); await onConfirm(); } }),
    ]);
  }

  function syncMaxIcon() {
    const btn = document.getElementById("tb-max");
    const isMax = Boolean(state.app.maximized);
    document.body.classList.toggle("is-maximized", isMax);
    btn.innerHTML = icon(isMax ? "restore" : "max", 12);
    btn.setAttribute("aria-label", isMax ? "Восстановить" : "Развернуть");
  }

  function syncSidebarCounts() {
    document.getElementById("st-games").textContent = String(state.counts.games || 0);
    document.getElementById("st-configs").textContent = String(state.counts.configs || 0);
    const libBadge = document.getElementById("lib-count-pill");
    if (libBadge) libBadge.textContent = String(state.games.length);
  }

  function syncLiveCard() {
    const card = document.getElementById("live-card");
    const show = state.settings.monitor_sidebar_widget !== "false";
    card.classList.toggle("hidden", !show);
    const ms = state.monitorState || {};
    const dot = document.getElementById("live-dot");
    const st = document.getElementById("live-state");
    dot.classList.remove("paused", "off");
    if (!ms.enabled) {
      dot.classList.add("off");
      st.textContent = "выкл";
    } else if (ms.game_paused) {
      dot.classList.add("paused");
      st.textContent = "пауза";
    } else {
      st.textContent = "";
    }
    const s = ms.enabled ? ms.latest : null;
    document.getElementById("lv-cpu").textContent = s ? fmtMetric(s.cpu_pct, "%") : "—";
    document.getElementById("lv-ram").textContent = s ? fmtMetric(s.ram_pct, "%") : "—";
    document.getElementById("lv-gput").textContent = s ? fmtMetric(s.gpu_temp, "°C") : "—";
    document.getElementById("lv-cput").textContent = s ? fmtMetric(s.cpu_temp, "°C") : "—";
    document.getElementById("lv-vram").textContent = s ? fmtMetric(s.vram_pct, "%") : "—";
    document.getElementById("lv-disk").textContent = s ? fmtMetric(s.disk_pct, "%") : "—";
  }

  function syncSessionCard() {
    const card = document.getElementById("session-card");
    const ses = state.activeSession || {};
    card.classList.toggle("hidden", !ses.active);
    if (ses.active) {
      document.getElementById("session-title").textContent = ses.title || "Сессия";
      document.getElementById("session-clock").textContent = formatClock(ses.elapsed_sec || 0);
      document.getElementById("session-cfg").textContent = ses.config_name ? `${ses.config_name}.Vconf` : "Без конфига";
    }
    document.getElementById("restore-banner").classList.toggle("hidden", !state.pendingRestore);
  }

  async function openLogsModal() {
    const res = await api("session_logs", {});
    if (!res) return;
    const text = (res.lines || []).length ? res.lines.join("\n") : "Журнал пока пуст.";
    const pre = el("pre", { className: "log-pre selectable", text });
    openModal(res.title ? `Журнал — ${res.title}` : "Журнал сессии", [pre], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Закрыть", onClick: closeModal }),
    ], { wide: true });
    pre.scrollTop = pre.scrollHeight;
  }

  async function refreshGames() {
    const seq = ++state.gamesReqSeq;
    const res = await api("games_list", {
      search: state.libSearch,
      source_filter: state.libFilter,
      sort_by: state.libSort,
    }, true);
    if (!res || seq !== state.gamesReqSeq) return;
    state.games = res.games || [];
    state.counts = res.counts || state.counts;
    syncSidebarCounts();
    if (state.view === "library" && state.mountedViews.library) {
      state.libDirty = false;
      renderLibraryItems();
    } else {
      state.libDirty = true;
    }
  }

  function shouldAskConfig(game) {
    const mode = String(game.ask_on_launch || "inherit");
    if (mode === "always") return true;
    if (mode === "never") return false;
    return state.settings.ask_config_on_launch !== "false";
  }

  async function triggerLaunch(game, forcePicker) {
    const chosenCfg = game.default_config || state.settings.default_global_config || "";
    if (forcePicker || shouldAskConfig(game)) {
      openLaunchPickerModal(game, true);
      return;
    }
    await executeLaunch(game, chosenCfg);
  }

  async function executeLaunch(game, configName) {
    if (state.cfgDirty && configName && state.cfgSelected === configName) {
      const ok = await saveCurrentConfig(true);
      if (!ok) return;
    }
    const res = await api("game_launch", { game_id: game.id, config_name: configName });
    if (!res) return;
    state.activeSession = res.active_session;
    syncSessionCard();
    toast(configName ? `Запуск ${game.name} (${configName})` : `Запуск ${game.name}`, "ok");
  }

  function openLaunchPickerModal(game, launchMode) {
    let selected = game.default_config || "";
    const cbRemember = el("input", { type: "checkbox" });
    cbRemember.checked = !launchMode;
    const list = el("div", { className: "pick-list" });
    const draw = () => {
      list.innerHTML = "";
      const options = [{ name: "", description: "Запустить без изменения параметров дисплея и системы" }, ...state.configs];
      options.forEach((c) => {
        const label = c.name ? c.name : "Без конфига";
        list.appendChild(
          el("button", {
            type: "button",
            className: `pick-item${selected === c.name ? " selected" : ""}`,
            onClick: () => { selected = c.name; draw(); },
            onDblclick: async () => {
              selected = c.name;
              await submit();
            },
          }, [
            el("div", { className: "setting-copy" }, [
              el("strong", { text: label }),
              el("span", { text: c.description || c.summary || "" }),
            ]),
            c.name ? el("span", { className: "cfg-tag mono", text: `${c.override_count || 0} пар.` }) : null,
          ])
        );
      });
    };
    const submit = async () => {
      closeModal();
      if (!launchMode || cbRemember.checked) {
        const updated = await api("game_set_config", { game_id: game.id, config_name: selected });
        if (updated && updated.game) {
          const idx = state.games.findIndex((g) => g.id === game.id);
          if (idx >= 0) state.games[idx] = updated.game;
          if (state.view === "library") renderLibraryItems();
        }
        if (!launchMode) {
          toast(selected ? `Назначен конфиг «${selected}»` : "Конфиг по умолчанию снят", "ok");
          return;
        }
      }
      await executeLaunch(game, selected);
    };
    draw();
    const nodes = [list];
    if (launchMode) {
      nodes.push(el("label", { className: "check-row" }, [cbRemember, el("span", { text: "Запомнить как конфиг по умолчанию для этой игры" })]));
    }
    openModal(launchMode ? `Запуск — ${game.name}` : `Конфиг для ${game.name}`, nodes, [
      el("button", { type: "button", className: "btn btn-subtle", text: "Отмена", onClick: closeModal }),
      el("button", { type: "button", className: "btn btn-accent", text: launchMode ? "Запустить" : "Назначить", onClick: submit }),
    ]);
  }

  function openGameEditorModal(existing) {
    const isEdit = Boolean(existing);
    const data = existing ? Object.assign({}, existing) : {
      name: "", exe_path: "", working_dir: "", launch_args: "",
      default_config: "", ask_on_launch: "inherit", monitor_process: "", notes: "", source: "manual",
    };
    const inName = el("input", { type: "text", className: "z-input", value: data.name, placeholder: "Counter-Strike 2" });
    const inExe = el("input", { type: "text", className: "z-input mono", value: data.exe_path, placeholder: "C:\\Games\\game.exe" });
    const inDir = el("input", { type: "text", className: "z-input mono", value: data.working_dir });
    const inArgs = el("input", { type: "text", className: "z-input mono", value: data.launch_args, placeholder: "-novid -high" });
    const inProc = el("input", { type: "text", className: "z-input mono", value: data.monitor_process, placeholder: "Если отличается от .exe" });
    const inNotes = el("textarea", { className: "z-textarea", placeholder: "Короткая заметка..." });
    inNotes.value = data.notes || "";

    const cfgSpan = el("span", { text: data.default_config || "Без конфига" });
    const cfgTrig = el("button", { type: "button", className: "dd-trigger dd-trigger-full" }, [
      cfgSpan,
      el("span", { className: "dd-caret", html: icon("chevron", 13) }),
    ]);
    cfgTrig.addEventListener("click", () => {
      const items = [{ value: "", label: "Без конфига" }, ...state.configs.map((c) => ({ value: c.name, label: c.name }))];
      openDropdown(cfgTrig, items, data.default_config, (v) => { data.default_config = v; cfgSpan.textContent = v || "Без конфига"; });
    });

    const askMap = { inherit: "Как в настройках", always: "Всегда спрашивать", never: "Сразу запускать" };
    const askSpan = el("span", { text: askMap[data.ask_on_launch] || askMap.inherit });
    const askTrig = el("button", { type: "button", className: "dd-trigger dd-trigger-full" }, [
      askSpan,
      el("span", { className: "dd-caret", html: icon("chevron", 13) }),
    ]);
    askTrig.addEventListener("click", () => {
      const items = Object.entries(askMap).map(([value, label]) => ({ value, label }));
      openDropdown(askTrig, items, data.ask_on_launch, (v) => { data.ask_on_launch = v; askSpan.textContent = askMap[v]; });
    });

    const btnPickExe = el("button", {
      type: "button",
      className: "btn btn-subtle btn-sm",
      text: "Обзор...",
      onClick: async () => {
        const res = await api("pick_game_exe", {});
        if (!res || res.cancelled) return;
        inExe.value = res.exe_path;
        if (!inDir.value.trim()) inDir.value = res.working_dir;
        if (!inName.value.trim()) inName.value = res.suggested_name;
      },
    });
    const btnPickDir = el("button", {
      type: "button",
      className: "btn btn-subtle btn-sm",
      text: "Обзор...",
      onClick: async () => {
        const res = await api("pick_folder", { directory: inDir.value });
        if (!res || res.cancelled) return;
        inDir.value = res.folder;
      },
    });

    const submit = async () => {
      const payload = {
        name: inName.value.trim(),
        exe_path: inExe.value.trim(),
        working_dir: inDir.value.trim(),
        launch_args: inArgs.value.trim(),
        monitor_process: inProc.value.trim(),
        default_config: data.default_config,
        ask_on_launch: data.ask_on_launch,
        notes: inNotes.value.trim(),
        source: data.source || "manual",
      };
      if (!payload.name || !payload.exe_path) {
        toast("Укажите название и путь к файлу игры", "err");
        return;
      }
      const res = isEdit
        ? await api("game_update", { game_id: existing.id, patch: payload })
        : await api("game_add", { game: payload });
      if (!res) return;
      closeModal();
      await refreshGames();
      toast(isEdit ? "Карточка обновлена" : `Игра «${payload.name}» добавлена`, "ok");
    };

    openModal(isEdit ? `Редактировать — ${existing.name}` : "Добавить игру", [
      el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Название игры" }), inName]),
      el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: "Исполняемый файл" }),
        el("div", { className: "input-row" }, [inExe, btnPickExe]),
      ]),
      el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: "Рабочая папка" }),
        el("div", { className: "input-row" }, [inDir, btnPickDir]),
      ]),
      el("div", { className: "field-grid" }, [
        el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Конфиг по умолчанию" }), cfgTrig]),
        el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "При запуске" }), askTrig]),
      ]),
      el("div", { className: "field-grid" }, [
        el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Аргументы запуска" }), inArgs]),
        el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Отслеживаемый процесс" }), inProc]),
      ]),
      el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Заметки" }), inNotes]),
    ], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Отмена", onClick: closeModal }),
      el("button", { type: "button", className: "btn btn-accent", text: isEdit ? "Сохранить" : "Добавить", onClick: submit }),
    ], { wide: true });
    setTimeout(() => inName.focus(), 20);
  }

  function openCoverPickerModal(game) {
    let source = "all";
    const qInp = el("input", { type: "text", className: "z-input", value: game.name, placeholder: "Название игры для поиска..." });
    const srcChoices = [
      { value: "all", label: "Все источники" },
      { value: "steam", label: "Steam" },
      { value: "steamgriddb", label: "SteamGridDB" },
      { value: "cheapshark", label: "CheapShark" },
      { value: "wikipedia", label: "Wikipedia" },
    ];
    const srcSpan = el("span", { text: "Все источники" });
    const srcTrig = el("button", { type: "button", className: "dd-trigger dd-trigger-sm" }, [
      srcSpan,
      el("span", { className: "dd-caret", html: icon("chevron", 13) }),
    ]);
    srcTrig.addEventListener("click", () => {
      openDropdown(srcTrig, srcChoices, source, (v) => {
        source = v;
        const found = srcChoices.find((x) => x.value === v);
        srcSpan.textContent = found ? found.label : v;
      });
    });

    const resultsHost = el("div", { className: "field-hint", style: "padding:18px;text-align:center;", text: "Нажмите «Найти» или выберите локальный файл." });

    const runSearch = async () => {
      const q = qInp.value.trim();
      if (!q) return;
      resultsHost.className = "field-hint";
      resultsHost.textContent = "Поиск обложек...";
      const res = await api("covers_search", { query: q, source });
      if (!res) return;
      const items = res.candidates || [];
      if (!items.length) {
        resultsHost.className = "field-hint";
        resultsHost.textContent = "Подходящие обложки не найдены. Попробуйте упростить запрос или выбрать файл с диска.";
        return;
      }
      resultsHost.className = "cover-results";
      resultsHost.innerHTML = "";
      items.forEach((c) => {
        const img = el("img", { className: "cand-img", alt: c.title, decoding: "async", referrerpolicy: "no-referrer" });
        img.addEventListener("load", () => img.classList.add("is-loaded"));
        img.src = c.thumb_url || (c.urls && c.urls[0]) || "";
        if (img.complete && img.naturalWidth > 0) img.classList.add("is-loaded");
        img.addEventListener("error", async () => {
          if (img.dataset.proxied) return;
          img.dataset.proxied = "1";
          const pv = await api("cover_preview_proxy", { urls: c.urls || [] }, true);
          if (pv && pv.url) img.src = pv.url;
        });
        resultsHost.appendChild(
          el("button", {
            type: "button",
            className: "cand-card",
            onClick: async () => {
              toast("Сохранение обложки...");
              const saved = await api("cover_apply_urls", { game_id: game.id, urls: c.urls || [], app_id: c.app_id || "" });
              if (!saved) return;
              if (saved.game) {
                const idx = state.games.findIndex((g) => g.id === game.id);
                if (idx >= 0) state.games[idx] = saved.game;
              }
              state.coverState = saved.cover_state || state.coverState;
              closeModal();
              renderLibraryItems();
              toast("Обложка обновлена", "ok");
            },
          }, [
            img,
            el("div", { className: "cand-info" }, [
              el("span", { className: "cand-title", text: c.title }),
              el("span", { className: "cand-sub mono", text: `${c.source}${c.subtitle ? " · " + c.subtitle : ""}` }),
            ]),
          ])
        );
      });
    };

    qInp.addEventListener("keydown", (e) => { if (e.key === "Enter") runSearch(); });
    openModal(`Обложка — ${game.name}`, [
      el("div", { className: "input-row" }, [
        qInp,
        srcTrig,
        el("button", { type: "button", className: "btn btn-accent btn-sm", text: "Найти", onClick: runSearch }),
      ]),
      el("div", { className: "head-actions" }, [
        el("button", {
          type: "button",
          className: "btn btn-subtle btn-sm",
          text: "Выбрать файл с диска...",
          onClick: async () => {
            const res = await api("cover_import_local", { game_id: game.id });
            if (!res || res.cancelled) return;
            if (res.game) {
              const idx = state.games.findIndex((g) => g.id === game.id);
              if (idx >= 0) state.games[idx] = res.game;
            }
            closeModal();
            renderLibraryItems();
            toast("Обложка импортирована", "ok");
          },
        }),
        game.cover_url ? el("button", {
          type: "button",
          className: "btn btn-danger-ghost btn-sm",
          text: "Убрать обложку",
          onClick: async () => {
            const res = await api("cover_clear_game", { game_id: game.id });
            if (res && res.game) {
              const idx = state.games.findIndex((g) => g.id === game.id);
              if (idx >= 0) state.games[idx] = res.game;
            }
            closeModal();
            renderLibraryItems();
            toast("Обложка убрана", "ok");
          },
        }) : null,
      ]),
      resultsHost,
    ], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Закрыть", onClick: closeModal }),
    ], { wide: true });
    if (state.coverState.enabled) runSearch();
  }

  function showGameMenu(game, x, y) {
    openContextMenu(x, y, [
      { label: "Запустить", ico: "play", action: () => executeLaunch(game, game.default_config || state.settings.default_global_config || "") },
      { label: "Выбрать конфиг и запустить...", ico: "sliders", action: () => openLaunchPickerModal(game, true) },
      { label: "Конфиг по умолчанию...", ico: "check", action: () => openLaunchPickerModal(game, false) },
      { sep: true },
      { label: "Сменить обложку...", ico: "image", action: () => openCoverPickerModal(game) },
      { label: "Редактировать...", ico: "edit", action: () => openGameEditorModal(game) },
      { label: game.favorite ? "Убрать из избранного" : "В избранное", ico: game.favorite ? "starFill" : "star", action: () => toggleFavorite(game) },
      { label: "Открыть папку игры", ico: "folder", action: () => api("open_target", { kind: "game_dir", game_id: game.id }) },
      { sep: true },
      { label: "Удалить из библиотеки", ico: "trash", danger: true, action: () => confirmModal(
        "Удалить игру",
        `Убрать «${game.name}» из библиотеки ZETO? Файлы самой игры на диске останутся нетронутыми.`,
        "Удалить",
        async () => {
          const res = await api("game_delete", { game_id: game.id });
          if (!res) return;
          await refreshGames();
          toast("Игра удалена из библиотеки", "ok");
        }
      ) },
    ]);
  }

  async function toggleFavorite(game) {
    const nextFav = !game.favorite;
    const hit = state.games.find((g) => g.id === game.id);
    if (hit) hit.favorite = nextFav;
    if (state.view === "library" && state.mountedViews.library) {
      renderLibraryItems();
      pulseFavNode(game.id);
    }
    const res = await api("game_toggle_favorite", { game_id: game.id });
    if (!res) {
      if (hit) hit.favorite = !nextFav;
      if (state.view === "library" && state.mountedViews.library) renderLibraryItems();
      return;
    }
    await refreshGames();
  }

  function makeStatusPill(game) {
    const has = Boolean(game.default_config);
    return el("button", {
      type: "button",
      className: `status-pill${has ? " ok" : ""}`,
      title: has ? `Конфиг: ${game.default_config}.Vconf (нажмите, чтобы сменить)` : "Назначить конфиг",
      onClick: (e) => { e.stopPropagation(); openLaunchPickerModal(game, false); },
    }, [
      el("span", { className: "sp-dot" }),
      el("span", { className: "sp-text", text: has ? game.default_config : "Без конфига" }),
    ]);
  }

  function makeCoverFallback(game) {
    return el("div", { className: "cover-placeholder" }, [
      el("span", { className: "cover-initials", text: initialsOf(game.name) }),
      el("span", { className: "cover-subtag mono", text: game.source_label || "GAME" }),
    ]);
  }

  const libGridCache = new Map();
  const libListCache = new Map();

  function updateStatusPillNode(pill, game) {
    const has = Boolean(game.default_config);
    const label = has ? game.default_config : "Без конфига";
    pill.classList.toggle("ok", has);
    const nextTitle = has ? `Конфиг: ${game.default_config}.Vconf (нажмите, чтобы сменить)` : "Назначить конфиг";
    if (pill.title !== nextTitle) pill.title = nextTitle;
    const spText = pill.querySelector(".sp-text");
    if (spText && spText.textContent !== label) spText.textContent = label;
  }

  function createGridCardEntry(game) {
    const entry = { game };
    const fallbackInit = el("span", { className: "cover-initials", text: initialsOf(game.name) });
    const fallbackSub = el("span", { className: "cover-subtag mono", text: game.source_label || "GAME" });
    const fallback = el("div", { className: "cover-placeholder" }, [fallbackInit, fallbackSub]);
    const srcChip = el("span", { className: "source-chip", text: game.source_label || "GAME" });
    const favBtn = el("button", {
      type: "button",
      className: `fav-btn${game.favorite ? " is-fav" : ""}`,
      html: icon(game.favorite ? "starFill" : "star", 13),
      "aria-label": game.favorite ? "Убрать из избранного" : "В избранное",
      onClick: (e) => { e.stopPropagation(); toggleFavorite(entry.game); },
    });
    const cover = el("div", { className: "game-cover", onDblclick: () => triggerLaunch(entry.game, false) }, [
      fallback,
      srcChip,
      favBtn,
    ]);
    const titleEl = el("h3", { className: "game-title", text: game.name, title: game.name });
    const pill = el("button", {
      type: "button",
      className: "status-pill",
      onClick: (e) => { e.stopPropagation(); openLaunchPickerModal(entry.game, false); },
    }, [
      el("span", { className: "sp-dot" }),
      el("span", { className: "sp-text" }),
    ]);
    updateStatusPillNode(pill, game);
    const metaEl = el("div", { className: "game-meta", text: formatLastPlayed(game) });
    const moreBtn = el("button", {
      type: "button",
      className: "btn btn-subtle btn-icon",
      html: icon("more", 15),
      "aria-label": "Действия",
      onClick: (e) => {
        e.stopPropagation();
        const r = moreBtn.getBoundingClientRect();
        showGameMenu(entry.game, r.right - 210, r.bottom + 5);
      },
    });
    const card = el("article", { className: "game-card" }, [
      cover,
      el("div", { className: "game-body" }, [
        titleEl,
        pill,
        metaEl,
        el("div", { className: "game-actions" }, [
          el("button", {
            type: "button",
            className: "btn btn-accent",
            onClick: () => triggerLaunch(entry.game, false),
          }, [
            el("span", { className: "nav-icon", html: icon("play", 11) }),
            el("span", { text: "Запустить" }),
          ]),
          moreBtn,
        ]),
      ]),
    ]);
    card.dataset.gid = String(game.id);
    card.addEventListener("contextmenu", (e) => { e.preventDefault(); showGameMenu(entry.game, e.clientX, e.clientY); });
    Object.assign(entry, { node: card, cover, fallbackInit, fallbackSub, srcChip, favBtn, titleEl, pill, metaEl, favState: Boolean(game.favorite) });
    return entry;
  }

  function patchGridCardEntry(entry, game, eager) {
    entry.game = game;
    const srcLbl = game.source_label || "GAME";
    const initLbl = initialsOf(game.name);
    if (entry.titleEl.textContent !== game.name) {
      entry.titleEl.textContent = game.name;
      entry.titleEl.title = game.name;
    }
    if (entry.fallbackInit.textContent !== initLbl) entry.fallbackInit.textContent = initLbl;
    if (entry.fallbackSub.textContent !== srcLbl) entry.fallbackSub.textContent = srcLbl;
    if (entry.srcChip.textContent !== srcLbl) entry.srcChip.textContent = srcLbl;
    updateStatusPillNode(entry.pill, game);
    const metaTxt = formatLastPlayed(game);
    if (entry.metaEl.textContent !== metaTxt) entry.metaEl.textContent = metaTxt;
    const fav = Boolean(game.favorite);
    if (entry.favState !== fav) {
      entry.favState = fav;
      entry.favBtn.classList.toggle("is-fav", fav);
      entry.favBtn.innerHTML = icon(fav ? "starFill" : "star", 13);
      entry.favBtn.setAttribute("aria-label", fav ? "Убрать из избранного" : "В избранное");
    }
    syncCoverMedia(entry.cover, coverThumbUrl(game.cover_url, 520), game.name, eager);
  }

  function createListRowEntry(game) {
    const entry = { game };
    const thumbTxt = el("span", { text: initialsOf(game.name) });
    const thumb = el("div", { className: "row-thumb", onDblclick: () => triggerLaunch(entry.game, false) }, [thumbTxt]);
    const srcEl = el("span", { className: "row-src mono", text: game.source_label || "GAME" });
    const nameEl = el("span", { className: "row-name", text: game.name, title: game.name });
    const pill = el("button", {
      type: "button",
      className: "status-pill",
      onClick: (e) => { e.stopPropagation(); openLaunchPickerModal(entry.game, false); },
    }, [
      el("span", { className: "sp-dot" }),
      el("span", { className: "sp-text" }),
    ]);
    updateStatusPillNode(pill, game);
    const metaEl = el("span", { className: "row-meta", text: formatLastPlayed(game) });
    const favBtn = el("button", {
      type: "button",
      className: "btn btn-ghost btn-icon-sm",
      style: game.favorite ? "color:#ffffff;" : "",
      html: icon(game.favorite ? "starFill" : "star", 14),
      "aria-label": "Избранное",
      onClick: () => toggleFavorite(entry.game),
    });
    const row = el("div", { className: "game-row" }, [
      thumb,
      el("div", { className: "row-title-col" }, [srcEl, nameEl]),
      pill,
      metaEl,
      favBtn,
      el("button", {
        type: "button",
        className: "btn btn-accent btn-sm",
        onClick: () => triggerLaunch(entry.game, false),
      }, [
        el("span", { className: "nav-icon", html: icon("play", 11) }),
        el("span", { text: "Запустить" }),
      ]),
      el("button", {
        type: "button",
        className: "btn btn-subtle btn-icon-sm",
        html: icon("more", 14),
        "aria-label": "Меню игры",
        onClick: (e) => {
          e.stopPropagation();
          const r = e.currentTarget.getBoundingClientRect();
          showGameMenu(entry.game, r.right - 210, r.bottom + 5);
        },
      }),
    ]);
    row.dataset.gid = String(game.id);
    row.addEventListener("contextmenu", (e) => { e.preventDefault(); showGameMenu(entry.game, e.clientX, e.clientY); });
    Object.assign(entry, { node: row, thumb, thumbTxt, srcEl, nameEl, pill, metaEl, favBtn, favState: Boolean(game.favorite) });
    return entry;
  }

  function patchListRowEntry(entry, game, eager) {
    entry.game = game;
    const srcLbl = game.source_label || "GAME";
    const initLbl = initialsOf(game.name);
    if (entry.thumbTxt.textContent !== initLbl) entry.thumbTxt.textContent = initLbl;
    if (entry.srcEl.textContent !== srcLbl) entry.srcEl.textContent = srcLbl;
    if (entry.nameEl.textContent !== game.name) {
      entry.nameEl.textContent = game.name;
      entry.nameEl.title = game.name;
    }
    updateStatusPillNode(entry.pill, game);
    const metaTxt = formatLastPlayed(game);
    if (entry.metaEl.textContent !== metaTxt) entry.metaEl.textContent = metaTxt;
    const fav = Boolean(game.favorite);
    if (entry.favState !== fav) {
      entry.favState = fav;
      entry.favBtn.style.color = fav ? "#ffffff" : "";
      entry.favBtn.innerHTML = icon(fav ? "starFill" : "star", 14);
    }
    syncCoverMedia(entry.thumb, coverThumbUrl(game.cover_url, 160), game.name, eager);
  }

  function reconcileContainer(container, orderedNodes) {
    const wanted = new Set(orderedNodes);
    Array.from(container.children).forEach((child) => {
      if (!wanted.has(child)) child.remove();
    });
    orderedNodes.forEach((node, idx) => {
      const current = container.children[idx];
      if (current !== node) container.insertBefore(node, current || null);
    });
  }

  function renderLibraryItems() {
    const host = document.getElementById("lib-body");
    if (!host) return;
    const games = state.games || [];

    if (!games.length) {
      const hasFilter = Boolean(state.libSearch.trim() || state.libFilter !== "all");
      const modeKey = hasFilter ? "empty-filter" : "empty-all";
      if (host.dataset.renderMode === modeKey) return;
      host.dataset.renderMode = modeKey;
      host.replaceChildren(
        el("div", { className: "empty-card" }, [
          el("div", { className: "empty-ico", html: icon(hasFilter ? "search" : "grid", 20) }),
          el("h3", { className: "empty-title", text: hasFilter ? "Игры по фильтру не найдены" : "Библиотека пока пуста" }),
          el("p", {
            className: "empty-desc",
            text: hasFilter
              ? "Попробуйте изменить поисковый запрос или сбросить активный фильтр."
              : "Запустите автопоиск по Steam, Epic, GOG и другим лаунчерам или добавьте игру вручную.",
          }),
          el("div", { className: "empty-actions" }, hasFilter ? [
            el("button", {
              type: "button",
              className: "btn btn-light",
              text: "Сбросить фильтры",
              onClick: async () => {
                state.libSearch = "";
                state.libFilter = "all";
                syncLibraryShell();
                await refreshGames();
              },
            }),
          ] : [
            el("button", { type: "button", className: "btn btn-subtle", text: "Автопоиск", onClick: startScan }),
            el("button", { type: "button", className: "btn btn-accent", text: "Добавить игру", onClick: () => openGameEditorModal(null) }),
          ]),
        ])
      );
      return;
    }

    const isList = state.libView === "list";
    const modeKey = isList ? "list" : "grid";
    const cls = isList ? "game-list" : "game-grid";
    let container = host.firstElementChild;
    if (host.dataset.renderMode !== modeKey || !container || !container.classList.contains(cls)) {
      container = el("div", { className: cls });
      host.dataset.renderMode = modeKey;
      host.replaceChildren(container);
    }

    const cache = isList ? libListCache : libGridCache;
    const isFreshGrid = !isList && cache.size === 0 && !document.body.classList.contains("fx-reduced");
    const ordered = [];
    const seenIds = new Set();
    games.forEach((game, idx) => {
      const id = String(game.id);
      seenIds.add(id);
      let entry = cache.get(id);
      if (!entry) {
        entry = isList ? createListRowEntry(game) : createGridCardEntry(game);
        if (isFreshGrid && idx < 12) {
          const node = entry.node;
          node.style.setProperty("--stagger", `${idx * 24}ms`);
          node.classList.add("card-enter");
          const clearEnter = () => {
            node.classList.remove("card-enter");
            node.style.removeProperty("--stagger");
          };
          node.addEventListener("animationend", clearEnter, { once: true });
          setTimeout(clearEnter, 420 + idx * 24);
        }
        cache.set(id, entry);
      }
      ordered.push(entry.node);
      if (isList) patchListRowEntry(entry, game, idx < 20);
      else patchGridCardEntry(entry, game, idx < 16);
    });
    reconcileContainer(container, ordered);
    if (cache.size > games.length + 60) {
      Array.from(cache.keys()).forEach((k) => { if (!seenIds.has(k)) cache.delete(k); });
    }
  }

  function syncLibraryShell() {
    const root = document.getElementById("view-library");
    const ref = root && root._libRef;
    if (!ref) return;
    document.documentElement.style.setProperty("--card-min", `${state.cardWidth}px`);
    if (ref.searchInp.value !== state.libSearch && document.activeElement !== ref.searchInp) {
      ref.searchInp.value = state.libSearch;
    }
    ref.clearBtn.classList.toggle("hidden", !state.libSearch);
    ref.zoomSlider.value = String(state.cardWidth);
    window.ZetoEditors.setRangePct(ref.zoomSlider);
    ref.zoomWrap.classList.toggle("hidden", state.libView === "list");
    ref.btnGrid.classList.toggle("active", state.libView === "grid");
    ref.btnList.classList.toggle("active", state.libView === "list");
    syncGlider(ref.btnGrid.parentElement, ".seg-btn.active", "seg-glider", false);
    const hit = SORTS.find((s) => s.value === state.libSort) || SORTS[0];
    ref.sortSpan.textContent = hit.label;
    ref.chips.querySelectorAll(":scope > .chip").forEach((ch, idx) => {
      ch.classList.toggle("active", FILTERS[idx] && FILTERS[idx].id === state.libFilter);
    });
    syncGlider(ref.chips, ".chip.active", "chip-glider", false);
    const covPending = state.coverState && state.coverState.pending > 0;
    ref.covPill.classList.toggle("hidden", !covPending);
    ref.covPill.textContent = covPending ? `Загрузка обложек: ${state.coverState.pending}` : "";
    ref.scanBtn.disabled = Boolean(state.scanState.running);
    ref.scanBtn.classList.toggle("spin", Boolean(state.scanState.running));
  }

  async function startScan() {
    const res = await api("games_scan", {});
    if (!res) return;
    state.scanState = res;
    const btn = document.getElementById("btn-scan-games");
    if (btn) {
      btn.disabled = true;
      btn.classList.add("spin");
    }
    toast("Сканирование установленных игр...");
  }

  function renderLibraryView(root) {
    if (root._libRef && root.contains(root._libRef.body)) {
      syncLibraryShell();
      renderLibraryItems();
      return;
    }
    root.innerHTML = "";
    document.documentElement.style.setProperty("--card-min", `${state.cardWidth}px`);

    const scanBtn = el("button", {
      type: "button",
      id: "btn-scan-games",
      className: `btn btn-subtle${state.scanState.running ? " spin" : ""}`,
      disabled: Boolean(state.scanState.running),
      onClick: startScan,
    }, [
      el("span", { className: "nav-icon", html: icon("refresh", 14) }),
      el("span", { text: "Автопоиск" }),
    ]);

    const addBtn = el("button", {
      type: "button",
      className: "btn btn-accent",
      onClick: () => openGameEditorModal(null),
    }, [
      el("span", { className: "nav-icon", html: icon("plus", 14) }),
      el("span", { text: "Добавить игру" }),
    ]);

    const covPending = state.coverState && state.coverState.pending > 0;
    const covPill = el("span", {
      id: "lib-cover-pill",
      className: `count-pill mono${covPending ? "" : " hidden"}`,
      text: covPending ? `Загрузка обложек: ${state.coverState.pending}` : "",
    });

    const searchInp = el("input", {
      type: "text",
      id: "lib-search-input",
      placeholder: "Поиск игр в библиотеке...",
      value: state.libSearch,
    });
    const clearBtn = el("button", {
      type: "button",
      className: `search-clear${state.libSearch ? "" : " hidden"}`,
      html: icon("x", 13),
      "aria-label": "Очистить поиск",
      onClick: () => {
        state.libSearch = "";
        searchInp.value = "";
        clearBtn.classList.add("hidden");
        refreshGames();
        searchInp.focus();
      },
    });
    searchInp.addEventListener("input", () => {
      state.libSearch = searchInp.value;
      clearBtn.classList.toggle("hidden", !state.libSearch);
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(refreshGames, 110);
    });

    const zoomSlider = el("input", {
      type: "range",
      className: "z-range zoom-slider",
      min: "176",
      max: "340",
      step: "2",
      value: String(state.cardWidth),
      title: "Размер карточек",
      "aria-label": "Размер карточек",
    });
    window.ZetoEditors.setRangePct(zoomSlider);
    let zoomRaf = 0;
    zoomSlider.addEventListener("input", () => {
      window.ZetoEditors.setRangePct(zoomSlider);
      state.cardWidth = parseInt(zoomSlider.value, 10) || 220;
      if (!zoomRaf) {
        zoomRaf = requestAnimationFrame(() => {
          zoomRaf = 0;
          document.documentElement.style.setProperty("--card-min", `${state.cardWidth}px`);
        });
      }
      clearTimeout(state.zoomSaveTimer);
      state.zoomSaveTimer = setTimeout(() => {
        api("settings_update", { patch: { library_card_width: String(state.cardWidth) } }, true);
      }, 280);
    });
    const zoomWrap = el("div", { className: `zoom-wrap${state.libView === "list" ? " hidden" : ""}` }, [zoomSlider]);

    const btnGrid = el("button", {
      type: "button",
      className: `seg-btn${state.libView === "grid" ? " active" : ""}`,
      html: icon("grid", 14),
      title: "Сетка",
      onClick: () => {
        if (state.libView === "grid") return;
        state.libView = "grid";
        api("settings_update", { patch: { library_view_mode: "grid" } }, true);
        syncLibraryShell();
        renderLibraryItems();
      },
    });
    const btnList = el("button", {
      type: "button",
      className: `seg-btn${state.libView === "list" ? " active" : ""}`,
      html: icon("list", 14),
      title: "Список",
      onClick: () => {
        if (state.libView === "list") return;
        state.libView = "list";
        api("settings_update", { patch: { library_view_mode: "list" } }, true);
        syncLibraryShell();
        renderLibraryItems();
      },
    });
    const viewToggle = el("div", { className: "seg-group", role: "group", "aria-label": "Режим отображения" }, [btnGrid, btnList]);

    const curSort = SORTS.find((s) => s.value === state.libSort) || SORTS[0];
    const sortSpan = el("span", { text: curSort.label });
    const sortTrig = el("button", { type: "button", className: "dd-trigger" }, [
      sortSpan,
      el("span", { className: "dd-caret", html: icon("chevron", 13) }),
    ]);
    sortTrig.addEventListener("click", (e) => {
      e.stopPropagation();
      openDropdown(sortTrig, SORTS, state.libSort, (val) => {
        state.libSort = val;
        const hit = SORTS.find((s) => s.value === val);
        sortSpan.textContent = hit ? hit.label : val;
        api("settings_update", { patch: { sort_by: val } }, true);
        refreshGames();
      });
    });

    const chips = el("div", { className: "chip-row" });
    FILTERS.forEach((f) => {
      chips.appendChild(
        el("button", {
          type: "button",
          className: `chip${state.libFilter === f.id ? " active" : ""}`,
          text: f.label,
          onClick: () => {
            if (state.libFilter === f.id) return;
            state.libFilter = f.id;
            Array.from(chips.querySelectorAll(":scope > .chip")).forEach((ch, idx) => ch.classList.toggle("active", FILTERS[idx].id === f.id));
            syncGlider(chips, ".chip.active", "chip-glider", false);
            refreshGames();
          },
        })
      );
    });

    root.appendChild(
      el("div", { className: "lib-head-block" }, [
        el("div", { className: "page-head" }, [
          el("div", { className: "page-title-wrap" }, [
            el("h1", { className: "page-title", text: "Библиотека игр" }),
            el("span", { className: "count-pill mono", id: "lib-count-pill", text: String(state.games.length) }),
            covPill,
          ]),
          el("div", { className: "head-actions" }, [scanBtn, addBtn]),
        ]),
        el("div", { className: "lib-toolbar" }, [
          el("div", { className: "search-box" }, [
            el("span", { className: "search-ico", html: icon("search", 14) }),
            searchInp,
            clearBtn,
          ]),
          viewToggle,
          zoomWrap,
          el("div", { className: "sort-wrap" }, [
            el("span", { className: "sort-label", text: "Сортировка:" }),
            sortTrig,
          ]),
        ]),
        chips,
      ])
    );
    const headBlock = root.querySelector(".lib-head-block");
    const body = el("div", { className: "lib-body", id: "lib-body" });
    let wasScrolled = false;
    body.addEventListener("scroll", () => {
      const nextScrolled = body.scrollTop > 4;
      if (headBlock && nextScrolled !== wasScrolled) {
        wasScrolled = nextScrolled;
        headBlock.classList.toggle("is-scrolled", nextScrolled);
      }
    }, { passive: true });
    root.appendChild(body);
    root._libRef = { body, searchInp, clearBtn, zoomSlider, zoomWrap, btnGrid, btnList, sortSpan, chips, covPill, scanBtn };
    state.mountedViews.library = true;
    state.libDirty = false;
    renderLibraryItems();
    requestAnimationFrame(() => {
      syncGlider(btnGrid.parentElement, ".seg-btn.active", "seg-glider", true);
      syncGlider(chips, ".chip.active", "chip-glider", true);
    });
  }

  function drawLineChart(canvas, tipEl, points, series, opts) {
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(260, Math.round(rect.width || 640));
    const h = Math.max(150, Math.round(rect.height || 210));
    const g = window.ZetoEditors.setupHiDpi(canvas, w, h);
    g.clearRect(0, 0, w, h);

    const pad = { l: 42, r: 14, t: 10, b: 24 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;
    const minY = opts.minY;
    const maxY = opts.maxY;
    const unit = opts.unit;

    g.strokeStyle = "rgba(255,255,255,0.06)";
    g.fillStyle = "#5c6679";
    g.font = "500 10px 'Cascadia Mono', Consolas, monospace";
    g.textAlign = "right";
    g.textBaseline = "middle";
    const steps = 4;
    for (let i = 0; i <= steps; i++) {
      const frac = i / steps;
      const y = pad.t + frac * ph;
      const val = Math.round(maxY - frac * (maxY - minY));
      g.beginPath();
      g.moveTo(pad.l, Math.round(y) + 0.5);
      g.lineTo(w - pad.r, Math.round(y) + 0.5);
      g.stroke();
      g.fillText(`${val}${unit}`, pad.l - 6, y);
    }

    const validAny = points.some((pt) => series.some((s) => pt[s.key] !== null && pt[s.key] !== undefined));
    if (points.length < 2 || !validAny) {
      g.fillStyle = "#626c80";
      g.font = "500 12px 'Segoe UI', sans-serif";
      g.textAlign = "center";
      g.fillText(points.length < 2 ? "Накопление данных..." : "Нет доступных датчиков", pad.l + pw / 2, pad.t + ph / 2);
      return;
    }

    const t0 = Number(points[0].ts || 0);
    const t1 = Math.max(t0 + 1, Number(points[points.length - 1].ts || t0 + 1));
    const xOf = (i) => pad.l + ((Number(points[i].ts || t0) - t0) / (t1 - t0)) * pw;
    const yOf = (v) => pad.t + (1 - Math.max(0, Math.min(1, (Number(v) - minY) / (maxY - minY)))) * ph;

    g.textBaseline = "top";
    g.fillStyle = "#6c778c";
    [0, 0.25, 0.5, 0.75, 1].forEach((f) => {
      const ts = Math.round(t0 + f * (t1 - t0));
      const d = new Date(ts * 1000);
      const lbl = d.toTimeString().slice(0, 8);
      g.textAlign = f === 0 ? "left" : f === 1 ? "right" : "center";
      g.fillText(lbl, pad.l + f * pw, h - 16);
    });

    series.forEach((s) => {
      const segs = [];
      let cur = [];
      points.forEach((pt, i) => {
        const v = pt[s.key];
        if (v === null || v === undefined || Number.isNaN(Number(v))) {
          if (cur.length) { segs.push(cur); cur = []; }
        } else {
          cur.push([xOf(i), yOf(v)]);
        }
      });
      if (cur.length) segs.push(cur);

      segs.forEach((seg) => {
        if (seg.length === 1) {
          g.fillStyle = s.color;
          g.beginPath();
          g.arc(seg[0][0], seg[0][1], 2.5, 0, Math.PI * 2);
          g.fill();
          return;
        }
        if (s.fill) {
          const gr = g.createLinearGradient(0, pad.t, 0, pad.t + ph);
          gr.addColorStop(0, s.fill);
          gr.addColorStop(1, "rgba(0,0,0,0)");
          g.fillStyle = gr;
          g.beginPath();
          g.moveTo(seg[0][0], pad.t + ph);
          seg.forEach(([px, py]) => g.lineTo(px, py));
          g.lineTo(seg[seg.length - 1][0], pad.t + ph);
          g.closePath();
          g.fill();
        }
        g.strokeStyle = s.color;
        g.lineWidth = 1.85;
        g.lineJoin = "round";
        g.beginPath();
        seg.forEach(([px, py], idx) => (idx === 0 ? g.moveTo(px, py) : g.lineTo(px, py)));
        g.stroke();
      });
    });

    if (opts.hoverIdx !== undefined && opts.hoverIdx >= 0 && opts.hoverIdx < points.length) {
      const hx = xOf(opts.hoverIdx);
      const pt = points[opts.hoverIdx];
      g.strokeStyle = "rgba(255,255,255,0.22)";
      g.lineWidth = 1;
      g.setLineDash([3, 3]);
      g.beginPath();
      g.moveTo(hx, pad.t);
      g.lineTo(hx, pad.t + ph);
      g.stroke();
      g.setLineDash([]);
      series.forEach((s) => {
        const v = pt[s.key];
        if (v === null || v === undefined) return;
        g.fillStyle = s.color;
        g.beginPath();
        g.arc(hx, yOf(v), 3.3, 0, Math.PI * 2);
        g.fill();
      });
      if (tipEl) {
        const d = new Date(Number(pt.ts || 0) * 1000).toTimeString().slice(0, 8);
        tipEl.innerHTML = "";
        tipEl.appendChild(el("div", { className: "mono", style: "color:var(--text-4);margin-bottom:4px;", text: d }));
        series.forEach((s) => {
          tipEl.appendChild(el("div", { style: "display:flex;justify-content:space-between;gap:12px;" }, [
            el("span", { style: `color:${s.color};`, text: s.label }),
            el("strong", { className: "mono", text: fmtMetric(pt[s.key], unit) }),
          ]));
        });
        tipEl.classList.remove("hidden");
        const placeLeft = hx > w * 0.62;
        tipEl.style.left = placeLeft ? `${Math.max(8, hx - 146)}px` : `${Math.min(w - 146, hx + 12)}px`;
      }
    } else if (tipEl) {
      tipEl.classList.add("hidden");
    }
  }

  let monitorResizeObs = null;

  function updateMonitorViewInPlace(root) {
    const ref = root && root._monRef;
    if (!ref) return false;
    const ms = state.monitorState || {};
    if (ref.enabled !== Boolean(ms.enabled)) return false;
    const s = ms.enabled ? ms.latest : null;
    const pillClass = !ms.enabled ? "off" : ms.game_paused ? "warn" : "ok";
    const pillText = !ms.enabled ? "Выключен" : ms.game_paused ? "Пауза в игре" : "Активен";
    ref.pill.className = `status-pill ${pillClass}`;
    if (ref.pillText.textContent !== pillText) ref.pillText.textContent = pillText;
    const gpuName = ms.gpu_name || "";
    ref.gpuSubHead.textContent = gpuName;
    ref.gpuSubHead.classList.toggle("hidden", !gpuName);
    ref.swEn.classList.toggle("on", Boolean(ms.enabled));
    ref.swPause.classList.toggle("on", state.settings.monitor_pause_in_game === "true");
    if (!ms.enabled) return true;

    const ranges = state.schema.monitor_ranges || [];
    ref.rangeRow.querySelectorAll(":scope > .chip").forEach((btn, idx) => {
      btn.classList.toggle("active", ranges[idx] && ranges[idx].seconds === state.monitorRange);
    });
    syncGlider(ref.rangeRow, ".chip.active", "chip-glider", false);

    const setKpi = (k, valText, subText, pct) => {
      const clamped = pct === null || pct === undefined ? 0 : Math.max(0, Math.min(100, Number(pct)));
      if (k.val.textContent !== valText) k.val.textContent = valText;
      if (k.sub.textContent !== subText) k.sub.textContent = subText;
      k.bar.style.width = `${clamped}%`;
    };
    const ramSub = s && s.ram_total_mb ? `${(s.ram_used_mb / 1024).toFixed(1)} / ${(s.ram_total_mb / 1024).toFixed(1)} ГБ` : "Нет данных";
    const gpuSub = s && s.vram_used_mb !== null && s.vram_used_mb !== undefined
      ? `VRAM ${(s.vram_used_mb / 1024).toFixed(1)} ГБ${s.gpu_temp != null ? " · " + Math.round(s.gpu_temp) + "°C" : ""}`
      : (s && s.gpu_temp != null ? `Температура: ${Math.round(s.gpu_temp)}°C` : "Датчик недоступен");
    const dskSub = s ? `R ${Number(s.disk_read_mbs || 0).toFixed(1)} · W ${Number(s.disk_write_mbs || 0).toFixed(1)} МБ/с` : "Нет данных";
    setKpi(ref.kpis.cpu, fmtMetric(s && s.cpu_pct, "%"), s && s.cpu_temp != null ? `Температура: ${Math.round(s.cpu_temp)}°C` : "Температура: —", s && s.cpu_pct);
    setKpi(ref.kpis.ram, fmtMetric(s && s.ram_pct, "%"), ramSub, s && s.ram_pct);
    setKpi(ref.kpis.gpu, fmtMetric(s && s.gpu_pct, "%"), gpuSub, s && s.gpu_pct);
    setKpi(ref.kpis.disk, fmtMetric(s && s.disk_pct, "%"), dskSub, s && s.disk_pct);

    const sensors = (s && s.sensors && typeof s.sensors === "object") ? Object.entries(s.sensors) : [];
    const sensSig = sensors.map(([k, v]) => `${k}=${typeof v === "number" ? v.toFixed(0) : v}`).join("|");
    if (sensSig !== ref.sensSig) {
      ref.sensSig = sensSig;
      if (sensors.length) {
        const sg = el("div", { className: "sensor-grid" });
        sensors.forEach(([k, v]) => {
          sg.appendChild(el("div", { className: "sensor-item" }, [
            el("span", { text: k, title: k }),
            el("strong", { className: "mono", text: typeof v === "number" ? `${v.toFixed(0)}°C` : String(v) }),
          ]));
        });
        ref.sensBody.replaceChildren(sg);
      } else {
        ref.sensBody.replaceChildren(el("div", { className: "field-hint", text: "Расширенные датчики WMI/GPU сейчас не сообщаются системой." }));
      }
    }

    if (state.view === "monitor") {
      ref.chLoad.redraw();
      ref.chTemp.redraw();
    }
    return true;
  }

  function renderMonitorView(root) {
    if (updateMonitorViewInPlace(root)) return;
    if (monitorResizeObs) { monitorResizeObs.disconnect(); monitorResizeObs = null; }
    root.innerHTML = "";
    const ms = state.monitorState || {};
    const pillText = el("span");
    const pill = el("span", { className: "status-pill off" }, [el("span", { className: "sp-dot" }), pillText]);
    const gpuSubHead = el("span", { className: "page-subtitle hidden" });

    const swEn = el("button", { type: "button", className: `switch${ms.enabled ? " on" : ""}` });
    swEn.addEventListener("click", async () => {
      const next = !(state.monitorState && state.monitorState.enabled);
      swEn.classList.toggle("on", next);
      const res = await api("monitor_set_enabled", { enabled: next });
      if (!res) { swEn.classList.toggle("on", !next); return; }
      state.monitorState = res.state;
      state.settings.monitoring_enabled = res.state.enabled ? "true" : "false";
      syncLiveCard();
      renderMonitorView(root);
      if (res.state.enabled) await loadMonitorHistory();
    });

    const swPause = el("button", { type: "button", className: `switch${state.settings.monitor_pause_in_game === "true" ? " on" : ""}` });
    swPause.addEventListener("click", async () => {
      const next = state.settings.monitor_pause_in_game !== "true";
      swPause.classList.toggle("on", next);
      const res = await api("settings_update", { patch: { monitor_pause_in_game: next } });
      if (!res) { swPause.classList.toggle("on", !next); return; }
      state.settings = res.settings;
      updateMonitorViewInPlace(root);
    });

    const scroll = el("div", { className: "view-scroll", style: "display:flex;flex-direction:column;gap:16px;" });
    scroll.appendChild(
      el("div", { className: "page-head" }, [
        el("div", { className: "page-title-wrap" }, [
          el("h1", { className: "page-title", text: "Мониторинг системы" }),
          pill,
          gpuSubHead,
        ]),
        el("div", { className: "head-actions" }, [
          el("label", { className: "check-row" }, [el("span", { text: "Мониторинг" }), swEn]),
          el("label", { className: "check-row" }, [el("span", { text: "Пауза в игре" }), swPause]),
        ]),
      ])
    );

    if (!ms.enabled) {
      scroll.appendChild(
        el("div", { className: "empty-card" }, [
          el("div", { className: "empty-ico", html: icon("activity", 20) }),
          el("h3", { className: "empty-title", text: "Мониторинг нагрузки отключён" }),
          el("p", { className: "empty-desc", text: "Фоновый опрос датчиков полностью остановлен и не тратит ресурсы процессора." }),
          el("div", { className: "empty-actions" }, [
            el("button", {
              type: "button",
              className: "btn btn-accent",
              text: "Включить мониторинг",
              onClick: async () => {
                const res = await api("monitor_set_enabled", { enabled: true });
                if (!res) return;
                state.monitorState = res.state;
                state.settings.monitoring_enabled = "true";
                syncLiveCard();
                renderMonitorView(root);
                await loadMonitorHistory();
              },
            }),
          ]),
        ])
      );
      root.appendChild(scroll);
      root._monRef = { enabled: false, scroll, pill, pillText, gpuSubHead, swEn, swPause };
      state.mountedViews.monitor = true;
      updateMonitorViewInPlace(root);
      return;
    }

    const rangeRow = el("div", { className: "chip-row" });
    (state.schema.monitor_ranges || []).forEach((r) => {
      rangeRow.appendChild(
        el("button", {
          type: "button",
          className: `chip chip-sm${state.monitorRange === r.seconds ? " active" : ""}`,
          text: r.label,
          onClick: async () => {
            if (state.monitorRange === r.seconds) return;
            state.monitorRange = r.seconds;
            updateMonitorViewInPlace(root);
            await loadMonitorHistory();
          },
        })
      );
    });

    scroll.appendChild(
      el("div", { className: "page-head" }, [
        rangeRow,
        el("div", { className: "head-actions" }, [
          el("button", {
            type: "button",
            className: "btn btn-subtle btn-sm",
            text: "Экспорт CSV",
            onClick: async () => {
              const res = await api("monitor_export_csv", { range_seconds: state.monitorRange });
              if (res && !res.cancelled) toast("Телеметрия экспортирована в CSV", "ok");
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-danger-ghost btn-sm",
            text: "Очистить",
            onClick: () => confirmModal("Очистить телеметрию", "Удалить накопленную историю графиков из базы данных?", "Очистить", async () => {
              await api("monitor_clear_history", {});
              state.monitorPoints = [];
              toast("История мониторинга очищена", "ok");
              updateMonitorViewInPlace(root);
            }),
          }),
        ]),
      ])
    );

    const makeKpi = (title, color) => {
      const val = el("div", { className: "kpi-val mono", text: "—" });
      const sub = el("div", { className: "kpi-sub mono", text: "Нет данных" });
      const bar = el("div", { className: "kpi-bar-fill", style: `width:0%;background:${color};` });
      const node = el("div", { className: "kpi-card", style: `--kpi-accent:${color};` }, [
        el("div", { className: "kpi-head" }, [el("span", { text: title })]),
        val,
        sub,
        el("div", { className: "kpi-bar" }, [bar]),
      ]);
      return { node, val, sub, bar };
    };
    const kpis = {
      cpu: makeKpi("Процессор", "#dc262a"),
      ram: makeKpi("Оперативная память", "#e5eaf3"),
      gpu: makeKpi("Видеокарта", "#58a6ff"),
      disk: makeKpi("Диск", "#34c784"),
    };
    scroll.appendChild(el("div", { className: "kpi-grid" }, [kpis.cpu.node, kpis.ram.node, kpis.gpu.node, kpis.disk.node]));

    const loadSeries = [
      { key: "cpu_pct", label: "CPU", color: "#dc262a", fill: "rgba(220, 38, 42, 0.16)" },
      { key: "ram_pct", label: "RAM", color: "#e5eaf3", fill: "rgba(229, 234, 243, 0.08)" },
      { key: "gpu_pct", label: "GPU", color: "#58a6ff", fill: "rgba(88, 166, 255, 0.12)" },
      { key: "vram_pct", label: "VRAM", color: "#a78bfa" },
      { key: "disk_pct", label: "Диск", color: "#34c784" },
    ];
    const tempSeries = [
      { key: "cpu_temp", label: "CPU", color: "#dc262a", fill: "rgba(220, 38, 42, 0.14)" },
      { key: "gpu_temp", label: "GPU", color: "#58a6ff", fill: "rgba(88, 166, 255, 0.11)" },
      { key: "vram_temp", label: "VRAM", color: "#f59e0b" },
      { key: "disk_temp", label: "Диск", color: "#34c784" },
      { key: "board_temp", label: "Плата", color: "#94a3b8" },
    ];

    const makeChartCard = (title, series, minY, maxY, unit) => {
      const c = el("canvas");
      const tip = el("div", { className: "chart-tip hidden" });
      const legend = el("div", { className: "chart-legend" }, series.map((sr) =>
        el("span", { className: "legend-item" }, [
          el("span", { className: "legend-dot", style: `background:${sr.color};` }),
          el("span", { text: sr.label }),
        ])
      ));
      const wrap = el("div", { className: "chart-wrap" }, [c, tip]);
      let hoverFrac = -1;
      const redraw = () => {
        const pts = state.monitorPoints || [];
        const hoverIdx = hoverFrac >= 0 && pts.length >= 2 ? Math.round(hoverFrac * (pts.length - 1)) : -1;
        drawLineChart(c, tip, pts, series, { minY, maxY, unit, hoverIdx });
      };
      c.addEventListener("mousemove", (e) => {
        const pts = state.monitorPoints || [];
        if (pts.length < 2) return;
        const r = c.getBoundingClientRect();
        hoverFrac = Math.max(0, Math.min(1, (e.clientX - r.left - 42) / Math.max(1, r.width - 56)));
        redraw();
      });
      c.addEventListener("mouseleave", () => { hoverFrac = -1; redraw(); });
      return {
        node: el("div", { className: "chart-card" }, [
          el("div", { className: "panel-head" }, [el("h3", { className: "panel-title", text: title }), legend]),
          wrap,
        ]),
        redraw,
      };
    };

    const chLoad = makeChartCard("Загрузка системы (%)", loadSeries, 0, 100, "%");
    const chTemp = makeChartCard("Температуры (°C)", tempSeries, 20, 105, "°");
    scroll.appendChild(chLoad.node);
    scroll.appendChild(chTemp.node);

    const sensBody = el("div");
    scroll.appendChild(el("div", { className: "panel-card" }, [
      el("h3", { className: "panel-title", text: "Датчики температуры" }),
      sensBody,
    ]));
    root.appendChild(scroll);
    root._monRef = { enabled: true, scroll, pill, pillText, gpuSubHead, swEn, swPause, rangeRow, kpis, chLoad, chTemp, sensBody, sensSig: null };
    state.mountedViews.monitor = true;
    updateMonitorViewInPlace(root);
    requestAnimationFrame(() => { chLoad.redraw(); chTemp.redraw(); });
    if (typeof ResizeObserver !== "undefined") {
      monitorResizeObs = new ResizeObserver(() => {
        if (state.view === "monitor") {
          chLoad.redraw();
          chTemp.redraw();
        }
      });
      monitorResizeObs.observe(scroll);
    }
  }

  async function loadMonitorHistory() {
    const seq = ++state.monReqSeq;
    const res = await api("monitor_history", { range_seconds: state.monitorRange }, true);
    if (!res || seq !== state.monReqSeq) return;
    state.monitorPoints = res.points || [];
    state.monitorState = res.state || state.monitorState;
    const root = document.getElementById("view-monitor");
    if (state.view === "monitor" && root) renderMonitorView(root);
  }

  function renderHistoryBody(ref) {
    const allRows = state.historyRows || [];
    const q = (state.historySearch || "").trim().toLowerCase();
    ref.countPill.textContent = String(allRows.length);
    ref.clearHistBtn.disabled = !allRows.length;
    ref.sClr.classList.toggle("hidden", !state.historySearch);
    const rows = allRows.filter((r) => {
      if (!q) return true;
      return String(r.game_name || "").toLowerCase().includes(q) || String(r.config_name || "").toLowerCase().includes(q);
    });
    const sig = `${q}||` + rows.map((r) => `${r.id || ""}:${r.started_at || ""}:${r.duration_sec || ""}:${r.status || ""}:${r.details || ""}`).join("|");
    if (sig === ref.bodySig) return;
    ref.bodySig = sig;
    if (!rows.length) {
      ref.bodyHost.replaceChildren(el("div", { className: "empty-card" }, [
        el("div", { className: "empty-ico", html: icon("history", 20) }),
        el("h3", { className: "empty-title", text: q ? "Записей по запросу нет" : "История запусков пуста" }),
        el("p", { className: "empty-desc", text: "После запуска игры через ZETO здесь появятся время сессии, выбранный конфиг и статус восстановления." }),
      ]));
      return;
    }
    const statusMap = {
      completed: ["ok", "Завершено"],
      running: ["warn", "Активно"],
      stopped: ["off", "Остановлено"],
      error: ["err", "Ошибка"],
    };
    const tbody = el("tbody", {}, rows.map((r) => {
      const [cls, lbl] = statusMap[r.status] || ["off", r.status || "—"];
      return el("tr", {}, [
        el("td", { style: "font-weight:600;color:var(--text);", text: r.game_name }),
        el("td", { className: "mono", text: r.config_name || "—" }),
        el("td", { className: "mono", style: "white-space:nowrap;", text: String(r.started_at || "").slice(0, 16) }),
        el("td", { className: "mono", style: "white-space:nowrap;", text: formatDuration(r.duration_sec) }),
        el("td", {}, [el("span", { className: `status-pill ${cls}` }, [el("span", { className: "sp-dot" }), el("span", { text: lbl })])]),
        el("td", { style: "color:var(--text-3);max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;", text: r.details || "—", title: r.details || "" }),
      ]);
    }));
    ref.bodyHost.replaceChildren(el("div", { className: "table-card" }, [
      el("table", { className: "z-table" }, [
        el("thead", {}, [el("tr", {}, [
          el("th", { text: "Игра" }),
          el("th", { text: "Конфиг" }),
          el("th", { text: "Начало" }),
          el("th", { text: "Длительность" }),
          el("th", { text: "Статус" }),
          el("th", { text: "Подробности" }),
        ])]),
        tbody,
      ]),
    ]));
  }

  function renderHistoryView(root) {
    let ref = root._histRef;
    if (!ref || !root.contains(ref.scroll)) {
      root.innerHTML = "";
      const countPill = el("span", { className: "count-pill mono", text: "0" });
      const clearHistBtn = el("button", {
        type: "button",
        className: "btn btn-danger-ghost btn-sm",
        text: "Очистить историю",
        onClick: () => confirmModal("Очистить историю", "Удалить все записи о прошлых запусках из zeto.db?", "Очистить", async () => {
          const res = await api("history_clear", {});
          if (!res) return;
          state.historyRows = [];
          state.counts = res.counts || state.counts;
          toast("История очищена", "ok");
          renderHistoryBody(ref);
        }),
      });
      const sInp = el("input", { type: "text", placeholder: "Поиск по игре или конфигу...", value: state.historySearch || "" });
      const sClr = el("button", { type: "button", className: `search-clear${state.historySearch ? "" : " hidden"}`, html: icon("x", 13) });
      const bodyHost = el("div");
      const scroll = el("div", { className: "view-scroll", style: "display:flex;flex-direction:column;gap:16px;" }, [
        el("div", { className: "page-head" }, [
          el("div", { className: "page-title-wrap" }, [
            el("h1", { className: "page-title", text: "История запусков" }),
            countPill,
          ]),
          el("div", { className: "head-actions" }, [
            el("button", { type: "button", className: "btn btn-subtle btn-sm", text: "Последний лог", onClick: openLogsModal }),
            clearHistBtn,
          ]),
        ]),
        el("div", { className: "search-box", style: "flex:0 0 auto;width:100%;max-width:380px;" }, [
          el("span", { className: "search-ico", html: icon("search", 14) }),
          sInp,
          sClr,
        ]),
        bodyHost,
      ]);
      ref = { scroll, countPill, clearHistBtn, sInp, sClr, bodyHost, bodySig: null };
      sInp.addEventListener("input", () => { state.historySearch = sInp.value; renderHistoryBody(ref); });
      sClr.addEventListener("click", () => { state.historySearch = ""; sInp.value = ""; renderHistoryBody(ref); sInp.focus(); });
      root.appendChild(scroll);
      root._histRef = ref;
      state.mountedViews.history = true;
    }
    if (ref.sInp.value !== (state.historySearch || "") && document.activeElement !== ref.sInp) {
      ref.sInp.value = state.historySearch || "";
    }
    renderHistoryBody(ref);
  }

  function renderSettingsView(root) {
    const prevScrollEl = root.querySelector(".view-scroll");
    const prevScrollTop = prevScrollEl ? prevScrollEl.scrollTop : 0;
    const st = state.settings;
    const cs = state.coverState || {};
    root.innerHTML = "";

    const saveSetting = async (patch, msg, skipRerender) => {
      const res = await api("settings_update", { patch });
      if (!res) {
        renderSettingsView(root);
        return false;
      }
      const prevRestart = state.restartRequired;
      state.settings = res.settings;
      state.restartRequired = Boolean(res.restart_required);
      state.monitorState = res.monitor_state || state.monitorState;
      state.coverState = res.cover_state || state.coverState;
      applyEffectsPref();
      syncLiveCard();
      const monRoot = document.getElementById("view-monitor");
      if (monRoot && monRoot._monRef) renderMonitorView(monRoot);
      if (state.mountedViews.library) syncLibraryShell();
      if (msg) toast(msg, "ok");
      if (!skipRerender || prevRestart !== state.restartRequired) renderSettingsView(root);
      return true;
    };

    const toggleRow = (key, title, desc, defVal) => {
      let curOn = st[key] !== undefined ? st[key] === "true" : defVal;
      const sw = el("button", { type: "button", className: `switch${curOn ? " on" : ""}` });
      sw.addEventListener("click", async () => {
        curOn = !curOn;
        sw.classList.toggle("on", curOn);
        await saveSetting({ [key]: curOn }, "Настройка сохранена", true);
      });
      return el("div", { className: "setting-item" }, [
        el("div", { className: "setting-copy" }, [el("strong", { text: title }), el("span", { text: desc })]),
        sw,
      ]);
    };

    const ddRow = (key, title, desc, items) => {
      const cur = st[key] || (items[0] ? items[0].value : "");
      const hit = items.find((i) => String(i.value) === String(cur));
      const sp = el("span", { text: hit ? hit.label : String(cur) });
      const trig = el("button", { type: "button", className: "dd-trigger dd-trigger-sm" }, [
        sp,
        el("span", { className: "dd-caret", html: icon("chevron", 13) }),
      ]);
      trig.addEventListener("click", (e) => {
        e.stopPropagation();
        openDropdown(trig, items, cur, (v) => saveSetting({ [key]: v }, "Настройка сохранена"));
      });
      return el("div", { className: "setting-item" }, [
        el("div", { className: "setting-copy" }, [el("strong", { text: title }), el("span", { text: desc })]),
        trig,
      ]);
    };

    const avail = new Set(state.app.available_engines || []);
    const engineItems = [
      { value: "auto", label: "Авто (Qt6)" },
      { value: "qt", label: avail.has("qt") ? "Qt6 WebEngine" : "Qt6 (нет)" },
      { value: "webview", label: avail.has("webview") ? "PyWebView" : "PyWebView (нет)" },
      { value: "tk", label: "Tkinter" },
    ];
    const appearanceCard = el("div", { className: "panel-card" }, [
      el("div", { className: "panel-head" }, [
        el("h3", { className: "panel-title", text: "Внешний вид" }),
        el("span", { className: "cfg-tag mono", text: `${state.app.engine_label || "Qt6 WebEngine"} · v${state.app.version || "3.1.0"}` }),
      ]),
      state.restartRequired ? el("div", { className: "notice-bar" }, [
        el("span", { text: "Перезапустите окно, чтобы применить параметры окна и движка." }),
        el("button", { type: "button", className: "btn btn-accent btn-xs", text: "Перезапустить", onClick: () => api("window_restart", {}) }),
      ]) : null,
      ddRow("ui_engine", "Движок интерфейса", "Qt6 WebEngine даёт аппаратный рендеринг и нативное перетаскивание окна без .NET-прослойки.", engineItems),
      toggleRow("webview_frameless", "Встроенный заголовок окна", "Тонкая тёмная верхняя панель в стиле ZETO (отключите для стандартной рамки Windows).", true),
      toggleRow("ui_effects", "Плавные эффекты и подсветка", "Анимации переходов, скользящие индикаторы вкладок, блики карточек и подсветка под курсором.", true),
      el("div", { className: "setting-item" }, [
        el("div", { className: "setting-copy" }, [el("strong", { text: "Вид библиотеки по умолчанию" }), el("span", { text: "Сетка карточек или компактные строки." })]),
        el("div", { className: "seg-group seg-text-group" }, [
          el("button", { type: "button", className: `seg-text-btn${state.libView === "grid" ? " active" : ""}`, text: "Сетка", onClick: () => { state.libView = "grid"; state.libDirty = true; saveSetting({ library_view_mode: "grid" }, "Выбрана сетка"); } }),
          el("button", { type: "button", className: `seg-text-btn${state.libView === "list" ? " active" : ""}`, text: "Список", onClick: () => { state.libView = "list"; state.libDirty = true; saveSetting({ library_view_mode: "list" }, "Выбран список"); } }),
        ]),
      ]),
      el("div", { className: "setting-item" }, [
        el("div", { className: "setting-copy" }, [el("strong", { text: `Ширина карточек: ${state.cardWidth} px` }), el("span", { text: "Также меняется ползунком прямо в библиотеке." })]),
        el("button", {
          type: "button",
          className: "btn btn-subtle btn-sm",
          text: "Сбросить",
          onClick: () => {
            state.cardWidth = 220;
            document.documentElement.style.setProperty("--card-min", "220px");
            saveSetting({ library_card_width: "220" }, "Размер карточек сброшен");
          },
        }),
      ]),
    ]);

    const cfgChoices = [{ value: "", label: "Без конфига" }, ...state.configs.map((c) => ({ value: c.name, label: c.name }))];
    const launchCard = el("div", { className: "panel-card" }, [
      el("h3", { className: "panel-title", text: "Запуск и сессии" }),
      toggleRow("ask_config_on_launch", "Спрашивать конфиг при запуске", "Открывать выбор профиля перед стартом каждой игры.", true),
      toggleRow("restore_on_exit", "Восстанавливать дисплей после выхода", "Автоматически возвращать разрешение, масштабирование и цвета.", true),
      toggleRow("minimize_on_launch", "Сворачивать ZETO при запуске игры", "Освобождает рабочий стол на время игровой сессии.", false),
      ddRow("default_global_config", "Общий конфиг по умолчанию", "Используется, если у игры не назначен свой профиль.", cfgChoices),
      el("div", { className: "head-actions", style: "margin-top:4px;" }, [
        el("button", {
          type: "button",
          className: "btn btn-subtle btn-sm",
          text: "Восстановить экран сейчас",
          onClick: async () => {
            const res = await api("restore_now", {});
            if (!res) return;
            state.pendingRestore = res.pending_restore;
            syncSessionCard();
            toast("Восстановление выполнено", "ok");
          },
        }),
      ]),
    ]);

    const intChoices = (state.schema.monitor_interval_choices || [1, 2, 3, 5, 10]).map((n) => ({ value: String(n), label: `${n} сек` }));
    const retChoices = (state.schema.monitor_retention_choices || [1, 6, 24, 72, 168]).map((n) => ({ value: String(n), label: `${n} ч` }));
    const monCard = el("div", { className: "panel-card" }, [
      el("h3", { className: "panel-title", text: "Мониторинг нагрузки" }),
      toggleRow("monitoring_enabled", "Включить сбор телеметрии", "При отключении фоновый поток не запускается.", true),
      toggleRow("monitor_sidebar_widget", "Мини-блок LIVE в боковой панели", "Показывает компактную сводку CPU, RAM, GPU и диска.", true),
      toggleRow("monitor_pause_in_game", "Пауза во время игры", "Приостанавливает фоновый сбор основного окна на время сессии.", false),
      toggleRow("monitor_save_history", "Сохранять историю в zeto.db", "Нужно для графиков за длинный период и экспорта CSV.", true),
      ddRow("monitor_interval_sec", "Интервал опроса", "Частота обновления графиков и мини-виджета.", intChoices),
      ddRow("monitor_retention_hours", "Срок хранения точек", "Старые замеры удаляются автоматически.", retChoices),
    ]);

    const apiKeyInp = el("input", { type: "password", className: "z-input z-input-sm mono", value: st.steamgriddb_api_key || "", placeholder: "Необязательный ключ API v2" });
    const eyeBtn = el("button", {
      type: "button",
      className: "btn btn-subtle btn-icon-sm",
      html: icon("eye", 14),
      onClick: () => {
        const show = apiKeyInp.type === "password";
        apiKeyInp.type = show ? "text" : "password";
        eyeBtn.innerHTML = icon(show ? "eyeOff" : "eye", 14);
      },
    });
    const covCard = el("div", { className: "panel-card" }, [
      el("div", { className: "panel-head" }, [
        el("h3", { className: "panel-title", text: "Обложки игр" }),
        el("span", { className: "cfg-tag mono", text: `${cs.files || 0} ф. · ${formatBytes(cs.bytes || 0)}` }),
      ]),
      toggleRow("fetch_covers_online", "Подгружать обложки из сети", "Кэширует баннеры в локальной папке cache.", true),
      toggleRow("covers_pause_in_game", "Пауза загрузки во время игры", "Не занимает сеть, пока запущена игра.", true),
      el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: "SteamGridDB API Key" }),
        el("div", { className: "input-row" }, [
          apiKeyInp,
          eyeBtn,
          el("button", { type: "button", className: "btn btn-subtle btn-sm", text: "Сохранить", onClick: () => saveSetting({ steamgriddb_api_key: apiKeyInp.value.trim() }, "Ключ сохранён") }),
        ]),
      ]),
      el("div", { className: "head-actions" }, [
        el("button", {
          type: "button",
          className: "btn btn-subtle btn-sm",
          text: "Докачать недостающие",
          onClick: async () => {
            const res = await api("covers_enqueue_missing", { reset_misses: true });
            if (res) {
              state.coverState = res.cover_state;
              toast(res.queued ? `В очереди на загрузку: ${res.queued}` : "Все обложки уже на месте", "ok");
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-subtle btn-sm",
          text: "Сбросить пропуски",
          onClick: async () => { await api("covers_reset_misses", {}); toast("Список пропусков очищен", "ok"); },
        }),
        el("button", {
          type: "button",
          className: "btn btn-danger-ghost btn-sm",
          text: "Очистить кэш",
          onClick: () => confirmModal("Очистить кэш обложек", "Удалить сохранённые обложки из папки cache?", "Очистить", async () => {
            const res = await api("covers_clear_cache", {});
            if (!res) return;
            state.coverState = res.cover_state;
            await refreshGames();
            toast(`Удалено файлов: ${res.removed_files}`, "ok");
            renderSettingsView(root);
          }),
        }),
      ]),
    ]);

    const dirs = String(st.custom_scan_dirs || "").split("\n").map((s) => s.trim()).filter(Boolean);
    const dirList = el("div", { className: "dir-list" });
    if (dirs.length) {
      dirs.forEach((d, idx) => {
        dirList.appendChild(el("div", { className: "dir-row mono" }, [
          el("span", { text: d, title: d }),
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-icon-sm",
            html: icon("x", 13),
            onClick: () => {
              const next = dirs.filter((_, i) => i !== idx);
              saveSetting({ custom_scan_dirs: next.join("\n") }, "Папка удалена");
            },
          }),
        ]));
      });
    } else {
      dirList.appendChild(el("div", { className: "field-hint", text: "Дополнительные папки не добавлены (стандартные пути Steam, Epic, GOG, Ubisoft, EA и Riot проверяются автоматически)." }));
    }

    const storageCard = el("div", { className: "panel-card" }, [
      el("h3", { className: "panel-title", text: "Папки и база данных" }),
      el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: "Папка конфигов .Vconf" }),
        el("div", { className: "input-row" }, [
          el("input", { type: "text", className: "z-input z-input-sm mono", value: state.app.configs_dir || "", disabled: true }),
          el("button", {
            type: "button",
            className: "btn btn-subtle btn-sm",
            text: "Изменить",
            onClick: async () => {
              const res = await api("settings_change_configs_dir", {});
              if (!res || res.cancelled) return;
              state.app.configs_dir = res.configs_dir;
              state.configs = res.configs;
              state.counts = res.counts;
              syncSidebarCounts();
              toast("Папка конфигов обновлена", "ok");
              renderSettingsView(root);
            },
          }),
        ]),
      ]),
      el("div", { className: "panel-head" }, [
        el("span", { className: "field-label", text: "Дополнительные папки автопоиска" }),
        el("button", {
          type: "button",
          className: "btn btn-subtle btn-xs",
          text: "+ Добавить папку",
          onClick: async () => {
            const res = await api("settings_add_scan_dir", {});
            if (!res || res.cancelled) return;
            state.settings = res.settings;
            toast("Папка добавлена", "ok");
            renderSettingsView(root);
          },
        }),
      ]),
      dirList,
      el("div", { className: "head-actions", style: "margin-top:4px;" }, [
        el("button", {
          type: "button",
          className: "btn btn-subtle btn-sm",
          text: "Резервная копия zeto.db",
          onClick: async () => {
            const res = await api("settings_backup_db", {});
            if (res && !res.cancelled) toast("Резервная копия сохранена", "ok");
          },
        }),
      ]),
    ]);

    const nextScroll = el("div", { className: "view-scroll", style: "display:flex;flex-direction:column;gap:18px;" }, [
      el("div", { className: "page-head" }, [el("h1", { className: "page-title", text: "Настройки" })]),
      el("div", { className: "settings-grid" }, [appearanceCard, launchCard, monCard, covCard, storageCard]),
    ]);
    root.appendChild(nextScroll);
    if (prevScrollTop > 0) nextScroll.scrollTop = prevScrollTop;
    state.mountedViews.settings = true;
  }

  function markCfgDirty() {
    if (state.cfgDirty) return;
    state.cfgDirty = true;
    const badge = document.getElementById("cfg-dirty-badge");
    if (badge) badge.classList.remove("hidden");
  }

  async function selectConfig(name) {
    const seq = ++state.cfgReqSeq;
    const doc = await api("config_load", { name });
    if (!doc || seq !== state.cfgReqSeq) return;
    state.cfgSelected = doc.name;
    state.cfgDoc = doc;
    state.cfgDirty = false;
    state.mountedViews.configs = true;
    renderView("configs");
  }

  async function saveCurrentConfig(silent) {
    if (!state.cfgDoc) return false;
    const doc = state.cfgDoc;
    const res = state.cfgMode === "text"
      ? await api("config_save_text", { name: doc.name, raw_text: doc.raw_text })
      : await api("config_save_values", {
          name: doc.name,
          values: doc.values,
          extra_lines: doc.extra_lines,
          crosshairs: doc.crosshairs,
          macros: doc.macros,
        });
    if (!res) return false;
    state.cfgDoc = res.config;
    state.configs = res.configs;
    state.counts = res.counts;
    state.cfgDirty = false;
    syncSidebarCounts();
    const badge = document.getElementById("cfg-dirty-badge");
    if (badge) badge.classList.add("hidden");
    if (!silent) {
      toast(`Конфиг «${doc.name}.Vconf» сохранён`, "ok");
      renderView("configs");
    }
    return true;
  }

  const editorCtx = {
    state,
    el,
    api,
    toast,
    icon,
    openDropdown,
    openContextMenu,
    openModal,
    closeModal,
    confirmModal,
    markCfgDirty,
    selectConfig,
    saveCurrentConfig,
    syncSidebarCounts,
    refreshGames,
    renderView,
    syncGlider,
  };

  function renderView(name) {
    const elView = document.getElementById(`view-${name}`);
    if (!elView) return;
    if (name === "library") renderLibraryView(elView);
    else if (name === "configs") window.ZetoEditors.renderConfigsView(editorCtx, elView);
    else if (name === "monitor") renderMonitorView(elView);
    else if (name === "history") renderHistoryView(elView);
    else if (name === "settings") renderSettingsView(elView);
  }

  function activateViewNode(name, animate) {
    const nav = document.getElementById("sidebar-nav");
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
    const prevName = activeViewKey;
    const isInitial = prevName === null;
    if (nav) syncGlider(nav, ".nav-item.active", "nav-glider", isInitial);
    activeViewKey = name;

    const nextEl = document.getElementById(`view-${name}`);
    const prevEl = prevName && prevName !== name ? document.getElementById(`view-${prevName}`) : null;
    const reduced = document.body.classList.contains("fx-reduced");
    const seq = ++viewAnimSeq;
    const clsReset = ["is-animating", "is-prep-down", "is-prep-up", "is-leaving-up", "is-leaving-down"];

    document.querySelectorAll(".view").forEach((s) => {
      if (s !== nextEl && s !== prevEl) {
        s.classList.remove("active", ...clsReset);
      }
    });

    if (!animate || !prevEl || reduced || !nextEl) {
      if (prevEl) prevEl.classList.remove("active", ...clsReset);
      if (nextEl) {
        nextEl.classList.remove(...clsReset);
        nextEl.classList.add("active");
      }
      return;
    }

    const forward = (VIEW_ORDER[name] ?? 0) >= (VIEW_ORDER[prevName] ?? 0);
    prevEl.classList.remove("active", ...clsReset);
    prevEl.classList.add(forward ? "is-leaving-up" : "is-leaving-down");

    nextEl.classList.remove("active", ...clsReset);
    nextEl.classList.add(forward ? "is-prep-down" : "is-prep-up");
    void nextEl.offsetWidth;
    nextEl.classList.remove("is-prep-down", "is-prep-up");
    nextEl.classList.add("active", "is-animating");

    setTimeout(() => {
      if (seq !== viewAnimSeq) return;
      prevEl.classList.remove(...clsReset);
      nextEl.classList.remove("is-animating");
    }, 220);
  }

  async function switchView(name) {
    closePopover();
    const changed = state.view !== name;
    const alreadyMounted = Boolean(state.mountedViews[name]);
    if (!changed && alreadyMounted) return;
    state.view = name;

    if (name === "configs") {
      if (!state.cfgDoc && state.configs.length) {
        const wanted = state.cfgSelected && state.configs.some((c) => c.name === state.cfgSelected)
          ? state.cfgSelected
          : state.configs[0].name;
        activateViewNode(name, changed && Object.keys(state.mountedViews).length > 0);
        await selectConfig(wanted);
        return;
      }
      if (!alreadyMounted) {
        renderView("configs");
        state.mountedViews.configs = true;
      }
      activateViewNode(name, changed);
      return;
    }

    if (name === "library") {
      if (!alreadyMounted) {
        renderView("library");
      } else {
        syncLibraryShell();
        if (state.libDirty) {
          state.libDirty = false;
          renderLibraryItems();
        }
      }
      activateViewNode(name, changed);
      return;
    }

    if (name === "monitor") {
      renderView("monitor");
      activateViewNode(name, changed);
      loadMonitorHistory();
      return;
    }

    if (name === "history") {
      renderView("history");
      activateViewNode(name, changed);
      const seq = ++state.histReqSeq;
      const res = await api("history_list", { limit: 150 }, true);
      if (res && seq === state.histReqSeq) {
        state.historyRows = res.rows || [];
        const hRoot = document.getElementById("view-history");
        if (hRoot && hRoot._histRef) renderHistoryBody(hRoot._histRef);
      }
      return;
    }

    renderView(name);
    activateViewNode(name, changed);
  }

  async function pollTick() {
    if (state.pollBusy) return;
    state.pollBusy = true;
    try {
      const res = await api("poll_state", {}, true);
      if (!res) return;
      const prevScanRev = state.scanState.rev || 0;
      const prevCoverRev = state.coverState.rev || 0;
      const prevMax = Boolean(state.app.maximized);
      state.monitorState = res.monitor_state || state.monitorState;
      state.activeSession = res.active_session || state.activeSession;
      state.pendingRestore = Boolean(res.pending_restore);
      state.counts = res.counts || state.counts;
      state.scanState = res.scan_state || state.scanState;
      state.coverState = res.cover_state || state.coverState;
      state.previewState = res.preview_state || state.previewState;
      state.app.maximized = Boolean(res.maximized);

      if (prevMax !== state.app.maximized) syncMaxIcon();
      syncLiveCard();
      syncSessionCard();
      syncSidebarCounts();

      const covPill = document.getElementById("lib-cover-pill");
      if (covPill) {
        const n = state.coverState.pending || 0;
        covPill.classList.toggle("hidden", n <= 0);
        covPill.textContent = n > 0 ? `Загрузка обложек: ${n}` : "";
      }

      if (state.scanState.rev !== prevScanRev) {
        const btn = document.getElementById("btn-scan-games");
        if (btn) { btn.disabled = false; btn.classList.remove("spin"); }
        if (state.scanState.error) toast(`Ошибка поиска: ${state.scanState.error}`, "err");
        else toast(`Найдено игр: ${state.scanState.found}, добавлено: ${state.scanState.added}`, "ok");
        await refreshGames();
      } else if (state.coverState.rev !== prevCoverRev) {
        await refreshGames();
      }

      if (state.view === "monitor" && state.monitorState.enabled) {
        await loadMonitorHistory();
      }
    } finally {
      state.pollBusy = false;
    }
  }

  function wireStaticShell() {
    document.getElementById("tb-min").innerHTML = icon("min", 12);
    document.getElementById("tb-close").innerHTML = icon("x", 13);
    document.querySelectorAll("[data-svg]").forEach((n) => {
      n.innerHTML = icon(n.getAttribute("data-svg"), 15);
    });

    document.getElementById("tb-min").addEventListener("click", () => api("window_minimize", {}, true));
    document.getElementById("tb-max").addEventListener("click", async () => {
      const res = await api("window_toggle_maximize", {}, true);
      if (res) { state.app.maximized = Boolean(res.maximized); syncMaxIcon(); }
    });
    document.getElementById("tb-close").addEventListener("click", () => api("window_close", {}, true));
    const dragBar = document.getElementById("titlebar-drag");
    let dragOrigin = null;
    dragBar.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.detail >= 2 || dragBar.classList.contains("pywebview-drag-region")) return;
      dragOrigin = { x: e.screenX, y: e.screenY };
    });
    window.addEventListener("pointermove", (e) => {
      if (!dragOrigin) return;
      if ((e.buttons & 1) === 0) { dragOrigin = null; return; }
      const dx = Math.abs(e.screenX - dragOrigin.x);
      const dy = Math.abs(e.screenY - dragOrigin.y);
      if (dx >= 4 || dy >= 4) {
        dragOrigin = null;
        api("window_start_drag", {}, true);
      }
    }, { passive: true });
    window.addEventListener("pointerup", () => { dragOrigin = null; }, { passive: true });
    dragBar.addEventListener("dblclick", async () => {
      dragOrigin = null;
      const res = await api("window_toggle_maximize", {}, true);
      if (res) { state.app.maximized = Boolean(res.maximized); syncMaxIcon(); }
    });

    document.querySelectorAll(".resize-edge").forEach((edge) => {
      edge.addEventListener("mousedown", (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        api("window_start_resize", { edge: edge.dataset.edge }, true);
      });
    });

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    document.getElementById("live-card").addEventListener("click", () => switchView("monitor"));
    document.getElementById("btn-open-configs-dir").addEventListener("click", () => api("open_target", { kind: "configs_dir" }));
    document.getElementById("btn-session-logs").addEventListener("click", openLogsModal);
    document.getElementById("btn-session-stop").addEventListener("click", async () => {
      await api("session_stop", {});
      toast("Запрошена остановка сессии");
    });
    document.getElementById("restore-banner").addEventListener("click", async () => {
      const res = await api("restore_now", {});
      if (!res) return;
      state.pendingRestore = res.pending_restore;
      syncSessionCard();
      toast("Экран восстановлен", "ok");
    });

    document.addEventListener("click", closePopover);
    window.addEventListener("blur", closePopover);
    document.getElementById("modal-layer").addEventListener("click", (e) => {
      if (e.target.id === "modal-layer") closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.code === "Escape") {
        const pop = document.getElementById("popover-layer");
        if (pop.children.length) { closePopover(); return; }
        const mod = document.getElementById("modal-layer");
        if (mod.classList.contains("open")) { closeModal(); return; }
      }
      if ((e.ctrlKey || e.metaKey) && e.code === "KeyS" && state.view === "configs" && state.cfgDoc) {
        e.preventDefault();
        saveCurrentConfig(false);
      }
      if ((e.ctrlKey || e.metaKey) && e.code === "KeyF") {
        const target = state.view === "configs"
          ? document.getElementById("cfg-search-input")
          : state.view === "library"
            ? document.getElementById("lib-search-input")
            : null;
        if (target) { e.preventDefault(); target.focus(); target.select(); }
      }
    });
  }

  async function init() {
    wireStaticShell();
    wireInteractiveEffects();
    const initNav = document.getElementById("sidebar-nav");
    if (initNav) syncGlider(initNav, ".nav-item.active", "nav-glider", true);
    const data = await api("bootstrap", {});
    if (!data) return;
    state.app = data.app || {};
    state.settings = data.settings || {};
    state.restartRequired = Boolean(data.restart_required);
    state.counts = data.counts || state.counts;
    state.schema = data.schema || {};
    state.displayInfo = data.display_info || {};
    state.games = data.games || [];
    state.configs = data.configs || [];
    state.activeSession = data.active_session || state.activeSession;
    state.pendingRestore = Boolean(data.pending_restore);
    state.monitorState = data.monitor_state || state.monitorState;
    state.coverState = data.cover_state || state.coverState;
    state.previewState = data.preview_state || state.previewState;
    state.scanState = data.scan_state || state.scanState;
    state.libSort = state.settings.sort_by || "recent";
    state.libView = state.settings.library_view_mode === "list" ? "list" : "grid";
    state.cardWidth = Math.max(176, Math.min(340, parseInt(state.settings.library_card_width, 10) || 220));

    document.body.classList.toggle("is-native-frame", !state.app.frameless);
    const dragBarEl = document.getElementById("titlebar-drag");
    if (dragBarEl) dragBarEl.classList.toggle("pywebview-drag-region", !state.app.is_windows && state.app.engine_id === "webview");
    applyEffectsPref();
    document.getElementById("titlebar-ver").textContent = `[ v${state.app.version || "3.1.0"} ]`;
    document.getElementById("st-db").textContent = state.app.db_filename || "zeto.db";
    syncMaxIcon();
    syncSidebarCounts();
    syncLiveCard();
    syncSessionCard();

    const params = new URLSearchParams(window.location.search);
    const startView = params.get("view") || "library";
    if (params.get("cfg")) state.cfgSelected = params.get("cfg");
    if (params.get("tab")) state.cfgTab = params.get("tab");
    const pMode = params.get("mode");
    if (pMode === "text" || pMode === "raw") state.cfgMode = "text";
    else if (pMode === "visual") state.cfgMode = "visual";
    await switchView(startView);

    let pollTimer = 0;
    const schedulePoll = () => {
      clearTimeout(pollTimer);
      if (document.hidden) return;
      const busyMode = Boolean(
        state.view === "monitor"
        || (state.activeSession && state.activeSession.active)
        || (state.scanState && state.scanState.running)
        || (state.coverState && state.coverState.pending > 0)
      );
      pollTimer = setTimeout(async () => {
        if (!document.hidden) await pollTick();
        schedulePoll();
      }, busyMode ? 1200 : 2500);
    };
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        clearTimeout(pollTimer);
      } else {
        pollTick().finally(schedulePoll);
      }
    });
    schedulePoll();
  }

  init();
})();
