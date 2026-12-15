from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable
import ctypes
import math
import os
import re
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk

try:
    from tkinter import font as tkfont
except Exception:
    tkfont = None

from .constants import APP_NAME, PALETTE, is_windows

FONT_UI = "Segoe UI" if is_windows() else "DejaVu Sans"
FONT_MONO = "Consolas" if is_windows() else "DejaVu Sans Mono"
P = PALETTE

GEOM_RE = re.compile(r"^(\d+)x(\d+)(?:([+-])(-?\d+)([+-])(-?\d+))?$")


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", ctypes.c_uint32),
    ]


def _safe_parent_bg(widget: tk.Misc, fallback: str | None = None) -> str:
    fb = fallback if fallback is not None else P["bg"]
    try:
        val = str(widget.cget("bg"))
        if val:
            return val
    except Exception:
        pass
    return fb


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    cleaned = color.lstrip("#")
    if len(cleaned) != 6:
        return (214, 41, 45)
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def mix_hex(c1: str, c2: str, ratio: float) -> str:
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    t = max(0.0, min(1.0, ratio))
    return f"#{int(r1 + (r2 - r1) * t):02x}{int(g1 + (g2 - g1) * t):02x}{int(b1 + (b2 - b1) * t):02x}"


def _hex_to_colorref(color_hex: str) -> int:
    r, g, b = hex_to_rgb(color_hex)
    return r | (g << 8) | (b << 16)


def rounded_rect_points(x0: float, y0: float, x1: float, y1: float, radius: float) -> list[float]:
    w = max(0.0, x1 - x0)
    h = max(0.0, y1 - y0)
    r = max(0.0, min(float(radius), w / 2.0, h / 2.0))
    if r < 1.0:
        return [x0, y0, x1, y0, x1, y1, x0, y1]
    return [
        x0 + r, y0,
        x0 + r, y0,
        x1 - r, y0,
        x1 - r, y0,
        x1, y0,
        x1, y0 + r,
        x1, y0 + r,
        x1, y1 - r,
        x1, y1 - r,
        x1, y1,
        x1 - r, y1,
        x1 - r, y1,
        x0 + r, y1,
        x0 + r, y1,
        x0, y1,
        x0, y1 - r,
        x0, y1 - r,
        x0, y0 + r,
        x0, y0 + r,
        x0, y0,
    ]


def draw_rounded_rect(
    canvas: tk.Canvas,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    radius: float,
    fill: str = "",
    outline: str = "",
    width: float = 1,
    tags: tuple[str, ...] = (),
) -> int:
    pts = rounded_rect_points(x0, y0, x1, y1, radius)
    return canvas.create_polygon(
        *pts,
        smooth=radius >= 1.0,
        splinesteps=28,
        fill=fill,
        outline=outline,
        width=width,
        tags=tags,
    )


def update_rounded_rect(canvas: tk.Canvas, item_id: int, x0: float, y0: float, x1: float, y1: float, radius: float) -> None:
    pts = rounded_rect_points(x0, y0, x1, y1, radius)
    canvas.coords(item_id, *pts)


def draw_top_corner_masks(
    canvas: tk.Canvas,
    width: float,
    radius: float,
    mask_color: str,
    steps: int = 14,
    tag: str = "corner_mask",
    border_color: str = "",
    arc_tag: str = "corner_arc",
) -> None:
    canvas.delete(tag)
    canvas.delete(arc_tag)
    r = max(2.0, min(float(radius), width / 4.0))
    tl_arc: list[float] = []
    for i in range(steps + 1):
        ang = math.pi * 1.5 - (math.pi * 0.5) * (i / steps)
        tl_arc.extend([r + math.cos(ang) * r, r + math.sin(ang) * r])
    tl_pts = [-1.5, -1.5, r + 1.0, -1.5, *tl_arc, -1.5, r + 1.0]
    canvas.create_polygon(*tl_pts, fill=mask_color, outline="", tags=(tag,))

    w = float(width)
    tr_arc: list[float] = []
    for i in range(steps + 1):
        ang = math.pi * 1.5 + (math.pi * 0.5) * (i / steps)
        tr_arc.extend([(w - r) + math.cos(ang) * r, r + math.sin(ang) * r])
    tr_pts = [w + 1.5, -1.5, w - r - 1.0, -1.5, *tr_arc, w + 1.5, r + 1.0]
    canvas.create_polygon(*tr_pts, fill=mask_color, outline="", tags=(tag,))

    if border_color:
        tl_line: list[float] = []
        tr_line: list[float] = []
        ri = max(1.0, r - 0.5)
        for i in range(steps + 1):
            a_l = math.pi * 1.5 - (math.pi * 0.5) * (i / steps)
            tl_line.extend([0.5 + ri + math.cos(a_l) * ri, 0.5 + ri + math.sin(a_l) * ri])
            a_r = math.pi * 1.5 + (math.pi * 0.5) * (i / steps)
            tr_line.extend([(w - 0.5 - ri) + math.cos(a_r) * ri, 0.5 + ri + math.sin(a_r) * ri])
        canvas.create_line(*tl_line, fill=border_color, width=1, tags=(arc_tag,))
        canvas.create_line(*tr_line, fill=border_color, width=1, tags=(arc_tag,))
        canvas.create_line(r, 0.5, max(r, w - r), 0.5, fill=border_color, width=1, tags=(arc_tag,))


def draw_brand_mark(canvas: tk.Canvas, size: int = 34, radius: int = 9, fill: str | None = None, fg: str | None = None) -> None:
    canvas.delete("all")
    s = float(size) / 64.0
    bg_col = P["accent"] if fill is None else fill
    ink = P["accent_text"] if fg is None else fg
    draw_rounded_rect(canvas, 0.8, 0.8, size - 0.8, size - 0.8, radius, fill=bg_col, outline="")
    up = [
        14.8 * s, 16.4 * s,
        49.2 * s, 16.4 * s,
        38.28 * s, 30.25 * s,
        28.48 * s, 30.25 * s,
        33.64 * s, 23.7 * s,
        14.8 * s, 23.7 * s,
    ]
    lo = [
        49.2 * s, 47.6 * s,
        14.8 * s, 47.6 * s,
        25.72 * s, 33.75 * s,
        35.52 * s, 33.75 * s,
        30.36 * s, 40.3 * s,
        49.2 * s, 40.3 * s,
    ]
    canvas.create_polygon(*up, fill=ink, outline="")
    canvas.create_polygon(*lo, fill=ink, outline="")


def create_app_icon_image(size: int = 32) -> tk.PhotoImage | None:
    try:
        img = tk.PhotoImage(width=size, height=size)
    except Exception:
        return None
    try:
        r = size * 0.26
        bg_hex = P["accent"]
        fg_hex = P["accent_text"]
        x0 = size * 0.28
        x1 = size * 0.72
        y0 = size * 0.25
        y1 = size * 0.75
        thick = max(2.4, size * 0.125)
        span_x = x1 - x0
        span_y = y1 - y0
        transparent: list[tuple[int, int]] = []
        rows: list[str] = []
        for py in range(size):
            cy = py + 0.5
            row_cols: list[str] = []
            for px in range(size):
                cx = px + 0.5
                dx = 0.0
                dy = 0.0
                if cx < r:
                    dx = r - cx
                elif cx > size - r:
                    dx = cx - (size - r)
                if cy < r:
                    dy = r - cy
                elif cy > size - r:
                    dy = cy - (size - r)
                if dx * dx + dy * dy > r * r:
                    row_cols.append(bg_hex)
                    transparent.append((px, py))
                    continue
                gx = cx * (64.0 / size)
                gy = cy * (64.0 / size)
                in_z = False
                if 14.8 <= gx <= 49.2 and 16.4 <= gy <= 47.6 and not (30.25 < gy < 33.75):
                    rx = 49.2 - (gy - 16.4) * (24.6 / 31.2)
                    lx = rx - 9.8
                    if gy <= 23.7:
                        in_z = gx <= rx
                    elif gy >= 40.3:
                        in_z = gx >= lx
                    else:
                        in_z = lx <= gx <= rx
                row_cols.append(fg_hex if in_z else bg_hex)
            rows.append("{" + " ".join(row_cols) + "}")
        img.put(" ".join(rows))
        for px, py in transparent:
            img.transparency_set(px, py, True)
        return img
    except Exception:
        return None


