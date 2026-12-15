from __future__ import annotations

from collections import OrderedDict, deque
import ctypes
import dataclasses
import hashlib
import hmac
import importlib.util
import io
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import secrets
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
from urllib.parse import parse_qs, quote, urlparse
import zlib

from zeto_core.constants import (
    APP_NAME,
    APP_VERSION,
    BUILTIN_PRESETS,
    COLOR_PRESETS,
    COMMON_BACKGROUND_APPS,
    CONFIG_EXT,
    CROSSHAIR_STYLE_CHOICES,
    DB_FILENAME,
    DEFAULT_CONFIG_VALUES,
    DEFAULT_SETTINGS,
    FIELD_SPECS,
    FPS_QUICK_VALUES,
    IGPU_STRETCH_LABELS,
    MONITOR_INTERVAL_CHOICES,
    MONITOR_RANGES,
    MONITOR_RETENTION_CHOICES,
    OVERLAY_LAYOUT_CHOICES,
    OVERLAY_POSITION_CHOICES,
    OVERLAY_PRESET_CHOICES,
    REFRESH_PRESETS,
    RESOLUTION_PRESETS,
    SCALING_MODE_LABELS,
    SECTION_META,
    SNIPPET_INSERTS,
    SOURCE_LABELS,
    get_base_dir,
    get_default_cache_dir,
    is_windows,
)
from zeto_core.covers import CoverCacheManager, has_pillow
from zeto_core.crosshair import (
    CROSSHAIR_DEFAULTS,
    CROSSHAIR_PRESETS,
    CROSSHAIR_SWATCHES,
    apply_crosshair_preset,
    apply_crosshair_profile_data,
    extract_crosshair_dict,
    parse_crosshair_profiles,
    replace_crosshair_profiles_in_extra,
)
from zeto_core.database import Database
from zeto_core.launcher import ActiveSession, GameLauncher
from zeto_core.macros import (
    ACTION_SPECS,
    MACRO_MODE_LABELS,
    MACRO_TEMPLATES,
    parse_macros_from_extra,
    replace_macros_in_extra,
)
from zeto_core.monitor import HardwareMonitor
from zeto_core.optimizer import (
    SystemOptimizer,
    detect_primary_display_info,
    list_supported_resolutions,
    suggest_laptop_stretch_resolution,
)
from zeto_core.overlay import (
    OVERLAY_DEFAULTS,
    OVERLAY_PRESET_PATCHES,
    OVERLAY_STYLE_PRESETS,
    SAMPLE_PREVIEW_HISTORY,
    SAMPLE_PREVIEW_METRICS,
    OverlayController,
    build_overlay_items,
    compact_overlay_metrics,
)
from zeto_core.scanner import scan_all_games
from zeto_core.vconf import (
    coerce_values,
    VconfManager,
    count_active_overrides,
    parse_vconf_text,
    serialize_vconf,
    summarize_config,
)

WEBUI_DIR = Path(__file__).resolve().parent / "webui"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"

STATIC_FILES: dict[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/editors.js": ("editors.js", "application/javascript; charset=utf-8"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
    "/logo-mono.svg": ("logo-mono.svg", "image/svg+xml"),
}

THUMB_BUCKETS: tuple[int, ...] = (160, 320, 520, 720)
_BRAND_PNG_CACHE: dict[int, bytes] = {}

SC_SIZE_MAP: dict[str, int] = {
    "w": 1,
    "e": 2,
    "n": 3,
    "nw": 4,
    "ne": 5,
    "s": 6,
    "sw": 7,
    "se": 8,
}

IMAGE_EXTS: set[str] = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico"}


def _sniff_image_mime(data: bytes, path: Path) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"BM"):
        return "image/bmp"
    if data.startswith(b"\x00\x00\x01\x00"):
        return "image/x-icon"
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def _render_brand_png(size: int = 32) -> bytes:
    cached = _BRAND_PNG_CACHE.get(size)
    if cached is not None:
        return cached
    asset_png = ASSETS_DIR / "zeto_logo.png"
    if asset_png.is_file() and has_pillow():
        try:
            from PIL import Image

            with Image.open(asset_png) as im:
                out = io.BytesIO()
                im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS).save(out, format="PNG", optimize=True)
                raw = out.getvalue()
                _BRAND_PNG_CACHE[size] = raw
                return raw
        except Exception:
            pass
    scale = 64.0 / float(size)
    slope = 24.6 / 31.2
    offsets = (-0.25, 0.25)
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            ar = ag = ab = aa = 0.0
            for oy in offsets:
                gy = (y + 0.5 + oy) * scale
                tgrad = max(0.0, min(1.0, (gy - 2.0) / 60.0))
                br = 242.0 + (182.0 - 242.0) * tgrad
                bg = 56.0 + (21.0 - 56.0) * tgrad
                bb = 60.0 + (25.0 - 60.0) * tgrad
                for ox in offsets:
                    gx = (x + 0.5 + ox) * scale
                    dx = max(0.0, max(17.0 - gx, gx - 47.0))
                    dy = max(0.0, max(17.0 - gy, gy - 47.0))
                    dist = (dx * dx + dy * dy) ** 0.5
                    if dist > 15.0:
                        continue
                    pr, pg, pb = br, bg, bb
                    if dist > 13.5:
                        rim = 0.28 + (0.06 - 0.28) * tgrad
                        pr = pr + (255.0 - pr) * rim
                        pg = pg + (255.0 - pg) * rim
                        pb = pb + (255.0 - pb) * rim
                    if 14.8 <= gx <= 49.2 and 16.4 <= gy <= 47.6 and not (30.25 < gy < 33.75):
                        rx = 49.2 - (gy - 16.4) * slope
                        lx = rx - 9.8
                        hit = (gx <= rx) if gy <= 23.7 else ((gx >= lx) if gy >= 40.3 else (lx <= gx <= rx))
                        if hit:
                            pr = pg = pb = 255.0
                    ar += pr
                    ag += pg
                    ab += pb
                    aa += 1.0
            if aa <= 0.0:
                rows.extend((0, 0, 0, 0))
            else:
                rows.extend((int(ar / aa + 0.5), int(ag / aa + 0.5), int(ab / aa + 0.5), int(aa * 63.75 + 0.5)))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), 9)
    raw = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")
    _BRAND_PNG_CACHE[size] = raw
    return raw


def _resolve_brand_ico() -> Path | None:
    bundled = ASSETS_DIR / "zeto.ico"
    if bundled.is_file():
        return bundled
    return _write_brand_ico()


def _write_brand_ico() -> Path | None:
    try:
        png48 = _render_brand_png(48)
        png32 = _render_brand_png(32)
        png16 = _render_brand_png(16)
        header = struct.pack("<HHH", 0, 1, 3)
        off1 = 6 + 48
        off2 = off1 + len(png48)
        off3 = off2 + len(png32)
        e1 = struct.pack("<BBBBHHII", 48, 48, 0, 0, 1, 32, len(png48), off1)
        e2 = struct.pack("<BBBBHHII", 32, 32, 0, 0, 1, 32, len(png32), off2)
        e3 = struct.pack("<BBBBHHII", 16, 16, 0, 0, 1, 32, len(png16), off3)
        dest = Path(tempfile.gettempdir()) / "zeto_brand_v31.ico"
        dest.write_bytes(header + e1 + e2 + e3 + png48 + png32 + png16)
        return dest
    except OSError:
        return None


def _set_win_app_id(app_id: str = "ZETO.GameOptimizer.3") -> None:
    if not is_windows():
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def _enable_win_dpi() -> None:
    if not is_windows():
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def _resolve_win_hwnd(window: Any, title: str) -> int:
    if not is_windows() or window is None:
        return 0
    try:
        native = getattr(window, "native", None)
        handle = getattr(native, "Handle", None)
        if handle is not None:
            if hasattr(handle, "ToInt64"):
                val = int(handle.ToInt64())
                if val:
                    return val
            val = int(handle)
            if val:
                return val
    except Exception:
        pass
    try:
        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        user32.FindWindowW.restype = ctypes.c_void_p
        hwnd = int(user32.FindWindowW(None, title) or 0)
        if hwnd:
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
            if pid.value == os.getpid():
                return hwnd
    except Exception:
        pass
    return 0


def _apply_win_chrome(hwnd: int, ico_path: Path | None) -> None:
    if not is_windows() or not hwnd:
        return
    try:
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        dwm.DwmSetWindowAttribute.restype = ctypes.c_long
        h = ctypes.c_void_p(hwnd)
        dark = ctypes.c_int(1)
        for attr in (20, 19):
            dwm.DwmSetWindowAttribute(h, attr, ctypes.byref(dark), ctypes.sizeof(dark))
        corner = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(h, 33, ctypes.byref(corner), ctypes.sizeof(corner))
        border_col = ctypes.c_uint(0x00382A22)
        dwm.DwmSetWindowAttribute(h, 34, ctypes.byref(border_col), ctypes.sizeof(border_col))
        caption_col = ctypes.c_uint(0x00100C0A)
        dwm.DwmSetWindowAttribute(h, 35, ctypes.byref(caption_col), ctypes.sizeof(caption_col))
        text_col = ctypes.c_uint(0x00F8F4F2)
        dwm.DwmSetWindowAttribute(h, 36, ctypes.byref(text_col), ctypes.sizeof(text_col))
    except Exception:
        pass
    if ico_path and ico_path.is_file():
        try:
            user32 = ctypes.windll.user32
            user32.LoadImageW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_uint,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint,
            ]
            user32.LoadImageW.restype = ctypes.c_void_p
            user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            h_big = user32.LoadImageW(None, str(ico_path), 1, 32, 32, 0x0010)
            h_sml = user32.LoadImageW(None, str(ico_path), 1, 16, 16, 0x0010)
            if h_big:
                user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0080, 1, int(h_big))
            if h_sml:
                user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0080, 0, int(h_sml))
        except Exception:
            pass


