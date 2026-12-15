(function () {
  "use strict";

  const XH_GROUPS = [
    {
      title: "Основные и цвета",
      open: true,
      keys: [
        "crosshair_enabled", "crosshair_style", "crosshair_color", "crosshair_alpha",
        "crosshair_dual_color", "crosshair_dot_color", "crosshair_circle_color",
        "crosshair_outer_color", "crosshair_outline_color", "crosshair_shadow_color",
      ],
    },
    {
      title: "Внутренние линии",
      open: true,
      keys: [
        "crosshair_inner_show", "crosshair_inner_length_x", "crosshair_inner_length_y",
        "crosshair_inner_thickness", "crosshair_inner_gap_x", "crosshair_inner_gap_y",
        "crosshair_t_style", "crosshair_hide_bottom", "crosshair_hide_left",
        "crosshair_hide_right", "crosshair_rounded_caps", "crosshair_rotation", "crosshair_taper",
      ],
    },
    {
      title: "Точка и кольцо",
      open: false,
      keys: [
        "crosshair_dot_show", "crosshair_dot_size", "crosshair_dot_shape",
        "crosshair_circle_show", "crosshair_circle_radius_x", "crosshair_circle_radius_y",
        "crosshair_circle_thickness", "crosshair_circle_segments",
      ],
    },
    {
      title: "Внешние линии",
      open: false,
      keys: [
        "crosshair_outer_show", "crosshair_outer_length_x", "crosshair_outer_length_y",
        "crosshair_outer_thickness", "crosshair_outer_gap_x", "crosshair_outer_gap_y",
        "crosshair_outer_t_style",
      ],
    },
    {
      title: "Диагонали и особые формы",
      open: false,
      keys: [
        "crosshair_diagonal_show", "crosshair_diagonal_length", "crosshair_diagonal_gap",
        "crosshair_diagonal_thickness", "crosshair_chevron_size", "crosshair_chevron_angle",
        "crosshair_brackets_width", "crosshair_brackets_height", "crosshair_brackets_hook",
        "crosshair_square_size", "crosshair_square_thickness", "crosshair_sniper_ticks",
        "crosshair_sniper_tick_step", "crosshair_sniper_tick_size", "crosshair_sniper_full_lines",
      ],
    },
    {
      title: "Обводка и тень",
      open: false,
      keys: [
        "crosshair_outline_show", "crosshair_outline_thickness",
        "crosshair_shadow_show", "crosshair_shadow_offset_x", "crosshair_shadow_offset_y",
      ],
    },
    {
      title: "Смещение, масштаб и динамика",
      open: false,
      keys: [
        "crosshair_offset_x", "crosshair_offset_y", "crosshair_scale",
        "crosshair_stretch_compensate", "crosshair_hide_on_rmb",
        "crosshair_show_only_on_rmb", "crosshair_expand_on_lmb", "crosshair_expand_speed",
      ],
    },
    {
      title: "Управление оверлеем прицела",
      open: false,
      keys: ["crosshair_toggle_hotkey", "crosshair_only_when_focused", "crosshair_topmost_interval_ms"],
    },
  ];

  const OV_GROUPS = [
    {
      title: "Расположение и оформление",
      keys: [
        "overlay_enabled", "overlay_preset", "overlay_position", "overlay_layout",
        "overlay_margin_x", "overlay_margin_y", "overlay_opacity", "overlay_scale",
        "overlay_font_size", "overlay_corner_radius", "overlay_show_accent_bar",
        "overlay_border_show", "overlay_bg_color", "overlay_border_color",
        "overlay_text_color", "overlay_label_color", "overlay_accent_color",
      ],
    },
    {
      title: "Отображаемые метрики",
      keys: [
        "overlay_show_fps", "overlay_show_fps_1low", "overlay_show_frametime",
        "overlay_show_gpu_pct", "overlay_show_gpu_temp", "overlay_show_vram",
        "overlay_show_cpu_pct", "overlay_show_cpu_temp", "overlay_show_ram",
        "overlay_show_disk", "overlay_show_graph", "overlay_show_clock",
        "overlay_show_session_time", "overlay_show_config_name",
        "overlay_show_units", "overlay_temp_warnings",
      ],
    },
    {
      title: "Источник FPS и обновление",
      keys: [
        "overlay_fps_source", "overlay_refresh_ms",
        "overlay_toggle_hotkey", "overlay_only_when_focused",
      ],
    },
  ];

  const BACKDROPS = [
    { id: "dark", label: "Тёмная" },
    { id: "dust", label: "Песок" },
    { id: "sky", label: "Небо" },
    { id: "foliage", label: "Зелень" },
    { id: "grid", label: "Сетка" },
  ];

  const STRETCH_X = {
    none: 1,
    "4_3_to_16_9": 0.75,
    "5_4_to_16_9": 0.703125,
    "16_10_to_16_9": 0.9,
  };

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function num(v, fallback) {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  }

  function safeColor(v, fallback) {
    return typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v.trim()) ? v.trim() : fallback;
  }

  function hexToRgba(hex, alpha) {
    const clean = safeColor(hex, "#11151d").slice(1);
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${clamp(alpha, 0, 1)})`;
  }

  function setupHiDpi(canvas, cssW, cssH) {
    const dpr = Math.max(2, Math.min(3, window.devicePixelRatio || 1));
    const tw = Math.round(cssW * dpr);
    const th = Math.round(cssH * dpr);
    if (canvas.width !== tw) canvas.width = tw;
    if (canvas.height !== th) canvas.height = th;
    const g = canvas.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, cssW, cssH);
    return g;
  }

  function drawBackdrop(g, w, h, mode) {
    if (mode === "thumb") {
      g.fillStyle = "#121721";
      g.fillRect(0, 0, w, h);
      return;
    }
    if (mode === "dust") {
      const gr = g.createLinearGradient(0, 0, 0, h);
      gr.addColorStop(0, "#d7c5a3");
      gr.addColorStop(0.55, "#b79e77");
      gr.addColorStop(1, "#7c684c");
      g.fillStyle = gr;
      g.fillRect(0, 0, w, h);
      g.fillStyle = "rgba(74, 58, 39, 0.25)";
      g.fillRect(0, h * 0.62, w * 0.38, h * 0.38);
      g.fillRect(w * 0.68, h * 0.44, w * 0.32, h * 0.56);
    } else if (mode === "sky") {
      const gr = g.createLinearGradient(0, 0, 0, h);
      gr.addColorStop(0, "#4b7cb3");
      gr.addColorStop(0.65, "#92b6dc");
      gr.addColorStop(1, "#374657");
      g.fillStyle = gr;
      g.fillRect(0, 0, w, h);
    } else if (mode === "foliage") {
      const gr = g.createLinearGradient(0, 0, w, h);
      gr.addColorStop(0, "#1d3826");
      gr.addColorStop(0.5, "#2f5339");
      gr.addColorStop(1, "#18291e");
      g.fillStyle = gr;
      g.fillRect(0, 0, w, h);
    } else if (mode === "grid") {
      g.fillStyle = "#141923";
      g.fillRect(0, 0, w, h);
      g.strokeStyle = "rgba(255,255,255,0.065)";
      g.lineWidth = 1;
      for (let x = 0; x <= w; x += 16) {
        g.beginPath();
        g.moveTo(x + 0.5, 0);
        g.lineTo(x + 0.5, h);
        g.stroke();
      }
      for (let y = 0; y <= h; y += 16) {
        g.beginPath();
        g.moveTo(0, y + 0.5);
        g.lineTo(w, y + 0.5);
        g.stroke();
      }
      g.strokeStyle = "rgba(255,255,255,0.14)";
      g.beginPath();
      g.moveTo(w / 2, 0);
      g.lineTo(w / 2, h);
      g.moveTo(0, h / 2);
      g.lineTo(w, h / 2);
      g.stroke();
    } else {
      const gr = g.createRadialGradient(w * 0.5, h * 0.45, 16, w * 0.5, h * 0.5, w * 0.72);
      gr.addColorStop(0, "#232a36");
      gr.addColorStop(1, "#0d1016");
      g.fillStyle = gr;
      g.fillRect(0, 0, w, h);
      g.strokeStyle = "rgba(255,255,255,0.035)";
      g.lineWidth = 1;
      g.strokeRect(w * 0.24, h * 0.22, w * 0.52, h * 0.56);
    }
  }

  function drawCrosshairCanvas(canvas, rawCfg, opts) {
    const o = opts || {};
    const cssW = o.width || 336;
    const cssH = o.height || 204;
    const zoom = o.zoom || 1;
    const backdrop = o.backdrop || "dark";
    const dynamicGap = o.dynamicGap || 0;
    const isThumb = backdrop === "thumb";
    const cfg = rawCfg || {};
    const g = setupHiDpi(canvas, cssW, cssH);
    drawBackdrop(g, cssW, cssH, backdrop);

    const style = String(cfg.crosshair_style || "classic");
    const mainCol = safeColor(cfg.crosshair_color, "#00FF66");
    const dual = Boolean(cfg.crosshair_dual_color);
    const dotCol = dual ? safeColor(cfg.crosshair_dot_color, "#FFFFFF") : mainCol;
    const circleCol = dual ? safeColor(cfg.crosshair_circle_color, mainCol) : mainCol;
    const outerCol = dual ? safeColor(cfg.crosshair_outer_color, mainCol) : mainCol;
    const outCol = safeColor(cfg.crosshair_outline_color, "#000000");
    const shdCol = safeColor(cfg.crosshair_shadow_color, "#000000");
    const outShow = Boolean(cfg.crosshair_outline_show);
    const outTh = Math.max(0.5, num(cfg.crosshair_outline_thickness, 1));
    const shdShow = !isThumb && Boolean(cfg.crosshair_shadow_show);
    const shdX = num(cfg.crosshair_shadow_offset_x, 1);
    const shdY = num(cfg.crosshair_shadow_offset_y, 1);
    const scale = clamp(num(cfg.crosshair_scale, 1), 0.25, 4) * zoom;
    const sx = STRETCH_X[String(cfg.crosshair_stretch_compensate || "none")] || 1;
    const rot = (num(cfg.crosshair_rotation, 0) * Math.PI) / 180;
    const alpha = isThumb ? 1 : clamp(num(cfg.crosshair_alpha, 1), 0.05, 1);
    const offX = isThumb ? 0 : num(cfg.crosshair_offset_x, 0) * zoom;
    const offY = isThumb ? 0 : num(cfg.crosshair_offset_y, 0) * zoom;
    const cap = cfg.crosshair_rounded_caps ? "round" : "butt";

    g.save();
    g.globalAlpha = alpha;
    g.translate(cssW / 2 + offX, cssH / 2 + offY);
    g.scale(scale * sx, scale);
    g.rotate(rot);

    function drawSeg(x1, y1, x2, y2, thickness, color) {
      const th = Math.max(0.6, thickness);
      g.lineCap = cap;
      if (shdShow) {
        g.strokeStyle = shdCol;
        g.lineWidth = th + (outShow ? outTh * 2 : 0);
        g.beginPath();
        g.moveTo(x1 + shdX, y1 + shdY);
        g.lineTo(x2 + shdX, y2 + shdY);
        g.stroke();
      }
      if (outShow) {
        g.strokeStyle = outCol;
        g.lineWidth = th + outTh * 2;
        g.beginPath();
        g.moveTo(x1, y1);
        g.lineTo(x2, y2);
        g.stroke();
      }
      g.strokeStyle = color;
      g.lineWidth = th;
      g.beginPath();
      g.moveTo(x1, y1);
      g.lineTo(x2, y2);
      g.stroke();
    }

    function drawArmGroup(show, lx, ly, th, gx, gy, tStyle, hideB, hideL, hideR, color, extra) {
      if (!show) return;
      const dx = gx + extra;
      const dy = gy + extra;
      if (!tStyle && ly > 0) drawSeg(0, -dy, 0, -(dy + ly), th, color);
      if (!hideB && ly > 0) drawSeg(0, dy, 0, dy + ly, th, color);
      if (!hideL && lx > 0) drawSeg(-dx, 0, -(dx + lx), 0, th, color);
      if (!hideR && lx > 0) drawSeg(dx, 0, dx + lx, 0, th, color);
    }

    if (style === "sniper") {
      const span = isThumb ? 18 : 110;
      const full = cfg.crosshair_sniper_full_lines !== false;
      const sLen = full ? span : 28;
      const th = Math.max(1, num(cfg.crosshair_inner_thickness, 1.5));
      drawSeg(-sLen, 0, sLen, 0, th, mainCol);
      drawSeg(0, -sLen, 0, sLen, th, mainCol);
      const ticks = clamp(Math.round(num(cfg.crosshair_sniper_ticks, 4)), 0, 10);
      const step = Math.max(3, num(cfg.crosshair_sniper_tick_step, 10));
      const tsz = Math.max(1.5, num(cfg.crosshair_sniper_tick_size, 4));
      for (let i = 1; i <= ticks; i++) {
        const d = i * step + dynamicGap * 0.35;
        if (d > sLen) break;
        drawSeg(d, -tsz, d, tsz, 1, mainCol);
        drawSeg(-d, -tsz, -d, tsz, 1, mainCol);
        drawSeg(-tsz, d, tsz, d, 1, mainCol);
        drawSeg(-tsz, -d, tsz, -d, 1, mainCol);
      }
    }

    const showInner =
      style === "classic" || style === "t_shape"
        ? cfg.crosshair_inner_show !== false
        : Boolean(cfg.crosshair_inner_show) && style !== "dot" && style !== "sniper";
    if (showInner) {
      drawArmGroup(
        true,
        num(cfg.crosshair_inner_length_x, 6),
        num(cfg.crosshair_inner_length_y, 6),
        num(cfg.crosshair_inner_thickness, 2),
        num(cfg.crosshair_inner_gap_x, 4),
        num(cfg.crosshair_inner_gap_y, 4),
        Boolean(cfg.crosshair_t_style) || style === "t_shape",
        Boolean(cfg.crosshair_hide_bottom),
        Boolean(cfg.crosshair_hide_left),
        Boolean(cfg.crosshair_hide_right),
        mainCol,
        dynamicGap
      );
    }

    drawArmGroup(
      Boolean(cfg.crosshair_outer_show),
      num(cfg.crosshair_outer_length_x, 4),
      num(cfg.crosshair_outer_length_y, 4),
      num(cfg.crosshair_outer_thickness, 2),
      num(cfg.crosshair_outer_gap_x, 12),
      num(cfg.crosshair_outer_gap_y, 12),
      Boolean(cfg.crosshair_outer_t_style),
      false,
      false,
      false,
      outerCol,
      dynamicGap * 1.35
    );

    if (Boolean(cfg.crosshair_circle_show) || style === "circle" || style === "circle_dot") {
      const rx = Math.max(2, num(cfg.crosshair_circle_radius_x, 12) + dynamicGap);
      const ry = Math.max(2, num(cfg.crosshair_circle_radius_y, 12) + dynamicGap);
      const cth = Math.max(0.8, num(cfg.crosshair_circle_thickness, 1.8));
      const segs = clamp(Math.round(num(cfg.crosshair_circle_segments, 1)), 1, 8);
      const drawArcSet = (ox, oy, width, color) => {
        g.strokeStyle = color;
        g.lineWidth = width;
        if (segs <= 1) {
          g.beginPath();
          g.ellipse(ox, oy, rx, ry, 0, 0, Math.PI * 2);
          g.stroke();
        } else {
          const slice = (Math.PI * 2) / segs;
          const pad = slice * 0.16;
          for (let i = 0; i < segs; i++) {
            g.beginPath();
            g.ellipse(ox, oy, rx, ry, 0, i * slice + pad, (i + 1) * slice - pad);
            g.stroke();
          }
        }
      };
      if (shdShow) drawArcSet(shdX, shdY, cth + (outShow ? outTh * 2 : 0), shdCol);
      if (outShow) drawArcSet(0, 0, cth + outTh * 2, outCol);
      drawArcSet(0, 0, cth, circleCol);
    }

    if (Boolean(cfg.crosshair_diagonal_show) || style === "cross_x") {
      const dl = Math.max(1, num(cfg.crosshair_diagonal_length, 8));
      const dg = Math.max(0, num(cfg.crosshair_diagonal_gap, 4) + dynamicGap);
      const dth = Math.max(0.8, num(cfg.crosshair_diagonal_thickness, 2));
      const s2 = Math.SQRT1_2;
      for (const [dx, dy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) {
        drawSeg(dx * dg * s2, dy * dg * s2, dx * (dg + dl) * s2, dy * (dg + dl) * s2, dth, mainCol);
      }
    }

    if (style === "chevron") {
      const sz = Math.max(3, num(cfg.crosshair_chevron_size, 10));
      const ang = (clamp(num(cfg.crosshair_chevron_angle, 90), 25, 160) * Math.PI) / 360;
      const th = Math.max(1, num(cfg.crosshair_inner_thickness, 2));
      const dx = Math.sin(ang) * sz;
      const dy = Math.cos(ang) * sz;
      drawSeg(-dx, dy + dynamicGap * 0.5, 0, dynamicGap * 0.5, th, mainCol);
      drawSeg(0, dynamicGap * 0.5, dx, dy + dynamicGap * 0.5, th, mainCol);
    }

    if (style === "brackets") {
      const bw = Math.max(4, num(cfg.crosshair_brackets_width, 14) + dynamicGap);
      const bh = Math.max(4, num(cfg.crosshair_brackets_height, 16));
      const hk = Math.max(2, num(cfg.crosshair_brackets_hook, 5));
      const th = Math.max(1, num(cfg.crosshair_inner_thickness, 2));
      drawSeg(-bw, -bh / 2, -bw, bh / 2, th, mainCol);
      drawSeg(-bw, -bh / 2, -bw + hk, -bh / 2, th, mainCol);
      drawSeg(-bw, bh / 2, -bw + hk, bh / 2, th, mainCol);
      drawSeg(bw, -bh / 2, bw, bh / 2, th, mainCol);
      drawSeg(bw, -bh / 2, bw - hk, -bh / 2, th, mainCol);
      drawSeg(bw, bh / 2, bw - hk, bh / 2, th, mainCol);
    }

    if (style === "square") {
      const half = Math.max(3, num(cfg.crosshair_square_size, 14) / 2 + dynamicGap);
      const th = Math.max(1, num(cfg.crosshair_square_thickness, 1.8));
      drawSeg(-half, -half, half, -half, th, mainCol);
      drawSeg(half, -half, half, half, th, mainCol);
      drawSeg(half, half, -half, half, th, mainCol);
      drawSeg(-half, half, -half, -half, th, mainCol);
    }

    if (Boolean(cfg.crosshair_dot_show) || style === "dot" || style === "circle_dot") {
      const ds = Math.max(1.2, num(cfg.crosshair_dot_size, 2.5));
      const shape = String(cfg.crosshair_dot_shape || "circle");
      const drawDot = (ox, oy, rad, color) => {
        g.fillStyle = color;
        g.beginPath();
        if (shape === "square") {
          g.rect(ox - rad, oy - rad, rad * 2, rad * 2);
        } else if (shape === "diamond") {
          g.moveTo(ox, oy - rad * 1.25);
          g.lineTo(ox + rad * 1.25, oy);
          g.lineTo(ox, oy + rad * 1.25);
          g.lineTo(ox - rad * 1.25, oy);
          g.closePath();
        } else {
          g.arc(ox, oy, rad, 0, Math.PI * 2);
        }
        g.fill();
      };
      if (shdShow) drawDot(shdX, shdY, ds + (outShow ? outTh : 0), shdCol);
      if (outShow) drawDot(0, 0, ds + outTh, outCol);
      drawDot(0, 0, ds, dotCol);
    }

    g.restore();
  }

  function drawScalingCanvas(canvas, cfg, displayInfo) {
    const w = clamp(Math.round((canvas.parentElement && canvas.parentElement.clientWidth) || 640), 440, 760);
    const h = 190;
    const g = setupHiDpi(canvas, w, h);
    g.fillStyle = "#0c1017";
    g.fillRect(0, 0, w, h);

    const natW = Math.max(640, num(displayInfo && (displayInfo.native_width || displayInfo.width), 1920));
    const natH = Math.max(480, num(displayInfo && (displayInfo.native_height || displayInfo.height), 1080));
    const change = Boolean(cfg.resolution_change);
    const tgtW = change ? Math.max(640, num(cfg.resolution_width, natW)) : natW;
    const tgtH = change ? Math.max(480, num(cfg.resolution_height, natH)) : natH;
    const mode = String(cfg.scaling_mode || "keep");

    const monH = 128;
    const monW = Math.min(270, Math.round((monH * natW) / natH));
    const mx = Math.round((w - monW) / 2);
    const my = 20;

    g.fillStyle = "#080a0f";
    g.strokeStyle = "rgba(255,255,255,0.18)";
    g.lineWidth = 2;
    roundRect(g, mx, my, monW, monH, 7);
    g.fill();
    g.stroke();

    g.fillStyle = "#1b2230";
    g.fillRect(mx + monW / 2 - 18, my + monH + 2, 36, 10);
    g.fillRect(mx + monW / 2 - 42, my + monH + 11, 84, 3);

    const innerPad = 3;
    const iw = monW - innerPad * 2;
    const ih = monH - innerPad * 2;
    let rw = iw;
    let rh = ih;
    const natAr = natW / natH;
    const tgtAr = tgtW / tgtH;

    if (mode === "stretch") {
      rw = iw;
      rh = ih;
    } else if (mode === "center") {
      rw = clamp((tgtW / natW) * iw, 40, iw);
      rh = clamp((tgtH / natH) * ih, 28, ih);
    } else if (mode === "integer") {
      const k = Math.max(1, Math.min(Math.floor(natW / tgtW), Math.floor(natH / tgtH)));
      rw = clamp(((tgtW * k) / natW) * iw, 40, iw);
      rh = clamp(((tgtH * k) / natH) * ih, 28, ih);
    } else if (mode === "aspect_ratio" || (mode === "keep" && Math.abs(tgtAr - natAr) > 0.02)) {
      if (tgtAr < natAr) {
        rh = ih;
        rw = Math.round(ih * tgtAr);
      } else {
        rw = iw;
        rh = Math.round(iw / tgtAr);
      }
    }

    const rx = mx + innerPad + (iw - rw) / 2;
    const ry = my + innerPad + (ih - rh) / 2;
    g.fillStyle = mode === "stretch" ? "rgba(220, 38, 42, 0.24)" : "rgba(88, 166, 255, 0.18)";
    g.strokeStyle = mode === "stretch" ? "#dc262a" : "#58a6ff";
    g.lineWidth = 1.5;
    roundRect(g, rx, ry, rw, rh, 4);
    g.fill();
    g.stroke();

    const stretched = mode === "stretch" && Math.abs(tgtAr - natAr) > 0.03;
    g.fillStyle = "#f2f4f8";
    g.font = "600 12px 'Cascadia Mono', Consolas, monospace";
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillText(`${tgtW}×${tgtH}`, mx + monW / 2, my + monH / 2 - (stretched ? 8 : 0));
    if (stretched) {
      g.fillStyle = "#f49799";
      g.font = "500 10.5px 'Segoe UI', sans-serif";
      g.fillText("Растянуто без полос", mx + monW / 2, my + monH / 2 + 10);
    }

    g.fillStyle = "#7e889b";
    g.font = "500 10.5px 'Cascadia Mono', Consolas, monospace";
    g.fillText(`Монитор: ${natW}×${natH}`, w / 2, h - 11);
  }

  function drawHudOverlayCanvas(canvas, cfg, configName, schema, liveSample, useLive) {
    const w = clamp(Math.round((canvas.parentElement && canvas.parentElement.clientWidth) || 640), 500, 760);
    const h = 198;
    const g = setupHiDpi(canvas, w, h);
    drawBackdrop(g, w, h, "dark");

    g.strokeStyle = "rgba(255,255,255,0.06)";
    g.lineWidth = 1;
    g.strokeRect(8.5, 8.5, w - 17, h - 17);

    const isDemo = !(useLive && liveSample);
    const m = isDemo ? schema.overlay_sample_metrics : liveSample;
    const units = cfg.overlay_show_units !== false;
    const textCol = safeColor(cfg.overlay_text_color, "#F2F4F8");
    const labelCol = safeColor(cfg.overlay_label_color, "#8E98AB");
    const accCol = safeColor(cfg.overlay_accent_color, "#DC262D");
    const bgCol = safeColor(cfg.overlay_bg_color, "#0D1016");
    const brdCol = safeColor(cfg.overlay_border_color, "#283142");
    const warnTemp = Boolean(cfg.overlay_temp_warnings);
    const tempCol = (t) => (!warnTemp || t == null ? textCol : t >= 85 ? "#FF4D4F" : t >= 75 ? "#F2C464" : textCol);
    const fmt = (v, suf, d) => (v == null || Number.isNaN(Number(v)) ? "Н/Д" : `${Number(v).toFixed(d || 0)}${units ? suf : ""}`);

    const items = [];
    if (cfg.overlay_show_fps) items.push(["FPS", fmt(m.fps, "", 0), accCol]);
    if (cfg.overlay_show_fps_1low) items.push(["1% LOW", fmt(m.fps_1low, "", 0), textCol]);
    if (cfg.overlay_show_frametime) items.push(["FT", fmt(m.frametime_ms, " ms", 1), textCol]);
    if (cfg.overlay_show_gpu_pct) items.push(["GPU", fmt(m.gpu_pct, "%", 0), textCol]);
    if (cfg.overlay_show_gpu_temp) items.push(["GPU T", fmt(m.gpu_temp, "°C", 0), tempCol(m.gpu_temp)]);
    if (cfg.overlay_show_vram) {
      const vt = m.vram_used_mb == null ? "Н/Д" : `${(m.vram_used_mb / 1024).toFixed(1)}${units ? " ГБ" : ""}`;
      items.push(["VRAM", vt, textCol]);
    }
    if (cfg.overlay_show_cpu_pct) items.push(["CPU", fmt(m.cpu_pct, "%", 0), textCol]);
    if (cfg.overlay_show_cpu_temp) items.push(["CPU T", fmt(m.cpu_temp, "°C", 0), tempCol(m.cpu_temp)]);
    if (cfg.overlay_show_ram) {
      const rt = m.ram_used_mb == null ? "Н/Д" : `${(m.ram_used_mb / 1024).toFixed(1)}${units ? " ГБ" : ""}`;
      items.push(["RAM", rt, textCol]);
    }
    if (cfg.overlay_show_disk) items.push(["DSK", fmt(m.disk_pct, "%", 0), textCol]);
    if (cfg.overlay_show_clock) items.push(["TIME", new Date().toTimeString().slice(0, 5), textCol]);
    if (cfg.overlay_show_session_time) items.push(["SES", "03:04", textCol]);
    if (items.length === 0) items.push(["HUD", "Пусто", labelCol]);

    const layout = String(cfg.overlay_layout || "horizontal");
    const fs = clamp(num(cfg.overlay_font_size, 11) * clamp(num(cfg.overlay_scale, 1), 0.7, 1.4), 8.5, 14);
    const padX = 11;
    const padY = 8;
    const barW = cfg.overlay_show_accent_bar ? 3 : 0;
    const hasHdr = Boolean(cfg.overlay_show_config_name && configName);
    const hdrH = hasHdr ? fs + 5 : 0;
    const hasGraph = Boolean(cfg.overlay_show_graph);
    const graphH = hasGraph ? 24 : 0;
    const cellW = Math.round(fs * 5.2);
    const rowH = Math.round(fs * 2.15);

    let cols = items.length;
    let rows = 1;
    if (layout === "vertical") {
      cols = 1;
      rows = items.length;
    } else if (layout === "grid") {
      cols = Math.min(4, Math.max(2, Math.ceil(Math.sqrt(items.length))));
      rows = Math.ceil(items.length / cols);
    } else {
      cols = Math.min(items.length, Math.max(1, Math.floor((w - 50) / cellW)));
      rows = Math.ceil(items.length / cols);
    }

    const boxW = clamp(cols * cellW + padX * 2 + barW, 96, w - 28);
    const boxH = clamp(rows * rowH + padY * 2 + hdrH + graphH, 34, h - 28);
    const pos = String(cfg.overlay_position || "top_right");
    const mx = clamp(num(cfg.overlay_margin_x, 16) * 0.65, 12, 60);
    const my = clamp(num(cfg.overlay_margin_y, 16) * 0.65, 12, 48);

    let ox = mx;
    if (pos.endsWith("center")) ox = (w - boxW) / 2;
    else if (pos.endsWith("right")) ox = w - boxW - mx;
    let oy = my;
    if (pos.startsWith("bottom")) oy = h - boxH - my;

    const rad = clamp(num(cfg.overlay_corner_radius, 8), 0, 16);
    const op = clamp(num(cfg.overlay_opacity, 0.86), 0.15, 1);

    g.fillStyle = hexToRgba(bgCol, op);
    roundRect(g, ox, oy, boxW, boxH, rad);
    g.fill();

    if (cfg.overlay_border_show !== false) {
      g.strokeStyle = hexToRgba(brdCol, 0.9);
      g.lineWidth = 1;
      roundRect(g, ox + 0.5, oy + 0.5, boxW - 1, boxH - 1, rad);
      g.stroke();
    }

    if (barW > 0) {
      g.fillStyle = accCol;
      roundRect(g, ox + 1, oy + 6, barW, Math.max(12, boxH - 12), 2);
      g.fill();
    }

    let cy = oy + padY;
    const cx0 = ox + padX + barW;
    if (hasHdr) {
      g.fillStyle = labelCol;
      g.font = `600 ${Math.max(8, fs - 2)}px 'Cascadia Mono', Consolas, monospace`;
      g.textAlign = "left";
      g.textBaseline = "top";
      g.fillText(String(configName).slice(0, 28), cx0, cy);
      cy += hdrH;
    }

    const actualCellW = (boxW - padX * 2 - barW) / cols;
    items.forEach(([lbl, val, col], idx) => {
      const c = idx % cols;
      const r = Math.floor(idx / cols);
      const x = cx0 + c * actualCellW;
      const y = cy + r * rowH;
      if (y + rowH > oy + boxH - graphH + 2) return;
      g.textAlign = "left";
      g.textBaseline = "top";
      g.fillStyle = labelCol;
      g.font = `600 ${Math.max(7.5, fs - 2.6)}px 'Segoe UI', sans-serif`;
      g.fillText(lbl, x, y);
      g.fillStyle = col;
      g.font = `700 ${fs}px 'Cascadia Mono', Consolas, monospace`;
      g.fillText(val, x, y + Math.max(9, fs - 0.5));
    });

    if (hasGraph) {
      const hist = schema.overlay_sample_history || [];
      if (hist.length > 1) {
        const gx = cx0;
        const gy = oy + boxH - graphH - 3;
        const gw = boxW - padX * 2 - barW;
        const gh = graphH - 4;
        const lo = Math.min(...hist) * 0.92;
        const hi = Math.max(...hist) * 1.05;
        g.strokeStyle = isDemo ? accCol : "rgba(132,142,162,0.5)";
        g.lineWidth = 1.5;
        g.beginPath();
        hist.forEach((v, i) => {
          const px = gx + (i / (hist.length - 1)) * gw;
          const py = gy + gh - ((v - lo) / Math.max(1, hi - lo)) * gh;
          if (i === 0) g.moveTo(px, py);
          else g.lineTo(px, py);
        });
        g.stroke();
      }
    }
  }

  function roundRect(g, x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    g.beginPath();
    g.moveTo(x + rr, y);
    g.arcTo(x + w, y, x + w, y + h, rr);
    g.arcTo(x + w, y + h, x, y + h, rr);
    g.arcTo(x, y + h, x, y, rr);
    g.arcTo(x, y, x + w, y, rr);
    g.closePath();
  }

  function setRangePct(input) {
    const min = num(input.min, 0);
    const max = num(input.max, 100);
    const val = num(input.value, min);
    const pct = max === min ? 0 : ((val - min) / (max - min)) * 100;
    input.style.setProperty("--pct", `${clamp(pct, 0, 100)}%`);
  }

  function keyEventToHotkey(e) {
    const mods = [];
    if (e.ctrlKey) mods.push("CTRL");
    if (e.altKey) mods.push("ALT");
    if (e.shiftKey) mods.push("SHIFT");
    const code = e.code || "";
    if (["ControlLeft", "ControlRight", "AltLeft", "AltRight", "ShiftLeft", "ShiftRight", "MetaLeft", "MetaRight"].includes(code)) {
      return "";
    }
    let key = "";
    if (code.startsWith("Key")) key = code.slice(3);
    else if (code.startsWith("Digit")) key = code.slice(5);
    else if (/^F\d{1,2}$/.test(code)) key = code;
    else if (code === "Space") key = "SPACE";
    else if (code === "Enter") key = "ENTER";
    else if (code === "Tab") key = "TAB";
    else if (code === "Backspace") key = "BACKSPACE";
    else if (code === "Delete") key = "DELETE";
    else if (code === "Insert") key = "INSERT";
    else if (code === "Home") key = "HOME";
    else if (code === "End") key = "END";
    else if (code === "PageUp") key = "PGUP";
    else if (code === "PageDown") key = "PGDN";
    else if (code.startsWith("Arrow")) key = code.slice(5).toUpperCase();
    else if (code.startsWith("Numpad")) key = "NUM" + code.slice(6).toUpperCase();
    else key = String(e.key || "").toUpperCase();
    if (!key) return "";
    return [...mods, key].join("+");
  }

  function buildFieldControl(ctx, spec, onLiveChange) {
    const { el, state, openDropdown, icon } = ctx;
    const vals = state.cfgDoc.values;
    const cur = vals[spec.key] !== undefined ? vals[spec.key] : spec.default;

    if (spec.kind === "bool") {
      const sw = el("button", {
        type: "button",
        className: `switch${cur ? " on" : ""}`,
        role: "switch",
        "aria-checked": cur ? "true" : "false",
      });
      sw.addEventListener("click", () => {
        const next = !Boolean(state.cfgDoc.values[spec.key]);
        state.cfgDoc.values[spec.key] = next;
        sw.classList.toggle("on", next);
        sw.setAttribute("aria-checked", next ? "true" : "false");
        ctx.markCfgDirty();
        if (onLiveChange) onLiveChange(spec.key, next);
      });
      return el("div", { className: "field-row field-row-inline" }, [
        el("div", { className: "setting-copy" }, [
          el("span", { className: "field-label", text: spec.label }),
          spec.description ? el("span", { className: "field-hint", text: spec.description }) : null,
        ]),
        sw,
      ]);
    }

    if (spec.kind === "choice") {
      const findLabel = (v) => {
        const hit = (spec.choices || []).find((c) => String(c.value) === String(v));
        return hit ? hit.label : String(v);
      };
      const lblSpan = el("span", { text: findLabel(cur) });
      const trig = el("button", { type: "button", className: "dd-trigger dd-trigger-sm dd-trigger-full" }, [
        lblSpan,
        el("span", { className: "dd-caret", html: icon("chevron", 13) }),
      ]);
      trig.addEventListener("click", () => {
        const items = (spec.choices || []).map((c) => ({ value: c.value, label: c.label }));
        openDropdown(trig, items, state.cfgDoc.values[spec.key], (picked) => {
          state.cfgDoc.values[spec.key] = picked;
          lblSpan.textContent = findLabel(picked);
          ctx.markCfgDirty();
          if (onLiveChange) onLiveChange(spec.key, picked);
        });
      });
      return el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: spec.label }),
        trig,
        spec.description ? el("span", { className: "field-hint", text: spec.description }) : null,
      ]);
    }

    if (spec.kind === "color") {
      const hex = safeColor(cur, safeColor(spec.default, "#00FF66"));
      const picker = el("input", { type: "color", className: "color-swatch-input", value: hex });
      const txt = el("input", { type: "text", className: "z-input z-input-sm mono", value: hex, maxlength: 7 });
      const apply = (nv) => {
        const clean = nv.trim().toUpperCase();
        if (/^#[0-9A-F]{6}$/.test(clean)) {
          state.cfgDoc.values[spec.key] = clean;
          picker.value = clean;
          txt.value = clean;
          ctx.markCfgDirty();
          if (onLiveChange) onLiveChange(spec.key, clean);
        }
      };
      picker.addEventListener("input", () => apply(picker.value));
      txt.addEventListener("change", () => apply(txt.value));
      return el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: spec.label }),
        el("div", { className: "color-field" }, [picker, txt]),
      ]);
    }

    if ((spec.kind === "int" || spec.kind === "float") && spec.min_val !== null && spec.max_val !== null) {
      const step = spec.step || (spec.kind === "float" ? 0.05 : 1);
      const dec = spec.kind === "float" ? (String(step).includes(".") ? String(step).split(".")[1].length : 2) : 0;
      const fmtVal = (v) => (dec > 0 ? Number(v).toFixed(dec) : String(Math.round(Number(v))));
      const valEl = el("span", { className: "field-val mono", text: fmtVal(cur) });
      const span = num(spec.max_val, 100) - num(spec.min_val, 0);
      if (span <= 2500) {
        const slider = el("input", {
          type: "range",
          className: "z-range",
          min: String(spec.min_val),
          max: String(spec.max_val),
          step: String(step),
          value: String(cur),
        });
        setRangePct(slider);
        slider.addEventListener("input", () => {
          setRangePct(slider);
          const parsed = spec.kind === "float" ? parseFloat(slider.value) : parseInt(slider.value, 10);
          if (Number.isNaN(parsed)) return;
          if (state.cfgDoc.values[spec.key] === parsed) return;
          state.cfgDoc.values[spec.key] = parsed;
          valEl.textContent = fmtVal(parsed);
          ctx.markCfgDirty();
          if (onLiveChange) onLiveChange(spec.key, parsed);
        });
        return el("div", { className: "field-row" }, [
          el("div", { className: "field-label-row" }, [
            el("span", { className: "field-label", text: spec.label }),
            valEl,
          ]),
          slider,
          spec.description ? el("span", { className: "field-hint", text: spec.description }) : null,
        ]);
      }
      const inp = el("input", {
        type: "number",
        className: "z-input z-input-sm mono",
        min: String(spec.min_val),
        max: String(spec.max_val),
        step: String(step),
        value: String(cur),
      });
      inp.addEventListener("input", () => {
        const parsed = spec.kind === "float" ? parseFloat(inp.value) : parseInt(inp.value, 10);
        if (Number.isNaN(parsed)) return;
        state.cfgDoc.values[spec.key] = clamp(parsed, spec.min_val, spec.max_val);
        ctx.markCfgDirty();
        if (onLiveChange) onLiveChange(spec.key, state.cfgDoc.values[spec.key]);
      });
      return el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: spec.label }),
        inp,
        spec.description ? el("span", { className: "field-hint", text: spec.description }) : null,
      ]);
    }

    const isMono = /args|env|command|process|apps|hotkey|affinity|script|exec/i.test(spec.key);
    const inp = el("input", {
      type: "text",
      className: `z-input z-input-sm${isMono ? " mono" : ""}`,
      value: String(cur ?? ""),
    });
    inp.addEventListener("input", () => {
      state.cfgDoc.values[spec.key] = inp.value;
      ctx.markCfgDirty();
      if (onLiveChange) onLiveChange(spec.key, inp.value);
    });
    return el("div", { className: "field-row" }, [
      el("span", { className: "field-label", text: spec.label }),
      inp,
      spec.description ? el("span", { className: "field-hint", text: spec.description }) : null,
    ]);
  }

  function updateColorStrip(strip, vals) {
    const gamma = clamp(num(vals.gamma, 1), 0.4, 2.6);
    const bright = clamp(1 + num(vals.brightness, 0) / 110, 0.35, 1.9);
    const contr = clamp(num(vals.contrast, 1), 0.4, 2.0);
    const vib = clamp(num(vals.digital_vibrance, 50) / 50, 0, 2.2);
    const base = ["#1c222d", "#4c5a70", "#c93b3f", "#38a169", "#3b82f6", "#d69e2e"];
    strip.innerHTML = "";
    strip.style.filter = `brightness(${(bright * Math.pow(gamma, 0.45)).toFixed(2)}) contrast(${contr.toFixed(2)}) saturate(${vib.toFixed(2)})`;
    base.forEach((hex) => {
      const box = document.createElement("div");
      box.style.background = hex;
      strip.appendChild(box);
    });
  }

  function renderConfigsView(ctx, root) {
    const { el, state, api, toast, icon, openModal, closeModal, confirmModal } = ctx;
    const schema = state.schema;
    const fieldMap = {};
    (schema.fields || []).forEach((f) => { fieldMap[f.key] = f; });

    let ref = root._cfgRef;
    if (!ref || !root.contains(ref.shell)) {
      root.innerHTML = "";
      const shell = el("div", { className: "cfg-shell" });
      const listPane = el("aside", { className: "cfg-list-pane" });
      const countPill = el("span", { className: "count-pill mono", text: String(state.configs.length) });
      const searchInp = el("input", {
        type: "text",
        id: "cfg-search-input",
        placeholder: "Поиск конфига...",
        value: state.cfgSearch || "",
      });
      const clearBtn = el("button", {
        type: "button",
        className: `search-clear${state.cfgSearch ? "" : " hidden"}`,
        html: icon("x", 13),
        "aria-label": "Очистить поиск",
      });
      const listScroll = el("div", { className: "cfg-list-scroll" });
      const mainPane = el("div", { className: "cfg-main-pane" });

      const btnNew = el("button", { type: "button", className: "btn btn-accent btn-sm" }, [
        el("span", { className: "nav-icon", html: icon("plus", 14) }),
        el("span", { text: "Новый" }),
      ]);
      btnNew.addEventListener("click", () => openCreateConfigModal(ctx, false));

      const btnPreset = el("button", { type: "button", className: "btn btn-subtle btn-sm", text: "Пресет" });
      btnPreset.addEventListener("click", () => openCreateConfigModal(ctx, true));

      const btnImport = el("button", { type: "button", className: "btn btn-subtle btn-icon-sm", html: icon("upload", 14), title: "Импортировать .Vconf" });
      btnImport.addEventListener("click", async () => {
        const res = await api("config_import", {});
        if (!res || res.cancelled) return;
        state.configs = res.configs;
        state.counts = res.counts;
        state.cfgSelected = res.name;
        state.cfgDoc = res.config;
        state.cfgDirty = false;
        ctx.syncSidebarCounts();
        toast(`Конфиг «${res.name}» импортирован`, "ok");
        renderConfigsView(ctx, root);
      });

      listPane.appendChild(
        el("div", { className: "cfg-list-top" }, [
          el("h2", { className: "cfg-list-title" }, [
            el("span", { text: "Конфиги" }),
            countPill,
          ]),
          el("div", { className: "search-box search-box-sm" }, [
            el("span", { className: "search-ico", html: icon("search", 13) }),
            searchInp,
            clearBtn,
          ]),
          el("div", { className: "cfg-list-btns" }, [btnNew, btnPreset, btnImport]),
        ])
      );
      listPane.appendChild(listScroll);
      shell.appendChild(listPane);
      shell.appendChild(mainPane);
      root.appendChild(shell);

      ref = { shell, listPane, countPill, searchInp, clearBtn, listScroll, mainPane, listSig: "", docName: null, mode: null, tab: null, header: null, tabRow: null, body: null, empty: false };
      ref.fillList = (force) => {
        ref.countPill.textContent = String(state.configs.length);
        const q = (state.cfgSearch || "").trim().toLowerCase();
        const filtered = state.configs.filter((c) => {
          if (!q) return true;
          return c.name.toLowerCase().includes(q) || (c.description || "").toLowerCase().includes(q);
        });
        const sig = `${q}||${state.cfgSelected}||${state.cfgDirty ? 1 : 0}||` + filtered.map((c) => `${c.name}:${c.override_count || 0}:${c.crosshair_count || 0}:${c.macro_count || 0}`).join("|");
        if (!force && sig === ref.listSig) return;
        ref.listSig = sig;
        const prevTop = ref.listScroll.scrollTop;
        ref.listScroll.innerHTML = "";
        if (!filtered.length) {
          ref.listScroll.appendChild(el("div", { className: "field-hint", style: "padding:16px 8px;text-align:center;", text: "Ничего не найдено" }));
          return;
        }
        filtered.forEach((c) => {
          const active = state.cfgSelected === c.name;
          const btn = el("button", { type: "button", className: `cfg-item${active ? " active" : ""}` }, [
            el("div", { className: "cfg-item-row" }, [
              el("span", { className: "cfg-item-name", text: c.name }),
              active && state.cfgDirty ? el("span", { className: "dirty-dot", title: "Есть несохранённые изменения" }) : null,
            ]),
            el("div", { className: "cfg-item-sub" }, [
              el("span", { className: "cfg-tag mono", text: `${c.override_count || 0} пар.` }),
              c.crosshair_count ? el("span", { className: "cfg-tag", text: `прицелы: ${c.crosshair_count}` }) : null,
              c.macro_count ? el("span", { className: "cfg-tag", text: `макросы: ${c.macro_count}` }) : null,
            ]),
          ]);
          btn.addEventListener("click", () => {
            if (state.cfgSelected === c.name) return;
            if (state.cfgDirty) {
              confirmModal(
                "Несохранённые изменения",
                `В конфиге «${state.cfgSelected}» есть несохранённые правки. Переключиться без сохранения?`,
                "Переключить",
                () => ctx.selectConfig(c.name)
              );
            } else {
              ctx.selectConfig(c.name);
            }
          });
          ref.listScroll.appendChild(btn);
        });
        ref.listScroll.scrollTop = prevTop;
      };

      searchInp.addEventListener("input", () => {
        state.cfgSearch = searchInp.value;
        clearBtn.classList.toggle("hidden", !state.cfgSearch);
        ref.fillList(false);
      });
      clearBtn.addEventListener("click", () => {
        state.cfgSearch = "";
        searchInp.value = "";
        clearBtn.classList.add("hidden");
        ref.fillList(false);
        searchInp.focus();
      });
      root._cfgRef = ref;
    }

    if (ref.searchInp.value !== (state.cfgSearch || "") && document.activeElement !== ref.searchInp) {
      ref.searchInp.value = state.cfgSearch || "";
    }
    ref.clearBtn.classList.toggle("hidden", !state.cfgSearch);
    ref.fillList(false);

    const mainPane = ref.mainPane;
    if (!state.cfgDoc) {
      if (!ref.empty) {
        mainPane.innerHTML = "";
        mainPane.appendChild(
          el("div", { className: "view-scroll" }, [
            el("div", { className: "empty-card" }, [
              el("div", { className: "empty-ico", html: icon("sliders", 20) }),
              el("h3", { className: "empty-title", text: "Выберите или создайте конфиг" }),
              el("p", { className: "empty-desc", text: "Каждый профиль сохраняется как обычный текстовый файл .Vconf, который можно редактировать визуально и строками." }),
              el("div", { className: "empty-actions" }, [
                el("button", { type: "button", className: "btn btn-accent", text: "Создать конфиг", onClick: () => openCreateConfigModal(ctx, false) }),
                el("button", { type: "button", className: "btn btn-subtle", text: "Из пресета", onClick: () => openCreateConfigModal(ctx, true) }),
              ]),
            ]),
          ])
        );
        ref.empty = true;
        ref.docName = null;
        ref.mode = null;
        ref.tab = null;
        ref.header = null;
        ref.tabRow = null;
        ref.body = null;
      }
      return;
    }
    ref.empty = false;

    const prevSameDoc = ref.docName === state.cfgDoc.name;
    const prevSameMode = ref.mode === state.cfgMode;
    const prevSameTab = ref.tab === (state.cfgTab || "display");
    const prevBodyScroll = ref.body && prevSameDoc && prevSameMode && prevSameTab ? ref.body.scrollTop : 0;
    const isTabOrDocSwitch = !(prevSameDoc && prevSameMode && prevSameTab) && ref.docName !== null;

    const secsAll = schema.sections || [];
    const prevTabIdx = secsAll.findIndex((s) => s.id === ref.tab);
    const nextTabIdx = secsAll.findIndex((s) => s.id === (state.cfgTab || "display"));
    const switchCls = !isTabOrDocSwitch
      ? ""
      : (prevSameDoc && prevSameMode && prevTabIdx !== -1 && nextTabIdx !== -1 && prevTabIdx !== nextTabIdx)
        ? (nextTabIdx > prevTabIdx ? " is-switching-next" : " is-switching-prev")
        : " is-switching";

    if (prevSameDoc && prevSameMode && ref.header && ref.body && state.cfgMode === "visual") {
      if (ref.tabRow) {
        const tabBtns = ref.tabRow.querySelectorAll(":scope > .chip");
        tabBtns.forEach((btn, idx) => {
          btn.classList.toggle("active", secsAll[idx] && secsAll[idx].id === (state.cfgTab || "display"));
        });
        if (ctx.syncGlider) ctx.syncGlider(ref.tabRow, ".chip.active", "chip-glider", false);
      }
      const dBadge = ref.header.querySelector("#cfg-dirty-badge");
      if (dBadge) dBadge.classList.toggle("hidden", !state.cfgDirty);
      const nextBody = el("div", { className: `cfg-body-scroll${switchCls}` });
      const tab = state.cfgTab || "display";
      if (tab === "display") renderDisplayTab(ctx, nextBody, state.cfgDoc, fieldMap, root);
      else if (tab === "color") renderColorTab(ctx, nextBody, state.cfgDoc, fieldMap, root);
      else if (tab === "crosshair") renderCrosshairTab(ctx, nextBody, state.cfgDoc, fieldMap, root);
      else if (tab === "macros") renderMacrosTab(ctx, nextBody, state.cfgDoc, fieldMap, root);
      else if (tab === "overlay") renderOverlayTab(ctx, nextBody, state.cfgDoc, fieldMap, root);
      else renderGenericTab(ctx, nextBody, state.cfgDoc, tab, root);
      ref.body.replaceWith(nextBody);
      ref.body = nextBody;
      ref.tab = tab;
      if (prevBodyScroll > 0) nextBody.scrollTop = prevBodyScroll;
      return;
    }

    const doc = state.cfgDoc;
    const dirtyBadge = el("span", {
      id: "cfg-dirty-badge",
      className: `cfg-dirty-label${state.cfgDirty ? "" : " hidden"}`,
      text: "Не сохранено",
    });

    const modeSwitch = el("div", { className: "seg-group seg-text-group" }, [
      el("button", {
        type: "button",
        className: `seg-text-btn${state.cfgMode === "visual" ? " active" : ""}`,
        text: "Визуальный",
        onClick: async () => {
          if (state.cfgMode === "visual") return;
          const res = await api("config_parse", { raw_text: doc.raw_text });
          if (!res) return;
          doc.values = res.values;
          doc.extra_lines = res.extra_lines;
          doc.diagnostics = res.diagnostics;
          doc.crosshairs = res.crosshairs;
          doc.macros = res.macros;
          doc.summary = res.summary;
          doc.override_count = res.override_count;
          state.cfgMode = "visual";
          renderConfigsView(ctx, root);
        },
      }),
      el("button", {
        type: "button",
        className: `seg-text-btn${state.cfgMode === "text" ? " active" : ""}`,
        text: "Текст .Vconf",
        onClick: async () => {
          if (state.cfgMode === "text") return;
          const res = await api("config_serialize", {
            values: doc.values,
            extra_lines: doc.extra_lines,
            crosshairs: doc.crosshairs,
            macros: doc.macros,
          });
          if (!res) return;
          doc.raw_text = res.raw_text;
          doc.extra_lines = res.extra_lines;
          doc.diagnostics = res.diagnostics;
          state.cfgMode = "text";
          renderConfigsView(ctx, root);
        },
      }),
    ]);

    const btnSave = el("button", { type: "button", className: "btn btn-accent btn-sm", onClick: () => ctx.saveCurrentConfig(false) }, [
      el("span", { className: "nav-icon", html: icon("check", 14) }),
      el("span", { text: "Сохранить" }),
    ]);

    const btnApplyNow = el("button", {
      type: "button",
      className: "btn btn-subtle btn-sm",
      title: "Применить профиль без запуска игры",
      onClick: async () => {
        if (state.cfgDirty) {
          const ok = await ctx.saveCurrentConfig(true);
          if (!ok) return;
        }
        const res = await api("config_apply_standalone", { config_name: doc.name });
        if (res) {
          state.activeSession = res.active_session;
          ctx.syncSessionCard();
          toast(`Применён профиль «${doc.name}»`, "ok");
        }
      },
    }, [
      el("span", { className: "nav-icon", html: icon("play", 12) }),
      el("span", { text: "Применить" }),
    ]);

    const btnMore = el("button", { type: "button", className: "btn btn-subtle btn-icon-sm", html: icon("more", 15), title: "Действия с конфигом" });
    btnMore.addEventListener("click", (e) => {
      const rect = btnMore.getBoundingClientRect();
      ctx.openContextMenu(rect.right - 200, rect.bottom + 6, [
        { label: "Открыть файл в системе", ico: "external", action: () => api("open_target", { kind: "config_file", name: doc.name }) },
        { label: "Дублировать", ico: "copy", action: () => openPromptModal(ctx, "Дублировать конфиг", "Имя копии", `${doc.name}_copy`, async (nv) => {
          const res = await api("config_duplicate", { source_name: doc.name, new_name: nv });
          if (!res) return;
          state.configs = res.configs;
          state.counts = res.counts;
          state.cfgSelected = res.name;
          state.cfgDoc = res.config;
          state.cfgDirty = false;
          ctx.syncSidebarCounts();
          toast(`Создана копия «${res.name}»`, "ok");
          renderConfigsView(ctx, root);
        }) },
        { label: "Переименовать", ico: "edit", action: () => openPromptModal(ctx, "Переименовать конфиг", "Новое имя", doc.name, async (nv) => {
          const res = await api("config_rename", { old_name: doc.name, new_name: nv });
          if (!res) return;
          state.configs = res.configs;
          state.cfgSelected = res.name;
          state.cfgDoc = res.config;
          state.cfgDirty = false;
          ctx.refreshGames();
          toast(`Переименовано в «${res.name}»`, "ok");
          renderConfigsView(ctx, root);
        }) },
        { label: "Экспортировать .Vconf...", ico: "download", action: async () => {
          const res = await api("config_export", { name: doc.name });
          if (res && !res.cancelled) toast("Конфиг экспортирован", "ok");
        } },
        { sep: true },
        { label: "Удалить конфиг", ico: "trash", danger: true, action: () => confirmModal(
          "Удалить конфиг",
          `Удалить файл «${doc.name}.Vconf»? Игры, использующие его, перейдут в режим без конфига.`,
          "Удалить",
          async () => {
            const res = await api("config_delete", { name: doc.name });
            if (!res) return;
            state.configs = res.configs;
            state.counts = res.counts;
            state.cfgDirty = false;
            state.cfgSelected = state.configs[0] ? state.configs[0].name : "";
            state.cfgDoc = state.cfgSelected ? await api("config_load", { name: state.cfgSelected }) : null;
            ctx.syncSidebarCounts();
            ctx.refreshGames();
            toast("Конфиг удалён", "ok");
            renderConfigsView(ctx, root);
          }
        ) },
      ]);
      e.stopPropagation();
    });

    const header = el("div", { className: "cfg-header" }, [
      el("div", { className: "cfg-header-top" }, [
        el("div", { className: "cfg-title-block" }, [
          el("h2", { text: doc.name }),
          el("span", { className: "cfg-ext mono", text: ".Vconf" }),
          dirtyBadge,
        ]),
        el("div", { className: "head-actions" }, [modeSwitch, btnApplyNow, btnMore, btnSave]),
      ]),
    ]);

    let tabRow = null;
    if (state.cfgMode === "visual") {
      tabRow = el("div", { className: "chip-row" });
      (schema.sections || []).forEach((sec) => {
        tabRow.appendChild(
          el("button", {
            type: "button",
            className: `chip chip-sm${state.cfgTab === sec.id ? " active" : ""}`,
            text: sec.label,
            onClick: () => {
              if (state.cfgTab === sec.id) return;
              state.cfgTab = sec.id;
              renderConfigsView(ctx, root);
            },
          })
        );
      });
      header.appendChild(tabRow);
    }

    const body = el("div", { className: `cfg-body-scroll${isTabOrDocSwitch ? " is-switching" : ""}` });

    if (state.cfgMode === "text") {
      renderTextEditor(ctx, body, doc);
    } else {
      const tab = state.cfgTab || "display";
      if (tab === "display") renderDisplayTab(ctx, body, doc, fieldMap, root);
      else if (tab === "color") renderColorTab(ctx, body, doc, fieldMap, root);
      else if (tab === "crosshair") renderCrosshairTab(ctx, body, doc, fieldMap, root);
      else if (tab === "macros") renderMacrosTab(ctx, body, doc, fieldMap, root);
      else if (tab === "overlay") renderOverlayTab(ctx, body, doc, fieldMap, root);
      else renderGenericTab(ctx, body, doc, tab, root);
    }

    mainPane.replaceChildren(header, body);
    ref.header = header;
    ref.tabRow = tabRow;
    ref.body = body;
    ref.docName = doc.name;
    ref.mode = state.cfgMode;
    ref.tab = state.cfgTab || "display";
    if (prevBodyScroll > 0) body.scrollTop = prevBodyScroll;
    if (ctx.syncGlider) {
      requestAnimationFrame(() => {
        if (tabRow && tabRow.isConnected) ctx.syncGlider(tabRow, ".chip.active", "chip-glider", true);
        if (modeSwitch && modeSwitch.isConnected) ctx.syncGlider(modeSwitch, ".seg-text-btn.active", "seg-glider", true);
      });
    }
  }

  function renderDisplayTab(ctx, body, doc, fieldMap, root) {
    const { el, state, api, toast } = ctx;
    const schema = state.schema;
    const canvas = el("canvas");
    const redraw = () => drawScalingCanvas(canvas, doc.values, state.displayInfo);

    const btnModes = el("button", {
      type: "button",
      className: "btn btn-subtle btn-sm",
      text: "Режимы монитора",
      onClick: () => openDisplayModesModal(ctx, () => renderConfigsView(ctx, root)),
    });
    const btnIgpu = el("button", {
      type: "button",
      className: "btn btn-subtle btn-sm",
      text: "Для встройки 4:3",
      onClick: async () => {
        const res = await api("display_suggest_igpu", {});
        if (!res) return;
        doc.values.resolution_change = true;
        doc.values.resolution_width = res.width;
        doc.values.resolution_height = res.height;
        if (res.refresh) doc.values.refresh_rate = res.refresh;
        doc.values.scaling_mode = "stretch";
        doc.values.scaling_performer = "gpu";
        doc.values.override_scaling_mode = true;
        doc.values.igpu_stretch_mode = "auto";
        ctx.markCfgDirty();
        toast(`Подобрано ${res.width}×${res.height} (растяг iGPU)`, "ok");
        renderConfigsView(ctx, root);
      },
    });
    const btnTest = el("button", {
      type: "button",
      className: "btn btn-subtle btn-sm",
      text: "Тест 5 сек",
      onClick: async () => {
        const res = await api("display_preview_5s", { values: doc.values });
        if (res) toast(res.message || "Запущен 5-секундный тест с автовозвратом", "ok");
      },
    });

    const previewCard = el("div", { className: "panel-card" }, [
      el("div", { className: "panel-head" }, [
        el("div", {}, [
          el("h3", { className: "panel-title", text: "Масштабирование и растяг экрана" }),
          el("p", {
            className: "panel-desc",
            text: state.displayInfo && state.displayInfo.adapter_name
              ? `${state.displayInfo.adapter_name}${state.displayInfo.is_igpu ? " (iGPU)" : ""}`
              : "Поддерживаются режимы NVIDIA/GPU и принудительный растяг CCD на ноутбуках со встройкой",
          }),
        ]),
        el("div", { className: "head-actions" }, [btnIgpu, btnModes, btnTest]),
      ]),
      el("div", { className: "preview-stage" }, [
        canvas,
        el("span", { className: "preview-caption", text: "Предпросмотр игрового экрана" }),
      ]),
    ]);

    const scaleRow = el("div", { className: "chip-row" });
    Object.entries(schema.scaling_mode_labels || {}).forEach(([val, lbl]) => {
      scaleRow.appendChild(
        el("button", {
          type: "button",
          className: `chip chip-sm${doc.values.scaling_mode === val ? " active" : ""}`,
          text: lbl,
          onClick: () => {
            doc.values.scaling_mode = val;
            ctx.markCfgDirty();
            renderConfigsView(ctx, root);
          },
        })
      );
    });
    previewCard.appendChild(scaleRow);

    const resRow = el("div", { className: "chip-row" });
    (schema.resolution_presets || []).forEach((rp) => {
      const isCur = Boolean(doc.values.resolution_change) && Number(doc.values.resolution_width) === rp.width && Number(doc.values.resolution_height) === rp.height;
      resRow.appendChild(
        el("button", {
          type: "button",
          className: `chip chip-sm mono${isCur ? " active" : ""}`,
          text: `${rp.width}×${rp.height}`,
          title: rp.label,
          onClick: () => {
            doc.values.resolution_change = true;
            doc.values.resolution_width = rp.width;
            doc.values.resolution_height = rp.height;
            ctx.markCfgDirty();
            renderConfigsView(ctx, root);
          },
        })
      );
    });
    previewCard.appendChild(el("div", { className: "field-hint", text: "Быстрый выбор разрешения:" }));
    previewCard.appendChild(resRow);
    body.appendChild(previewCard);
    redraw();

    const grid = el("div", { className: "field-grid" });
    (schema.fields || [])
      .filter((f) => f.section === "display")
      .forEach((spec) => grid.appendChild(buildFieldControl(ctx, spec, redraw)));
    body.appendChild(el("div", { className: "panel-card" }, [
      el("h3", { className: "panel-title", text: "Параметры дисплея" }),
      grid,
    ]));
  }

  function renderColorTab(ctx, body, doc, fieldMap, root) {
    const { el, state } = ctx;
    const strip = el("div", { className: "color-preview-strip" });
    updateColorStrip(strip, doc.values);

    const presetRow = el("div", { className: "chip-row" });
    Object.entries(state.schema.color_presets || {}).forEach(([name, patch]) => {
      presetRow.appendChild(
        el("button", {
          type: "button",
          className: "chip chip-sm",
          text: name,
          onClick: () => {
            doc.values.gamma_enabled = name !== "Стандарт";
            Object.assign(doc.values, patch);
            ctx.markCfgDirty();
            renderConfigsView(ctx, root);
          },
        })
      );
    });

    const grid = el("div", { className: "field-grid" });
    (state.schema.fields || [])
      .filter((f) => f.section === "color")
      .forEach((spec) => grid.appendChild(buildFieldControl(ctx, spec, () => updateColorStrip(strip, doc.values))));

    body.appendChild(el("div", { className: "panel-card" }, [
      el("div", { className: "panel-head" }, [
        el("div", {}, [
          el("h3", { className: "panel-title", text: "Цветовые профили" }),
          el("p", { className: "panel-desc", text: "Оценочная полоса тонов; гамма и насыщенность применяются к дисплею при запуске игры." }),
        ]),
      ]),
      presetRow,
      strip,
      grid,
    ]));
  }

  function renderCrosshairTab(ctx, body, doc, fieldMap, root) {
    const { el, state, api, toast, icon } = ctx;
    const schema = state.schema;
    const layout = el("div", { className: "xh-layout" });
    const canvas = el("canvas");
    let dynamicGap = 0;

    const redraw = () => {
      drawCrosshairCanvas(canvas, doc.values, {
        width: 336,
        height: 204,
        zoom: state.xhZoom || 1,
        backdrop: state.xhBackdrop || "dark",
        dynamicGap,
      });
    };

    const pushLiveOverlay = () => {
      if (state.previewState && state.previewState.crosshair) {
        api("overlay_preview_update", { values: doc.values, config_name: doc.name }, true);
      }
    };

    const bgRow = el("div", { className: "chip-row" });
    BACKDROPS.forEach((b) => {
      const btn = el("button", {
        type: "button",
        className: `chip chip-sm${(state.xhBackdrop || "dark") === b.id ? " active" : ""}`,
        text: b.label,
        onClick: () => {
          state.xhBackdrop = b.id;
          Array.from(bgRow.children).forEach((ch, idx) => ch.classList.toggle("active", BACKDROPS[idx].id === b.id));
          redraw();
        },
      });
      bgRow.appendChild(btn);
    });

    const zoomGroup = el("div", { className: "seg-group seg-text-group" });
    [1, 2, 3].forEach((z) => {
      zoomGroup.appendChild(
        el("button", {
          type: "button",
          className: `seg-text-btn mono${(state.xhZoom || 1) === z ? " active" : ""}`,
          text: `${z}×`,
          onClick: () => {
            state.xhZoom = z;
            Array.from(zoomGroup.children).forEach((ch, idx) => ch.classList.toggle("active", idx + 1 === z));
            redraw();
          },
        })
      );
    });

    const btnBloom = el("button", { type: "button", className: "btn btn-subtle btn-sm", text: "Тест стрельбы" });
    const startBloom = () => { dynamicGap = Math.max(4, num(doc.values.crosshair_expand_speed, 6)); redraw(); };
    const stopBloom = () => { dynamicGap = 0; redraw(); };
    btnBloom.addEventListener("pointerdown", startBloom);
    btnBloom.addEventListener("pointerup", stopBloom);
    btnBloom.addEventListener("pointerleave", stopBloom);

    const previewOn = Boolean(state.previewState && state.previewState.crosshair);
    const btnScreen = el("button", {
      type: "button",
      className: `btn btn-sm${previewOn ? " btn-accent" : " btn-subtle"}`,
      text: previewOn ? "Скрыть с экрана" : "Тест на экране",
      onClick: async () => {
        const res = await api("overlay_preview_toggle", { mode: "crosshair", values: doc.values, config_name: doc.name });
        if (!res) return;
        state.previewState = res;
        renderConfigsView(ctx, root);
      },
    });

    const swatches = el("div", { className: "swatch-bar" });
    (schema.crosshair_swatches || []).forEach((hex) => {
      swatches.appendChild(
        el("button", {
          type: "button",
          className: "swatch-dot",
          style: `background:${hex};`,
          title: hex,
          onClick: () => {
            doc.values.crosshair_color = hex;
            ctx.markCfgDirty();
            redraw();
            pushLiveOverlay();
            renderConfigsView(ctx, root);
          },
        })
      );
    });

    const presetRow = el("div", { className: "chip-row" });
    (schema.crosshair_presets || []).forEach((pname) => {
      presetRow.appendChild(
        el("button", {
          type: "button",
          className: "chip chip-sm",
          text: pname,
          onClick: async () => {
            const res = await api("crosshair_apply_preset", { values: doc.values, preset_name: pname });
            if (!res) return;
            doc.values = res.values;
            doc.values.crosshair_enabled = true;
            ctx.markCfgDirty();
            pushLiveOverlay();
            renderConfigsView(ctx, root);
          },
        })
      );
    });

    const leftCol = el("div", { className: "xh-sticky" }, [
      el("div", { className: "panel-card" }, [
        el("div", { className: "panel-head" }, [
          el("h3", { className: "panel-title", text: "Предпросмотр прицела" }),
          zoomGroup,
        ]),
        el("div", { className: "preview-stage" }, [
          canvas,
          el("span", { className: "preview-caption", text: "Предпросмотр игрового экрана" }),
        ]),
        bgRow,
        el("div", { className: "head-actions" }, [btnBloom, btnScreen]),
        el("div", { className: "field-hint", text: "Быстрый цвет:" }),
        swatches,
      ]),
      el("div", { className: "panel-card" }, [
        el("h3", { className: "panel-title", text: "Готовые пресеты" }),
        presetRow,
      ]),
    ]);

    const rightCol = el("div", { style: "display:flex;flex-direction:column;gap:12px;min-width:0;" });

    const slotsCard = el("div", { className: "panel-card" }, [
      el("div", { className: "panel-head" }, [
        el("div", {}, [
          el("h3", { className: "panel-title", text: `Вшитые прицелы (${(doc.crosshairs || []).length})` }),
          el("p", { className: "panel-desc", text: "Сохраняются прямо в .Vconf и сразу записываются на диск для переключения макросами." }),
        ]),
        el("div", { className: "head-actions" }, [
          el("button", {
            type: "button",
            className: "btn btn-light btn-sm",
            text: "+ В слот",
            onClick: () => openPromptModal(ctx, "Сохранить прицел в слот", "Название слота", `Прицел ${(doc.crosshairs || []).length + 1}`, async (sname) => {
              const snap = {};
              Object.keys(schema.crosshair_defaults || {}).forEach((k) => {
                if (doc.values[k] !== undefined) snap[k] = doc.values[k];
              });
              doc.crosshairs = [...(doc.crosshairs || []), { name: sname, values: snap }];
              await ctx.saveCurrentConfig(true);
              toast(`Слот «${sname}» вшит в ${doc.name}.Vconf`, "ok");
              renderConfigsView(ctx, root);
            }),
          }),
          el("button", {
            type: "button",
            className: "btn btn-subtle btn-sm",
            text: "Вшить в другие...",
            onClick: () => openEmbedCrosshairModal(ctx),
          }),
          el("button", {
            type: "button",
            className: "btn btn-subtle btn-sm",
            text: "Импорт...",
            onClick: () => openImportCrosshairModal(ctx, () => renderConfigsView(ctx, root)),
          }),
        ]),
      ]),
    ]);

    if ((doc.crosshairs || []).length) {
      const sgrid = el("div", { className: "slot-grid" });
      doc.crosshairs.forEach((slot, idx) => {
        const th = el("canvas", { className: "slot-thumb" });
        const merged = Object.assign({}, schema.crosshair_defaults, slot.values || {});
        drawCrosshairCanvas(th, merged, { width: 38, height: 38, zoom: 0.72, backdrop: "thumb" });
        sgrid.appendChild(
          el("div", { className: "slot-card" }, [
            el("div", { className: "slot-top" }, [
              th,
              el("span", { className: "slot-name", text: slot.name, title: slot.name }),
            ]),
            el("div", { className: "slot-btns" }, [
              el("button", {
                type: "button",
                className: "btn btn-subtle btn-xs",
                text: "Применить",
                onClick: async () => {
                  const res = await api("crosshair_apply_profile", { values: doc.values, profile_values: slot.values });
                  if (!res) return;
                  doc.values = res.values;
                  doc.values.crosshair_enabled = true;
                  ctx.markCfgDirty();
                  pushLiveOverlay();
                  renderConfigsView(ctx, root);
                },
              }),
              el("button", {
                type: "button",
                className: "btn btn-ghost btn-xs",
                title: "Удалить слот",
                html: icon("trash", 12),
                style: "flex:0 0 26px;padding:0;",
                onClick: async () => {
                  doc.crosshairs = doc.crosshairs.filter((_, i) => i !== idx);
                  await ctx.saveCurrentConfig(true);
                  toast("Слот удалён", "ok");
                  renderConfigsView(ctx, root);
                },
              }),
            ]),
          ])
        );
      });
      slotsCard.appendChild(sgrid);
    } else {
      slotsCard.appendChild(el("div", { className: "field-hint", text: "Слотов пока нет — настройте прицел и нажмите «+ В слот»." }));
    }
    rightCol.appendChild(slotsCard);

    XH_GROUPS.forEach((grp) => {
      const specs = grp.keys.map((k) => fieldMap[k]).filter(Boolean);
      if (!specs.length) return;
      const ggrid = el("div", { className: "field-grid", style: "margin-top:12px;" });
      specs.forEach((spec) => ggrid.appendChild(buildFieldControl(ctx, spec, () => { redraw(); pushLiveOverlay(); })));
      const det = el("details", { className: "details-card" });
      if (grp.open) det.open = true;
      det.appendChild(
        el("summary", {}, [
          el("span", { text: grp.title }),
          el("span", { className: "sum-caret", html: icon("chevron", 14) }),
        ])
      );
      det.appendChild(el("div", { className: "details-body" }, [ggrid]));
      rightCol.appendChild(det);
    });

    layout.appendChild(leftCol);
    layout.appendChild(rightCol);
    body.appendChild(layout);
    redraw();
  }

  function renderMacrosTab(ctx, body, doc, fieldMap, root) {
    const { el, state, toast, icon } = ctx;
    const schema = state.schema;
    const actionLabels = {};
    (schema.macro_action_specs || []).forEach((a) => { actionLabels[a.id] = a.label; });

    const topGrid = el("div", { className: "field-grid" });
    ["macros_enabled", "macros_only_when_focused"].forEach((k) => {
      if (fieldMap[k]) topGrid.appendChild(buildFieldControl(ctx, fieldMap[k]));
    });

    const tplRow = el("div", { className: "chip-row" });
    (schema.macro_templates || []).forEach((t) => {
      tplRow.appendChild(
        el("button", {
          type: "button",
          className: "chip chip-sm",
          text: `+ ${t.label}`,
          onClick: async () => {
            doc.macros = [...(doc.macros || []), JSON.parse(JSON.stringify(t.macro))];
            doc.values.macros_enabled = true;
            await ctx.saveCurrentConfig(true);
            toast(`Добавлен макрос «${t.macro.name}»`, "ok");
            renderConfigsView(ctx, root);
          },
        })
      );
    });

    body.appendChild(el("div", { className: "panel-card" }, [
      el("div", { className: "panel-head" }, [
        el("div", {}, [
          el("h3", { className: "panel-title", text: `Макросы в конфиге (${(doc.macros || []).length})` }),
          el("p", { className: "panel-desc", text: "Поддерживаются нажатия клавиш, смена прицела, цветов и оверлея HUD. Изменения сразу пишутся в .Vconf." }),
        ]),
        el("button", {
          type: "button",
          className: "btn btn-light btn-sm",
          text: "+ Новый макрос",
          onClick: () => openMacroEditorModal(ctx, -1, () => renderConfigsView(ctx, root)),
        }),
      ]),
      topGrid,
      el("div", { className: "field-hint", text: "Быстрые шаблоны:" }),
      tplRow,
    ]));

    if ((doc.macros || []).length) {
      const mlist = el("div", { className: "macro-list" });
      doc.macros.forEach((m, idx) => {
        const sw = el("button", { type: "button", className: `switch${m.enabled ? " on" : ""}` });
        sw.addEventListener("click", async () => {
          m.enabled = !m.enabled;
          await ctx.saveCurrentConfig(true);
          renderConfigsView(ctx, root);
        });
        const stepsTxt = (m.actions || []).map(([id, arg]) => `${actionLabels[id] || id}${arg ? `: ${arg}` : ""}`).join(" → ") || "Без действий";
        const modeLbl = (schema.macro_mode_labels || {})[m.mode] || m.mode;
        mlist.appendChild(
          el("div", { className: "macro-row" }, [
            sw,
            el("div", { className: "macro-info" }, [
              el("div", { className: "macro-head" }, [
                el("span", { className: "macro-name", text: m.name }),
                el("span", { className: "kbd", text: m.trigger || "—" }),
                el("span", { className: "cfg-tag", text: modeLbl }),
                m.repeat > 1 ? el("span", { className: "cfg-tag mono", text: `×${m.repeat}` }) : null,
              ]),
              el("div", { className: "macro-steps-txt", text: stepsTxt, title: stepsTxt }),
            ]),
            el("button", {
              type: "button",
              className: "btn btn-subtle btn-icon-sm",
              html: icon("edit", 14),
              title: "Редактировать",
              onClick: () => openMacroEditorModal(ctx, idx, () => renderConfigsView(ctx, root)),
            }),
            el("button", {
              type: "button",
              className: "btn btn-ghost btn-icon-sm",
              html: icon("trash", 14),
              title: "Удалить",
              onClick: async () => {
                doc.macros = doc.macros.filter((_, i) => i !== idx);
                await ctx.saveCurrentConfig(true);
                toast("Макрос удалён", "ok");
                renderConfigsView(ctx, root);
              },
            }),
          ])
        );
      });
      body.appendChild(mlist);
    } else {
      body.appendChild(el("div", { className: "empty-card", style: "padding:32px;" }, [
        el("h3", { className: "empty-title", text: "Макросов пока нет" }),
        el("p", { className: "empty-desc", text: "Добавьте готовый шаблон выше или соберите собственную цепочку действий." }),
      ]));
    }
  }

  function renderOverlayTab(ctx, body, doc, fieldMap, root) {
    const { el, state, api } = ctx;
    const schema = state.schema;
    const canvas = el("canvas");
    const cap = el("span", { className: "preview-caption" });

    const redraw = () => {
      const live = state.monitorState && state.monitorState.latest;
      const useLive = Boolean(state.hudPreviewLive && live);
      drawHudOverlayCanvas(canvas, doc.values, doc.name, schema, live, useLive);
      cap.textContent = useLive ? "Реальные датчики ПК (FPS — при запущенной игре)" : "Пример предпросмотра (демо-цифры)";
    };

    const pushLive = () => {
      if (state.previewState && state.previewState.overlay) {
        api("overlay_preview_update", { values: doc.values, config_name: doc.name }, true);
      }
    };

    const previewOn = Boolean(state.previewState && state.previewState.overlay);
    const srcSwitch = el("div", { className: "seg-group seg-text-group" }, [
      el("button", {
        type: "button",
        className: `seg-text-btn${!state.hudPreviewLive ? " active" : ""}`,
        text: "Демо",
        onClick: () => { state.hudPreviewLive = false; renderConfigsView(ctx, root); },
      }),
      el("button", {
        type: "button",
        className: `seg-text-btn${state.hudPreviewLive ? " active" : ""}`,
        text: "Датчики ПК",
        onClick: () => { state.hudPreviewLive = true; renderConfigsView(ctx, root); },
      }),
    ]);

    const btnScreen = el("button", {
      type: "button",
      className: `btn btn-sm${previewOn ? " btn-accent" : " btn-subtle"}`,
      text: previewOn ? "Скрыть с экрана" : "Тест на экране",
      onClick: async () => {
        const res = await api("overlay_preview_toggle", { mode: "overlay", values: doc.values, config_name: doc.name });
        if (!res) return;
        state.previewState = res;
        renderConfigsView(ctx, root);
      },
    });

    const metricPresets = el("div", { className: "chip-row" });
    (schema.overlay_presets || []).forEach((p) => {
      metricPresets.appendChild(
        el("button", {
          type: "button",
          className: `chip chip-sm${doc.values.overlay_preset === p.value ? " active" : ""}`,
          text: p.label,
          onClick: () => {
            const patch = (schema.overlay_preset_patches || {})[p.value] || {};
            doc.values.overlay_preset = p.value;
            Object.assign(doc.values, patch);
            doc.values.overlay_enabled = true;
            ctx.markCfgDirty();
            pushLive();
            renderConfigsView(ctx, root);
          },
        })
      );
    });

    const stylePresets = el("div", { className: "chip-row" });
    Object.entries(schema.overlay_style_presets || {}).forEach(([name, patch]) => {
      stylePresets.appendChild(
        el("button", {
          type: "button",
          className: "chip chip-sm",
          text: name,
          onClick: () => {
            Object.assign(doc.values, patch);
            doc.values.overlay_enabled = true;
            ctx.markCfgDirty();
            pushLive();
            renderConfigsView(ctx, root);
          },
        })
      );
    });

    body.appendChild(el("div", { className: "panel-card" }, [
      el("div", { className: "panel-head" }, [
        el("div", {}, [
          el("h3", { className: "panel-title", text: "Предпросмотр HUD-оверлея" }),
          el("p", { className: "panel-desc", text: "Реальный FPS в игре считывается через RTSS или PresentMon; без них выводится «Н/Д»." }),
        ]),
        el("div", { className: "head-actions" }, [srcSwitch, btnScreen]),
      ]),
      el("div", { className: "preview-stage" }, [canvas, cap]),
      el("div", { className: "field-hint", text: "Набор метрик:" }),
      metricPresets,
      el("div", { className: "field-hint", text: "Стили оформления:" }),
      stylePresets,
    ]));
    redraw();

    OV_GROUPS.forEach((grp) => {
      const specs = grp.keys.map((k) => fieldMap[k]).filter(Boolean);
      if (!specs.length) return;
      const ggrid = el("div", { className: "field-grid" });
      specs.forEach((spec) => ggrid.appendChild(buildFieldControl(ctx, spec, () => { redraw(); pushLive(); })));
      body.appendChild(el("div", { className: "panel-card" }, [
        el("h3", { className: "panel-title", text: grp.title }),
        ggrid,
      ]));
    });
  }

  function renderGenericTab(ctx, body, doc, sectionId, root) {
    const { el, state } = ctx;
    const schema = state.schema;
    const secMeta = (schema.sections || []).find((s) => s.id === sectionId);
    const specs = (schema.fields || []).filter((f) => f.section === sectionId);
    const card = el("div", { className: "panel-card" }, [
      el("div", {}, [
        el("h3", { className: "panel-title", text: secMeta ? secMeta.label : sectionId }),
        secMeta ? el("p", { className: "panel-desc", text: secMeta.description }) : null,
      ]),
    ]);

    if (sectionId === "graphics") {
      const fpsRow = el("div", { className: "chip-row" });
      (schema.fps_quick_values || []).forEach((v) => {
        const cur = Number(doc.values.fps_limit || 0) === v;
        fpsRow.appendChild(
          el("button", {
            type: "button",
            className: `chip chip-sm mono${cur ? " active" : ""}`,
            text: v === 0 ? "Без лимита" : `${v} FPS`,
            onClick: () => {
              doc.values.fps_limit = v;
              ctx.markCfgDirty();
              renderConfigsView(ctx, root);
            },
          })
        );
      });
      card.appendChild(el("div", { className: "field-hint", text: "Быстрый лимит FPS:" }));
      card.appendChild(fpsRow);
    }

    const grid = el("div", { className: "field-grid" });
    specs.forEach((spec) => grid.appendChild(buildFieldControl(ctx, spec)));
    card.appendChild(grid);

    if (sectionId === "system") {
      const killKey = specs.find((s) => s.key.includes("close_apps") || s.key.includes("background") || s.key.includes("kill"));
      if (killKey) {
        const appRow = el("div", { className: "chip-row" });
        (schema.common_background_apps || []).forEach((exe) => {
          const curList = String(doc.values[killKey.key] || "").split(/[,\s;]+/).map((s) => s.trim()).filter(Boolean);
          const has = curList.some((x) => x.toLowerCase() === exe.toLowerCase());
          appRow.appendChild(
            el("button", {
              type: "button",
              className: `chip chip-sm mono${has ? " active" : ""}`,
              text: exe,
              onClick: () => {
                const next = has
                  ? curList.filter((x) => x.toLowerCase() !== exe.toLowerCase())
                  : [...curList, exe];
                doc.values[killKey.key] = next.join(", ");
                ctx.markCfgDirty();
                renderConfigsView(ctx, root);
              },
            })
          );
        });
        card.appendChild(el("div", { className: "field-hint", text: "Частые фоновые приложения (нажмите, чтобы добавить или убрать):" }));
        card.appendChild(appRow);
      }
    }

    body.appendChild(card);
  }

  function renderTextEditor(ctx, body, doc) {
    const { el, state } = ctx;
    const gutter = el("div", { className: "raw-gutter" });
    const ta = el("textarea", {
      className: "raw-textarea",
      spellcheck: "false",
      value: doc.raw_text || "",
    });
    ta.value = doc.raw_text || "";

    const syncLines = () => {
      const count = Math.max(1, ta.value.split("\n").length);
      let s = "";
      for (let i = 1; i <= count; i++) s += (i > 1 ? "\n" : "") + i;
      gutter.textContent = s;
    };
    syncLines();

    ta.addEventListener("input", () => {
      doc.raw_text = ta.value;
      syncLines();
      ctx.markCfgDirty();
    });
    ta.addEventListener("scroll", () => { gutter.scrollTop = ta.scrollTop; });

    const snipRow = el("div", { className: "chip-row" });
    (state.schema.snippet_inserts || []).forEach((sn) => {
      snipRow.appendChild(
        el("button", {
          type: "button",
          className: "chip chip-sm",
          text: `+ ${sn.label}`,
          onClick: () => {
            const sep = ta.value && !ta.value.endsWith("\n") ? "\n" : "";
            ta.value = ta.value + sep + sn.text + "\n";
            doc.raw_text = ta.value;
            syncLines();
            ctx.markCfgDirty();
            ta.focus();
          },
        })
      );
    });

    const wrap = el("div", { className: "raw-editor-wrap" }, [
      snipRow,
      el("div", { className: "raw-box" }, [gutter, ta]),
    ]);

    if ((doc.diagnostics || []).length) {
      const dlist = el("div", { className: "diag-list" });
      doc.diagnostics.forEach((d) => {
        dlist.appendChild(el("div", {
          className: `diag-item${d.level === "error" ? " error" : ""}`,
          text: `Строка ${d.line_no}: ${d.message}`,
        }));
      });
      wrap.appendChild(dlist);
    }

    body.appendChild(wrap);
  }

  function openPromptModal(ctx, title, label, initial, onSubmit) {
    const { el, openModal, closeModal } = ctx;
    const inp = el("input", { type: "text", className: "z-input", value: initial || "" });
    const go = async () => {
      const v = inp.value.trim();
      if (!v) return;
      closeModal();
      await onSubmit(v);
    };
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    openModal(title, [
      el("div", { className: "field-row" }, [el("span", { className: "field-label", text: label }), inp]),
    ], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Отмена", onClick: closeModal }),
      el("button", { type: "button", className: "btn btn-accent", text: "Готово", onClick: go }),
    ]);
    setTimeout(() => { inp.focus(); inp.select(); }, 20);
  }

  function openCreateConfigModal(ctx, withPreset) {
    const { el, state, api, toast, openModal, closeModal } = ctx;
    const presets = state.schema.builtin_presets || [];
    let chosen = withPreset && presets[0] ? presets[0].key : "";
    const nameInp = el("input", { type: "text", className: "z-input", placeholder: "Например: CS2_Stretch", value: chosen ? `${chosen}_Custom` : "" });
    const nodes = [
      el("div", { className: "field-row" }, [
        el("span", { className: "field-label", text: "Имя файла (без .Vconf)" }),
        nameInp,
      ]),
    ];
    if (withPreset) {
      const plist = el("div", { className: "pick-list" });
      const drawP = () => {
        plist.innerHTML = "";
        presets.forEach((p) => {
          plist.appendChild(
            el("button", {
              type: "button",
              className: `pick-item${chosen === p.key ? " selected" : ""}`,
              onClick: () => {
                chosen = p.key;
                if (!nameInp.dataset.touched) nameInp.value = `${p.key}_Custom`;
                drawP();
              },
            }, [
              el("div", { className: "setting-copy" }, [
                el("strong", { text: p.key }),
                el("span", { text: p.description }),
              ]),
              el("span", { className: "cfg-tag", text: p.category }),
            ])
          );
        });
      };
      nameInp.addEventListener("input", () => { nameInp.dataset.touched = "1"; });
      drawP();
      nodes.push(el("span", { className: "field-label", text: "Базовый пресет" }));
      nodes.push(plist);
    }
    const submit = async () => {
      const name = nameInp.value.trim();
      if (!name) return;
      const res = await api("config_create", { name, preset_key: chosen });
      if (!res) return;
      closeModal();
      state.configs = res.configs;
      state.counts = res.counts;
      state.cfgSelected = res.name;
      state.cfgDoc = res.config;
      state.cfgDirty = false;
      ctx.syncSidebarCounts();
      toast(`Создан конфиг «${res.name}.Vconf»`, "ok");
      ctx.renderView("configs");
    };
    nameInp.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });
    openModal(withPreset ? "Новый конфиг из пресета" : "Новый конфиг .Vconf", nodes, [
      el("button", { type: "button", className: "btn btn-subtle", text: "Отмена", onClick: closeModal }),
      el("button", { type: "button", className: "btn btn-accent", text: "Создать", onClick: submit }),
    ]);
    setTimeout(() => nameInp.focus(), 20);
  }

  function openEmbedCrosshairModal(ctx) {
    const { el, state, api, toast, openModal, closeModal } = ctx;
    const slotInp = el("input", { type: "text", className: "z-input", value: `${state.cfgDoc.name} прицел` });
    const selected = new Set(state.configs.map((c) => c.name));
    const list = el("div", { className: "pick-list" });
    state.configs.forEach((c) => {
      const cb = el("input", { type: "checkbox" });
      cb.checked = true;
      cb.addEventListener("change", () => { if (cb.checked) selected.add(c.name); else selected.delete(c.name); });
      list.appendChild(el("label", { className: "pick-item check-row" }, [
        cb,
        el("span", { text: `${c.name}.Vconf` }),
      ]));
    });
    const cbActive = el("input", { type: "checkbox" });
    const cbEnable = el("input", { type: "checkbox" });
    openModal("Вшить текущий прицел в конфиги", [
      el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Имя слота" }), slotInp]),
      el("span", { className: "field-label", text: "Целевые файлы .Vconf" }),
      list,
      el("label", { className: "check-row" }, [cbActive, el("span", { text: "Также сделать активным прицелом" })]),
      el("label", { className: "check-row" }, [cbEnable, el("span", { text: "Включить отображение прицела" })]),
    ], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Отмена", onClick: closeModal }),
      el("button", {
        type: "button",
        className: "btn btn-accent",
        text: "Вшить",
        onClick: async () => {
          const res = await api("crosshair_embed", {
            target_names: Array.from(selected),
            slot_name: slotInp.value.trim() || "Прицел",
            crosshair_values: state.cfgDoc.values,
            set_as_active: cbActive.checked,
            enable_crosshair: cbEnable.checked,
          });
          if (!res) return;
          closeModal();
          state.configs = res.configs;
          if (selected.has(state.cfgSelected)) {
            state.cfgDoc = await api("config_load", { name: state.cfgSelected });
            state.cfgDirty = false;
          }
          toast(`Прицел вшит в конфигов: ${res.updated.length}`, "ok");
          ctx.renderView("configs");
        },
      }),
    ]);
  }

  async function openImportCrosshairModal(ctx, onDone) {
    const { el, state, api, toast, openModal, closeModal } = ctx;
    const res = await api("crosshair_list_configs", {});
    if (!res) return;
    const list = el("div", { className: "pick-list", style: "max-height:420px;" });
    (res.items || []).forEach((item) => {
      const addRow = (title, sub, vals) => {
        const th = el("canvas", { className: "slot-thumb" });
        drawCrosshairCanvas(th, Object.assign({}, state.schema.crosshair_defaults, vals), { width: 38, height: 38, zoom: 0.72, backdrop: "thumb" });
        list.appendChild(
          el("button", {
            type: "button",
            className: "pick-item",
            onClick: async () => {
              const applied = await api("crosshair_apply_profile", { values: state.cfgDoc.values, profile_values: vals });
              if (!applied) return;
              state.cfgDoc.values = applied.values;
              state.cfgDoc.values.crosshair_enabled = true;
              state.cfgDoc.crosshairs = [...(state.cfgDoc.crosshairs || []), { name: title, values: vals }];
              await ctx.saveCurrentConfig(true);
              closeModal();
              toast(`Прицел «${title}» импортирован`, "ok");
              onDone();
            },
          }, [
            el("div", { className: "slot-top" }, [
              th,
              el("div", { className: "setting-copy" }, [el("strong", { text: title }), el("span", { text: sub })]),
            ]),
            el("span", { className: "btn btn-subtle btn-xs", text: "Выбрать" }),
          ])
        );
      };
      addRow(`${item.name} (активный)`, `${item.name}.Vconf`, item.active);
      (item.profiles || []).forEach((p) => addRow(p.name, `Слот из ${item.name}.Vconf`, p.values));
    });
    openModal("Импорт прицела из другого конфига", [list], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Закрыть", onClick: closeModal }),
    ]);
  }

  function openMacroEditorModal(ctx, editIdx, onDone) {
    const { el, state, toast, icon, openModal, closeModal, openDropdown } = ctx;
    const schema = state.schema;
    const specs = schema.macro_action_specs || [];
    const draft = editIdx >= 0
      ? JSON.parse(JSON.stringify(state.cfgDoc.macros[editIdx]))
      : { name: "Новый макрос", trigger: "ALT+2", mode: "once", enabled: true, repeat: 1, actions: [["key_tap", "E"]], revert: [] };

    const nameInp = el("input", { type: "text", className: "z-input", value: draft.name });
    const trigTxt = el("span", { text: draft.trigger || "Нажмите клавишу..." });
    let listening = false;
    const trigBox = el("button", { type: "button", className: "hotkey-cap" }, [
      trigTxt,
      el("span", { className: "field-hint", text: "Запись" }),
    ]);
    const stopListen = () => {
      listening = false;
      trigBox.classList.remove("listening");
      trigTxt.textContent = draft.trigger || "Нажмите клавишу...";
    };
    const keyListener = (e) => {
      if (!listening) return;
      e.preventDefault();
      e.stopPropagation();
      if (e.code === "Escape") { stopListen(); return; }
      const hk = keyEventToHotkey(e);
      if (hk) {
        draft.trigger = hk;
        stopListen();
      }
    };
    window.addEventListener("keydown", keyListener, true);
    trigBox.addEventListener("click", () => {
      listening = !listening;
      trigBox.classList.toggle("listening", listening);
      trigTxt.textContent = listening ? "Ожидание нажатия..." : (draft.trigger || "—");
    });

    const mouseRow = el("div", { className: "chip-row" });
    ["MOUSE4", "MOUSE5", "MBUTTON"].forEach((mb) => {
      mouseRow.appendChild(el("button", {
        type: "button",
        className: "chip chip-sm mono",
        text: mb,
        onClick: () => { draft.trigger = mb; stopListen(); },
      }));
    });

    const modeLabels = schema.macro_mode_labels || {};
    const modeSpan = el("span", { text: modeLabels[draft.mode] || draft.mode });
    const modeTrig = el("button", { type: "button", className: "dd-trigger dd-trigger-full" }, [
      modeSpan,
      el("span", { className: "dd-caret", html: icon("chevron", 13) }),
    ]);
    modeTrig.addEventListener("click", () => {
      const items = Object.entries(modeLabels).map(([value, label]) => ({ value, label }));
      openDropdown(modeTrig, items, draft.mode, (v) => { draft.mode = v; modeSpan.textContent = modeLabels[v] || v; });
    });

    const repInp = el("input", { type: "number", className: "z-input mono", min: "1", max: "99", value: String(draft.repeat || 1) });
    const stepsHost = el("div", { style: "display:flex;flex-direction:column;gap:7px;" });

    const drawSteps = (arr, host) => {
      host.innerHTML = "";
      arr.forEach((step, idx) => {
        const curSpec = specs.find((s) => s.id === step[0]) || specs[0];
        const selLbl = el("span", { text: curSpec ? curSpec.label : step[0], style: "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" });
        const actBtn = el("button", { type: "button", className: "dd-trigger dd-trigger-sm dd-trigger-full" }, [
          selLbl,
          el("span", { className: "dd-caret", html: icon("chevron", 12) }),
        ]);
        const argInp = el("input", {
          type: "text",
          className: "z-input z-input-sm mono",
          value: step[1] || "",
          placeholder: curSpec && curSpec.default_arg ? curSpec.default_arg : "Аргумент",
        });
        actBtn.addEventListener("click", () => {
          const items = specs.map((s) => ({ value: s.id, label: `${s.label} (${s.group})` }));
          openDropdown(actBtn, items, step[0], (picked) => {
            const ns = specs.find((s) => s.id === picked);
            step[0] = picked;
            if (ns && !step[1]) step[1] = ns.default_arg || "";
            drawSteps(arr, host);
          });
        });
        argInp.addEventListener("input", () => { step[1] = argInp.value; });
        host.appendChild(
          el("div", { className: "step-row" }, [
            actBtn,
            argInp,
            el("button", {
              type: "button",
              className: "btn btn-ghost btn-icon-sm",
              html: icon("arrowUp", 13),
              disabled: idx === 0,
              onClick: () => { [arr[idx - 1], arr[idx]] = [arr[idx], arr[idx - 1]]; drawSteps(arr, host); },
            }),
            el("button", {
              type: "button",
              className: "btn btn-ghost btn-icon-sm",
              html: icon("arrowDown", 13),
              disabled: idx === arr.length - 1,
              onClick: () => { [arr[idx + 1], arr[idx]] = [arr[idx], arr[idx + 1]]; drawSteps(arr, host); },
            }),
            el("button", {
              type: "button",
              className: "btn btn-ghost btn-icon-sm",
              html: icon("trash", 13),
              onClick: () => { arr.splice(idx, 1); drawSteps(arr, host); },
            }),
          ])
        );
      });
    };
    drawSteps(draft.actions, stepsHost);

    const cleanupClose = () => {
      window.removeEventListener("keydown", keyListener, true);
      closeModal();
    };

    openModal(
      editIdx >= 0 ? "Редактировать макрос" : "Новый макрос",
      [
        el("div", { className: "field-grid" }, [
          el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Название" }), nameInp]),
          el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Горячая клавиша" }), trigBox]),
        ]),
        mouseRow,
        el("div", { className: "field-grid" }, [
          el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Режим работы" }), modeTrig]),
          el("div", { className: "field-row" }, [el("span", { className: "field-label", text: "Повторов" }), repInp]),
        ]),
        el("div", { className: "panel-head" }, [
          el("span", { className: "field-label", text: "Шаги выполнения" }),
          el("button", {
            type: "button",
            className: "btn btn-subtle btn-xs",
            text: "+ Добавить шаг",
            onClick: () => { draft.actions.push(["key_tap", "E"]); drawSteps(draft.actions, stepsHost); },
          }),
        ]),
        stepsHost,
      ],
      [
        el("button", { type: "button", className: "btn btn-subtle", text: "Отмена", onClick: cleanupClose }),
        el("button", {
          type: "button",
          className: "btn btn-accent",
          text: "Сохранить макрос",
          onClick: async () => {
            draft.name = nameInp.value.trim() || "Макрос";
            draft.repeat = clamp(parseInt(repInp.value, 10) || 1, 1, 99);
            if (!draft.trigger) { toast("Назначьте горячую клавишу", "err"); return; }
            if (!draft.actions.length) { toast("Добавьте хотя бы один шаг", "err"); return; }
            const list = [...(state.cfgDoc.macros || [])];
            if (editIdx >= 0) list[editIdx] = draft;
            else list.push(draft);
            state.cfgDoc.macros = list;
            state.cfgDoc.values.macros_enabled = true;
            await ctx.saveCurrentConfig(true);
            cleanupClose();
            toast("Макрос сохранён в .Vconf", "ok");
            onDone();
          },
        }),
      ],
      { wide: true, onClose: () => window.removeEventListener("keydown", keyListener, true) }
    );
  }

  async function openDisplayModesModal(ctx, onPicked) {
    const { el, state, api, toast, openModal, closeModal } = ctx;
    const res = await api("display_modes", {});
    if (!res) return;
    state.displayInfo = res.info || state.displayInfo;
    const modes = res.modes || [];
    if (!modes.length) {
      toast("Список режимов дисплея доступен на Windows", "err");
      return;
    }
    const list = el("div", { className: "pick-list", style: "max-height:380px;" });
    modes.forEach((m) => {
      list.appendChild(
        el("button", {
          type: "button",
          className: "pick-item",
          onClick: () => {
            state.cfgDoc.values.resolution_change = true;
            state.cfgDoc.values.resolution_width = m.width;
            state.cfgDoc.values.resolution_height = m.height;
            state.cfgDoc.values.refresh_rate = m.hz;
            ctx.markCfgDirty();
            closeModal();
            onPicked();
          },
        }, [
          el("span", { className: "mono", style: "font-weight:600;", text: `${m.width} × ${m.height}` }),
          el("span", { className: "cfg-tag mono", text: `${m.hz} Гц` }),
        ])
      );
    });
    openModal("Поддерживаемые режимы монитора", [list], [
      el("button", { type: "button", className: "btn btn-subtle", text: "Закрыть", onClick: closeModal }),
    ]);
  }

  window.ZetoEditors = {
    renderConfigsView,
    drawCrosshairCanvas,
    setRangePct,
    roundRect,
    setupHiDpi,
  };
})();