def draw_icon(
    canvas: tk.Canvas,
    name: str,
    cx: float,
    cy: float,
    size: float,
    color: str,
    stroke: float = 1.5,
    tags: tuple[str, ...] = (),
    cutout_bg: str = "",
) -> None:
    if not name:
        return
    h = float(size) * 0.5
    s = float(size)
    if name == "grid":
        gap = max(1.6, s * 0.13)
        cell = max(2.4, (s - gap) * 0.5)
        for ix in (0, 1):
            for iy in (0, 1):
                bx0 = cx - h + ix * (cell + gap)
                by0 = cy - h + iy * (cell + gap)
                draw_rounded_rect(canvas, bx0, by0, bx0 + cell, by0 + cell, max(1.1, s * 0.11), fill="", outline=color, width=stroke, tags=tags)
    elif name == "list":
        dr = max(1.0, stroke * 0.65)
        for dy in (-h * 0.64, 0.0, h * 0.64):
            y = cy + dy
            canvas.create_oval(cx - h, y - dr, cx - h + dr * 2.0, y + dr, fill=color, outline="", tags=tags)
            canvas.create_line(cx - h + dr * 2.0 + max(2.2, s * 0.18), y, cx + h, y, fill=color, width=stroke, capstyle=tk.ROUND, tags=tags)
    elif name == "sliders":
        node_r = max(1.7, s * 0.145)
        fill_in = cutout_bg if cutout_bg else P["sidebar"]
        for dy, frac in ((-h * 0.62, -0.32), (0.0, 0.30), (h * 0.62, -0.14)):
            y = cy + dy
            nx = cx + s * frac
            canvas.create_line(cx - h, y, cx + h, y, fill=color, width=stroke, capstyle=tk.ROUND, tags=tags)
            canvas.create_oval(nx - node_r, y - node_r, nx + node_r, y + node_r, fill=fill_in, outline=color, width=stroke, tags=tags)
    elif name == "pulse":
        pts = [
            cx - h, cy,
            cx - s * 0.24, cy,
            cx - s * 0.10, cy - h * 0.84,
            cx + s * 0.09, cy + h * 0.80,
            cx + s * 0.23, cy - h * 0.26,
            cx + s * 0.34, cy,
            cx + h, cy,
        ]
        canvas.create_line(*pts, fill=color, width=stroke, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tags)
    elif name == "history":
        r = h * 0.90
        canvas.create_arc(cx - r, cy - r, cx + r, cy + r, start=142, extent=-308, style=tk.ARC, outline=color, width=stroke, tags=tags)
        ax = cx - r * 0.82
        ay = cy - r * 0.56
        tip = max(2.2, s * 0.22)
        canvas.create_line(ax - tip * 0.15, ay - tip * 0.85, ax, ay, ax + tip * 0.92, ay + tip * 0.08, fill=color, width=stroke, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tags)
        canvas.create_line(cx, cy - r * 0.48, cx, cy + r * 0.04, cx + r * 0.36, cy + r * 0.26, fill=color, width=stroke, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tags)
    elif name == "settings":
        ro = h * 0.68
        ri = h * 0.30
        rt = h * 0.96
        for idx in range(8):
            ang = idx * (math.pi / 4.0)
            ca, sa = math.cos(ang), math.sin(ang)
            canvas.create_line(cx + ca * (ro - 0.3), cy + sa * (ro - 0.3), cx + ca * rt, cy + sa * rt, fill=color, width=max(1.6, stroke * 1.15), capstyle=tk.ROUND, tags=tags)
        canvas.create_oval(cx - ro, cy - ro, cx + ro, cy + ro, fill="", outline=color, width=stroke, tags=tags)
        canvas.create_oval(cx - ri, cy - ri, cx + ri, cy + ri, fill="", outline=color, width=stroke, tags=tags)
    elif name == "refresh":
        r = h * 0.84
        canvas.create_arc(cx - r, cy - r, cx + r, cy + r, start=28, extent=138, style=tk.ARC, outline=color, width=stroke, tags=tags)
        canvas.create_arc(cx - r, cy - r, cx + r, cy + r, start=208, extent=138, style=tk.ARC, outline=color, width=stroke, tags=tags)
        t = max(2.1, s * 0.22)
        tx1, ty1 = cx + r * 0.88, cy - r * 0.42
        canvas.create_line(tx1 - t * 0.78, ty1 - t * 0.15, tx1, ty1, tx1 + t * 0.12, ty1 - t * 0.82, fill=color, width=stroke, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tags)
        tx2, ty2 = cx - r * 0.88, cy + r * 0.42
        canvas.create_line(tx2 + t * 0.78, ty2 + t * 0.15, tx2, ty2, tx2 - t * 0.12, ty2 + t * 0.82, fill=color, width=stroke, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tags)
    elif name == "plus":
        canvas.create_line(cx - h * 0.78, cy, cx + h * 0.78, cy, fill=color, width=stroke, capstyle=tk.ROUND, tags=tags)
        canvas.create_line(cx, cy - h * 0.78, cx, cy + h * 0.78, fill=color, width=stroke, capstyle=tk.ROUND, tags=tags)
    elif name == "search":
        r = s * 0.31
        gcx = cx - s * 0.11
        gcy = cy - s * 0.11
        canvas.create_oval(gcx - r, gcy - r, gcx + r, gcy + r, fill="", outline=color, width=stroke, tags=tags)
        off = r * 0.72
        canvas.create_line(gcx + off, gcy + off, cx + h * 0.88, cy + h * 0.88, fill=color, width=stroke, capstyle=tk.ROUND, tags=tags)
    elif name == "close":
        d = h * 0.70
        canvas.create_line(cx - d, cy - d, cx + d, cy + d, fill=color, width=stroke, capstyle=tk.ROUND, tags=tags)
        canvas.create_line(cx + d, cy - d, cx - d, cy + d, fill=color, width=stroke, capstyle=tk.ROUND, tags=tags)
    elif name == "folder":
        pts = [
            cx - h, cy - h * 0.56,
            cx - h * 0.22, cy - h * 0.56,
            cx - h * 0.04, cy - h * 0.28,
            cx + h, cy - h * 0.28,
            cx + h, cy + h * 0.66,
            cx - h, cy + h * 0.66,
        ]
        canvas.create_polygon(*pts, fill="", outline=color, width=stroke, joinstyle=tk.ROUND, tags=tags)
    elif name == "play":
        ox = s * 0.07
        pts = [
            cx - h * 0.62 + ox, cy - h * 0.74,
            cx + h * 0.78 + ox, cy,
            cx - h * 0.62 + ox, cy + h * 0.74,
        ]
        canvas.create_polygon(*pts, fill=color, outline=color, width=0.6, joinstyle=tk.ROUND, tags=tags)
    elif name == "more":
        dr = max(1.2, s * 0.10)
        step = s * 0.32
        for dx in (-step, 0.0, step):
            canvas.create_oval(cx + dx - dr, cy - dr, cx + dx + dr, cy + dr, fill=color, outline="", tags=tags)
    elif name == "chevron_down":
        dx = h * 0.66
        dy = h * 0.34
        canvas.create_line(cx - dx, cy - dy, cx, cy + dy, cx + dx, cy - dy, fill=color, width=stroke, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tags)
    elif name in ("star", "star_outline"):
        ro = h * 0.94
        ri = h * 0.42
        pts: list[float] = []
        for idx in range(10):
            ang = -math.pi * 0.5 + idx * (math.pi / 5.0)
            rad = ro if idx % 2 == 0 else ri
            pts.extend([cx + math.cos(ang) * rad, cy + math.sin(ang) * rad])
        if name == "star":
            canvas.create_polygon(*pts, fill=color, outline=color, width=0.8, joinstyle=tk.ROUND, tags=tags)
        else:
            canvas.create_polygon(*pts, fill="", outline=color, width=max(1.25, stroke * 0.88), joinstyle=tk.ROUND, tags=tags)
    elif name == "min":
        canvas.create_line(cx - h * 0.72, cy, cx + h * 0.72, cy, fill=color, width=1.2, tags=tags)
    elif name == "max":
        d = h * 0.64
        canvas.create_rectangle(cx - d, cy - d, cx + d, cy + d, outline=color, width=1.15, tags=tags)
    elif name == "restore":
        d = h * 0.54
        canvas.create_rectangle(cx - d + 2, cy - d - 1.5, cx + d + 2, cy + d - 1.5, outline=color, width=1.1, tags=tags)
        bg_in = cutout_bg if cutout_bg else P["titlebar"]
        canvas.create_rectangle(cx - d - 1.5, cy - d + 1.5, cx + d - 1.5, cy + d + 1.5, fill=bg_in, outline=color, width=1.1, tags=tags)
    elif name == "spark":
        pts = [
            cx + h * 0.16, cy - h * 0.92,
            cx - h * 0.56, cy + h * 0.08,
            cx - h * 0.02, cy + h * 0.08,
            cx - h * 0.20, cy + h * 0.92,
            cx + h * 0.58, cy - h * 0.10,
            cx + h * 0.04, cy - h * 0.10,
        ]
        canvas.create_polygon(*pts, fill=color, outline="", tags=tags)


def enable_dpi_awareness() -> None:
    if not is_windows():
        return
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = ctypes.c_int
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    for level in (2, 1):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(level)
            return
        except Exception:
            continue
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def get_work_area(window: tk.Misc) -> tuple[int, int, int, int]:
    if is_windows():
        user32 = ctypes.windll.user32
        try:
            raw_id = int(window.winfo_id())
            if raw_id:
                user32.GetParent.argtypes = [ctypes.c_void_p]
                user32.GetParent.restype = ctypes.c_void_p
                hwnd = user32.GetParent(raw_id) or raw_id
                user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                user32.MonitorFromWindow.restype = ctypes.c_void_p
                hmon = user32.MonitorFromWindow(hwnd, 2)
                if hmon:
                    info = _MONITORINFO()
                    info.cbSize = ctypes.sizeof(_MONITORINFO)
                    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                    user32.GetMonitorInfoW.restype = ctypes.c_int
                    if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                        rc = info.rcWork
                        if (rc.right - rc.left) >= 320 and (rc.bottom - rc.top) >= 240:
                            return (int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))
        except Exception:
            pass
        try:
            rect = _RECT()
            user32.SystemParametersInfoW.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
            user32.SystemParametersInfoW.restype = ctypes.c_int
            if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                if (rect.right - rect.left) >= 320 and (rect.bottom - rect.top) >= 240:
                    return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            pass
    try:
        sw = max(320, int(window.winfo_screenwidth()))
        sh = max(240, int(window.winfo_screenheight()))
    except Exception:
        return (0, 0, 1280, 720)
    return (0, 0, sw, max(240, sh - 44))


def parse_geometry(raw: str) -> tuple[int, int, int | None, int | None] | None:
    match = GEOM_RE.match(raw.strip())
    if not match:
        return None
    w = int(match.group(1))
    h = int(match.group(2))
    if match.group(3) is None:
        return (w, h, None, None)
    x_raw = int(match.group(4))
    y_raw = int(match.group(6))
    x = x_raw if match.group(3) == "+" else -x_raw
    y = y_raw if match.group(5) == "+" else -y_raw
    return (w, h, x, y)


def clamp_window_geometry(
    window: tk.Misc,
    raw_geom: str,
    default_w: int = 1280,
    default_h: int = 800,
    base_min_w: int = 640,
    base_min_h: int = 460,
) -> tuple[str, int, int]:
    left, top, right, bottom = get_work_area(window)
    area_w = max(320, right - left)
    area_h = max(240, bottom - top)
    max_w = max(320, area_w - 16)
    max_h = max(240, area_h - 16)
    eff_min_w = min(base_min_w, max_w)
    eff_min_h = min(base_min_h, max_h)

    parsed = parse_geometry(raw_geom)
    if parsed is None:
        target_w = min(default_w, int(area_w * 0.88))
        target_h = min(default_h, int(area_h * 0.88))
        x = None
        y = None
    else:
        target_w, target_h, x, y = parsed

    w = max(eff_min_w, min(target_w, max_w))
    h = max(eff_min_h, min(target_h, max_h))

    if x is None or y is None:
        x = left + max(0, (area_w - w) // 2)
        y = top + max(0, (area_h - h) // 2)
    else:
        x = max(left, min(x, right - w))
        y = max(top, min(y, bottom - h))

    return (f"{w}x{h}+{x}+{y}", eff_min_w, eff_min_h)


def clear_unused_grid_columns(container: tk.Misc, active_cols: int, max_cols: int = 8) -> None:
    for col in range(active_cols, max_cols):
        try:
            container.columnconfigure(col, weight=0, uniform="", minsize=0)
        except tk.TclError:
            pass


def bind_dynamic_wrap(label: tk.Widget, container: tk.Misc | None = None, margin: int = 12, min_width: int = 100) -> None:
    host = container if container is not None else getattr(label, "master", None)
    if host is None:
        return
    state = [0]

    def sync(event: tk.Event[Any] | None = None) -> None:
        try:
            if not label.winfo_exists():
                return
            width = int(event.width) if event is not None and getattr(event, "width", 0) else int(host.winfo_width())
            if width <= 1:
                return
            target = max(min_width, width - margin)
            if abs(target - state[0]) >= 6:
                state[0] = target
                label.configure(wraplength=target)
        except tk.TclError:
            pass

    host.bind("<Configure>", sync, add="+")


def apply_dark_titlebar(window: tk.Misc) -> None:
    if not is_windows():
        return
    try:
        window.update_idletasks()
        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [ctypes.c_void_p]
        user32.GetParent.restype = ctypes.c_void_p
        raw_id = int(window.winfo_id())
        hwnd = user32.GetParent(raw_id) or raw_id
        value = ctypes.c_int(1)
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
        corner_round = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_round), ctypes.sizeof(corner_round))
        caption_col = ctypes.c_uint32(_hex_to_colorref(P["titlebar"]))
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_col), ctypes.sizeof(caption_col))
        border_col = ctypes.c_uint32(_hex_to_colorref(P["border_strong"]))
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border_col), ctypes.sizeof(border_col))
        text_col = ctypes.c_uint32(_hex_to_colorref(P["text"]))
        dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text_col), ctypes.sizeof(text_col))
    except Exception:
        pass


def set_window_appwindow(window: tk.Misc) -> None:
    if not is_windows():
        return
    try:
        window.update_idletasks()
        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [ctypes.c_void_p]
        user32.GetParent.restype = ctypes.c_void_p
        raw_id = int(window.winfo_id())
        hwnd = user32.GetParent(raw_id) or raw_id
        get_wl = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_wl = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        get_wl.argtypes = [ctypes.c_void_p, ctypes.c_int]
        get_wl.restype = ctypes.c_ssize_t
        set_wl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        set_wl.restype = ctypes.c_ssize_t
        ex_style = int(get_wl(hwnd, -20))
        ex_style = (ex_style & ~0x00000080) | 0x00040000
        set_wl(hwnd, -20, ex_style)
        style = int(get_wl(hwnd, -16))
        style |= 0x00020000 | 0x00010000
        set_wl(hwnd, -16, style)
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        corner_round = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_round), ctypes.sizeof(corner_round))
    except Exception:
        pass