def _post_win_move(hwnd: int) -> bool:
    if not is_windows() or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        user32.ReleaseCapture()
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0112, 0xF012, 0)
        return True
    except Exception:
        return False


def _detect_available_engines() -> list[str]:
    found: list[str] = []
    try:
        if (
            importlib.util.find_spec("PySide6") is not None
            and importlib.util.find_spec("PySide6.QtWebEngineWidgets") is not None
            and importlib.util.find_spec("PySide6.QtWebEngineCore") is not None
        ):
            found.append("qt")
    except Exception:
        pass
    try:
        if importlib.util.find_spec("webview") is not None:
            found.append("webview")
    except Exception:
        pass
    try:
        if importlib.util.find_spec("tkinter") is not None:
            found.append("tk")
    except Exception:
        pass
    return found


def _snap_thumb_width(raw: str) -> int:
    if not raw or not raw.isdigit():
        return 0
    val = int(raw)
    if val <= 0 or val > 720:
        return 0
    for bucket in THUMB_BUCKETS:
        if val <= bucket:
            return bucket
    return THUMB_BUCKETS[-1]


def _post_win_resize(hwnd: int, edge: str) -> bool:
    if not is_windows() or not hwnd:
        return False
    code = SC_SIZE_MAP.get(edge)
    if not code:
        return False
    try:
        user32 = ctypes.windll.user32
        user32.ReleaseCapture()
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0112, 0xF000 + code, 0)
        return True
    except Exception:
        return False


def _parse_window_geometry(raw: str) -> tuple[int, int]:
    default_w, default_h = 1280, 800
    text = str(raw or "").strip()
    if "x" not in text:
        return default_w, default_h
    try:
        size_part = text.split("+", 1)[0].split("-", 1)[0]
        w_s, h_s = size_part.split("x", 1)
        w = max(840, min(2560, int(w_s)))
        h = max(560, min(1600, int(h_s)))
        return w, h
    except ValueError:
        return default_w, default_h


def _resolve_dialog_mode(webview_mod: Any, kind: str) -> Any:
    enum_cls = getattr(webview_mod, "FileDialog", None)
    if enum_cls is not None:
        if kind == "open":
            for attr in ("OPEN", "LOAD"):
                if hasattr(enum_cls, attr):
                    return getattr(enum_cls, attr)
        elif kind == "save" and hasattr(enum_cls, "SAVE"):
            return enum_cls.SAVE
        elif kind == "folder" and hasattr(enum_cls, "FOLDER"):
            return enum_cls.FOLDER
    legacy = {
        "open": "OPEN_DIALOG",
        "save": "SAVE_DIALOG",
        "folder": "FOLDER_DIALOG",
    }
    return getattr(webview_mod, legacy[kind], 10)


def _normalize_dialog_result(result: Any) -> str:
    if not result:
        return ""
    if isinstance(result, (list, tuple)):
        return str(result[0]).strip() if result else ""
    return str(result).strip()


def _build_schema_payload() -> dict[str, Any]:
    return {
        "sections": [
            {"id": sid, "label": label, "description": desc}
            for sid, label, desc in SECTION_META
        ],
        "fields": [
            {
                "key": f.key,
                "section": f.section,
                "label": f.label,
                "kind": f.kind,
                "default": f.default,
                "description": f.description,
                "choices": [{"value": v, "label": lbl} for v, lbl in f.choices],
                "min_val": f.min_val,
                "max_val": f.max_val,
                "step": f.step,
            }
            for f in FIELD_SPECS
        ],
        "default_config_values": dict(DEFAULT_CONFIG_VALUES),
        "resolution_presets": [
            {"label": lbl, "width": w, "height": h}
            for lbl, w, h in RESOLUTION_PRESETS
        ],
        "refresh_presets": list(REFRESH_PRESETS),
        "fps_quick_values": list(FPS_QUICK_VALUES),
        "scaling_mode_labels": dict(SCALING_MODE_LABELS),
        "igpu_stretch_labels": dict(IGPU_STRETCH_LABELS),
        "color_presets": {k: dict(v) for k, v in COLOR_PRESETS.items()},
        "source_labels": dict(SOURCE_LABELS),
        "builtin_presets": [
            {
                "key": k,
                "description": str(v.get("description", "")),
                "category": str(v.get("category", "custom")),
            }
            for k, v in BUILTIN_PRESETS.items()
        ],
        "snippet_inserts": [
            {"label": lbl, "text": txt}
            for lbl, txt in SNIPPET_INSERTS
        ],
        "common_background_apps": list(COMMON_BACKGROUND_APPS),
        "monitor_ranges": [
            {"label": lbl, "seconds": sec}
            for lbl, sec in MONITOR_RANGES
        ],
        "monitor_interval_choices": list(MONITOR_INTERVAL_CHOICES),
        "monitor_retention_choices": list(MONITOR_RETENTION_CHOICES),
        "crosshair_styles": [
            {"value": v, "label": lbl}
            for v, lbl in CROSSHAIR_STYLE_CHOICES
        ],
        "crosshair_presets": list(CROSSHAIR_PRESETS.keys()),
        "crosshair_swatches": list(CROSSHAIR_SWATCHES),
        "crosshair_defaults": dict(CROSSHAIR_DEFAULTS),
        "macro_mode_labels": dict(MACRO_MODE_LABELS),
        "macro_action_specs": [
            {
                "id": item[0],
                "group": item[1],
                "label": item[2],
                "arg_kind": item[3],
                "default_arg": item[4],
                "description": item[5],
            }
            for item in ACTION_SPECS
        ],
        "macro_templates": [
            {
                "label": lbl,
                "macro": {
                    "name": m["name"],
                    "trigger": m["trigger"],
                    "mode": m["mode"],
                    "enabled": bool(m.get("enabled", True)),
                    "repeat": int(m.get("repeat", 1)),
                    "actions": [[a, b] for a, b in m.get("actions", [])],
                    "revert": [[a, b] for a, b in m.get("revert", [])],
                },
            }
            for lbl, m in MACRO_TEMPLATES
        ],
        "overlay_presets": [
            {"value": v, "label": lbl}
            for v, lbl in OVERLAY_PRESET_CHOICES
        ],
        "overlay_preset_patches": {k: dict(v) for k, v in OVERLAY_PRESET_PATCHES.items()},
        "overlay_style_presets": {k: dict(v) for k, v in OVERLAY_STYLE_PRESETS.items()},
        "overlay_positions": [
            {"value": v, "label": lbl}
            for v, lbl in OVERLAY_POSITION_CHOICES
        ],
        "overlay_layouts": [
            {"value": v, "label": lbl}
            for v, lbl in OVERLAY_LAYOUT_CHOICES
        ],
        "overlay_defaults": dict(OVERLAY_DEFAULTS),
        "overlay_sample_metrics": dict(SAMPLE_PREVIEW_METRICS),
        "overlay_sample_history": list(SAMPLE_PREVIEW_HISTORY),
    }


def _open_local_target(target: Path, select_file: bool = False) -> None:
    if is_windows():
        if select_file and target.is_file():
            subprocess.Popen(["explorer", f"/select,{target}"])
        else:
            os.startfile(str(target))
    elif sys.platform == "darwin":
        cmd = ["open", "-R", str(target)] if select_file else ["open", str(target)]
        subprocess.Popen(cmd)
    else:
        dest = target.parent if select_file and target.is_file() else target
        subprocess.Popen(["xdg-open", str(dest)])