def open_path_in_explorer(path: Path) -> None:
    try:
        if is_windows():
            if path.is_file():
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path if path.is_dir() else path.parent)])
        else:
            subprocess.Popen(["xdg-open", str(path if path.is_dir() else path.parent)])
    except OSError as exc:
        messagebox.showerror(APP_NAME, f"Не удалось открыть путь:\n{exc}")


def bind_recursive(widget: tk.Misc, sequence: str, callback: Callable[[tk.Event[Any]], Any]) -> None:
    if isinstance(widget, tk.Menu):
        return
    widget.bind(sequence, callback, add="+")
    for child in widget.winfo_children():
        bind_recursive(child, sequence, callback)


def is_descendant(widget: tk.Misc | None, ancestor: tk.Misc) -> bool:
    cur = widget
    while cur is not None:
        if cur == ancestor:
            return True
        cur = getattr(cur, "master", None)
    return False


def _measure_text(text: str, font_tuple: tuple[Any, ...]) -> tuple[int, int]:
    if not text:
        size = int(font_tuple[1]) if len(font_tuple) > 1 else 9
        return (0, int(round(size * 1.55)))
    family = str(font_tuple[0]) if font_tuple else FONT_UI
    size = int(font_tuple[1]) if len(font_tuple) > 1 else 9
    weight = str(font_tuple[2]) if len(font_tuple) > 2 else "normal"
    if tkfont is not None:
        try:
            fobj = tkfont.Font(family=family, size=size, weight=weight)
            return (max(1, int(fobj.measure(text))), max(1, int(fobj.metrics("linespace"))))
        except Exception:
            pass
    scale = 1.07 if weight == "bold" else 1.0
    est_w = int(round(max(1, len(text)) * size * 0.70 * scale))
    est_h = int(round(size * 1.60))
    return (est_w, est_h)


class RoundedButton(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], Any],
        bg_color: str,
        hover_color: str,
        fg_color: str,
        border_color: str,
        active_fg: str = "",
        padx: int = 14,
        pady: int = 7,
        font_tuple: tuple[Any, ...] = (FONT_UI, 9, "normal"),
        radius: int = 8,
        char_width: int | None = None,
        anchor: str = "center",
        show_border: bool = True,
        outer_bg: str | None = None,
        icon: str = "",
        icon_size: int = 13,
        icon_gap: int = 7,
        icon_color: str = "",
        icon_color_active: str = "",
        accent_left: str = "",
        min_width: int = 28,
        min_height: int = 24,
        hover_border: str = "",
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["bg"]) if outer_bg is None else outer_bg
        self._btn_text = str(text)
        self._btn_cmd = command
        self._fill_normal = bg_color
        self._fill_hover = hover_color
        self._fill_press = mix_hex(hover_color, P["bg"], 0.20)
        self._fill_disabled = P["surface"]
        self._fg_normal = fg_color
        self._fg_active = active_fg or fg_color
        self._fg_disabled = P["text_muted"]
        self._border_normal = border_color
        self._border_hover = hover_border if hover_border else (mix_hex(border_color, P["text"], 0.16) if show_border else hover_color)
        self._show_border = show_border
        self._padx = int(padx)
        self._pady = int(pady)
        self._font = font_tuple
        self._radius = int(radius)
        self._char_width = char_width
        self._anchor = anchor
        self._icon = str(icon)
        self._icon_size = int(icon_size)
        self._icon_gap = int(icon_gap)
        self._icon_color = str(icon_color)
        self._icon_color_active = str(icon_color_active)
        self._accent_left = str(accent_left)
        self._min_width = int(min_width)
        self._min_height = int(min_height)
        self._state = "normal"
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._host_bg = host_bg
        req_w, req_h = self._compute_preferred()
        super().__init__(parent, width=req_w, height=req_h, bg=host_bg, bd=0, highlightthickness=0, cursor="hand2", takefocus=1)
        self._drawn_key: tuple[Any, ...] | None = None
        self._shape_id: int | None = None
        self._label_id: int | None = None
        self.bind("<Configure>", self._on_cfg)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", lambda _e: self.invoke())
        self.bind("<space>", lambda _e: self.invoke())
        self._redraw(req_w, req_h)

    def _compute_preferred(self) -> tuple[int, int]:
        tw, th = _measure_text(self._btn_text, self._font)
        if self._char_width is not None:
            cw, _ = _measure_text("0" * max(1, int(self._char_width)), self._font)
            tw = max(tw, cw)
        icon_extra = self._icon_size if self._icon else 0
        if self._icon and self._btn_text:
            icon_extra += self._icon_gap
        content_h = max(th, self._icon_size if self._icon else 0)
        return (
            max(self._min_width, tw + icon_extra + self._padx * 2 + 2),
            max(self._min_height, content_h + self._pady * 2 + 2),
        )

    def _sync_size(self) -> None:
        req_w, req_h = self._compute_preferred()
        super().configure(width=req_w, height=req_h)
        cur_w = int(self.winfo_width())
        cur_h = int(self.winfo_height())
        self._drawn_key = None
        self._redraw(cur_w if cur_w > 1 else req_w, cur_h if cur_h > 1 else req_h)

    def _on_cfg(self, event: tk.Event[Any]) -> None:
        w = max(2, int(event.width))
        h = max(2, int(event.height))
        self._redraw(w, h)

    def _on_enter(self, _event: tk.Event[Any]) -> None:
        if self._state != "disabled":
            self._hovered = True
            self._redraw()

    def _on_leave(self, _event: tk.Event[Any]) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _event: tk.Event[Any]) -> None:
        if self._state != "disabled":
            self._pressed = True
            self._redraw()

    def _on_focus_in(self, _event: tk.Event[Any]) -> None:
        if self._state != "disabled":
            self._focused = True
            self._redraw()

    def _on_focus_out(self, _event: tk.Event[Any]) -> None:
        self._focused = False
        self._redraw()

    def _on_release(self, event: tk.Event[Any]) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and self._state != "disabled":
            w = max(1, int(self.winfo_width()))
            h = max(1, int(self.winfo_height()))
            ex = int(getattr(event, "x", 0))
            ey = int(getattr(event, "y", 0))
            if 0 <= ex <= w and 0 <= ey <= h and callable(self._btn_cmd):
                self._btn_cmd()

    def invoke(self) -> Any:
        if self._state != "disabled" and callable(self._btn_cmd):
            return self._btn_cmd()
        return None

    def _redraw(self, w_ov: int | None = None, h_ov: int | None = None) -> None:
        w = w_ov if w_ov is not None else int(self.winfo_width())
        h = h_ov if h_ov is not None else int(self.winfo_height())
        if w <= 1 or h <= 1:
            w, h = self._compute_preferred()
        if self._state == "disabled":
            fill = self._fill_disabled
            fg = self._fg_disabled
            ic = self._fg_disabled
            outline = P["border"] if self._show_border else self._fill_disabled
            dy = 0
        elif self._pressed:
            fill = self._fill_press
            fg = self._fg_active
            ic = self._icon_color_active or fg
            outline = self._border_hover if self._show_border else fill
            dy = 1
        elif self._hovered:
            fill = self._fill_hover
            fg = self._fg_active
            ic = self._icon_color_active or fg
            outline = self._border_hover if self._show_border else fill
            dy = 0
        else:
            fill = self._fill_normal
            fg = self._fg_normal
            ic = self._icon_color or fg
            outline = self._border_normal if self._show_border else fill
            dy = 0
        if self._focused and self._state != "disabled":
            outline = P["border_focus"]
        key = (w, h, fill, fg, ic, outline, self._btn_text, self._font, self._radius, self._anchor, self._icon, self._icon_size, self._accent_left, dy)
        if key == self._drawn_key:
            return
        self._drawn_key = key
        self.delete("all")
        x0, y0, x1, y1 = 1.0, 1.0, max(3.0, w - 1.2), max(3.0, h - 1.2)
        self._shape_id = draw_rounded_rect(self, x0, y0, x1, y1, self._radius, fill=fill, outline=outline, width=1)
        if self._accent_left:
            bar_pad = max(5.0, h * 0.18)
            draw_rounded_rect(self, 0.5, bar_pad, 3.6, max(bar_pad + 6.0, h - bar_pad), 1.6, fill=self._accent_left, outline="")
        cy = h / 2.0 + dy
        self._label_id = None
        if self._icon and not self._btn_text:
            draw_icon(self, self._icon, w / 2.0, cy, self._icon_size, ic, cutout_bg=fill)
            return
        if self._anchor == "w":
            cursor_x = float(self._padx + 2)
            if self._icon:
                draw_icon(self, self._icon, cursor_x + self._icon_size / 2.0, cy, self._icon_size, ic, cutout_bg=fill)
                cursor_x += self._icon_size + self._icon_gap
            self._label_id = self.create_text(cursor_x, cy, text=self._btn_text, fill=fg, font=self._font, anchor="w")
        elif self._anchor == "e":
            tx = max(4.0, w - self._padx - 2)
            if self._icon:
                tw, _ = _measure_text(self._btn_text, self._font)
                draw_icon(self, self._icon, tx - tw - self._icon_gap - self._icon_size / 2.0, cy, self._icon_size, ic, cutout_bg=fill)
            self._label_id = self.create_text(tx, cy, text=self._btn_text, fill=fg, font=self._font, anchor="e")
        else:
            if self._icon:
                tw, _ = _measure_text(self._btn_text, self._font)
                total = self._icon_size + self._icon_gap + tw
                start_x = (w - total) / 2.0
                draw_icon(self, self._icon, start_x + self._icon_size / 2.0, cy, self._icon_size, ic, cutout_bg=fill)
                self._label_id = self.create_text(start_x + self._icon_size + self._icon_gap, cy, text=self._btn_text, fill=fg, font=self._font, anchor="w")
            else:
                self._label_id = self.create_text(w / 2.0, cy, text=self._btn_text, fill=fg, font=self._font, anchor="center")

    def configure(self, cnf: dict[str, Any] | None = None, **kw: Any) -> Any:
        opts = dict(cnf or {})
        opts.update(kw)
        if not opts:
            return super().configure()
        resize_needed = False
        redraw_needed = False
        if "text" in opts:
            self._btn_text = str(opts.pop("text"))
            resize_needed = True
        if "command" in opts:
            self._btn_cmd = opts.pop("command")
        if "state" in opts:
            self._state = str(opts.pop("state"))
            super().configure(cursor="arrow" if self._state == "disabled" else "hand2")
            redraw_needed = True
        if "bg" in opts:
            self._fill_normal = str(opts.pop("bg"))
            self._fill_press = mix_hex(self._fill_hover, P["bg"], 0.20)
            redraw_needed = True
        if "background" in opts:
            self._fill_normal = str(opts.pop("background"))
            redraw_needed = True
        if "outer_bg" in opts:
            self._host_bg = str(opts.pop("outer_bg"))
            super().configure(bg=self._host_bg)
            redraw_needed = True
        if "activebackground" in opts:
            self._fill_hover = str(opts.pop("activebackground"))
            self._fill_press = mix_hex(self._fill_hover, P["bg"], 0.20)
            redraw_needed = True
        if "fg" in opts:
            self._fg_normal = str(opts.pop("fg"))
            redraw_needed = True
        if "foreground" in opts:
            self._fg_normal = str(opts.pop("foreground"))
            redraw_needed = True
        if "activeforeground" in opts:
            self._fg_active = str(opts.pop("activeforeground"))
            redraw_needed = True
        if "highlightbackground" in opts:
            self._border_normal = str(opts.pop("highlightbackground"))
            self._border_hover = mix_hex(self._border_normal, P["text"], 0.16) if self._show_border else self._fill_hover
            redraw_needed = True
        if "show_border" in opts:
            self._show_border = bool(opts.pop("show_border"))
            redraw_needed = True
        if "icon" in opts:
            self._icon = str(opts.pop("icon"))
            resize_needed = True
        if "icon_color" in opts:
            self._icon_color = str(opts.pop("icon_color"))
            redraw_needed = True
        if "icon_color_active" in opts:
            self._icon_color_active = str(opts.pop("icon_color_active"))
            redraw_needed = True
        if "accent_left" in opts:
            self._accent_left = str(opts.pop("accent_left"))
            redraw_needed = True
        if "font" in opts:
            fval = opts.pop("font")
            self._font = fval if isinstance(fval, tuple) else (str(fval), 9)
            resize_needed = True
        if "padx" in opts:
            self._padx = int(opts.pop("padx"))
            resize_needed = True
        if "pady" in opts:
            self._pady = int(opts.pop("pady"))
            resize_needed = True
        if "radius" in opts:
            self._radius = int(opts.pop("radius"))
            redraw_needed = True
        if "anchor" in opts:
            self._anchor = str(opts.pop("anchor"))
            redraw_needed = True
        if "width" in opts:
            self._char_width = int(opts.pop("width"))
            resize_needed = True
        for ignored in ("relief", "bd", "highlightthickness", "highlightcolor", "disabledforeground"):
            opts.pop(ignored, None)
        res = super().configure(**opts) if opts else None
        if resize_needed:
            self._sync_size()
        elif redraw_needed:
            self._drawn_key = None
            self._redraw()
        return res

    config = configure

    def cget(self, key: str) -> Any:
        if key == "text":
            return self._btn_text
        if key == "state":
            return self._state
        if key in ("bg", "background"):
            return self._fill_normal
        if key in ("fg", "foreground"):
            return self._fg_normal
        if key == "font":
            return self._font
        return super().cget(key)

    def __getitem__(self, key: str) -> Any:
        return self.cget(key)

    def __setitem__(self, key: str, value: Any) -> None:
        self.configure(**{key: value})