class ZetoWebBridge:
    def __init__(
        self,
        db: Database,
        vconf: VconfManager,
        monitor: HardwareMonitor,
        launcher: GameLauncher,
        cache_dir: Path | None = None,
        frameless: bool = True,
        engine_label: str = "PyWebView · WebView2",
        engine_id: str = "webview",
    ) -> None:
        self.db = db
        self.vconf = vconf
        self.monitor = monitor
        self.launcher = launcher
        self.cache_dir = (cache_dir or get_default_cache_dir()).resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.covers = CoverCacheManager(db, self.cache_dir)
        self.optimizer = SystemOptimizer(db)
        self.token = secrets.token_urlsafe(24)
        self.boot_frameless = bool(frameless)
        self.boot_engine_pref = str(self.db.get_setting("ui_engine", "auto") or "auto").strip().lower()
        self.engine_label = engine_label
        self.engine_id = engine_id
        self.available_engines = _detect_available_engines()
        self.window_title = f"{APP_NAME} — Game Optimizer  [ v{APP_VERSION} ]"
        self.thumbs_dir = self.cache_dir / ".thumbs"

        self._host: Any = None
        self._window: Any = None
        self._webview_mod: Any = None
        self._hwnd: int = 0
        self._maximized: bool = False
        self._ico_path: Path | None = None
        self._server: ThreadingHTTPServer | None = None
        self._server_thread: threading.Thread | None = None
        self.base_url: str = ""
        self._restart_requested: bool = False
        self._closed: bool = False

        self._lock = threading.RLock()
        self._latest_sample: dict[str, Any] | None = None
        self._session_info: dict[str, Any] | None = None
        self._session_logs: deque[str] = deque(maxlen=800)
        self._last_log_title: str = ""
        self._last_log_config: str = ""
        self._scan_state: dict[str, Any] = {
            "running": False,
            "found": 0,
            "added": 0,
            "error": "",
            "rev": 0,
        }
        self._cover_rev: int = 0
        self._cover_stats_cache: tuple[int, int] = (0, 0)
        self._cover_stats_rev: int = -1
        self._cover_stats_ts: float = 0.0
        self._static_cache: dict[str, tuple[int, int, str, bytes]] = {}
        self._cover_mem_cache: OrderedDict[tuple[str, int, int, int], tuple[str, str, bytes]] = OrderedDict()
        self._cover_mem_bytes: int = 0
        self._cover_mem_limit: int = 28 * 1024 * 1024
        self._preview_files: dict[str, Path] = {}
        self._preview_ctrl = OverlayController(get_base_dir())
        self._preview_show_xhair = False
        self._preview_show_hud = False
        self._disp_preview_active = False
        self._disp_preview_cancel: threading.Event | None = None
        self._disp_preview_snap: dict[str, Any] | None = None
        self._preview_cfg_name = ""
        self._preview_refresh_ms = 500
        self._preview_stop = threading.Event()
        self._preview_thread: threading.Thread | None = None
        self._schema = _build_schema_payload()

        self.monitor.add_listener(self._on_monitor_sample)
        self.covers.add_listener(self._on_cover_updated)

    def attach_host(self, host: Any, ico_path: Path | None = None) -> None:
        self._host = host
        self._ico_path = ico_path

    def attach_window(self, window: Any, webview_mod: Any, ico_path: Path | None = None) -> None:
        self._window = window
        self._webview_mod = webview_mod
        self._ico_path = ico_path

    def on_window_shown(self) -> None:
        self._hwnd = _resolve_win_hwnd(self._window, self.window_title)
        _apply_win_chrome(self._hwnd, self._ico_path)

    def on_window_maximized(self) -> None:
        with self._lock:
            self._maximized = True

    def on_window_restored(self) -> None:
        with self._lock:
            self._maximized = False

    def start_background(self) -> None:
        if self.db.get_bool_setting("monitoring_enabled", True):
            self.monitor.start()
        if self.db.get_bool_setting("fetch_covers_online", True):
            try:
                self.covers.enqueue_missing()
            except Exception:
                pass

    def shutdown(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._stop_desktop_preview()
        self._finish_display_preview()
        try:
            if not self._maximized:
                w = 0
                h = 0
                if self._host is not None:
                    w, h = self._host.get_size()
                elif self._window is not None:
                    w = int(getattr(self._window, "width", 0) or 0)
                    h = int(getattr(self._window, "height", 0) or 0)
                if w >= 760 and h >= 500:
                    self.db.set_setting("window_geometry", f"{w}x{h}")
        except Exception:
            pass
        try:
            self.monitor.remove_listener(self._on_monitor_sample)
        except Exception:
            pass
        try:
            self.covers.remove_listener(self._on_cover_updated)
        except Exception:
            pass
        try:
            self.covers.stop()
        except Exception:
            pass
        try:
            self.monitor.stop()
        except Exception:
            pass
        self.stop_server()

    def _invalidate_cover_cache(self, clear_thumbs: bool = False) -> None:
        with self._lock:
            self._cover_stats_rev = -1
            self._cover_stats_ts = 0.0
            self._cover_mem_cache.clear()
            self._cover_mem_bytes = 0
        if clear_thumbs and self.thumbs_dir.is_dir():
            for item in self.thumbs_dir.iterdir():
                try:
                    if item.is_file():
                        item.unlink()
                except OSError:
                    continue

    def _get_cached_cover_stats(self, force: bool = False) -> tuple[int, int]:
        now = time.monotonic()
        with self._lock:
            if not force and self._cover_stats_rev == self._cover_rev and (now - self._cover_stats_ts) < 30.0:
                return self._cover_stats_cache
            target_rev = self._cover_rev
        stats = self.covers.get_cache_stats()
        with self._lock:
            self._cover_stats_cache = stats
            self._cover_stats_rev = target_rev
            self._cover_stats_ts = now
        return stats

    def _load_static_asset(self, fname: str) -> tuple[str, bytes] | None:
        fpath = WEBUI_DIR / fname
        try:
            st = fpath.stat()
        except OSError:
            return None
        with self._lock:
            hit = self._static_cache.get(fname)
            if hit is not None and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
                return hit[2], hit[3]
        try:
            raw = fpath.read_bytes()
        except OSError:
            return None
        if fname == "index.html":
            raw = raw.decode("utf-8").replace("__ZETO_TOKEN__", self.token).encode("utf-8")
        etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
        with self._lock:
            self._static_cache[fname] = (st.st_mtime_ns, st.st_size, etag, raw)
        return etag, raw

    def _load_cover_bytes(self, target: Path, mtime_ns: int, size: int, thumb_w: int) -> tuple[str, str, bytes] | None:
        key = (str(target), mtime_ns, size, thumb_w)
        with self._lock:
            hit = self._cover_mem_cache.get(key)
            if hit is not None:
                self._cover_mem_cache.move_to_end(key)
                return hit
        etag = f'"{mtime_ns:x}-{size:x}-w{thumb_w}"' if thumb_w else f'"{mtime_ns:x}-{size:x}"'
        data: bytes | None = None
        mime = ""
        if thumb_w > 0 and has_pillow():
            digest = hashlib.blake2b(f"{target}|{mtime_ns}|{size}|{thumb_w}".encode("utf-8", "replace"), digest_size=12).hexdigest()
            thumb_path = self.thumbs_dir / f"{digest}.jpg"
            if thumb_path.is_file():
                try:
                    data = thumb_path.read_bytes()
                    mime = "image/jpeg"
                except OSError:
                    data = None
            if data is None:
                try:
                    from PIL import Image

                    with Image.open(target) as im:
                        w0, h0 = im.size
                        if w0 > thumb_w and w0 > 0 and h0 > 0:
                            nh = max(1, int(round(h0 * (thumb_w / float(w0)))))
                            rgb = im.convert("RGB").resize((thumb_w, nh), Image.Resampling.LANCZOS)
                            buf = io.BytesIO()
                            rgb.save(buf, format="JPEG", quality=84, optimize=True)
                            data = buf.getvalue()
                            mime = "image/jpeg"
                            try:
                                self.thumbs_dir.mkdir(parents=True, exist_ok=True)
                                tmp = self.thumbs_dir / f"{digest}.tmp"
                                tmp.write_bytes(data)
                                tmp.replace(thumb_path)
                            except OSError:
                                pass
                except Exception:
                    data = None
        if data is None:
            try:
                data = target.read_bytes()
            except OSError:
                return None
            mime = _sniff_image_mime(data, target)
        if len(data) <= 4 * 1024 * 1024:
            with self._lock:
                old = self._cover_mem_cache.pop(key, None)
                if old is not None:
                    self._cover_mem_bytes -= len(old[2])
                self._cover_mem_cache[key] = (etag, mime, data)
                self._cover_mem_bytes += len(data)
                while len(self._cover_mem_cache) > 64 or self._cover_mem_bytes > self._cover_mem_limit:
                    _, evicted = self._cover_mem_cache.popitem(last=False)
                    self._cover_mem_bytes -= len(evicted[2])
        return etag, mime, data

    def start_server(self) -> str:
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _write_packet(
                self,
                status: int,
                headers: list[tuple[str, str]],
                body: bytes = b"",
            ) -> None:
                try:
                    phrase = HTTPStatus(status).phrase
                except ValueError:
                    phrase = "OK"
                conn_req = self.headers.get("Connection", "").strip().lower()
                should_close = conn_req == "close" or self.request_version < "HTTP/1.1" or int(status) >= 400
                self.close_connection = should_close
                lines = [
                    f"HTTP/1.1 {int(status)} {phrase}",
                    f"Connection: {'close' if should_close else 'keep-alive'}",
                ]
                for hk, hv in headers:
                    lines.append(f"{hk}: {hv}")
                lines.append("")
                lines.append("")
                packet = "\r\n".join(lines).encode("latin-1") + body
                try:
                    self.connection.sendall(packet)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    self.close_connection = True

            def _send_bytes(
                self,
                status: int,
                body: bytes,
                content_type: str,
                cache_control: str = "no-store",
                etag: str = "",
            ) -> None:
                headers = [
                    ("Content-Type", content_type),
                    ("Content-Length", str(len(body))),
                    ("Cache-Control", cache_control),
                    ("X-Content-Type-Options", "nosniff"),
                    ("Referrer-Policy", "no-referrer"),
                ]
                if etag:
                    headers.append(("ETag", etag))
                self._write_packet(status, headers, body)

            def _send_json(self, status: int, payload: dict[str, Any]) -> None:
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send_bytes(status, raw, "application/json; charset=utf-8")

            def _check_origin(self) -> bool:
                origin = self.headers.get("Origin", "").strip()
                if not origin:
                    return True
                return origin == bridge.base_url

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                route = parsed.path
                if route == "/favicon.ico":
                    self._send_bytes(HTTPStatus.OK, _render_brand_png(32), "image/png", "public, max-age=86400")
                    return
                if route == "/brand.png":
                    self._send_bytes(HTTPStatus.OK, _render_brand_png(64), "image/png", "public, max-age=86400")
                    return
                if route == "/cover":
                    qs = parse_qs(parsed.query)
                    tok = qs.get("t", [""])[0]
                    if not hmac.compare_digest(tok, bridge.token):
                        self._send_bytes(HTTPStatus.FORBIDDEN, b"forbidden", "text/plain; charset=utf-8")
                        return
                    pv_id = qs.get("pv", [""])[0]
                    gid_s = qs.get("gid", [""])[0]
                    target: Path | None = None
                    if pv_id:
                        target = bridge.resolve_preview_file(pv_id)
                    elif gid_s.isdigit():
                        target = bridge.resolve_game_cover(int(gid_s))
                    if target is None or not target.is_file():
                        self._send_bytes(HTTPStatus.NOT_FOUND, b"not found", "text/plain; charset=utf-8")
                        return
                    try:
                        st = target.stat()
                    except OSError:
                        self._send_bytes(HTTPStatus.NOT_FOUND, b"unreadable", "text/plain; charset=utf-8")
                        return
                    thumb_w = _snap_thumb_width(qs.get("w", [""])[0])
                    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}-w{thumb_w}"' if thumb_w else f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
                    if self.headers.get("If-None-Match", "").strip() == etag:
                        self._write_packet(
                            HTTPStatus.NOT_MODIFIED,
                            [
                                ("ETag", etag),
                                ("Cache-Control", "private, max-age=31536000, immutable"),
                                ("Content-Length", "0"),
                            ],
                        )
                        return
                    loaded = bridge._load_cover_bytes(target, st.st_mtime_ns, st.st_size, thumb_w)
                    if loaded is None:
                        self._send_bytes(HTTPStatus.NOT_FOUND, b"unreadable", "text/plain; charset=utf-8")
                        return
                    res_etag, mime, data = loaded
                    self._send_bytes(HTTPStatus.OK, data, mime, "private, max-age=31536000, immutable", etag=res_etag)
                    return
                entry = STATIC_FILES.get(route)
                if entry is None:
                    self._send_bytes(HTTPStatus.NOT_FOUND, b"not found", "text/plain; charset=utf-8")
                    return
                fname, mime = entry
                asset = bridge._load_static_asset(fname)
                if asset is None:
                    self._send_bytes(HTTPStatus.NOT_FOUND, b"missing asset", "text/plain; charset=utf-8")
                    return
                etag, raw = asset
                if fname != "index.html" and self.headers.get("If-None-Match", "").strip() == etag:
                    self._write_packet(
                        HTTPStatus.NOT_MODIFIED,
                        [
                            ("ETag", etag),
                            ("Cache-Control", "private, max-age=3600"),
                            ("Content-Length", "0"),
                        ],
                    )
                    return
                cc = "no-store" if fname == "index.html" else "private, max-age=3600"
                self._send_bytes(HTTPStatus.OK, raw, mime, cc, etag="" if fname == "index.html" else etag)

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                if not parsed.path.startswith("/api/"):
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Маршрут не найден."})
                    return
                if not self._check_origin():
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Запрос отклонён."})
                    return
                tok = self.headers.get("X-Zeto-Token", "")
                if not hmac.compare_digest(tok, bridge.token):
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Неверный токен сессии."})
                    return
                method = parsed.path[5:].strip("/")
                try:
                    length = int(self.headers.get("Content-Length", "0") or "0")
                except ValueError:
                    length = 0
                if length > 8 * 1024 * 1024:
                    self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Слишком большой запрос."})
                    return
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                    if not isinstance(payload, dict):
                        payload = {}
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Некорректный JSON."})
                    return
                try:
                    result = bridge.dispatch(method, payload)
                    self._send_json(HTTPStatus.OK, {"ok": True, "data": result})
                except ValueError as exc:
                    self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
                except RuntimeError as exc:
                    self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
                except FileNotFoundError as exc:
                    self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
                except Exception as exc:
                    self._send_json(HTTPStatus.OK, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})

        class ReusableServer(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True
            request_queue_size = 128

        self._server = ReusableServer(("127.0.0.1", 0), Handler)
        port = self._server.server_address[1]
        self.base_url = f"http://127.0.0.1:{port}"
        self._server_thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self._server_thread.start()
        return self.base_url

    def stop_server(self) -> None:
        srv = self._server
        self._server = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass

    def _on_monitor_sample(self, sample: dict[str, Any]) -> None:
        with self._lock:
            self._latest_sample = dict(sample)

    def _on_cover_updated(self, game_id: int, path: str, ok: bool) -> None:
        if not ok or not str(path or "").strip():
            return
        with self._lock:
            self._cover_rev += 1
            self._cover_stats_rev = -1

    @staticmethod
    def _format_log_line(level: str, message: str | None = None) -> str:
        if message is None:
            return str(level)
        return f"[{level}] {message}"

    def _on_session_log(self, level: str, message: str | None = None) -> None:
        formatted = self._format_log_line(level, message)
        with self._lock:
            self._session_logs.append(formatted)

    def _finish_display_preview(self, log_cb: Any = None) -> bool:
        with self._lock:
            cancel_ev = self._disp_preview_cancel
            snap = self._disp_preview_snap
            self._disp_preview_snap = None
            if cancel_ev is not None:
                cancel_ev.set()
        if not snap:
            return False
        cb = log_cb if callable(log_cb) else self._on_session_log
        try:
            self.optimizer.restore(snap, log=cb)
        except Exception as exc:
            cb("ERR", f"Ошибка восстановления экрана: {exc}")
        host = self._host
        if host is not None and hasattr(host, "refresh"):
            try:
                host.refresh()
            except Exception:
                pass
        return True

    def _on_session_state(self, session: ActiveSession | None) -> None:
        pause_mon = self.db.get_bool_setting("monitor_pause_in_game", False)
        pause_cov = self.db.get_bool_setting("covers_pause_in_game", True)
        with self._lock:
            if session is None:
                self._session_info = None
                if pause_mon:
                    self.monitor.set_game_paused(False)
                if pause_cov:
                    self.covers.set_paused(False)
            else:
                self._session_info = {
                    "active": True,
                    "title": session.title,
                    "config_name": session.config_name,
                    "started_monotonic": session.started_monotonic,
                    "started_at": session.started_at,
                    "game_id": session.game_id,
                    "standalone": session.standalone,
                }
                self._last_log_title = session.title
                self._last_log_config = session.config_name
                if pause_mon:
                    self.monitor.set_game_paused(True)
                if pause_cov:
                    self.covers.set_paused(True)

    def resolve_preview_file(self, pv_id: str) -> Path | None:
        with self._lock:
            path = self._preview_files.get(pv_id)
        if path is None:
            return None
        try:
            rp = path.resolve()
        except OSError:
            return None
        return rp if rp.is_file() else None

    def resolve_game_cover(self, game_id: int) -> Path | None:
        game = self.db.get_game(game_id)
        if not game:
            return None
        raw = str(game.get("cover_path", "")).strip()
        if not raw:
            return None
        try:
            rp = Path(raw).resolve()
        except OSError:
            return None
        if not rp.is_file() or rp.suffix.lower() not in IMAGE_EXTS:
            return None
        return rp

    def _serialize_game(self, game: dict[str, Any]) -> dict[str, Any]:
        out = dict(game)
        out["favorite"] = bool(game.get("favorite"))
        cover_url = ""
        raw_cover = str(game.get("cover_path", "")).strip()
        if raw_cover:
            p = Path(raw_cover)
            try:
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
                    st = p.stat()
                    cover_url = f"/cover?t={quote(self.token)}&gid={game['id']}&v={st.st_mtime_ns}_{st.st_size}"
            except OSError:
                cover_url = ""
        out["cover_url"] = cover_url
        out["source_label"] = SOURCE_LABELS.get(str(game.get("source", "manual")).lower(), str(game.get("source", "manual")).upper())
        return out

    def _serialize_configs(self) -> list[dict[str, Any]]:
        rows = self.vconf.sync()
        out: list[dict[str, Any]] = []
        for item in rows:
            entry = dict(item)
            try:
                values, extra, _, _ = self.vconf.load(str(item["name"]))
                entry["override_count"] = count_active_overrides(values, extra)
                entry["summary"] = summarize_config(values, extra)
                entry["crosshair_count"] = len(parse_crosshair_profiles(extra))
                entry["macro_count"] = len(parse_macros_from_extra(extra))
                entry["crosshair_enabled"] = bool(values.get("crosshair_enabled", False))
                entry["overlay_enabled"] = bool(values.get("overlay_enabled", False))
            except OSError:
                entry["override_count"] = 0
                entry["summary"] = ""
                entry["crosshair_count"] = 0
                entry["macro_count"] = 0
                entry["crosshair_enabled"] = False
                entry["overlay_enabled"] = False
            out.append(entry)
        return out

    def _load_config_payload(self, name: str) -> dict[str, Any]:
        values, extra, diagnostics, raw_text = self.vconf.load(name)
        crosshairs = parse_crosshair_profiles(extra)
        macros_raw = parse_macros_from_extra(extra)
        macros = [
            {
                "name": m["name"],
                "trigger": m["trigger"],
                "mode": m["mode"],
                "enabled": bool(m.get("enabled", True)),
                "repeat": int(m.get("repeat", 1)),
                "actions": [[a, b] for a, b in m.get("actions", [])],
                "revert": [[a, b] for a, b in m.get("revert", [])],
            }
            for m in macros_raw
        ]
        return {
            "name": name,
            "file_path": str(self.vconf.get_path(name)),
            "values": values,
            "extra_lines": list(extra),
            "diagnostics": [dataclasses.asdict(d) for d in diagnostics],
            "raw_text": raw_text,
            "summary": summarize_config(values, extra),
            "override_count": count_active_overrides(values, extra),
            "crosshairs": crosshairs,
            "macros": macros,
        }

    def _session_payload(self) -> dict[str, Any]:
        with self._lock:
            log_count = len(self._session_logs)
            if not self._session_info:
                return {"active": False, "log_count": log_count}
            elapsed = max(0, int(time.monotonic() - float(self._session_info["started_monotonic"])))
            return {
                "active": True,
                "title": self._session_info["title"],
                "config_name": self._session_info["config_name"],
                "started_at": self._session_info["started_at"],
                "elapsed_sec": elapsed,
                "game_id": self._session_info["game_id"],
                "standalone": self._session_info["standalone"],
                "log_count": log_count,
            }

    def _monitor_payload(self) -> dict[str, Any]:
        with self._lock:
            latest = dict(self._latest_sample) if self._latest_sample else None
        return {
            "enabled": bool(self.monitor.enabled),
            "game_paused": bool(self.monitor.game_paused),
            "gpu_name": str(self.monitor.gpu_name or ""),
            "latest": latest,
        }

    def _cover_payload(self, force_stats: bool = False) -> dict[str, Any]:
        files, total_bytes = self._get_cached_cover_stats(force=force_stats)
        with self._lock:
            rev = self._cover_rev
        return {
            "pending": int(self.covers.pending_count()),
            "files": int(files),
            "bytes": int(total_bytes),
            "enabled": bool(self.covers.enabled),
            "paused": bool(self.covers.paused),
            "has_steamgriddb_key": bool(self.covers.get_steamgriddb_key()),
            "rev": rev,
        }

    def _preview_payload(self) -> dict[str, Any]:
        running = self._preview_ctrl.is_running()
        if not running:
            self._preview_show_xhair = False
            self._preview_show_hud = False
        return {
            "running": running,
            "crosshair": bool(running and self._preview_show_xhair),
            "overlay": bool(running and self._preview_show_hud),
            "config_name": self._preview_cfg_name if running else "",
        }

    def _stop_desktop_preview(self) -> None:
        self._preview_stop.set()
        self._preview_show_xhair = False
        self._preview_show_hud = False
        try:
            self._preview_ctrl.stop()
        except Exception:
            pass
        th = self._preview_thread
        self._preview_thread = None
        if th is not None and th.is_alive():
            th.join(timeout=0.8)

    def _ensure_preview_feeder(self) -> None:
        if self._preview_thread is not None and self._preview_thread.is_alive():
            return
        self._preview_stop.clear()
        started = time.monotonic()

        def worker() -> None:
            sampler = HardwareMonitor(self.db)
            sampler.prepare_counters()
            try:
                while not self._preview_stop.is_set() and self._preview_ctrl.is_running():
                    raw = sampler.collect_once()
                    metrics = compact_overlay_metrics(raw)
                    elapsed = int(time.monotonic() - started)
                    self._preview_ctrl.update_metrics(metrics, elapsed)
                    interval = max(0.25, min(5.0, self._preview_refresh_ms / 1000.0))
                    self._preview_stop.wait(interval)
            finally:
                sampler.close_counters()

        self._preview_thread = threading.Thread(target=worker, daemon=True)
        self._preview_thread.start()

    def _open_file_dialog(
        self,
        kind: str,
        file_types: tuple[str, ...] = (),
        save_filename: str = "",
        directory: str = "",
    ) -> str:
        if self._host is not None:
            return self._host.open_file_dialog(
                kind,
                file_types=file_types,
                save_filename=save_filename,
                directory=directory,
            )
        if self._window is None or self._webview_mod is None:
            raise RuntimeError("Файловый диалог доступен только внутри окна приложения.")
        mode = _resolve_dialog_mode(self._webview_mod, kind)
        kwargs: dict[str, Any] = {}
        if directory and Path(directory).is_dir():
            kwargs["directory"] = directory
        if kind == "open":
            kwargs["allow_multiple"] = False
            if file_types:
                kwargs["file_types"] = file_types
        elif kind == "save":
            if save_filename:
                kwargs["save_filename"] = save_filename
            if file_types:
                kwargs["file_types"] = file_types
        res = self._window.create_file_dialog(mode, **kwargs)
        return _normalize_dialog_result(res)

    def _safe_settings(self) -> dict[str, str]:
        all_s = self.db.get_all_settings()
        return {k: str(v) for k, v in all_s.items()}

    def _coerce_macros_input(self, raw_macros: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in raw_macros:
            actions = [(str(step[0]), str(step[1])) for step in item.get("actions", []) if len(step) >= 2 and str(step[0]).strip()]
            revert = [(str(step[0]), str(step[1])) for step in item.get("revert", []) if len(step) >= 2 and str(step[0]).strip()]
            out.append(
                {
                    "name": str(item.get("name", "")).strip() or "Макрос",
                    "trigger": str(item.get("trigger", "")).strip().upper(),
                    "mode": str(item.get("mode", "once")).strip().lower(),
                    "enabled": bool(item.get("enabled", True)),
                    "repeat": max(1, min(99, int(item.get("repeat", 1) or 1))),
                    "actions": actions,
                    "revert": revert,
                }
            )
        return out

    def dispatch(self, method: str, data: dict[str, Any]) -> Any:
        if method == "bootstrap":
            settings = self._safe_settings()
            sort_by = settings.get("sort_by", "recent")
            games = [self._serialize_game(g) for g in self.db.list_games(sort_by=sort_by)]
            configs = self._serialize_configs()
            return {
                "app": {
                    "name": APP_NAME,
                    "version": APP_VERSION,
                    "config_ext": CONFIG_EXT,
                    "db_filename": DB_FILENAME,
                    "is_windows": is_windows(),
                    "frameless": self.boot_frameless,
                    "maximized": self._maximized,
                    "engine_label": self.engine_label,
                    "engine_id": self.engine_id,
                    "available_engines": list(self.available_engines),
                    "has_pillow": has_pillow(),
                    "configs_dir": str(self.vconf.configs_dir),
                    "cache_dir": str(self.cache_dir),
                },
                "settings": settings,
                "restart_required": (
                    (settings.get("webview_frameless", "true") == "true") != self.boot_frameless
                    or str(settings.get("ui_engine", "auto") or "auto").strip().lower() != self.boot_engine_pref
                ),
                "counts": self.db.get_counts(),
                "schema": self._schema,
                "display_info": detect_primary_display_info(),
                "games": games,
                "configs": configs,
                "active_session": self._session_payload(),
                "pending_restore": bool(self.launcher.has_pending_restore()),
                "monitor_state": self._monitor_payload(),
                "cover_state": self._cover_payload(),
                "preview_state": self._preview_payload(),
                "scan_state": dict(self._scan_state),
            }

        if method == "poll_state":
            with self._lock:
                scan = dict(self._scan_state)
                maximized = self._maximized
            return {
                "monitor_state": self._monitor_payload(),
                "active_session": self._session_payload(),
                "pending_restore": bool(self.launcher.has_pending_restore()),
                "counts": self.db.get_counts(),
                "scan_state": scan,
                "cover_state": self._cover_payload(),
                "preview_state": self._preview_payload(),
                "maximized": maximized,
            }

        if method == "games_list":
            search = str(data.get("search", ""))
            source_filter = str(data.get("source_filter", "all"))
            sort_by = str(data.get("sort_by", "recent"))
            games = [self._serialize_game(g) for g in self.db.list_games(search=search, source_filter=source_filter, sort_by=sort_by)]
            return {"games": games, "counts": self.db.get_counts()}

        if method == "game_add":
            payload = dict(data.get("game") or data)
            gid = self.db.add_game(payload)
            game = self.db.get_game(gid)
            if game and not str(game.get("cover_path", "")).strip() and self.db.get_bool_setting("fetch_covers_online", True):
                self.covers.enqueue_game(gid, force=False)
            return {
                "game_id": gid,
                "game": self._serialize_game(game) if game else None,
                "counts": self.db.get_counts(),
            }

        if method == "game_update":
            gid = int(data["game_id"])
            patch = dict(data.get("patch") or {})
            self.db.update_game(gid, patch)
            game = self.db.get_game(gid)
            return {
                "game": self._serialize_game(game) if game else None,
                "counts": self.db.get_counts(),
            }

        if method == "game_delete":
            gid = int(data["game_id"])
            self.db.delete_game(gid)
            return {"counts": self.db.get_counts()}

        if method == "game_toggle_favorite":
            gid = int(data["game_id"])
            self.db.toggle_favorite(gid)
            game = self.db.get_game(gid)
            return {"game": self._serialize_game(game) if game else None}

        if method == "game_set_config":
            gid = int(data["game_id"])
            cfg_name = str(data.get("config_name", "")).strip()
            self.db.set_game_default_config(gid, cfg_name)
            game = self.db.get_game(gid)
            return {"game": self._serialize_game(game) if game else None}

        if method == "games_scan":
            with self._lock:
                if self._scan_state["running"]:
                    return dict(self._scan_state)
                self._scan_state = {
                    "running": True,
                    "found": 0,
                    "added": 0,
                    "error": "",
                    "rev": int(self._scan_state["rev"]),
                }

            def run_scan() -> None:
                try:
                    raw_dirs = self.db.get_setting("custom_scan_dirs", "")
                    custom = [p.strip() for p in raw_dirs.splitlines() if p.strip()]
                    existing = {g["exe_path"] for g in self.db.list_games()}
                    found = scan_all_games(custom_folders=custom or None, existing_exe_paths=existing)
                    added = 0
                    for item in found:
                        try:
                            self.db.add_game(item.to_dict())
                            added += 1
                        except ValueError:
                            continue
                    if added and self.db.get_bool_setting("fetch_covers_online", True):
                        self.covers.enqueue_missing()
                    with self._lock:
                        self._scan_state = {
                            "running": False,
                            "found": len(found),
                            "added": added,
                            "error": "",
                            "rev": int(self._scan_state["rev"]) + 1,
                        }
                except Exception as exc:
                    with self._lock:
                        self._scan_state = {
                            "running": False,
                            "found": 0,
                            "added": 0,
                            "error": str(exc),
                            "rev": int(self._scan_state["rev"]) + 1,
                        }

            threading.Thread(target=run_scan, daemon=True).start()
            return dict(self._scan_state)

        if method == "game_launch":
            gid = int(data["game_id"])
            cfg_name = str(data.get("config_name", "")).strip()
            game = self.db.get_game(gid)
            if not game:
                raise ValueError("Игра не найдена.")
            self._stop_desktop_preview()
            with self._lock:
                self._session_logs.clear()
                self._last_log_title = str(game["name"])
                self._last_log_config = cfg_name
            self.launcher.launch_game(
                game,
                config_name=cfg_name,
                on_log=self._on_session_log,
                on_state=self._on_session_state,
                blocking=False,
            )
            if self.db.get_bool_setting("minimize_on_launch", False):
                target_win = self._host if self._host is not None else self._window
                if target_win is not None:
                    try:
                        target_win.minimize()
                    except Exception:
                        pass
            return {"active_session": self._session_payload()}

        if method == "config_apply_standalone":
            cfg_name = str(data.get("config_name", "")).strip()
            if not cfg_name:
                raise ValueError("Не выбран конфиг.")
            self._stop_desktop_preview()
            with self._lock:
                self._session_logs.clear()
                self._last_log_title = f"Профиль {cfg_name}"
                self._last_log_config = cfg_name
            self.launcher.apply_standalone_config(
                config_name=cfg_name,
                on_log=self._on_session_log,
                on_state=self._on_session_state,
                blocking=False,
            )
            return {"active_session": self._session_payload()}

        if method == "session_stop":
            self.launcher.request_stop()
            return {"active_session": self._session_payload()}

        if method == "session_logs":
            with self._lock:
                return {
                    "title": self._last_log_title,
                    "config_name": self._last_log_config,
                    "lines": list(self._session_logs),
                }

        if method == "restore_now":
            logs: list[str] = []

            def log_cb(level: str, message: str | None = None) -> None:
                logs.append(self._format_log_line(level, message))

            restored_preview = self._finish_display_preview(log_cb)
            if not restored_preview or self.launcher.has_pending_restore():
                self.launcher.restore_now(on_log=log_cb)
            host = self._host
            if host is not None and hasattr(host, "refresh"):
                try:
                    host.refresh()
                except Exception:
                    pass
            with self._lock:
                self._last_log_title = "Восстановление экрана"
                self._last_log_config = ""
                self._session_logs.clear()
                self._session_logs.extend(logs)
            return {
                "logs": logs,
                "pending_restore": bool(self.launcher.has_pending_restore()),
            }

        if method == "open_target":
            kind = str(data.get("kind", ""))
            if kind == "configs_dir":
                target = Path(self.vconf.configs_dir)
                target.mkdir(parents=True, exist_ok=True)
                _open_local_target(target, select_file=False)
                return {"opened": str(target)}
            if kind == "game_dir":
                gid = int(data["game_id"])
                game = self.db.get_game(gid)
                if not game:
                    raise ValueError("Игра не найдена.")
                exe = Path(str(game.get("exe_path", "")))
                wdir = Path(str(game.get("working_dir", "")))
                if exe.is_file():
                    _open_local_target(exe, select_file=True)
                    return {"opened": str(exe)}
                if wdir.is_dir():
                    _open_local_target(wdir, select_file=False)
                    return {"opened": str(wdir)}
                raise FileNotFoundError("Папка игры не найдена на диске.")
            if kind == "config_file":
                name = str(data.get("name", "")).strip()
                cpath = self.vconf.get_path(name)
                if not cpath.is_file():
                    raise FileNotFoundError("Файл конфига не найден.")
                _open_local_target(cpath, select_file=False)
                return {"opened": str(cpath)}
            raise ValueError("Неизвестное действие открытия.")

        if method == "covers_search":
            query = str(data.get("query", "")).strip()
            source = str(data.get("source", "all")).strip().lower()
            items = self.covers.search_candidates(query, source=source, limit=24)
            return {
                "candidates": [
                    {
                        "title": c.title,
                        "source": c.source,
                        "urls": list(c.urls),
                        "thumb_url": c.thumb_url,
                        "subtitle": c.subtitle,
                        "app_id": c.app_id,
                    }
                    for c in items
                ]
            }

        if method == "cover_preview_proxy":
            urls = [str(u) for u in data.get("urls", []) if isinstance(u, str) and u.startswith(("http://", "https://"))]
            if not urls:
                raise ValueError("Нет ссылок для предпросмотра.")
            p = self.covers.download_preview_file(urls)
            if p is None or not p.is_file():
                raise RuntimeError("Не удалось загрузить превью.")
            pv_id = secrets.token_hex(8)
            with self._lock:
                if len(self._preview_files) > 120:
                    oldest = next(iter(self._preview_files))
                    self._preview_files.pop(oldest, None)
                self._preview_files[pv_id] = p.resolve()
            return {"url": f"/cover?t={quote(self.token)}&pv={pv_id}"}

        if method == "cover_apply_urls":
            gid = int(data["game_id"])
            urls = [str(u) for u in data.get("urls", []) if isinstance(u, str)]
            app_id = str(data.get("app_id", ""))
            saved = self.covers.save_cover_from_urls(gid, urls, app_id=app_id)
            if saved is None:
                raise RuntimeError("Не удалось сохранить выбранную обложку.")
            game = self.db.get_game(gid)
            self._invalidate_cover_cache()
            return {
                "game": self._serialize_game(game) if game else None,
                "cover_state": self._cover_payload(force_stats=True),
            }

        if method == "cover_import_local":
            gid = int(data["game_id"])
            fpath = str(data.get("file_path", "")).strip()
            if not fpath:
                fpath = self._open_file_dialog(
                    "open",
                    file_types=("Изображения (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.gif)", "Все файлы (*.*)"),
                )
            if not fpath:
                return {"cancelled": True}
            saved = self.covers.import_local_cover(gid, fpath)
            if saved is None:
                raise RuntimeError("Не удалось импортировать файл обложки.")
            game = self.db.get_game(gid)
            self._invalidate_cover_cache()
            return {
                "cancelled": False,
                "game": self._serialize_game(game) if game else None,
                "cover_state": self._cover_payload(force_stats=True),
            }

        if method == "cover_clear_game":
            gid = int(data["game_id"])
            self.db.update_game(gid, {"cover_path": ""})
            game = self.db.get_game(gid)
            return {"game": self._serialize_game(game) if game else None}

        if method == "covers_enqueue_missing":
            reset = bool(data.get("reset_misses", False))
            queued = self.covers.enqueue_missing(reset_misses=reset)
            return {"queued": int(queued), "cover_state": self._cover_payload()}

        if method == "covers_reset_misses":
            self.covers.reset_misses()
            return {"cover_state": self._cover_payload()}

        if method == "covers_clear_cache":
            files, freed = self.covers.clear_cache()
            with self._lock:
                self._cover_rev += 1
            self._invalidate_cover_cache(clear_thumbs=True)
            return {"removed_files": int(files), "freed_bytes": int(freed), "cover_state": self._cover_payload(force_stats=True)}

        if method == "configs_list":
            return {"configs": self._serialize_configs(), "counts": self.db.get_counts()}

        if method == "config_load":
            name = str(data["name"]).strip()
            return self._load_config_payload(name)

        if method == "config_serialize":
            values = dict(data.get("values") or {})
            extra = [str(x) for x in data.get("extra_lines", [])]
            if "crosshairs" in data and data["crosshairs"] is not None:
                extra = replace_crosshair_profiles_in_extra(extra, list(data["crosshairs"]))
            if "macros" in data and data["macros"] is not None:
                extra = replace_macros_in_extra(extra, self._coerce_macros_input(list(data["macros"])))
            raw_text = serialize_vconf(values, extra)
            _, _, diagnostics = parse_vconf_text(raw_text)
            return {
                "raw_text": raw_text,
                "extra_lines": extra,
                "diagnostics": [dataclasses.asdict(d) for d in diagnostics],
                "summary": summarize_config(values, extra),
                "override_count": count_active_overrides(values, extra),
            }

        if method == "config_parse":
            raw_text = str(data.get("raw_text", ""))
            values, extra, diagnostics = parse_vconf_text(raw_text)
            crosshairs = parse_crosshair_profiles(extra)
            macros_raw = parse_macros_from_extra(extra)
            macros = [
                {
                    "name": m["name"],
                    "trigger": m["trigger"],
                    "mode": m["mode"],
                    "enabled": bool(m.get("enabled", True)),
                    "repeat": int(m.get("repeat", 1)),
                    "actions": [[a, b] for a, b in m.get("actions", [])],
                    "revert": [[a, b] for a, b in m.get("revert", [])],
                }
                for m in macros_raw
            ]
            return {
                "values": values,
                "extra_lines": list(extra),
                "diagnostics": [dataclasses.asdict(d) for d in diagnostics],
                "summary": summarize_config(values, extra),
                "override_count": count_active_overrides(values, extra),
                "crosshairs": crosshairs,
                "macros": macros,
            }

        if method == "config_save_values":
            name = str(data["name"]).strip()
            values = dict(data.get("values") or {})
            extra = [str(x) for x in data.get("extra_lines", [])]
            if "crosshairs" in data and data["crosshairs"] is not None:
                extra = replace_crosshair_profiles_in_extra(extra, list(data["crosshairs"]))
            if "macros" in data and data["macros"] is not None:
                extra = replace_macros_in_extra(extra, self._coerce_macros_input(list(data["macros"])))
            saved_name, _ = self.vconf.save_values(name, values, extra)
            loaded = self._load_config_payload(saved_name)
            if self._preview_ctrl.is_running() and self._preview_cfg_name == saved_name:
                self._preview_ctrl.update_crosshair(loaded["values"])
                self._preview_ctrl.update_overlay(loaded["values"], saved_name)
            return {"config": loaded, "configs": self._serialize_configs(), "counts": self.db.get_counts()}

        if method == "config_save_text":
            name = str(data["name"]).strip()
            raw_text = str(data.get("raw_text", ""))
            saved_name, _, _ = self.vconf.save_text(name, raw_text)
            loaded = self._load_config_payload(saved_name)
            if self._preview_ctrl.is_running() and self._preview_cfg_name == saved_name:
                self._preview_ctrl.update_crosshair(loaded["values"])
                self._preview_ctrl.update_overlay(loaded["values"], saved_name)
            return {"config": loaded, "configs": self._serialize_configs(), "counts": self.db.get_counts()}

        if method == "config_create":
            name = str(data.get("name", "")).strip()
            preset_key = str(data.get("preset_key", "")).strip()
            if not name:
                raise ValueError("Введите имя нового конфига.")
            if preset_key:
                created_name, _ = self.vconf.create_from_preset(name, preset_key)
            else:
                if self.vconf.exists(name):
                    raise ValueError(f"Конфиг «{name}» уже существует.")
                created_name, _ = self.vconf.save_values(name, dict(DEFAULT_CONFIG_VALUES), [])
            return {
                "name": created_name,
                "config": self._load_config_payload(created_name),
                "configs": self._serialize_configs(),
                "counts": self.db.get_counts(),
            }

        if method == "config_rename":
            old_name = str(data["old_name"]).strip()
            new_name = str(data["new_name"]).strip()
            renamed, _ = self.vconf.rename(old_name, new_name)
            return {
                "name": renamed,
                "config": self._load_config_payload(renamed),
                "configs": self._serialize_configs(),
            }

        if method == "config_duplicate":
            source_name = str(data["source_name"]).strip()
            new_name = str(data.get("new_name", "")).strip() or None
            created, _ = self.vconf.duplicate(source_name, new_name)
            return {
                "name": created,
                "config": self._load_config_payload(created),
                "configs": self._serialize_configs(),
                "counts": self.db.get_counts(),
            }

        if method == "config_delete":
            name = str(data["name"]).strip()
            self.vconf.delete(name)
            return {"configs": self._serialize_configs(), "counts": self.db.get_counts()}

        if method == "config_import":
            fpath = str(data.get("file_path", "")).strip()
            if not fpath:
                fpath = self._open_file_dialog(
                    "open",
                    file_types=(f"Конфиги ZETO (*{CONFIG_EXT})", "Текстовые файлы (*.txt)", "Все файлы (*.*)"),
                )
            if not fpath:
                return {"cancelled": True}
            imported, _ = self.vconf.import_file(Path(fpath))
            return {
                "cancelled": False,
                "name": imported,
                "config": self._load_config_payload(imported),
                "configs": self._serialize_configs(),
                "counts": self.db.get_counts(),
            }

        if method == "config_export":
            name = str(data["name"]).strip()
            dest = str(data.get("destination", "")).strip()
            if not dest:
                dest = self._open_file_dialog(
                    "save",
                    file_types=(f"Конфиги ZETO (*{CONFIG_EXT})", "Все файлы (*.*)"),
                    save_filename=f"{name}{CONFIG_EXT}",
                )
            if not dest:
                return {"cancelled": True}
            out = self.vconf.export_file(name, Path(dest))
            return {"cancelled": False, "path": str(out)}

        if method == "crosshair_apply_preset":
            values = dict(data.get("values") or {})
            preset_name = str(data["preset_name"])
            updated = apply_crosshair_preset(values, preset_name)
            return {"values": updated}

        if method == "crosshair_apply_profile":
            values = dict(data.get("values") or {})
            profile_values = dict(data.get("profile_values") or {})
            updated = apply_crosshair_profile_data(values, profile_values)
            return {"values": updated}

        if method == "crosshair_embed":
            targets = [str(n).strip() for n in data.get("target_names", []) if str(n).strip()]
            slot_name = str(data.get("slot_name", "")).strip() or "Прицел"
            xh_vals = extract_crosshair_dict(dict(data.get("crosshair_values") or {}))
            set_active = bool(data.get("set_as_active", False))
            enable_xh = bool(data.get("enable_crosshair", False))
            if not targets:
                raise ValueError("Выберите хотя бы один конфиг.")
            updated_names: list[str] = []
            for target in targets:
                saved_name, _, _ = self.vconf.embed_crosshair_into_config(
                    target,
                    slot_name,
                    xh_vals,
                    set_as_active=set_active,
                    enable_crosshair=enable_xh,
                )
                updated_names.append(saved_name)
            return {"updated": updated_names, "configs": self._serialize_configs()}

        if method == "crosshair_list_configs":
            return {"items": self.vconf.list_configs_with_crosshairs()}

        if method == "overlay_build_preview":
            cfg = dict(data.get("values") or {})
            cfg_name = str(data.get("config_name", "ZETO"))
            use_live = bool(data.get("use_live", False))
            with self._lock:
                live = compact_overlay_metrics(self._latest_sample) if self._latest_sample else None
            metrics = live if (use_live and live) else dict(SAMPLE_PREVIEW_METRICS)
            items = build_overlay_items(cfg, metrics, elapsed_sec=184, config_name=cfg_name)
            return {
                "items": [{"label": lbl, "value": val, "color": col} for lbl, val, col in items],
                "is_demo": not (use_live and bool(live)),
            }

        if method == "overlay_preview_toggle":
            if not is_windows():
                raise RuntimeError("Экранный оверлей поверх окон доступен только в Windows.")
            mode = str(data.get("mode", "crosshair"))
            cfg = dict(data.get("values") or {})
            cfg_name = str(data.get("config_name", ""))
            self._preview_cfg_name = cfg_name
            self._preview_refresh_ms = int(cfg.get("overlay_refresh_ms", 500) or 500)
            running = self._preview_ctrl.is_running()
            if not running:
                self._preview_show_xhair = mode == "crosshair"
                self._preview_show_hud = mode == "overlay"
                with self._lock:
                    initial = compact_overlay_metrics(self._latest_sample) if self._latest_sample else {}
                ok = self._preview_ctrl.start(
                    cfg,
                    cfg,
                    self._preview_show_xhair,
                    self._preview_show_hud,
                    cfg_name,
                    initial,
                )
                if not ok:
                    self._preview_show_xhair = False
                    self._preview_show_hud = False
                    raise RuntimeError("Не удалось запустить процесс экранного оверлея.")
                if self._preview_show_hud:
                    self._ensure_preview_feeder()
            else:
                if mode == "crosshair":
                    self._preview_show_xhair = not self._preview_show_xhair
                    self._preview_ctrl.update_crosshair(cfg)
                    self._preview_ctrl.set_crosshair_visible(self._preview_show_xhair)
                else:
                    self._preview_show_hud = not self._preview_show_hud
                    self._preview_ctrl.update_overlay(cfg, cfg_name)
                    self._preview_ctrl.set_overlay_visible(self._preview_show_hud)
                    if self._preview_show_hud:
                        self._ensure_preview_feeder()
                if not self._preview_show_xhair and not self._preview_show_hud:
                    self._stop_desktop_preview()
            return self._preview_payload()

        if method == "overlay_preview_update":
            if not self._preview_ctrl.is_running():
                return self._preview_payload()
            cfg = dict(data.get("values") or {})
            cfg_name = str(data.get("config_name", self._preview_cfg_name))
            self._preview_cfg_name = cfg_name
            self._preview_refresh_ms = int(cfg.get("overlay_refresh_ms", 500) or 500)
            if self._preview_show_xhair:
                self._preview_ctrl.update_crosshair(cfg)
            if self._preview_show_hud:
                self._preview_ctrl.update_overlay(cfg, cfg_name)
            return self._preview_payload()

        if method == "display_modes":
            info = detect_primary_display_info()
            modes = list_supported_resolutions(info.get("device_name"), include_raw=True)
            return {
                "info": info,
                "modes": [{"width": w, "height": h, "hz": hz} for w, h, hz in modes],
            }

        if method == "display_suggest_igpu":
            info = detect_primary_display_info()
            modes = list_supported_resolutions(info.get("device_name"), include_raw=True)
            nw = int(info.get("native_width") or info.get("width") or 1920)
            nh = int(info.get("native_height") or info.get("height") or 1080)
            sw, sh = suggest_laptop_stretch_resolution(nw, nh, modes)
            return {"width": int(sw), "height": int(sh), "refresh": int(info.get("refresh") or 0), "info": info}

        if method == "display_preview_5s":
            if not is_windows():
                raise RuntimeError("Тест разрешения и масштабирования доступен только в Windows.")
            with self._lock:
                already_active = self._disp_preview_active
            if already_active:
                self._finish_display_preview()
                return {"started": False, "restored": True, "message": "Исходный режим экрана восстановлен"}
            if self.launcher.is_running():
                raise RuntimeError("Остановите активную игровую сессию перед тестом экрана.")
            cfg = dict(data.get("values") or {})
            coerced = coerce_values(cfg)
            if not bool(coerced.get("resolution_change")) and str(coerced.get("scaling_mode") or "keep") == "keep":
                raise RuntimeError("Включите смену разрешения или выберите режим масштабирования.")
            cancel_ev = threading.Event()
            with self._lock:
                if self._disp_preview_active:
                    already_active = True
                else:
                    self._disp_preview_active = True
                    self._disp_preview_cancel = cancel_ev
                    self._disp_preview_snap = None
                    self._last_log_title = "Тест дисплея (5 сек)"
                    self._last_log_config = ""
                    self._session_logs.clear()
            if already_active:
                self._finish_display_preview()
                return {"started": False, "restored": True, "message": "Исходный режим экрана восстановлен"}

            def log_cb(level: str, message: str | None = None) -> None:
                self._on_session_log(level, message)

            def worker(ev: threading.Event) -> None:
                try:
                    snap = self.optimizer.preview_display_config(cfg, log=log_cb)
                    has_changes = bool(
                        isinstance(snap, dict)
                        and (snap.get("display") or snap.get("display_ccd") or snap.get("hklm_registry"))
                    )
                    if has_changes:
                        with self._lock:
                            self._disp_preview_snap = snap
                        try:
                            self.db.save_restore_state(snap, active=True)
                        except Exception:
                            pass
                        ev.wait(5.0)
                        if self._finish_display_preview(log_cb):
                            log_cb("OK", "Тест 5 сек завершён — исходный режим экрана восстановлен.")
                    else:
                        log_cb("SKIP", "Изменения дисплея не были применены драйвером.")
                except Exception as exc:
                    log_cb("ERR", str(exc))
                    self._finish_display_preview(log_cb)
                finally:
                    with self._lock:
                        if self._disp_preview_cancel is ev:
                            self._disp_preview_cancel = None
                            self._disp_preview_active = False

            threading.Thread(target=worker, args=(cancel_ev,), daemon=True).start()
            return {"started": True, "message": "Запущен 5-секундный тест с автовозвратом"}

        if method == "monitor_history":
            sec = max(60, min(86400, int(data.get("range_seconds", 300) or 300)))
            points = self.monitor.get_history(sec, max_points=180)
            return {"points": points, "state": self._monitor_payload()}

        if method == "monitor_set_enabled":
            flag = bool(data.get("enabled", True))
            self.db.set_setting("monitoring_enabled", "true" if flag else "false")
            self.monitor.set_enabled(flag)
            return {"state": self._monitor_payload()}

        if method == "monitor_clear_history":
            self.monitor.clear_history()
            return {"state": self._monitor_payload(), "counts": self.db.get_counts()}

        if method == "monitor_export_csv":
            sec = int(data.get("range_seconds", 3600) or 3600)
            dest = str(data.get("destination", "")).strip()
            if not dest:
                dest = self._open_file_dialog(
                    "save",
                    file_types=("CSV таблицы (*.csv)", "Все файлы (*.*)"),
                    save_filename="zeto_telemetry.csv",
                )
            if not dest:
                return {"cancelled": True}
            since_ts = int(time.time()) - sec if sec > 0 else 0
            self.db.export_telemetry_csv(Path(dest), since_ts)
            return {"cancelled": False, "path": dest}

        if method == "history_list":
            limit = max(10, min(500, int(data.get("limit", 150) or 150)))
            return {"rows": self.db.list_history(limit), "counts": self.db.get_counts()}

        if method == "history_clear":
            self.db.clear_history()
            return {"rows": [], "counts": self.db.get_counts()}

        if method == "settings_update":
            patch = dict(data.get("patch") or {})
            allowed = set(DEFAULT_SETTINGS.keys())
            for key, val in patch.items():
                if key not in allowed:
                    continue
                if isinstance(val, bool):
                    sval = "true" if val else "false"
                else:
                    sval = str(val)
                self.db.set_setting(key, sval)
                if key == "monitoring_enabled":
                    self.monitor.set_enabled(sval == "true")
                elif key == "fetch_covers_online":
                    self.covers.set_enabled(sval == "true")
                elif key == "covers_pause_in_game":
                    if sval != "true":
                        self.covers.set_paused(False)
                elif key == "steamgriddb_api_key":
                    self.covers.set_steamgriddb_key(sval.strip())
            settings = self._safe_settings()
            return {
                "settings": settings,
                "restart_required": (
                    (settings.get("webview_frameless", "true") == "true") != self.boot_frameless
                    or str(settings.get("ui_engine", "auto") or "auto").strip().lower() != self.boot_engine_pref
                ),
                "monitor_state": self._monitor_payload(),
                "cover_state": self._cover_payload(),
            }

        if method == "settings_add_scan_dir":
            folder = str(data.get("folder", "")).strip()
            if not folder:
                folder = self._open_file_dialog("folder")
            if not folder:
                return {"cancelled": True}
            current = [p.strip() for p in self.db.get_setting("custom_scan_dirs", "").splitlines() if p.strip()]
            if folder not in current:
                current.append(folder)
                self.db.set_setting("custom_scan_dirs", "\n".join(current))
            return {"cancelled": False, "dirs": current, "settings": self._safe_settings()}

        if method == "settings_change_configs_dir":
            folder = str(data.get("folder", "")).strip()
            if not folder:
                folder = self._open_file_dialog("folder", directory=str(self.vconf.configs_dir))
            if not folder:
                return {"cancelled": True}
            new_dir = Path(folder)
            self.vconf.set_configs_dir(new_dir)
            self.db.set_setting("configs_dir", str(new_dir))
            return {
                "cancelled": False,
                "configs_dir": str(new_dir),
                "configs": self._serialize_configs(),
                "counts": self.db.get_counts(),
            }

        if method == "settings_backup_db":
            dest = str(data.get("destination", "")).strip()
            if not dest:
                dest = self._open_file_dialog(
                    "save",
                    file_types=("База SQLite (*.db)", "Все файлы (*.*)"),
                    save_filename="zeto_backup.db",
                )
            if not dest:
                return {"cancelled": True}
            self.db.backup_to(Path(dest))
            return {"cancelled": False, "path": dest}

        if method == "pick_game_exe":
            chosen = self._open_file_dialog(
                "open",
                file_types=("Программы (*.exe;*.bat;*.cmd;*.lnk)", "Все файлы (*.*)"),
            )
            if not chosen:
                return {"cancelled": True}
            p = Path(chosen)
            return {
                "cancelled": False,
                "exe_path": str(p),
                "working_dir": str(p.parent),
                "suggested_name": p.stem.replace("_", " ").replace("-", " ").strip(),
            }

        if method == "pick_folder":
            chosen = self._open_file_dialog("folder", directory=str(data.get("directory", "")))
            if not chosen:
                return {"cancelled": True}
            return {"cancelled": False, "folder": chosen}

        if method == "window_minimize":
            if self._host is not None:
                self._host.minimize()
            elif self._window is not None:
                self._window.minimize()
            return {"ok": True}

        if method == "window_toggle_maximize":
            if self._host is not None:
                is_max = bool(self._host.toggle_maximize())
                with self._lock:
                    self._maximized = is_max
                return {"maximized": is_max}
            if self._window is not None:
                with self._lock:
                    currently_max = self._maximized
                if currently_max:
                    self._window.restore()
                    with self._lock:
                        self._maximized = False
                else:
                    self._window.maximize()
                    with self._lock:
                        self._maximized = True
            return {"maximized": self._maximized}

        if method == "window_close":
            if self._host is not None:
                self._host.close()
            elif self._window is not None:
                self._window.destroy()
            return {"ok": True}

        if method == "window_start_drag":
            if self._maximized:
                return {"started": False}
            if self._host is not None:
                return {"started": bool(self._host.start_drag())}
            if not self._hwnd:
                self._hwnd = _resolve_win_hwnd(self._window, self.window_title)
            return {"started": _post_win_move(self._hwnd)}

        if method == "window_start_resize":
            edge = str(data.get("edge", "")).strip().lower()
            if self._maximized:
                return {"started": False}
            if self._host is not None:
                return {"started": bool(self._host.start_resize(edge))}
            if not self._hwnd:
                self._hwnd = _resolve_win_hwnd(self._window, self.window_title)
            return {"started": _post_win_resize(self._hwnd, edge)}

        if method == "window_restart":
            self._restart_requested = True
            if self._host is not None:
                self._host.close()
            elif self._window is not None:
                self._window.destroy()
            return {"restarting": True}

        raise ValueError(f"Неизвестный метод API: {method}")


def launch_webview_gui(
    db: Database,
    vconf: VconfManager,
    monitor: HardwareMonitor,
    launcher: GameLauncher,
) -> None:
    import webview

    _enable_win_dpi()
    _set_win_app_id()
    frameless = db.get_bool_setting("webview_frameless", True)
    width, height = _parse_window_geometry(db.get_setting("window_geometry", "1300x820"))
    ico_path = _resolve_brand_ico() if is_windows() else None
    bridge = ZetoWebBridge(
        db,
        vconf,
        monitor,
        launcher,
        frameless=frameless,
        engine_label="PyWebView · WebView2" if is_windows() else "PyWebView",
        engine_id="webview",
    )
    url = bridge.start_server()
    bridge.start_background()

    settings_obj = getattr(webview, "settings", None)
    if settings_obj is not None:
        for _k, _v in (
            ("DRAG_REGION_SELECTOR", ".pywebview-drag-region"),
            ("OPEN_EXTERNAL_LINKS_IN_BROWSER", True),
            ("ALLOW_DOWNLOADS", False),
        ):
            try:
                settings_obj[_k] = _v
            except Exception:
                pass

    win_kwargs: dict[str, Any] = {
        "title": bridge.window_title,
        "url": url,
        "width": width,
        "height": height,
        "min_size": (760, 520),
        "resizable": True,
        "frameless": frameless,
        "easy_drag": False,
        "background_color": "#0A0C10",
        "text_select": False,
    }
    if is_windows():
        win_kwargs["shadow"] = True

    window = webview.create_window(**win_kwargs)
    bridge.attach_window(window, webview, ico_path=ico_path)
    window.events.shown += bridge.on_window_shown
    if hasattr(window.events, "maximized"):
        window.events.maximized += bridge.on_window_maximized
    if hasattr(window.events, "restored"):
        window.events.restored += bridge.on_window_restored
    window.events.closed += bridge.shutdown

    wv_storage = get_base_dir() / "cache" / "webview2"
    try:
        wv_storage.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    start_kwargs: dict[str, Any] = {
        "debug": False,
        "private_mode": False,
        "storage_path": str(wv_storage),
    }
    if is_windows():
        start_kwargs["gui"] = "edgechromium"
    if ico_path and ico_path.is_file():
        start_kwargs["icon"] = str(ico_path)

    try:
        for drop_key in (None, "icon", "storage_path", "private_mode"):
            if drop_key is not None:
                start_kwargs.pop(drop_key, None)
            try:
                webview.start(**start_kwargs)
                break
            except TypeError:
                if drop_key == "private_mode":
                    raise
    except Exception as exc:
        if is_windows():
            raise RuntimeError(f"Edge WebView2 недоступен: {exc}") from exc
        raise
    finally:
        bridge.shutdown()

    if bridge._restart_requested:
        entry = Path(__file__).resolve().parent.parent / "zeto.py"
        if entry.is_file():
            subprocess.Popen([sys.executable, str(entry), "--gui"])