def make_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], Any],
    variant: str = "secondary",
    padx: int = 14,
    pady: int = 7,
    font_size: int = 9,
    bold: bool = False,
    width: int | None = None,
    radius: int = 8,
    anchor: str = "center",
    outer_bg: str | None = None,
    icon: str = "",
    icon_size: int = 13,
    icon_gap: int = 7,
    icon_color: str = "",
    min_width: int = 28,
    min_height: int = 24,
) -> RoundedButton:
    styles = {
        "primary": (P["accent"], P["accent_hover"], P["accent_text"], P["accent"], P["accent_hover"]),
        "light": (P["text"], P["light_hover"], P["bg"], P["text"], P["light_hover"]),
        "secondary": (P["surface_alt"], P["surface_hover"], P["text"], P["border_strong"], P["border_hover"]),
        "chip": (P["surface"], P["surface_hover"], P["text_secondary"], P["border"], P["border_strong"]),
        "ghost": (P["surface"], P["surface_hover"], P["text_secondary"], P["surface"], P["surface_hover"]),
        "danger": (P["danger_soft"], P["accent"], P["text"], mix_hex(P["accent"], P["border"], 0.42), P["accent"]),
        "warn": (P["warn_soft"], P["warn"], P["warn"], mix_hex(P["warn"], P["border"], 0.42), P["warn"]),
    }
    bg, hover_bg, fg, border_col, hover_b = styles.get(variant, styles["secondary"])
    weight = "bold" if bold or variant in ("primary", "light") else "normal"
    active_fg = P["bg"] if variant in ("light", "warn") else P["text"]
    return RoundedButton(
        parent=parent,
        text=text,
        command=command,
        bg_color=bg,
        hover_color=hover_bg,
        fg_color=fg,
        border_color=border_col,
        active_fg=active_fg,
        padx=padx,
        pady=pady,
        font_tuple=(FONT_UI, font_size, weight),
        radius=radius,
        char_width=width,
        anchor=anchor,
        show_border=variant != "ghost",
        outer_bg=outer_bg,
        icon=icon,
        icon_size=icon_size,
        icon_gap=icon_gap,
        icon_color=icon_color,
        min_width=min_width,
        min_height=min_height,
        hover_border=hover_b,
    )


class RoundedCard(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        fill: str = P["surface"],
        border: str = P["border"],
        radius: int = 12,
        pad_x: int = 1,
        pad_y: int = 1,
        inner_padx: int = 0,
        inner_pady: int = 0,
        stretch_body: bool = False,
        accent_top: str = "",
        outer_bg: str | None = None,
        cursor: str = "",
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["bg"]) if outer_bg is None else outer_bg
        super().__init__(parent, bg=host_bg, bd=0, highlightthickness=0, cursor=cursor)
        self._fill = fill
        self._border = border
        self._radius = int(radius)
        self._pad_x = int(pad_x)
        self._pad_y = int(pad_y)
        self._stretch_body = bool(stretch_body)
        self._accent_top = accent_top
        self._last_w = 0
        self._last_h = 0
        self._last_draw: tuple[int, int, str, str] | None = None
        self._bg_poly = draw_rounded_rect(self, 0.8, 0.8, 20, 20, self._radius, fill=fill, outline=border, width=1)
        self._accent_id: int | None = None
        self.body = tk.Frame(self, bg=fill, bd=0, highlightthickness=0, padx=inner_padx, pady=inner_pady)
        self._win_id = self.create_window((self._pad_x, self._pad_y), window=self.body, anchor="nw")
        self.bind("<Configure>", self._on_canvas_cfg)
        self.body.bind("<Configure>", self._on_body_cfg)

    def _on_body_cfg(self, _event: tk.Event[Any] | None = None) -> None:
        try:
            if not self.winfo_exists():
                return
            need_h = max(12, int(self.body.winfo_reqheight())) + self._pad_y * 2
            if need_h != self._last_h:
                self._last_h = need_h
                super().configure(height=need_h)
                cur_w = int(self.winfo_width())
                cur_h = int(self.winfo_height())
                draw_h = max(need_h, cur_h) if self._stretch_body and cur_h > 1 else need_h
                if cur_w > 1:
                    self._redraw_shell(cur_w, draw_h)
        except tk.TclError:
            pass

    def _on_canvas_cfg(self, event: tk.Event[Any]) -> None:
        try:
            w = max(8, int(event.width))
            h = max(8, int(event.height))
            inner_w = max(4, w - self._pad_x * 2)
            if w != self._last_w:
                self._last_w = w
                self.itemconfigure(self._win_id, width=inner_w)
            draw_h = max(h, self._last_h) if self._stretch_body else (self._last_h if self._last_h > 1 else h)
            if self._stretch_body and h > 4:
                self.itemconfigure(self._win_id, height=max(4, h - self._pad_y * 2))
            self._redraw_shell(w, draw_h)
        except tk.TclError:
            pass

    def _redraw_shell(self, w: int, h: int) -> None:
        key = (w, h, self._fill, self._border)
        if key == self._last_draw:
            return
        self._last_draw = key
        update_rounded_rect(self, self._bg_poly, 0.8, 0.8, max(4.0, w - 1.2), max(4.0, h - 1.2), self._radius)
        self.itemconfigure(self._bg_poly, fill=self._fill, outline=self._border)
        if self._accent_top:
            if self._accent_id is not None:
                self.delete(self._accent_id)
            inset = max(12.0, self._radius * 0.85)
            if w - inset * 2 > 12:
                self._accent_id = draw_rounded_rect(self, inset, 2.0, w - inset, 4.0, 1.0, fill=self._accent_top, outline="")
                self.tag_lower(self._accent_id)
        self.tag_lower(self._bg_poly)

    def set_border_color(self, color: str) -> None:
        if color == self._border:
            return
        self._border = color
        self._last_draw = None
        try:
            self.itemconfigure(self._bg_poly, outline=color)
        except tk.TclError:
            pass

    def set_fill_color(self, color: str) -> None:
        if color == self._fill:
            return
        self._fill = color
        self._last_draw = None
        try:
            self.itemconfigure(self._bg_poly, fill=color)
            self.body.configure(bg=color)
        except tk.TclError:
            pass


class StatusPill(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        fill: str = P["status_neutral_bg"],
        fg: str = P["status_neutral_fg"],
        border: str = P["status_neutral_border"],
        dot_color: str = P["status_neutral_dot"],
        font_tuple: tuple[Any, ...] = (FONT_UI, 8),
        padx: int = 8,
        pady: int = 2,
        radius: int = 6,
        outer_bg: str | None = None,
        cursor: str = "",
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["surface"]) if outer_bg is None else outer_bg
        self._s_text = str(text)
        self._s_fill = fill
        self._s_fg = fg
        self._s_border = border
        self._s_dot = dot_color
        self._s_font = font_tuple
        self._s_padx = int(padx)
        self._s_pady = int(pady)
        self._s_radius = int(radius)
        w, h = self._calc_size()
        super().__init__(parent, width=w, height=h, bg=host_bg, bd=0, highlightthickness=0, cursor=cursor)
        self._redraw(w, h)

    def _calc_size(self) -> tuple[int, int]:
        tw, th = _measure_text(self._s_text, self._s_font)
        dot_w = 10 if self._s_dot else 0
        return (max(24, tw + dot_w + self._s_padx * 2 + 2), max(20, th + self._s_pady * 2 + 1))

    def _redraw(self, w: int, h: int) -> None:
        self.delete("all")
        draw_rounded_rect(self, 0.7, 0.7, w - 1.0, h - 1.0, min(self._s_radius, h / 2.0), fill=self._s_fill, outline=self._s_border, width=1)
        x = float(self._s_padx)
        cy = h / 2.0
        if self._s_dot:
            r = 2.6
            self.create_oval(x, cy - r, x + r * 2.0, cy + r, fill=self._s_dot, outline="")
            x += r * 2.0 + 5.0
        self.create_text(x, cy, text=self._s_text, fill=self._s_fg, font=self._s_font, anchor="w")

    def set_status(
        self,
        text: str,
        fill: str | None = None,
        fg: str | None = None,
        border: str | None = None,
        dot_color: str | None = None,
    ) -> None:
        self._s_text = str(text)
        if fill is not None:
            self._s_fill = fill
        if fg is not None:
            self._s_fg = fg
        if border is not None:
            self._s_border = border
        if dot_color is not None:
            self._s_dot = dot_color
        w, h = self._calc_size()
        super().configure(width=w, height=h)
        self._redraw(w, h)


class SegmentedToggle(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        options: tuple[tuple[str, str], ...],
        initial: str = "",
        command: Callable[[str], Any] | None = None,
        seg_width: int = 33,
        height: int = 34,
        radius: int = 8,
        icon_size: int = 13,
        outer_bg: str | None = None,
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["bg"]) if outer_bg is None else outer_bg
        self._seg_options = tuple(options)
        self._seg_value = initial if any(k == initial for k, _ in self._seg_options) else (self._seg_options[0][0] if self._seg_options else "")
        self._cmd = command
        self._seg_w = int(seg_width)
        self._seg_h = int(height)
        self._seg_r = int(radius)
        self._icon_size = int(icon_size)
        self._hover_idx = -1
        total_w = max(40, self._seg_w * len(self._seg_options) + 6)
        super().__init__(parent, width=total_w, height=self._seg_h, bg=host_bg, bd=0, highlightthickness=0, cursor="hand2", takefocus=1)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def get(self) -> str:
        return self._seg_value

    def set(self, value: str, notify: bool = False) -> None:
        if not any(k == value for k, _ in self._seg_options):
            return
        if value == self._seg_value and not notify:
            return
        self._seg_value = value
        self._draw()
        if notify and callable(self._cmd):
            self._cmd(value)

    def _index_at(self, x: int) -> int:
        count = len(self._seg_options)
        if count <= 0:
            return -1
        w = max(self._seg_w * count + 6, int(self.winfo_width()))
        inner = max(1.0, w - 6.0)
        idx = int((x - 3.0) / (inner / count))
        return max(0, min(count - 1, idx))

    def _on_motion(self, event: tk.Event[Any]) -> None:
        idx = self._index_at(int(getattr(event, "x", 0)))
        if idx != self._hover_idx:
            self._hover_idx = idx
            self._draw()

    def _on_leave(self, _event: tk.Event[Any]) -> None:
        if self._hover_idx != -1:
            self._hover_idx = -1
            self._draw()

    def _on_click(self, event: tk.Event[Any]) -> None:
        idx = self._index_at(int(getattr(event, "x", 0)))
        if 0 <= idx < len(self._seg_options):
            key = self._seg_options[idx][0]
            if key != self._seg_value:
                self.set(key, notify=True)

    def _draw(self) -> None:
        self.delete("all")
        count = len(self._seg_options)
        if count <= 0:
            return
        w = max(self._seg_w * count + 6, int(self.winfo_width()))
        h = max(24, int(self.winfo_height()) if int(self.winfo_height()) > 1 else self._seg_h)
        draw_rounded_rect(self, 0.8, 0.8, w - 1.2, h - 1.2, self._seg_r, fill=P["input"], outline=P["border_strong"], width=1)
        pad = 3.0
        cell_w = (w - pad * 2.0) / count
        for idx, (key, icon_name) in enumerate(self._seg_options):
            x0 = pad + idx * cell_w
            x1 = x0 + cell_w
            active = key == self._seg_value
            hovered = idx == self._hover_idx
            fill_seg = P["surface_hover"] if active else (P["surface_alt"] if hovered else P["input"])
            if active:
                draw_rounded_rect(self, x0 + 0.5, pad, x1 - 0.5, h - pad, max(4, self._seg_r - 2), fill=fill_seg, outline=P["border_hover"], width=1)
            elif hovered:
                draw_rounded_rect(self, x0 + 0.5, pad, x1 - 0.5, h - pad, max(4, self._seg_r - 2), fill=fill_seg, outline="")
            col = P["text"] if active else (P["text_secondary"] if hovered else P["text_muted"])
            draw_icon(self, icon_name, (x0 + x1) / 2.0, h / 2.0, self._icon_size, col, stroke=1.45, cutout_bg=fill_seg)


class SmoothSlider(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        from_: float = 0.0,
        to: float = 100.0,
        resolution: float = 1.0,
        variable: tk.Variable | None = None,
        command: Callable[[str], Any] | str | None = None,
        width: int = 96,
        height: int = 24,
        track_color: str = P["border_strong"],
        fill_color: str = P["text_secondary"],
        thumb_color: str = P["info"],
        thumb_hover: str = P["text"],
        thumb_radius: float = 5.5,
        outer_bg: str | None = None,
        on_release: Callable[[float], Any] | None = None,
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["surface"]) if outer_bg is None else outer_bg
        self._from = float(from_)
        self._to = float(to)
        self._step = max(1e-6, float(resolution))
        self._var = variable
        self._cmd: Callable[[str], Any] | None = command if callable(command) else None
        self._on_release_cb = on_release
        self._track_col = track_color
        self._fill_col = fill_color
        self._thumb_col = thumb_color
        self._thumb_hover = thumb_hover
        self._thumb_r = float(thumb_radius)
        self._hovered = False
        self._dragging = False
        self._focused = False
        self._internal_var = False
        self._value = self._clamp(self._read_var() if self._var is not None else self._from)
        self._trace_id: str | None = None
        super().__init__(parent, width=int(width), height=int(height), bg=host_bg, bd=0, highlightthickness=0, cursor="hand2", takefocus=1)
        if self._var is not None:
            try:
                self._trace_id = self._var.trace_add("write", self._on_var_write)
            except Exception:
                self._trace_id = None
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Left>", lambda _e: self._nudge(-1))
        self.bind("<Right>", lambda _e: self._nudge(1))
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _on_destroy(self, event: tk.Event[Any]) -> None:
        if event.widget is self and self._var is not None and self._trace_id is not None:
            try:
                self._var.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None

    def _read_var(self) -> float:
        if self._var is None:
            return self._value
        try:
            return float(str(self._var.get()).replace(",", "."))
        except (ValueError, TypeError, tk.TclError):
            return self._from

    def _on_var_write(self, *_args: Any) -> None:
        if self._internal_var:
            return
        val = self._clamp(self._read_var())
        if abs(val - self._value) >= 1e-6:
            self._value = val
            self._draw()

    def _clamp(self, raw: float) -> float:
        lo = min(self._from, self._to)
        hi = max(self._from, self._to)
        clamped = max(lo, min(hi, float(raw)))
        snapped = lo + round((clamped - lo) / self._step) * self._step
        snapped = max(lo, min(hi, snapped))
        if self._step >= 1.0 and float(self._step).is_integer() and float(lo).is_integer():
            return float(int(round(snapped)))
        return round(snapped, 4)

    def get(self) -> float:
        return self._value

    def set(self, value: float) -> None:
        try:
            num = float(str(value).replace(",", "."))
        except (ValueError, TypeError):
            num = self._from
        self._value = self._clamp(num)
        self._draw()

    def configure(self, cnf: dict[str, Any] | None = None, **kw: Any) -> Any:
        opts = dict(cnf or {})
        opts.update(kw)
        if not opts:
            return super().configure()
        redraw = False
        if "command" in opts:
            cmd = opts.pop("command")
            self._cmd = cmd if callable(cmd) else None
        if "from_" in opts:
            self._from = float(opts.pop("from_"))
            redraw = True
        if "to" in opts:
            self._to = float(opts.pop("to"))
            redraw = True
        if "resolution" in opts:
            self._step = max(1e-6, float(opts.pop("resolution")))
            redraw = True
        if "fill_color" in opts:
            self._fill_col = str(opts.pop("fill_color"))
            redraw = True
        res = super().configure(**opts) if opts else None
        if redraw:
            self._value = self._clamp(self._value)
            self._draw()
        return res

    config = configure

    def _set_hover(self, flag: bool) -> None:
        self._hovered = flag
        self._draw()

    def _set_focus(self, flag: bool) -> None:
        self._focused = flag
        self._draw()

    def _apply_from_x(self, x: float) -> None:
        w = max(24, int(self.winfo_width()))
        pad = self._thumb_r + 3.0
        span = max(1.0, w - pad * 2.0)
        frac = max(0.0, min(1.0, (x - pad) / span))
        new_val = self._clamp(self._from + frac * (self._to - self._from))
        if abs(new_val - self._value) < 1e-6:
            return
        self._value = new_val
        self._draw()
        self._emit_value(new_val)

    def _nudge(self, direction: int) -> None:
        new_val = self._clamp(self._value + direction * self._step)
        if abs(new_val - self._value) < 1e-6:
            return
        self._value = new_val
        self._draw()
        self._emit_value(new_val)
        if callable(self._on_release_cb):
            self._on_release_cb(new_val)

    def _emit_value(self, val: float) -> None:
        if self._var is not None:
            self._internal_var = True
            try:
                if isinstance(self._var, tk.IntVar):
                    self._var.set(int(round(val)))
                elif isinstance(self._var, tk.DoubleVar):
                    self._var.set(float(val))
                else:
                    self._var.set(str(int(round(val))) if float(val).is_integer() and self._step >= 1.0 else str(val))
            finally:
                self._internal_var = False
        if callable(self._cmd):
            self._cmd(str(val))

    def _on_press(self, event: tk.Event[Any]) -> None:
        self._dragging = True
        self._apply_from_x(float(getattr(event, "x", 0)))

    def _on_drag(self, event: tk.Event[Any]) -> None:
        if self._dragging:
            self._apply_from_x(float(getattr(event, "x", 0)))

    def _on_release(self, _event: tk.Event[Any]) -> None:
        was_drag = self._dragging
        self._dragging = False
        self._draw()
        if was_drag and callable(self._on_release_cb):
            self._on_release_cb(self._value)

    def _draw(self) -> None:
        self.delete("all")
        w = int(self.winfo_width())
        h = int(self.winfo_height())
        if w <= 1:
            w = 96
        if h <= 1:
            h = 24
        pad = self._thumb_r + 3.0
        span = max(1.0, w - pad * 2.0)
        denom = self._to - self._from
        frac = 0.0 if abs(denom) < 1e-9 else max(0.0, min(1.0, (self._value - self._from) / denom))
        kx = pad + frac * span
        cy = h / 2.0
        th = 1.6
        draw_rounded_rect(self, pad, cy - th, w - pad, cy + th, th, fill=self._track_col, outline="")
        if kx - pad >= 2.0:
            draw_rounded_rect(self, pad, cy - th, kx, cy + th, th, fill=self._fill_col, outline="")
        r = self._thumb_r + (0.9 if (self._dragging or self._hovered) else 0.0)
        if self._focused or self._dragging:
            hr = r + 2.4
            self.create_oval(kx - hr, cy - hr, kx + hr, cy + hr, fill="", outline=P["border_focus"], width=1.2)
        t_col = self._thumb_hover if (self._hovered or self._dragging) else self._thumb_col
        self.create_oval(kx - r, cy - r, kx + r, cy + r, fill=t_col, outline=P["bg"], width=1.0)


class DarkDropdown(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.StringVar,
        values: list[str] | tuple[str, ...],
        command: Callable[[str], Any] | None = None,
        width: int = 128,
        height: int = 34,
        radius: int = 8,
        font_tuple: tuple[Any, ...] = (FONT_UI, 9),
        outer_bg: str | None = None,
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["bg"]) if outer_bg is None else outer_bg
        self._dd_var = variable
        self._dd_values = list(values)
        self._cmd = command
        self._dd_w = int(width)
        self._dd_h = int(height)
        self._dd_r = int(radius)
        self._font = font_tuple
        self._hovered = False
        self._focused = False
        self._trace_id: str | None = None
        super().__init__(parent, width=self._dd_w, height=self._dd_h, bg=host_bg, bd=0, highlightthickness=0, cursor="hand2", takefocus=1)
        try:
            self._trace_id = self._dd_var.trace_add("write", lambda *_: self._draw())
        except Exception:
            self._trace_id = None
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", lambda _e: self._open_menu())
        self.bind("<Return>", lambda _e: self._open_menu())
        self.bind("<space>", lambda _e: self._open_menu())
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _on_destroy(self, event: tk.Event[Any]) -> None:
        if event.widget is self and self._trace_id is not None:
            try:
                self._dd_var.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None

    def set_values(self, values: list[str] | tuple[str, ...]) -> None:
        self._dd_values = list(values)
        self._draw()

    def configure(self, cnf: dict[str, Any] | None = None, **kw: Any) -> Any:
        opts = dict(cnf or {})
        opts.update(kw)
        if "values" in opts:
            self._dd_values = list(opts.pop("values"))
        res = super().configure(**opts) if opts else None
        self._draw()
        return res

    config = configure

    def _set_hover(self, flag: bool) -> None:
        self._hovered = flag
        self._draw()

    def _set_focus(self, flag: bool) -> None:
        self._focused = flag
        self._draw()

    def _pick(self, val: str) -> None:
        self._dd_var.set(val)
        self._draw()
        if callable(self._cmd):
            self._cmd(val)

    def _open_menu(self) -> None:
        if not self._dd_values:
            return
        menu = tk.Menu(
            self,
            tearoff=0,
            bg=P["surface_alt"],
            fg=P["text"],
            activebackground=P["surface_hover"],
            activeforeground=P["text"],
            bd=1,
            relief="solid",
            font=self._font,
        )
        cur = str(self._dd_var.get())
        for val in self._dd_values:
            prefix = "✓  " if val == cur else "    "
            menu.add_command(label=f"{prefix}{val}", command=lambda v=val: self._pick(v))
        try:
            rx = int(self.winfo_rootx())
            ry = int(self.winfo_rooty()) + max(self._dd_h, int(self.winfo_height())) + 3
            menu.tk_popup(rx, ry)
        finally:
            menu.grab_release()

    def _draw(self) -> None:
        try:
            if not self.winfo_exists():
                return
            label = str(self._dd_var.get())
        except Exception:
            return
        self.delete("all")
        w = int(self.winfo_width()) if int(self.winfo_width()) > 1 else self._dd_w
        h = int(self.winfo_height()) if int(self.winfo_height()) > 1 else self._dd_h
        fill = P["surface_hover"] if self._hovered else P["surface_alt"]
        border = P["border_focus"] if self._focused else (P["border_hover"] if self._hovered else P["border_strong"])
        draw_rounded_rect(self, 0.8, 0.8, w - 1.2, h - 1.2, self._dd_r, fill=fill, outline=border, width=1)
        max_chars = max(6, (w - 38) // 7)
        shown = label if len(label) <= max_chars else label[: max_chars - 1].rstrip() + "…"
        self.create_text(12, h / 2.0, text=shown, fill=P["text"], font=self._font, anchor="w")
        draw_icon(self, "chevron_down", w - 15, h / 2.0, 10, P["text_secondary"], stroke=1.45)


class ToggleSwitch(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.BooleanVar,
        command: Callable[[], Any] | None = None,
        width: int = 38,
        height: int = 21,
        outer_bg: str | None = None,
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["surface"]) if outer_bg is None else outer_bg
        self._sw_w = int(width)
        self._sw_h = int(height)
        super().__init__(parent, width=self._sw_w, height=self._sw_h, bg=host_bg, bd=0, highlightthickness=0, cursor="hand2", takefocus=1)
        self._var = variable
        self._cmd = command
        self._hovered = False
        self._focused = False
        self._trace_id: str | None = None
        try:
            self._trace_id = self._var.trace_add("write", lambda *_: self._draw())
        except Exception:
            self._trace_id = None
        self.bind("<Button-1>", lambda _e: self.toggle())
        self.bind("<Return>", lambda _e: self.toggle())
        self.bind("<space>", lambda _e: self.toggle())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _on_destroy(self, _event: tk.Event[Any]) -> None:
        if self._trace_id is not None:
            try:
                self._var.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None

    def _set_hover(self, flag: bool) -> None:
        self._hovered = flag
        self._draw()

    def _set_focus(self, flag: bool) -> None:
        self._focused = flag
        self._draw()

    def toggle(self) -> None:
        try:
            self._var.set(not bool(self._var.get()))
        except Exception:
            return
        if callable(self._cmd):
            self._cmd()

    def _draw(self) -> None:
        try:
            if not self.winfo_exists():
                return
            on = bool(self._var.get())
        except Exception:
            return
        self.delete("all")
        w, h = self._sw_w, self._sw_h
        r = (h - 2) / 2.0
        track_fill = (P["accent_hover"] if self._hovered else P["accent"]) if on else (P["surface_hover"] if self._hovered else P["input"])
        track_border = P["border_focus"] if self._focused else (track_fill if on else (P["border_hover"] if self._hovered else P["border_strong"]))
        draw_rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=track_fill, outline=track_border, width=1)
        pad = 3.2
        diam = h - pad * 2.0
        kx0 = (w - pad - diam) if on else pad
        knob_col = P["accent_text"] if on else P["text_secondary"]
        self.create_oval(kx0, pad, kx0 + diam, pad + diam, fill=knob_col, outline="")


class RoundedBadge(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        fill: str = P["surface_alt"],
        fg: str = P["text_secondary"],
        border: str = P["border_strong"],
        font_tuple: tuple[Any, ...] = (FONT_MONO, 8, "bold"),
        padx: int = 8,
        pady: int = 2,
        radius: int = 7,
        outer_bg: str | None = None,
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["surface"]) if outer_bg is None else outer_bg
        self._b_text = str(text)
        self._b_fill = fill
        self._b_fg = fg
        self._b_border = border
        self._b_font = font_tuple
        self._b_padx = padx
        self._b_pady = pady
        self._b_radius = radius
        tw, th = _measure_text(self._b_text, self._b_font)
        w = max(22, tw + padx * 2)
        h = max(18, th + pady * 2)
        super().__init__(parent, width=w, height=h, bg=host_bg, bd=0, highlightthickness=0)
        self._redraw(w, h)

    def _redraw(self, w: int, h: int) -> None:
        self.delete("all")
        draw_rounded_rect(self, 0.8, 0.8, w - 1.0, h - 1.0, min(self._b_radius, h / 2.0), fill=self._b_fill, outline=self._b_border, width=1)
        self.create_text(w / 2.0, h / 2.0, text=self._b_text, fill=self._b_fg, font=self._b_font, anchor="center")

    def set_badge(self, text: str, fill: str | None = None, fg: str | None = None, border: str | None = None) -> None:
        self._b_text = str(text)
        if fill is not None:
            self._b_fill = fill
        if fg is not None:
            self._b_fg = fg
        if border is not None:
            self._b_border = border
        tw, th = _measure_text(self._b_text, self._b_font)
        w = max(22, tw + self._b_padx * 2)
        h = max(18, th + self._b_pady * 2)
        super().configure(width=w, height=h)
        self._redraw(w, h)


class RoundedEntry(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        textvariable: tk.Variable | None = None,
        width: int | None = None,
        font_tuple: tuple[Any, ...] = (FONT_UI, 9),
        radius: int = 8,
        fill: str = P["input"],
        border: str = P["border_strong"],
        focus_border: str = P["border_focus"],
        suffix_text: str = "",
        suffix_fg: str = P["accent_bright"],
        outer_bg: str | None = None,
        show: str = "",
        leading_icon: str = "",
        placeholder: str = "",
        clearable: bool = False,
        height: int = 34,
    ) -> None:
        host_bg = _safe_parent_bg(parent, P["surface"]) if outer_bg is None else outer_bg
        self._box_h = int(height)
        super().__init__(parent, height=self._box_h, bg=host_bg, bd=0, highlightthickness=0)
        self._fill = fill
        self._border = border
        self._focus_border = focus_border
        self._cur_border = border
        self._radius = int(radius)
        self._var = textvariable
        self._placeholder_lbl: tk.Label | None = None
        self._clear_btn: tk.Canvas | None = None
        self._trace_id: str | None = None
        self._poly = draw_rounded_rect(self, 0.8, 0.8, 40, self._box_h - 1.2, self._radius, fill=fill, outline=border, width=1)
        inner = tk.Frame(self, bg=fill, bd=0, highlightthickness=0)
        if leading_icon:
            ic_c = tk.Canvas(inner, width=16, height=16, bg=fill, bd=0, highlightthickness=0)
            ic_c.pack(side="left", padx=(0, 8))
            draw_icon(ic_c, leading_icon, 8, 8, 12, P["text_muted"], stroke=1.5, cutout_bg=fill)
            ic_c.bind("<Button-1>", lambda _e: self.entry.focus_set())
        entry_host = tk.Frame(inner, bg=fill, bd=0, highlightthickness=0)
        entry_host.pack(side="left", fill="both", expand=True)
        ek: dict[str, Any] = {
            "bg": fill,
            "fg": P["text"],
            "insertbackground": P["text"],
            "disabledbackground": P["surface_alt"],
            "disabledforeground": P["text_muted"],
            "relief": "flat",
            "bd": 0,
            "highlightthickness": 0,
            "font": font_tuple,
        }
        if textvariable is not None:
            ek["textvariable"] = textvariable
        if width is not None:
            ek["width"] = width
        if show:
            ek["show"] = show
        self.entry = tk.Entry(entry_host, **ek)
        self.entry.pack(side="left", fill="both", expand=True)
        if placeholder:
            ph = tk.Label(entry_host, text=placeholder, bg=fill, fg=P["text_muted"], font=font_tuple, anchor="w", cursor="xterm")
            ph.bind("<Button-1>", lambda _e: self.entry.focus_set())
            self._placeholder_lbl = ph
        if clearable and textvariable is not None:
            cb = tk.Canvas(inner, width=18, height=18, bg=fill, bd=0, highlightthickness=0, cursor="hand2")
            draw_icon(cb, "close", 9, 9, 9, P["text_muted"], stroke=1.5)
            cb.bind("<Enter>", lambda _e, c=cb: self._draw_clear(c, P["text"]))
            cb.bind("<Leave>", lambda _e, c=cb: self._draw_clear(c, P["text_muted"]))
            cb.bind("<Button-1>", lambda _e: self._clear_text())
            self._clear_btn = cb
        if suffix_text:
            tk.Label(inner, text=suffix_text, bg=fill, fg=suffix_fg, font=(FONT_MONO, 9, "bold")).pack(side="left", padx=(4, 0))
        self._win_id = self.create_window((11, self._box_h / 2.0), window=inner, anchor="w")
        self.entry.bind("<FocusIn>", lambda _e: self._set_focus(True), add="+")
        self.entry.bind("<FocusOut>", lambda _e: self._set_focus(False), add="+")
        if textvariable is not None and (placeholder or clearable):
            try:
                self._trace_id = textvariable.trace_add("write", lambda *_: self._sync_overlay())
            except Exception:
                self._trace_id = None
        elif placeholder:
            self.entry.bind("<KeyRelease>", lambda _e: self._sync_overlay(), add="+")
        self.bind("<Configure>", self._on_cfg)
        self.bind("<Destroy>", self._on_destroy)
        self._sync_overlay()

    def _draw_clear(self, canvas: tk.Canvas, color: str) -> None:
        canvas.delete("all")
        draw_icon(canvas, "close", 9, 9, 9, color, stroke=1.5)

    def _clear_text(self) -> None:
        if self._var is not None:
            self._var.set("")
        else:
            self.entry.delete(0, "end")
        self._sync_overlay()
        self.entry.focus_set()

    def _sync_overlay(self) -> None:
        try:
            raw = str(self._var.get()) if self._var is not None else str(self.entry.get())
        except Exception:
            raw = ""
        empty = len(raw) == 0
        if self._placeholder_lbl is not None:
            try:
                if empty:
                    self._placeholder_lbl.place(x=1, rely=0.5, anchor="w")
                else:
                    self._placeholder_lbl.place_forget()
            except tk.TclError:
                pass
        if self._clear_btn is not None:
            try:
                if empty:
                    self._clear_btn.pack_forget()
                else:
                    self._clear_btn.pack(side="left", padx=(6, 0))
            except tk.TclError:
                pass

    def _on_destroy(self, event: tk.Event[Any]) -> None:
        if event.widget is self and self._var is not None and self._trace_id is not None:
            try:
                self._var.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None

    def _set_focus(self, focused: bool) -> None:
        self._cur_border = self._focus_border if focused else self._border
        try:
            self.itemconfigure(self._poly, outline=self._cur_border)
        except tk.TclError:
            pass

    def _on_cfg(self, event: tk.Event[Any]) -> None:
        w = max(24, int(event.width))
        h = max(24, int(event.height))
        update_rounded_rect(self, self._poly, 0.8, 0.8, w - 1.2, h - 1.2, self._radius)
        self.itemconfigure(self._poly, outline=self._cur_border)
        self.coords(self._win_id, 11, h / 2.0)
        self.itemconfigure(self._win_id, width=max(10, w - 22))


def center_modal(modal: tk.Toplevel, parent: tk.Misc, width: int, height: int, min_w: int = 340, min_h: int = 260) -> None:
    parent.update_idletasks()
    left, top, right, bottom = get_work_area(parent)
    area_w = max(320, right - left)
    area_h = max(240, bottom - top)
    max_w = max(300, area_w - 28)
    max_h = max(220, area_h - 36)
    fit_w = min(width, max_w)
    fit_h = min(height, max_h)
    eff_min_w = min(min_w, fit_w)
    eff_min_h = min(min_h, fit_h)
    px = parent.winfo_rootx()
    py = parent.winfo_rooty()
    pw = parent.winfo_width()
    ph = parent.winfo_height()
    x = px + (pw - fit_w) // 2
    y = py + (ph - fit_h) // 2
    x = max(left + 8, min(x, right - fit_w - 8))
    y = max(top + 8, min(y, bottom - fit_h - 8))
    modal.minsize(eff_min_w, eff_min_h)
    modal.geometry(f"{fit_w}x{fit_h}+{x}+{y}")


class WrapFrame(tk.Frame):
    def __init__(self, parent: tk.Misc, bg: str = P["bg"], hgap: int = 6, vgap: int = 6, align: str = "left") -> None:
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self._hgap = hgap
        self._vgap = vgap
        self._align = align
        self._flow_items: list[tk.Widget] = []
        self._last_width = 0
        self._last_height = 0
        self._job: str | None = None
        self.bind("<Configure>", self._on_configure)

    def add_item(self, widget: tk.Widget) -> tk.Widget:
        if widget not in self._flow_items:
            self._flow_items.append(widget)
        self._schedule_reflow()
        return widget

    def preferred_width(self) -> int:
        alive = [c for c in self._flow_items if c.winfo_exists()]
        if not alive:
            return 1
        total = sum(max(1, int(c.winfo_reqwidth())) for c in alive)
        return total + self._hgap * max(0, len(alive) - 1)

    def _on_configure(self, event: tk.Event[Any]) -> None:
        w = int(event.width)
        if w > 1 and abs(w - self._last_width) >= 2:
            self._last_width = w
            self.reflow(w)

    def _schedule_reflow(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        try:
            self._job = self.after(10, self.reflow)
        except tk.TclError:
            self._job = None

    def reflow(self, width_override: int | None = None) -> None:
        self._job = None
        try:
            if not self.winfo_exists():
                return
            max_w = int(width_override) if width_override is not None else int(self.winfo_width())
            if max_w <= 1:
                max_w = int(self.winfo_reqwidth())
            if max_w <= 1:
                max_w = 600
            rows: list[list[tuple[tk.Widget, int, int]]] = []
            current: list[tuple[tk.Widget, int, int]] = []
            cur_w = 0
            for child in self._flow_items:
                if not child.winfo_exists():
                    continue
                cw = max(1, int(child.winfo_reqwidth()))
                ch = max(1, int(child.winfo_reqheight()))
                place_w = min(cw, max_w)
                need = place_w if not current else (cur_w + self._hgap + place_w)
                if current and need > max_w:
                    rows.append(current)
                    current = [(child, place_w, ch)]
                    cur_w = place_w
                else:
                    current.append((child, place_w, ch))
                    cur_w = need
            if current:
                rows.append(current)
            y = 0
            for row_items in rows:
                row_w = sum(pw for _, pw, _ in row_items) + self._hgap * max(0, len(row_items) - 1)
                row_h = max(ch for _, _, ch in row_items)
                if self._align == "center":
                    x = max(0, (max_w - row_w) // 2)
                elif self._align == "right":
                    x = max(0, max_w - row_w)
                else:
                    x = 0
                for child, pw, ch in row_items:
                    cy = y + (row_h - ch) // 2
                    child.place(x=x, y=cy, width=pw, height=ch)
                    x += pw + self._hgap
                y += row_h + self._vgap
            total_h = max(1, y - self._vgap) if rows else 1
            if total_h != self._last_height:
                self._last_height = total_h
                self.configure(height=total_h)
        except tk.TclError:
            pass


class ScrollableFrame(tk.Frame):
    def __init__(self, parent: tk.Misc, bg: str = P["bg"]) -> None:
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self.canvas = tk.Canvas(self, bg=bg, bd=0, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Dark.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=bg, bd=0, highlightthickness=0)
        self._window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y", padx=(2, 0))
        self.inner.bind("<Configure>", self._sync_region)
        self.canvas.bind("<Configure>", self._sync_width)
        self.canvas.bind("<Enter>", self._attach_wheel)
        self.canvas.bind("<Leave>", self._detach_wheel)
        self.inner.bind("<Enter>", self._attach_wheel)
        self.inner.bind("<Leave>", self._detach_wheel)

    def _sync_region(self, _event: tk.Event[Any] | None = None) -> None:
        try:
            bbox = self.canvas.bbox("all")
            if bbox:
                self.canvas.configure(scrollregion=bbox)
                if (bbox[3] - bbox[1]) <= max(1, self.canvas.winfo_height()):
                    self.canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _sync_width(self, event: tk.Event[Any]) -> None:
        try:
            self.canvas.itemconfigure(self._window_id, width=max(1, int(event.width)))
            bbox = self.canvas.bbox("all")
            if bbox and (bbox[3] - bbox[1]) <= max(1, int(event.height)):
                self.canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _can_scroll(self) -> bool:
        try:
            if not self.winfo_exists():
                return False
            bbox = self.canvas.bbox("all")
            if not bbox:
                return False
            return (bbox[3] - bbox[1]) > self.canvas.winfo_height()
        except tk.TclError:
            return False

    def _on_wheel(self, event: tk.Event[Any]) -> None:
        if not self._can_scroll():
            return
        if getattr(event, "num", None) == 4:
            self.canvas.yview_scroll(-3, "units")
        elif getattr(event, "num", None) == 5:
            self.canvas.yview_scroll(3, "units")
        elif event.delta:
            step = -1 if event.delta > 0 else 1
            self.canvas.yview_scroll(step * 3, "units")

    def _attach_wheel(self, _event: tk.Event[Any]) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        self.canvas.bind_all("<Button-4>", self._on_wheel)
        self.canvas.bind_all("<Button-5>", self._on_wheel)

    def _detach_wheel(self, _event: tk.Event[Any]) -> None:
        try:
            if not self.winfo_exists():
                return
            px, py = self.winfo_pointerxy()
            target = self.winfo_containing(px, py)
            if is_descendant(target, self):
                return
            self.canvas.unbind_all("<MouseWheel>")
            self.canvas.unbind_all("<Button-4>")
            self.canvas.unbind_all("<Button-5>")
        except tk.TclError:
            pass


class ScalingPreviewCanvas(tk.Canvas):
    def __init__(self, parent: tk.Misc, width: int = 236, height: int = 152) -> None:
        host_bg = _safe_parent_bg(parent, P["surface"])
        super().__init__(parent, width=width, height=height, bg=host_bg, bd=0, highlightthickness=0)
        self._canvas_w = width
        self._canvas_h = height
        self._mode = "keep"
        self.render("keep")

    def set_size(self, width: int, height: int) -> None:
        w = max(170, int(width))
        h = max(116, int(height))
        if w == self._canvas_w and h == self._canvas_h:
            return
        self._canvas_w = w
        self._canvas_h = h
        self.configure(width=w, height=h)
        self.render(self._mode)

    def render(self, mode: str) -> None:
        self._mode = mode
        self.delete("all")
        w, h = self._canvas_w, self._canvas_h
        draw_rounded_rect(self, 1, 1, w - 1, h - 1, 10, fill=P["input"], outline=P["border"], width=1)
        bx0, by0, bx1, by1 = 18, 14, w - 18, h - 38
        draw_rounded_rect(self, bx0 - 4, by0 - 4, bx1 + 4, by1 + 4, 8, fill=P["bg"], outline=P["border_strong"], width=1)
        draw_rounded_rect(self, bx0, by0, bx1, by1, 5, fill=P["canvas_well"], outline="")

        sw = bx1 - bx0
        sh = by1 - by0
        cx = (bx0 + bx1) / 2.0
        cy = (by0 + by1) / 2.0

        captions = {
            "keep": "Текущая настройка драйвера",
            "aspect_ratio": "Пропорции 4:3 с полосами",
            "stretch": "Кадр 4:3 на всю ширину 16:9",
            "center": "Вывод 1:1 по центру экрана",
            "integer": "Кратное увеличение пикселей",
        }

        if mode == "stretch":
            draw_rounded_rect(self, bx0 + 2, by0 + 2, bx1 - 2, by1 - 2, 4, fill=P["accent_soft"], outline=P["accent"], width=1.6)
            self.create_line(bx0 + 14, cy, cx - 32, cy, fill=P["text"], width=1.6, arrow=tk.FIRST)
            self.create_line(cx + 32, cy, bx1 - 14, cy, fill=P["text"], width=1.6, arrow=tk.LAST)
            self.create_text(cx, cy, text="РАСТЯГ", fill=P["text"], font=(FONT_MONO, 8, "bold"))
        elif mode == "aspect_ratio":
            fw = min(sw - 6, sh * (4.0 / 3.0))
            fx0, fx1 = cx - fw / 2.0, cx + fw / 2.0
            draw_rounded_rect(self, fx0, by0 + 2, fx1, by1 - 2, 4, fill=P["surface_alt"], outline=P["text"], width=1.5)
            self.create_text(cx, cy, text="4 : 3", fill=P["text"], font=(FONT_MONO, 9, "bold"))
        elif mode == "center":
            fw = sw * 0.56
            fh = sh * 0.62
            draw_rounded_rect(self, cx - fw / 2.0, cy - fh / 2.0, cx + fw / 2.0, cy + fh / 2.0, 4, fill=P["surface_alt"], outline=P["text"], width=1.5)
            self.create_text(cx, cy, text="1 : 1", fill=P["text"], font=(FONT_MONO, 9, "bold"))
        elif mode == "integer":
            fw = sw * 0.62
            fh = sh * 0.72
            x0, y0, x1, y1 = cx - fw / 2.0, cy - fh / 2.0, cx + fw / 2.0, cy + fh / 2.0
            draw_rounded_rect(self, x0, y0, x1, y1, 4, fill=P["accent_soft"], outline=P["accent"], width=1.5)
            step = 12
            gx = x0 + step
            while gx < x1:
                self.create_line(gx, y0 + 2, gx, y1 - 2, fill=P["border_strong"])
                gx += step
            gy = y0 + step
            while gy < y1:
                self.create_line(x0 + 2, gy, x1 - 2, gy, fill=P["border_strong"])
                gy += step
            self.create_text(cx, cy, text="INT", fill=P["text"], font=(FONT_MONO, 9, "bold"))
        else:
            self.create_rectangle(bx0 + 7, by0 + 7, bx1 - 7, by1 - 7, fill=P["surface"], outline=P["border_strong"], dash=(4, 3))
            self.create_text(cx, cy, text="AUTO", fill=P["text_muted"], font=(FONT_MONO, 9, "bold"))

        neck_w = 16
        draw_rounded_rect(self, cx - neck_w / 2.0, by1 + 4, cx + neck_w / 2.0, by1 + 11, 2, fill=P["border_strong"], outline="")
        draw_rounded_rect(self, cx - 30, by1 + 10, cx + 30, by1 + 15, 2, fill=P["border_hover"], outline="")
        self.create_text(cx, h - 10, text=captions.get(mode, ""), fill=P["text_muted"], font=(FONT_UI, 7), width=max(120, w - 16))


class KpiMetricCard(RoundedCard):
    def __init__(self, parent: tk.Misc, title: str, bar_color: str = P["accent"]) -> None:
        super().__init__(
            parent,
            fill=P["surface"],
            border=P["border"],
            radius=12,
            pad_x=1,
            pad_y=1,
            inner_padx=15,
            inner_pady=13,
            stretch_body=True,
        )
        self._bar_color = bar_color
        self._pct = 0.0
        self._compact_font = False
        inner = self.body

        head = tk.Frame(inner, bg=P["surface"])
        head.pack(fill="x")
        tk.Label(head, text=title, bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9), anchor="w").pack(side="left")
        self.badge_lbl = tk.Label(head, text="", bg=P["surface_alt"], fg=P["text_secondary"], font=(FONT_MONO, 8), padx=7, pady=1)
        self.badge_lbl.pack(side="right")
        self.badge_lbl.pack_forget()

        self.value_lbl = tk.Label(inner, text="—", bg=P["surface"], fg=P["text"], font=(FONT_MONO, 19, "bold"), anchor="w")
        self.value_lbl.pack(fill="x", pady=(6, 2))

        self.sub_lbl = tk.Label(inner, text="Нет данных", bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
        self.sub_lbl.pack(fill="x", pady=(0, 9))

        self.bar = tk.Canvas(inner, height=5, bg=P["surface"], bd=0, highlightthickness=0)
        self.bar.pack(fill="x")
        self.bar.bind("<Configure>", lambda _e: self._draw_bar())

        self.stats_lbl = tk.Label(inner, text="Мин —   Сред —   Макс —", bg=P["surface"], fg=P["text_muted"], font=(FONT_MONO, 7), anchor="w", justify="left")
        self.stats_lbl.pack(fill="x", pady=(8, 0))

        bind_dynamic_wrap(self.sub_lbl, inner, margin=30, min_width=100)
        bind_dynamic_wrap(self.stats_lbl, inner, margin=30, min_width=100)
        self.bind("<Configure>", self._on_resize, add="+")

    def _on_resize(self, event: tk.Event[Any]) -> None:
        w = int(event.width)
        if w <= 1:
            return
        compact = w < 210
        if compact != self._compact_font:
            self._compact_font = compact
            self.value_lbl.configure(font=(FONT_MONO, 15 if compact else 19, "bold"))

    def _draw_bar(self) -> None:
        self.bar.delete("all")
        w = max(8, self.bar.winfo_width())
        draw_rounded_rect(self.bar, 0, 0.5, w, 4.5, 2.0, fill=P["input"], outline="")
        fill_w = int(round(w * max(0.0, min(100.0, self._pct)) / 100.0))
        color = P["accent"] if self._pct >= 80.0 else self._bar_color
        if fill_w >= 4:
            draw_rounded_rect(self.bar, 0, 0.5, fill_w, 4.5, 2.0, fill=color, outline="")
        elif fill_w > 0:
            self.bar.create_oval(0, 0.5, 4, 4.5, fill=color, outline="")

    def update_metric(
        self,
        value_text: str,
        sub_text: str,
        pct: float | None,
        stats_text: str,
        badge_text: str = "",
        badge_fg: str = P["text_secondary"],
    ) -> None:
        self.value_lbl.configure(text=value_text)
        self.sub_lbl.configure(text=sub_text)
        self.stats_lbl.configure(text=stats_text)
        self._pct = 0.0 if pct is None else float(pct)
        self._draw_bar()
        if badge_text:
            self.badge_lbl.configure(text=badge_text, fg=badge_fg)
            self.badge_lbl.pack(side="right")
        else:
            self.badge_lbl.pack_forget()


class MetricChartCanvas(RoundedCard):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        series: list[tuple[str, str, str, str | None, bool]],
        unit: str = "%",
        fixed_range: tuple[float, float] | None = (0.0, 100.0),
        height: int = 168,
    ) -> None:
        super().__init__(
            parent,
            fill=P["surface"],
            border=P["border"],
            radius=12,
            pad_x=1,
            pad_y=1,
            stretch_body=True,
        )
        self.series = series
        self.unit = unit
        self.fixed_range = fixed_range
        self._rows: list[dict[str, Any]] = []
        self._stacked_head: bool | None = None

        self._header = tk.Frame(self.body, bg=P["surface"], padx=14, pady=10)
        self._header.pack(fill="x")
        self._title_lbl = tk.Label(self._header, text=title, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9, "bold"), anchor="w")
        self._legend = WrapFrame(self._header, bg=P["surface"], hgap=10, vgap=2)
        for _, label, color, _, _ in series:
            item = tk.Frame(self._legend, bg=P["surface"])
            swatch = tk.Canvas(item, width=8, height=8, bg=P["surface"], bd=0, highlightthickness=0)
            swatch.pack(side="left", padx=(0, 4), pady=3)
            swatch.create_oval(1, 1, 7, 7, fill=color, outline="")
            tk.Label(item, text=label, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8)).pack(side="left")
            self._legend.add_item(item)
        self._title_lbl.pack(side="left")
        self._legend.pack(side="right")
        self._header.bind("<Configure>", self._sync_header)

        self.canvas = tk.Canvas(self.body, height=height, bg=P["surface"], bd=0, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.canvas.bind("<Configure>", lambda _e: self._redraw())

    def _sync_header(self, event: tk.Event[Any]) -> None:
        w = int(event.width)
        if w <= 1:
            return
        threshold = 390 + max(0, len(self.series) - 2) * 55
        stack = w < threshold
        if stack != self._stacked_head:
            self._stacked_head = stack
            self._title_lbl.pack_forget()
            self._legend.pack_forget()
            if stack:
                self._legend.configure(width=1)
                self._title_lbl.pack(fill="x", anchor="w")
                self._legend.pack(fill="x", pady=(4, 0))
            else:
                self._title_lbl.pack(side="left")
                self._legend.pack(side="right")
        if stack:
            self._legend.reflow(max(80, w - 28))
        else:
            avail_w = max(80, w - int(self._title_lbl.winfo_reqwidth()) - 40)
            nat_w = self._legend.preferred_width()
            legend_w = min(avail_w, max(60, nat_w))
            self._legend.configure(width=legend_w)
            self._legend.reflow(legend_w)

    def set_data(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self._redraw()

    def _compute_bounds(self) -> tuple[float, float]:
        if self.fixed_range is not None:
            return self.fixed_range
        vals: list[float] = []
        for row in self._rows:
            for key, _, _, _, _ in self.series:
                val = row.get(key)
                if val is not None:
                    vals.append(float(val))
        if not vals:
            return (20.0, 100.0)
        lo = max(0.0, (min(vals) // 10.0) * 10.0 - 10.0)
        hi = max(lo + 20.0, ((max(vals) // 10.0) + 1.0) * 10.0 + 10.0)
        return (lo, min(130.0, hi))

    def _redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        w = max(120, c.winfo_width())
        h = max(90, c.winfo_height())
        draw_rounded_rect(c, 0, 0, w, h, 8, fill=P["input"], outline=P["border"], width=1)
        pad_l, pad_r, pad_t, pad_b = 40, 12, 12, 22
        pw = max(10, w - pad_l - pad_r)
        ph = max(10, h - pad_t - pad_b)

        y_min, y_max = self._compute_bounds()
        span_y = max(1.0, y_max - y_min)

        for i in range(5):
            frac = i / 4.0
            y = pad_t + ph * (1.0 - frac)
            val = y_min + span_y * frac
            if i > 0:
                c.create_line(pad_l, y, pad_l + pw, y, fill=P["border"], dash=(2, 4))
            else:
                c.create_line(pad_l, y, pad_l + pw, y, fill=P["border"])
            c.create_text(pad_l - 6, y, text=f"{int(round(val))}{self.unit}", fill=P["text_muted"], font=(FONT_MONO, 7), anchor="e")

        if not self._rows:
            c.create_text(pad_l + pw / 2.0, pad_t + ph / 2.0, text="Нет данных за выбранный интервал", fill=P["text_muted"], font=(FONT_UI, 9), width=max(90, pw - 16))
            return

        t_start = int(self._rows[0]["ts"])
        t_end = int(self._rows[-1]["ts"])
        span_t = max(1, t_end - t_start)

        ticks = (
            ((0.0, "nw", t_start), (0.5, "n", int((t_start + t_end) / 2)), (1.0, "ne", t_end))
            if pw >= 190
            else ((0.0, "nw", t_start), (1.0, "ne", t_end))
        )
        for frac, anchor, ts_val in ticks:
            lx = pad_l + pw * frac
            stamp = datetime.fromtimestamp(ts_val).strftime("%H:%M:%S")
            c.create_text(lx, pad_t + ph + 5, text=stamp, fill=P["text_muted"], font=(FONT_MONO, 7), anchor=anchor)

        any_drawn = False
        base_y = pad_t + ph
        count = len(self._rows)

        for key, _, color, fill_color, dashed in self.series:
            segment: list[tuple[float, float]] = []

            def flush_segment(pts: list[tuple[float, float]]) -> None:
                nonlocal any_drawn
                if not pts:
                    return
                any_drawn = True
                if len(pts) == 1:
                    px, py = pts[0]
                    c.create_oval(px - 3, py - 3, px + 3, py + 3, fill=color, outline="")
                    return
                if fill_color:
                    poly: list[float] = [pts[0][0], base_y]
                    for px, py in pts:
                        poly.extend([px, py])
                    poly.extend([pts[-1][0], base_y])
                    c.create_polygon(*poly, fill=fill_color, outline="")
                flat: list[float] = []
                for px, py in pts:
                    flat.extend([px, py])
                if dashed:
                    c.create_line(*flat, fill=color, width=1.8, dash=(5, 3))
                else:
                    c.create_line(*flat, fill=color, width=1.8, smooth=True)

            for idx, row in enumerate(self._rows):
                val = row.get(key)
                if val is None:
                    flush_segment(segment)
                    segment = []
                    continue
                if t_end > t_start:
                    x = pad_l + ((int(row["ts"]) - t_start) / float(span_t)) * pw
                else:
                    x = pad_l + (idx / float(max(1, count - 1))) * pw
                clamped = max(y_min, min(y_max, float(val)))
                y = pad_t + ph - ((clamped - y_min) / span_y) * ph
                segment.append((x, y))
            flush_segment(segment)

        if not any_drawn:
            c.create_text(pad_l + pw / 2.0, pad_t + ph / 2.0, text="Датчики не передали значений", fill=P["text_muted"], font=(FONT_UI, 9), width=max(90, pw - 16))
