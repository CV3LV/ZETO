from __future__ import annotations

from collections import deque
import csv
import ctypes
from datetime import datetime
import glob
import io
import json
import os
from pathlib import Path
import queue
import shutil
import struct
import subprocess
import sys
import threading
import time
from typing import Any

from .constants import get_base_dir, is_windows
from .crosshair import (
    CROSSHAIR_DEFAULTS,
    TRANSPARENT_KEY_DEFAULT,
    compute_crosshair_box_size,
    draw_crosshair,
    sanitize_hex_color,
)

OVERLAY_DEFAULTS: dict[str, Any] = {
    "overlay_enabled": False,
    "overlay_preset": "basic",
    "overlay_position": "top_right",
    "overlay_layout": "horizontal",
    "overlay_margin_x": 16,
    "overlay_margin_y": 14,
    "overlay_opacity": 0.84,
    "overlay_scale": 1.0,
    "overlay_font_size": 10,
    "overlay_corner_radius": 12,
    "overlay_bg_color": "#0C0E14",
    "overlay_border_color": "#2A3040",
    "overlay_border_show": True,
    "overlay_text_color": "#F5F7FA",
    "overlay_label_color": "#8B95AA",
    "overlay_accent_color": "#E01E37",
    "overlay_show_accent_bar": True,
    "overlay_show_fps": True,
    "overlay_show_fps_1low": False,
    "overlay_show_frametime": False,
    "overlay_show_gpu_pct": True,
    "overlay_show_gpu_temp": True,
    "overlay_show_vram": False,
    "overlay_show_cpu_pct": True,
    "overlay_show_cpu_temp": True,
    "overlay_show_ram": True,
    "overlay_show_disk": False,
    "overlay_show_graph": False,
    "overlay_show_clock": False,
    "overlay_show_session_time": False,
    "overlay_show_config_name": False,
    "overlay_show_units": True,
    "overlay_temp_warnings": True,
    "overlay_fps_source": "auto",
    "overlay_refresh_ms": 1000,
    "overlay_toggle_hotkey": "ALT+R",
    "overlay_only_when_focused": False,
}

OVERLAY_PRESET_PATCHES: dict[str, dict[str, Any]] = {
    "fps_only": {
        "overlay_preset": "fps_only",
        "overlay_layout": "horizontal",
        "overlay_show_fps": True,
        "overlay_show_fps_1low": False,
        "overlay_show_frametime": False,
        "overlay_show_gpu_pct": False,
        "overlay_show_gpu_temp": False,
        "overlay_show_vram": False,
        "overlay_show_cpu_pct": False,
        "overlay_show_cpu_temp": False,
        "overlay_show_ram": False,
        "overlay_show_disk": False,
        "overlay_show_graph": False,
        "overlay_show_clock": False,
        "overlay_show_session_time": False,
        "overlay_show_config_name": False,
    },
    "basic": {
        "overlay_preset": "basic",
        "overlay_layout": "horizontal",
        "overlay_show_fps": True,
        "overlay_show_fps_1low": False,
        "overlay_show_frametime": False,
        "overlay_show_gpu_pct": True,
        "overlay_show_gpu_temp": True,
        "overlay_show_vram": False,
        "overlay_show_cpu_pct": True,
        "overlay_show_cpu_temp": True,
        "overlay_show_ram": True,
        "overlay_show_disk": False,
        "overlay_show_graph": False,
        "overlay_show_clock": False,
        "overlay_show_session_time": False,
        "overlay_show_config_name": False,
    },
    "advanced": {
        "overlay_preset": "advanced",
        "overlay_layout": "grid",
        "overlay_show_fps": True,
        "overlay_show_fps_1low": True,
        "overlay_show_frametime": True,
        "overlay_show_gpu_pct": True,
        "overlay_show_gpu_temp": True,
        "overlay_show_vram": True,
        "overlay_show_cpu_pct": True,
        "overlay_show_cpu_temp": True,
        "overlay_show_ram": True,
        "overlay_show_disk": True,
        "overlay_show_graph": True,
        "overlay_show_clock": False,
        "overlay_show_session_time": True,
        "overlay_show_config_name": True,
    },
}

OVERLAY_STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "Мини FPS": OVERLAY_PRESET_PATCHES["fps_only"],
    "Базовый (NVIDIA)": OVERLAY_PRESET_PATCHES["basic"],
    "Расширенный": OVERLAY_PRESET_PATCHES["advanced"],
    "Вертикальный": {
        **OVERLAY_PRESET_PATCHES["basic"],
        "overlay_preset": "custom",
        "overlay_layout": "vertical",
        "overlay_show_vram": True,
        "overlay_show_graph": True,
    },
    "NVIDIA Green": {
        "overlay_bg_color": "#0A0D0B",
        "overlay_border_color": "#233322",
        "overlay_accent_color": "#76B900",
        "overlay_text_color": "#F2F7F0",
        "overlay_label_color": "#8EA388",
        "overlay_show_accent_bar": True,
    },
    "ZETO Crimson": {
        "overlay_bg_color": "#0C0E14",
        "overlay_border_color": "#2A3040",
        "overlay_accent_color": "#E01E37",
        "overlay_text_color": "#F5F7FA",
        "overlay_label_color": "#8B95AA",
        "overlay_show_accent_bar": True,
    },
    "Минимал прозрачный": {
        "overlay_bg_color": "#090A0E",
        "overlay_border_show": False,
        "overlay_show_accent_bar": False,
        "overlay_opacity": 0.62,
        "overlay_corner_radius": 10,
    },
}

SAMPLE_PREVIEW_METRICS: dict[str, Any] = {
    "fps": 186.0,
    "fps_1low": 142.0,
    "frametime_ms": 5.4,
    "gpu_pct": 84.0,
    "gpu_temp": 66.0,
    "vram_used_mb": 5420.0,
    "vram_total_mb": 8192.0,
    "cpu_pct": 47.0,
    "cpu_temp": 63.0,
    "ram_pct": 58.0,
    "ram_used_mb": 9480.0,
    "ram_total_mb": 16384.0,
    "disk_pct": 12.0,
    "disk_read_mbs": 18.4,
    "disk_write_mbs": 3.2,
}

SAMPLE_PREVIEW_HISTORY: tuple[float, ...] = (
    162, 171, 168, 179, 185, 182, 174, 188, 194, 191,
    183, 177, 186, 192, 189, 184, 196, 190, 181, 186,
)

FILE_MAP_READ = 0x0004
RTSS_SIG_VALUES = (0x52545353, 0x53535452)
RTSS_HEADER_FMT = "<9I"
RTSS_HEADER_SIZE = struct.calcsize(RTSS_HEADER_FMT)
RTSS_ENTRY_MIN_SIZE = 284


def find_presentmon_exe(base_dir: Path | None = None) -> Path | None:
    if not is_windows():
        return None
    for name in ("PresentMon.exe", "PresentMonConsoleApplication.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    root = base_dir or get_base_dir()
    for folder in (root, root / "tools"):
        if not folder.is_dir():
            continue
        for pattern in ("PresentMon.exe", "PresentMonConsoleApplication.exe", "PresentMon*.exe"):
            matches = sorted(glob.glob(str(folder / pattern)))
            for match in matches:
                p = Path(match)
                if p.is_file():
                    return p
    return None


class RtssFpsReader:
    def __init__(self) -> None:
        self._ft_window: deque[tuple[float, float]] = deque(maxlen=240)
        self._last_sig: tuple[int, int, int] | None = None
        self._last_change_ts = 0.0
        self._last_fps: float | None = None
        self._last_ft: float | None = None

    def read(self, target_pids: list[int] | None = None) -> dict[str, Any]:
        empty = {"fps": None, "fps_1low": None, "frametime_ms": None, "fps_backend": ""}
        if not is_windows():
            return empty
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
        kernel32.OpenFileMappingW.restype = ctypes.c_void_p
        kernel32.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
        kernel32.MapViewOfFile.restype = ctypes.c_void_p
        kernel32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
        kernel32.UnmapViewOfFile.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int

        handle = kernel32.OpenFileMappingW(FILE_MAP_READ, 0, "RTSSSharedMemoryV2")
        if not handle:
            return empty
        view = None
        try:
            view = kernel32.MapViewOfFile(handle, FILE_MAP_READ, 0, 0, 0)
            if not view:
                return empty
            hdr_bytes = ctypes.string_at(view, RTSS_HEADER_SIZE)
            sig, ver, app_entry_sz, app_offset, app_count, _, _, _, _ = struct.unpack(RTSS_HEADER_FMT, hdr_bytes)
            if sig not in RTSS_SIG_VALUES or (ver >> 16) < 2:
                return empty
            if app_entry_sz < RTSS_ENTRY_MIN_SIZE or app_count == 0 or app_count > 1024:
                return empty
            wanted = {int(pid) for pid in (target_pids or []) if pid}
            best_entry: tuple[int, int, int, int, int] | None = None
            best_priority = -1
            for idx in range(app_count):
                base = int(view) + int(app_offset) + idx * int(app_entry_sz)
                raw = ctypes.string_at(base, RTSS_ENTRY_MIN_SIZE)
                pid = struct.unpack_from("<I", raw, 0)[0]
                if pid == 0:
                    continue
                t0, t1, frames, frame_time_us = struct.unpack_from("<4I", raw, 268)
                if t0 == 0 or t1 <= t0 or frames == 0:
                    continue
                prio = 2 if (wanted and pid in wanted) else 1
                if prio > best_priority or (prio == best_priority and best_entry is not None and t1 > best_entry[2]):
                    best_priority = prio
                    best_entry = (pid, t0, t1, frames, frame_time_us)
            if best_entry is None:
                return empty
            pid, t0, t1, frames, frame_time_us = best_entry
            now = time.monotonic()
            marker = (pid, t1, frames)
            if marker != self._last_sig:
                self._last_sig = marker
                self._last_change_ts = now
                span_ms = max(1, t1 - t0)
                fps_val = (frames * 1000.0) / float(span_ms)
                ft_ms = (frame_time_us / 1000.0) if frame_time_us > 0 else (1000.0 / max(0.1, fps_val))
                if 0.5 <= fps_val <= 5000.0:
                    self._last_fps = round(fps_val, 1)
                    self._last_ft = round(ft_ms, 1)
                    self._ft_window.append((now, ft_ms))
            if now - self._last_change_ts > 3.5 or self._last_fps is None:
                return empty
            cutoff = now - 4.0
            while self._ft_window and self._ft_window[0][0] < cutoff:
                self._ft_window.popleft()
            fps_1low = self._last_fps
            if len(self._ft_window) >= 3:
                ordered = sorted(item[1] for item in self._ft_window)
                p99 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.99))]
                if p99 > 0:
                    fps_1low = round(min(self._last_fps, 1000.0 / p99), 1)
            return {
                "fps": self._last_fps,
                "fps_1low": fps_1low,
                "frametime_ms": self._last_ft,
                "fps_backend": "RTSS",
            }
        except Exception:
            return empty
        finally:
            if view:
                kernel32.UnmapViewOfFile(view)
            kernel32.CloseHandle(handle)


class PresentMonFpsReader:
    def __init__(self, exe_path: Path) -> None:
        self._exe_path = Path(exe_path)
        self._proc: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._samples: deque[tuple[float, float]] = deque(maxlen=600)
        self._last_ts = 0.0

    def start(self, process_name: str = "", target_pid: int | None = None) -> bool:
        if not is_windows() or not self._exe_path.is_file():
            return False
        cmd = [str(self._exe_path), "--output_stdout", "--no_console_stats"]
        if target_pid:
            cmd.extend(["--process_id", str(int(target_pid))])
        elif process_name:
            cmd.extend(["--process_name", process_name])
        try:
            self._stop.clear()
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=0x08000000,
            )
            self._thread = threading.Thread(target=self._read_loop, daemon=True)
            self._thread.start()
            return True
        except OSError:
            self._proc = None
            return False

    def _read_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        ft_idx = -1
        for raw_line in proc.stdout:
            if self._stop.is_set():
                break
            line = raw_line.strip()
            if not line:
                continue
            try:
                cols = next(csv.reader(io.StringIO(line)))
            except Exception:
                continue
            if ft_idx < 0:
                lowered = [c.strip().lower() for c in cols]
                for candidate in ("msbetweenpresents", "msbetweendisplaychange"):
                    if candidate in lowered:
                        ft_idx = lowered.index(candidate)
                        break
                continue
            if ft_idx >= len(cols):
                continue
            try:
                ft_ms = float(cols[ft_idx])
            except ValueError:
                continue
            if 0.1 <= ft_ms <= 2000.0:
                now = time.monotonic()
                with self._lock:
                    self._samples.append((now, ft_ms))
                    self._last_ts = now

    def read(self) -> dict[str, Any]:
        empty = {"fps": None, "fps_1low": None, "frametime_ms": None, "fps_backend": ""}
        now = time.monotonic()
        with self._lock:
            if now - self._last_ts > 2.5:
                return empty
            cutoff = now - 1.5
            while self._samples and self._samples[0][0] < cutoff:
                self._samples.popleft()
            vals = [item[1] for item in self._samples]
        if len(vals) < 2:
            return empty
        avg_ft = sum(vals) / len(vals)
        ordered = sorted(vals)
        p99 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.99))]
        return {
            "fps": round(1000.0 / avg_ft, 1) if avg_ft > 0 else None,
            "fps_1low": round(1000.0 / p99, 1) if p99 > 0 else None,
            "frametime_ms": round(avg_ft, 1),
            "fps_backend": "PresentMon",
        }

    def stop(self) -> None:
        self._stop.set()
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


class FpsSampler:
    def __init__(self, mode: str = "auto", process_name: str = "", target_pid: int | None = None) -> None:
        self._mode = str(mode or "auto").lower()
        self._rtss = RtssFpsReader()
        self._pm: PresentMonFpsReader | None = None
        self._process_name = process_name
        self._target_pid = target_pid
        if self._mode in ("auto", "presentmon"):
            exe = find_presentmon_exe()
            if exe is not None:
                self._pm = PresentMonFpsReader(exe)
                if self._mode == "presentmon":
                    self._pm.start(process_name=process_name, target_pid=target_pid)
        self._pm_started = self._mode == "presentmon" and self._pm is not None

    def sample(self, target_pids: list[int] | None = None) -> dict[str, Any]:
        if self._mode == "off":
            return {"fps": None, "fps_1low": None, "frametime_ms": None, "fps_backend": ""}
        if self._mode in ("auto", "rtss"):
            rtss_data = self._rtss.read(target_pids)
            if rtss_data["fps"] is not None or self._mode == "rtss":
                return rtss_data
        if self._pm is not None:
            if not self._pm_started:
                pid = target_pids[0] if target_pids else self._target_pid
                self._pm_started = self._pm.start(process_name=self._process_name, target_pid=pid)
            if self._pm_started:
                return self._pm.read()
        return {"fps": None, "fps_1low": None, "frametime_ms": None, "fps_backend": ""}

    def stop(self) -> None:
        if self._pm is not None:
            self._pm.stop()
            self._pm_started = False


def _rounded_points(x0: float, y0: float, x1: float, y1: float, r: float) -> list[float]:
    rad = max(0.0, min(float(r), (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if rad < 1.0:
        return [x0, y0, x1, y0, x1, y1, x0, y1]
    return [
        x0 + rad, y0,
        x0 + rad, y0,
        x1 - rad, y0,
        x1 - rad, y0,
        x1, y0,
        x1, y0 + rad,
        x1, y0 + rad,
        x1, y1 - rad,
        x1, y1 - rad,
        x1, y1,
        x1 - rad, y1,
        x1 - rad, y1,
        x0 + rad, y1,
        x0 + rad, y1,
        x0, y1,
        x0, y1 - rad,
        x0, y1 - rad,
        x0, y0 + rad,
        x0, y0 + rad,
        x0, y0,
    ]


def _format_elapsed(seconds: int) -> str:
    sec = max(0, int(seconds))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def build_overlay_items(
    config: dict[str, Any],
    metrics: dict[str, Any],
    elapsed_sec: int = 0,
    config_name: str = "",
) -> list[tuple[str, str, str]]:
    text_col = sanitize_hex_color(config.get("overlay_text_color", "#F5F7FA"), "#F5F7FA", TRANSPARENT_KEY_DEFAULT)
    accent_col = sanitize_hex_color(config.get("overlay_accent_color", "#E01E37"), "#E01E37", TRANSPARENT_KEY_DEFAULT)
    units = bool(config.get("overlay_show_units", True))
    warn_temps = bool(config.get("overlay_temp_warnings", True))

    def temp_col(val: float | None) -> str:
        if not warn_temps or val is None:
            return text_col
        if val >= 85.0:
            return "#FF4D6D"
        if val >= 70.0:
            return "#F59E0B"
        return text_col

    items: list[tuple[str, str, str]] = []
    fps = metrics.get("fps")
    fps_low = metrics.get("fps_1low")
    ft = metrics.get("frametime_ms")
    gpu = metrics.get("gpu_pct")
    gpu_t = metrics.get("gpu_temp")
    vram_u = metrics.get("vram_used_mb")
    cpu = metrics.get("cpu_pct")
    cpu_t = metrics.get("cpu_temp")
    ram_u = metrics.get("ram_used_mb")
    ram_p = metrics.get("ram_pct")
    disk_p = metrics.get("disk_pct")

    if bool(config.get("overlay_show_fps", True)):
        val_s = f"{int(round(float(fps)))}" if fps is not None else "Н/Д"
        items.append(("FPS", val_s, accent_col if fps is not None else text_col))
    if bool(config.get("overlay_show_fps_1low", False)):
        val_s = f"{int(round(float(fps_low)))}" if fps_low is not None else "Н/Д"
        items.append(("1% LOW", val_s, text_col))
    if bool(config.get("overlay_show_frametime", False)):
        u = " мс" if units else ""
        val_s = f"{float(ft):.1f}{u}" if ft is not None else "Н/Д"
        items.append(("КАДР", val_s, text_col))
    if bool(config.get("overlay_show_gpu_pct", True)):
        u = "%" if units else ""
        val_s = f"{int(round(float(gpu)))}{u}" if gpu is not None else "Н/Д"
        items.append(("GPU", val_s, text_col))
    if bool(config.get("overlay_show_gpu_temp", True)):
        u = "°C" if units else "°"
        val_s = f"{int(round(float(gpu_t)))}{u}" if gpu_t is not None else "Н/Д"
        items.append(("GPU T", val_s, temp_col(float(gpu_t) if gpu_t is not None else None)))
    if bool(config.get("overlay_show_vram", False)):
        if vram_u is not None:
            gb = float(vram_u) / 1024.0
            val_s = f"{gb:.1f} ГБ" if units else f"{gb:.1f}"
        else:
            val_s = "Н/Д"
        items.append(("VRAM", val_s, text_col))
    if bool(config.get("overlay_show_cpu_pct", True)):
        u = "%" if units else ""
        val_s = f"{int(round(float(cpu)))}{u}" if cpu is not None else "Н/Д"
        items.append(("CPU", val_s, text_col))
    if bool(config.get("overlay_show_cpu_temp", True)):
        u = "°C" if units else "°"
        val_s = f"{int(round(float(cpu_t)))}{u}" if cpu_t is not None else "Н/Д"
        items.append(("CPU T", val_s, temp_col(float(cpu_t) if cpu_t is not None else None)))
    if bool(config.get("overlay_show_ram", True)):
        if ram_u is not None:
            gb = float(ram_u) / 1024.0
            val_s = f"{gb:.1f} ГБ" if units else f"{gb:.1f}"
        elif ram_p is not None:
            val_s = f"{int(round(float(ram_p)))}%"
        else:
            val_s = "Н/Д"
        items.append(("RAM", val_s, text_col))
    if bool(config.get("overlay_show_disk", False)):
        u = "%" if units else ""
        val_s = f"{int(round(float(disk_p)))}{u}" if disk_p is not None else "Н/Д"
        items.append(("ДИСК", val_s, text_col))
    if bool(config.get("overlay_show_session_time", False)):
        items.append(("СЕССИЯ", _format_elapsed(elapsed_sec), text_col))
    if bool(config.get("overlay_show_clock", False)):
        items.append(("ВРЕМЯ", datetime.now().strftime("%H:%M"), text_col))
    if bool(config.get("overlay_show_config_name", False)) and config_name:
        short_name = config_name if len(config_name) <= 14 else config_name[:13] + "…"
        items.append(("ПРОФИЛЬ", short_name, accent_col))
    if not items:
        items.append(("ZETO", "ON", accent_col))
    return items


def draw_hud_overlay(
    canvas: Any,
    config: dict[str, Any],
    metrics: dict[str, Any],
    elapsed_sec: int = 0,
    config_name: str = "",
    history: list[float] | tuple[float, ...] | None = None,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
    zoom: float = 1.0,
    tag: str = "hud",
) -> tuple[int, int]:
    canvas.delete(tag)
    scale = max(0.55, min(1.85, float(config.get("overlay_scale", 1.0)))) * max(0.5, float(zoom))
    base_fs = max(7, min(24, int(config.get("overlay_font_size", 10))))
    val_fs = max(6, int(round(base_fs * scale)))
    lbl_fs = max(5, int(round(max(7.0, base_fs * 0.72) * scale)))
    layout = str(config.get("overlay_layout", "horizontal")).lower()
    radius = max(0.0, min(24.0, float(config.get("overlay_corner_radius", 12)))) * scale
    bg_col = sanitize_hex_color(config.get("overlay_bg_color", "#0C0E14"), "#0C0E14", TRANSPARENT_KEY_DEFAULT)
    border_col = sanitize_hex_color(config.get("overlay_border_color", "#2A3040"), "#2A3040", TRANSPARENT_KEY_DEFAULT)
    lbl_col = sanitize_hex_color(config.get("overlay_label_color", "#8B95AA"), "#8B95AA", TRANSPARENT_KEY_DEFAULT)
    accent_col = sanitize_hex_color(config.get("overlay_accent_color", "#E01E37"), "#E01E37", TRANSPARENT_KEY_DEFAULT)
    show_border = bool(config.get("overlay_border_show", True))
    show_bar = bool(config.get("overlay_show_accent_bar", True))
    show_graph = bool(config.get("overlay_show_graph", False))

    font_ui = "Segoe UI" if is_windows() else "DejaVu Sans"
    font_mono = "Consolas" if is_windows() else "DejaVu Sans Mono"
    items = build_overlay_items(config, metrics, elapsed_sec=elapsed_sec, config_name=config_name)

    pad_x = max(6, int(round(12 * scale)))
    pad_y = max(5, int(round(8 * scale)))
    bar_w = max(2, int(round(3 * scale))) if show_bar else 0
    bar_gap = max(4, int(round(8 * scale))) if show_bar else 0
    char_val_w = val_fs * 0.68
    char_lbl_w = lbl_fs * 0.66
    graph_h = max(16, int(round(26 * scale))) if show_graph else 0
    graph_gap = max(4, int(round(6 * scale))) if show_graph else 0

    if layout == "vertical":
        row_h = max(14, int(round((val_fs + 8) * 1.18)))
        max_lbl = max(len(lbl) for lbl, _, _ in items)
        max_val = max(len(val) for _, val, _ in items)
        inner_w = int(round(max_lbl * char_lbl_w + max_val * char_val_w + 22 * scale))
        inner_w = max(inner_w, int(round(126 * scale)))
        inner_h = len(items) * row_h + (graph_gap + graph_h if show_graph else 0)
        card_w = pad_x * 2 + bar_w + bar_gap + inner_w
        card_h = pad_y * 2 + inner_h
    elif layout == "grid":
        cols = 2 if len(items) > 1 else 1
        rows = (len(items) + cols - 1) // cols
        cell_w = int(round(max(len(lbl) * char_lbl_w for lbl, _, _ in items) + max(len(val) * char_val_w for _, val, _ in items) + 18 * scale))
        cell_w = max(cell_w, int(round(108 * scale)))
        cell_gap = max(8, int(round(14 * scale)))
        row_h = max(14, int(round((val_fs + 7) * 1.18)))
        inner_w = cols * cell_w + (cols - 1) * cell_gap
        inner_h = rows * row_h + (graph_gap + graph_h if show_graph else 0)
        card_w = pad_x * 2 + bar_w + bar_gap + inner_w
        card_h = pad_y * 2 + inner_h
    else:
        col_gap = max(8, int(round(14 * scale)))
        widths = [
            max(int(round(len(lbl) * char_lbl_w)), int(round(len(val) * char_val_w)), int(round(34 * scale)))
            for lbl, val, _ in items
        ]
        graph_w = int(round(68 * scale)) if show_graph else 0
        inner_w = sum(widths) + col_gap * max(0, len(widths) - 1) + (col_gap + graph_w if show_graph else 0)
        inner_h = max(22, int(round(lbl_fs * 1.35 + val_fs * 1.45 + 2 * scale)))
        card_w = pad_x * 2 + bar_w + bar_gap + inner_w
        card_h = pad_y * 2 + inner_h

    x0 = origin_x + 1
    y0 = origin_y + 1
    x1 = origin_x + card_w - 1
    y1 = origin_y + card_h - 1
    pts = _rounded_points(x0, y0, x1, y1, radius)
    canvas.create_polygon(
        *pts,
        smooth=radius >= 1.0,
        splinesteps=20,
        fill=bg_col,
        outline=border_col if show_border else bg_col,
        width=1,
        tags=(tag,),
    )

    content_x = x0 + pad_x
    if show_bar:
        by0 = y0 + max(4, int(round(6 * scale)))
        by1 = y1 - max(4, int(round(6 * scale)))
        if by1 > by0:
            bpts = _rounded_points(content_x, by0, content_x + bar_w, by1, bar_w / 2.0)
            canvas.create_polygon(*bpts, smooth=True, splinesteps=10, fill=accent_col, outline="", tags=(tag,))
        content_x += bar_w + bar_gap

    def draw_sparkline(gx0: float, gy0: float, gx1: float, gy1: float) -> None:
        gpts = _rounded_points(gx0, gy0, gx1, gy1, max(2.0, 4.0 * scale))
        canvas.create_polygon(*gpts, smooth=True, splinesteps=10, fill="#07080C", outline=border_col if show_border else "", width=1, tags=(tag,))
        vals = [float(v) for v in (history or ()) if v is not None]
        if len(vals) < 2:
            return
        lo = min(vals)
        hi = max(vals)
        span = max(1.0, hi - lo)
        lo_pad = max(0.0, lo - span * 0.15)
        hi_pad = hi + span * 0.15
        denom = max(1.0, hi_pad - lo_pad)
        pw = max(4.0, (gx1 - gx0) - 4.0)
        ph = max(4.0, (gy1 - gy0) - 4.0)
        line_pts: list[float] = []
        for idx, v in enumerate(vals[-28:]):
            count = len(vals[-28:])
            px = gx0 + 2.0 + (pw * idx) / max(1, count - 1)
            py = gy1 - 2.0 - ph * ((v - lo_pad) / denom)
            line_pts.extend([px, py])
        canvas.create_line(*line_pts, fill=accent_col, width=max(1.2, 1.6 * scale), smooth=True, tags=(tag,))

    if layout == "vertical":
        ry = y0 + pad_y
        rx_right = x1 - pad_x
        for idx, (lbl, val, vcol) in enumerate(items):
            cy = ry + row_h / 2.0
            canvas.create_text(content_x, cy, text=lbl, fill=lbl_col, font=(font_ui, lbl_fs, "bold"), anchor="w", tags=(tag,))
            canvas.create_text(rx_right, cy, text=val, fill=vcol, font=(font_mono, val_fs, "bold"), anchor="e", tags=(tag,))
            ry += row_h
        if show_graph:
            draw_sparkline(content_x, ry + graph_gap, rx_right, ry + graph_gap + graph_h)
    elif layout == "grid":
        cols = 2 if len(items) > 1 else 1
        cell_gap = max(8, int(round(14 * scale)))
        for idx, (lbl, val, vcol) in enumerate(items):
            r_idx = idx // cols
            c_idx = idx % cols
            cx0 = content_x + c_idx * (cell_w + cell_gap)
            cx1 = cx0 + cell_w
            cy = y0 + pad_y + r_idx * row_h + row_h / 2.0
            canvas.create_text(cx0, cy, text=lbl, fill=lbl_col, font=(font_ui, lbl_fs, "bold"), anchor="w", tags=(tag,))
            canvas.create_text(cx1, cy, text=val, fill=vcol, font=(font_mono, val_fs, "bold"), anchor="e", tags=(tag,))
            if c_idx == 0 and cols == 2 and idx + 1 < len(items):
                div_x = cx1 + cell_gap / 2.0
                canvas.create_line(div_x, cy - row_h * 0.3, div_x, cy + row_h * 0.3, fill=border_col, width=1, tags=(tag,))
        if show_graph:
            gy0 = y0 + pad_y + rows * row_h + graph_gap
            draw_sparkline(content_x, gy0, x1 - pad_x, gy0 + graph_h)
    else:
        col_gap = max(8, int(round(14 * scale)))
        cx = content_x
        top_y = y0 + pad_y + int(round(lbl_fs * 0.65))
        bot_y = y1 - pad_y - int(round(val_fs * 0.65))
        for idx, (lbl, val, vcol) in enumerate(items):
            cw = widths[idx]
            mid_x = cx + cw / 2.0
            canvas.create_text(mid_x, top_y, text=lbl, fill=lbl_col, font=(font_ui, lbl_fs, "bold"), anchor="center", tags=(tag,))
            canvas.create_text(mid_x, bot_y, text=val, fill=vcol, font=(font_mono, val_fs, "bold"), anchor="center", tags=(tag,))
            cx += cw
            if idx + 1 < len(items) or show_graph:
                div_x = cx + col_gap / 2.0
                canvas.create_line(div_x, y0 + pad_y + 3, div_x, y1 - pad_y - 3, fill=border_col, width=1, tags=(tag,))
                cx += col_gap
        if show_graph:
            draw_sparkline(cx, y0 + pad_y + 2, x1 - pad_x, y1 - pad_y - 2)

    return (int(round(card_w)), int(round(card_h)))


def compute_overlay_origin(
    position: str,
    screen_w: int,
    screen_h: int,
    card_w: int,
    card_h: int,
    margin_x: int,
    margin_y: int,
) -> tuple[int, int]:
    pos = str(position or "top_right").lower()
    mx = max(0, int(margin_x))
    my = max(0, int(margin_y))
    if "left" in pos:
        x = mx
    elif "center" in pos:
        x = max(0, (screen_w - card_w) // 2)
    else:
        x = max(0, screen_w - card_w - mx)
    if pos.startswith("bottom"):
        y = max(0, screen_h - card_h - my)
    else:
        y = my
    return (x, y)


def _hex_to_colorref(color_hex: str) -> int:
    cleaned = sanitize_hex_color(color_hex, TRANSPARENT_KEY_DEFAULT).lstrip("#")
    r = int(cleaned[0:2], 16)
    g = int(cleaned[2:4], 16)
    b = int(cleaned[4:6], 16)
    return r | (g << 8) | (b << 16)


OVERLAY_METRIC_KEYS: tuple[str, ...] = (
    "ts",
    "mono",
    "fps",
    "fps_1low",
    "frametime_ms",
    "fps_backend",
    "gpu_pct",
    "gpu_temp",
    "vram_pct",
    "vram_used_mb",
    "vram_total_mb",
    "cpu_pct",
    "cpu_temp",
    "ram_pct",
    "ram_used_mb",
    "ram_total_mb",
    "disk_pct",
    "disk_read_mbs",
    "disk_write_mbs",
)


def compact_overlay_metrics(metrics: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(metrics, dict):
        return {}
    out: dict[str, Any] = {}
    for key in OVERLAY_METRIC_KEYS:
        if key in metrics:
            val = metrics[key]
            if val is None or isinstance(val, (int, float, str, bool)):
                out[key] = val
    return out


def _resolve_hwnd_win(window: Any) -> int:
    user32 = ctypes.windll.user32
    user32.GetParent.argtypes = [ctypes.c_void_p]
    user32.GetParent.restype = ctypes.c_void_p
    hwnd = int(window.winfo_id())
    parent = user32.GetParent(ctypes.c_void_p(hwnd))
    if parent:
        return int(parent)
    return hwnd


def _apply_clickthrough_layered(window: Any, colorkey_hex: str, alpha: float) -> None:
    if not is_windows():
        return
    try:
        window.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = _resolve_hwnd_win(window)
        hwnd_ptr = ctypes.c_void_p(hwnd)
        gwl_exstyle = -20
        ws_ex_layered = 0x00080000
        ws_ex_transparent = 0x00000020
        ws_ex_toolwindow = 0x00000080
        ws_ex_topmost = 0x00000008
        ws_ex_noactivate = 0x08000000
        flags = ws_ex_layered | ws_ex_transparent | ws_ex_toolwindow | ws_ex_topmost | ws_ex_noactivate
        if hasattr(user32, "GetWindowLongPtrW") and hasattr(user32, "SetWindowLongPtrW"):
            user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
            user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
            user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
            cur = int(user32.GetWindowLongPtrW(hwnd_ptr, gwl_exstyle))
            user32.SetWindowLongPtrW(hwnd_ptr, gwl_exstyle, cur | flags)
        else:
            user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
            user32.SetWindowLongW.restype = ctypes.c_long
            cur = int(user32.GetWindowLongW(hwnd_ptr, gwl_exstyle))
            user32.SetWindowLongW(hwnd_ptr, gwl_exstyle, cur | flags)
        cr_key = _hex_to_colorref(colorkey_hex)
        b_alpha = max(12, min(255, int(round(max(0.05, min(1.0, float(alpha))) * 255))))
        user32.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_ubyte, ctypes.c_uint32]
        user32.SetLayeredWindowAttributes.restype = ctypes.c_int
        user32.SetLayeredWindowAttributes(hwnd_ptr, cr_key, b_alpha, 0x00000003)
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
        user32.SetWindowPos.restype = ctypes.c_int
        user32.SetWindowPos(hwnd_ptr, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0020 | 0x0040)
    except Exception:
        pass


def _refresh_layered_win(window: Any) -> None:
    if not is_windows():
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = _resolve_hwnd_win(window)
        user32.RedrawWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        user32.RedrawWindow.restype = ctypes.c_int
        user32.RedrawWindow(ctypes.c_void_p(hwnd), None, None, 0x0001 | 0x0080 | 0x0100)
    except Exception:
        pass


def _raise_topmost_noactivate(window: Any) -> None:
    if not is_windows():
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = _resolve_hwnd_win(window)
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
        user32.SetWindowPos.restype = ctypes.c_int
        user32.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    except Exception:
        pass


def _screen_size(root: Any) -> tuple[int, int]:
    if is_windows():
        try:
            user32 = ctypes.windll.user32
            w = int(user32.GetSystemMetrics(0))
            h = int(user32.GetSystemMetrics(1))
            if w >= 320 and h >= 240:
                return (w, h)
        except Exception:
            pass
    return (max(320, int(root.winfo_screenwidth())), max(240, int(root.winfo_screenheight())))


def _key_down_win(vk: int) -> bool:
    if not is_windows():
        return False
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def _choose_python_executable() -> str:
    exe = Path(sys.executable)
    if is_windows() and exe.name.lower() == "python.exe":
        pyw = exe.with_name("pythonw.exe")
        if pyw.is_file():
            return str(pyw)
    return str(exe)


class OverlayController:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = base_dir or get_base_dir()
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._xhair_visible = False
        self._hud_visible = False

    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def start(
        self,
        crosshair_cfg: dict[str, Any],
        overlay_cfg: dict[str, Any],
        show_crosshair: bool = False,
        show_overlay: bool = False,
        config_name: str = "",
        initial_metrics: dict[str, Any] | None = None,
    ) -> bool:
        self.stop()
        cmd = [_choose_python_executable(), "-u", "-m", "zeto_core.overlay"]
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "cwd": str(self._base_dir),
            "env": env,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if is_windows():
            kwargs["creationflags"] = 0x08000000
        try:
            proc = subprocess.Popen(cmd, **kwargs)
        except OSError:
            return False
        with self._lock:
            self._proc = proc
            self._xhair_visible = bool(show_crosshair)
            self._hud_visible = bool(show_overlay)
        self._send(
            {
                "cmd": "init",
                "crosshair": crosshair_cfg,
                "overlay": overlay_cfg,
                "show_crosshair": bool(show_crosshair),
                "show_overlay": bool(show_overlay),
                "config_name": config_name,
                "metrics": compact_overlay_metrics(initial_metrics),
            }
        )
        return True

    def _send(self, payload: dict[str, Any]) -> bool:
        with self._lock:
            proc = self._proc
            if proc is None or proc.poll() is not None or proc.stdin is None:
                return False
            try:
                proc.stdin.write(json.dumps(payload, ensure_ascii=True) + "\n")
                proc.stdin.flush()
                return True
            except (OSError, ValueError, TypeError):
                return False

    def update_crosshair(self, crosshair_cfg: dict[str, Any]) -> None:
        self._send({"cmd": "update_crosshair", "crosshair": crosshair_cfg})

    def update_overlay(self, overlay_cfg: dict[str, Any], config_name: str | None = None) -> None:
        payload: dict[str, Any] = {"cmd": "update_overlay", "overlay": overlay_cfg}
        if config_name is not None:
            payload["config_name"] = str(config_name)
        self._send(payload)

    def update_metrics(self, metrics: dict[str, Any], elapsed_sec: int = 0) -> None:
        self._send({"cmd": "update_metrics", "metrics": compact_overlay_metrics(metrics), "elapsed_sec": int(elapsed_sec)})

    def set_crosshair_visible(self, visible: bool | None) -> bool:
        with self._lock:
            self._xhair_visible = (not self._xhair_visible) if visible is None else bool(visible)
            target = self._xhair_visible
        self._send({"cmd": "set_crosshair_visible", "visible": target})
        return target

    def set_overlay_visible(self, visible: bool | None) -> bool:
        with self._lock:
            self._hud_visible = (not self._hud_visible) if visible is None else bool(visible)
            target = self._hud_visible
        self._send({"cmd": "set_overlay_visible", "visible": target})
        return target

    def set_focus_state(self, focused: bool) -> None:
        self._send({"cmd": "set_focus", "focused": bool(focused)})

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            self._xhair_visible = False
            self._hud_visible = False
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.write('{"cmd":"stop"}\n')
                proc.stdin.flush()
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=1.2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def run_overlay_daemon() -> None:
    import tkinter as tk
    from .widgets import enable_dpi_awareness

    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()

    ckey = TRANSPARENT_KEY_DEFAULT
    xh_win = tk.Toplevel(root)
    xh_win.overrideredirect(True)
    xh_win.configure(bg=ckey)
    xh_win.attributes("-topmost", True)
    if is_windows():
        try:
            xh_win.attributes("-transparentcolor", ckey)
        except tk.TclError:
            pass
    xh_canvas = tk.Canvas(xh_win, bg=ckey, bd=0, highlightthickness=0)
    xh_canvas.pack(fill="both", expand=True)
    xh_win.withdraw()

    hud_win = tk.Toplevel(root)
    hud_win.overrideredirect(True)
    hud_win.configure(bg=ckey)
    hud_win.attributes("-topmost", True)
    if is_windows():
        try:
            hud_win.attributes("-transparentcolor", ckey)
        except tk.TclError:
            pass
    hud_canvas = tk.Canvas(hud_win, bg=ckey, bd=0, highlightthickness=0)
    hud_canvas.pack(fill="both", expand=True)
    hud_win.withdraw()

    state: dict[str, Any] = {
        "crosshair": dict(CROSSHAIR_DEFAULTS),
        "overlay": dict(OVERLAY_DEFAULTS),
        "show_xh": False,
        "show_hud": False,
        "focused": True,
        "config_name": "",
        "metrics": {},
        "elapsed": 0,
        "metric_base_elapsed": 0,
        "metric_base_mono": time.monotonic(),
        "last_clock_key": "",
        "history": deque(maxlen=32),
        "dyn_gap": 0.0,
        "xh_mapped": False,
        "hud_mapped": False,
        "xh_geom": "",
        "hud_geom": "",
        "xh_alpha": -1.0,
        "hud_alpha": -1.0,
        "last_topmost": 0.0,
        "last_screen": _screen_size(root),
        "running": True,
    }

    cmd_queue: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def reader() -> None:
        raw_stream = getattr(sys.stdin, "buffer", None)
        try:
            while True:
                try:
                    if raw_stream is not None:
                        raw_line = raw_stream.readline()
                        if not raw_line:
                            break
                        text_line = raw_line.decode("utf-8", errors="replace").strip()
                    else:
                        if sys.stdin is None:
                            break
                        text_in = sys.stdin.readline()
                        if not text_in:
                            break
                        text_line = text_in.strip()
                except UnicodeDecodeError:
                    continue
                except (OSError, ValueError):
                    break
                if not text_line:
                    continue
                try:
                    msg = json.loads(text_line)
                    if isinstance(msg, dict):
                        cmd_queue.put(msg)
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue
        finally:
            cmd_queue.put(None)

    threading.Thread(target=reader, daemon=True).start()

    def render_crosshair(force_geom: bool = False) -> None:
        cfg = state["crosshair"]
        want = bool(state["show_xh"])
        if want and bool(cfg.get("crosshair_only_when_focused", False)) and not state["focused"]:
            want = False
        if want:
            rmb = _key_down_win(0x02)
            if bool(cfg.get("crosshair_hide_on_rmb", False)) and rmb:
                want = False
            elif bool(cfg.get("crosshair_show_only_on_rmb", False)) and not rmb:
                want = False
        if not want:
            if state["xh_mapped"]:
                xh_win.withdraw()
                state["xh_mapped"] = False
            return
        sw, sh = _screen_size(root)
        box = compute_crosshair_box_size(cfg)
        if box == 0:
            bw, bh = sw, sh
            x, y = 0, 0
            cx = sw / 2.0 + float(cfg.get("crosshair_offset_x", 0))
            cy = sh / 2.0 + float(cfg.get("crosshair_offset_y", 0))
        else:
            bw, bh = box, box
            cx = bw / 2.0
            cy = bh / 2.0
            x = int(round(sw / 2.0 - bw / 2.0 + float(cfg.get("crosshair_offset_x", 0))))
            y = int(round(sh / 2.0 - bh / 2.0 + float(cfg.get("crosshair_offset_y", 0))))
        geom = f"{bw}x{bh}+{x}+{y}"
        if force_geom or geom != state["xh_geom"]:
            xh_win.geometry(geom)
            xh_canvas.configure(width=bw, height=bh)
            state["xh_geom"] = geom
        draw_crosshair(xh_canvas, cx, cy, cfg, dynamic_gap=state["dyn_gap"], zoom=1.0, transparent_key=ckey, screen_span=max(sw, sh))
        alpha = max(0.05, min(1.0, float(cfg.get("crosshair_alpha", 0.95))))
        if not state["xh_mapped"]:
            xh_win.deiconify()
            state["xh_mapped"] = True
            _apply_clickthrough_layered(xh_win, ckey, alpha)
            state["xh_alpha"] = alpha
        elif abs(alpha - state["xh_alpha"]) > 0.005:
            _apply_clickthrough_layered(xh_win, ckey, alpha)
            state["xh_alpha"] = alpha
        xh_win.update_idletasks()
        _refresh_layered_win(xh_win)

    def render_hud(force_geom: bool = False) -> None:
        cfg = state["overlay"]
        want = bool(state["show_hud"])
        if want and bool(cfg.get("overlay_only_when_focused", False)) and not state["focused"]:
            want = False
        if not want:
            if state["hud_mapped"]:
                hud_win.withdraw()
                state["hud_mapped"] = False
            return
        hud_canvas.delete("all")
        cw, ch = draw_hud_overlay(
            hud_canvas,
            cfg,
            state["metrics"],
            elapsed_sec=int(state["elapsed"]),
            config_name=str(state["config_name"]),
            history=list(state["history"]),
        )
        sw, sh = _screen_size(root)
        x, y = compute_overlay_origin(
            str(cfg.get("overlay_position", "top_right")),
            sw,
            sh,
            cw,
            ch,
            int(cfg.get("overlay_margin_x", 16)),
            int(cfg.get("overlay_margin_y", 14)),
        )
        geom = f"{cw}x{ch}+{x}+{y}"
        if force_geom or geom != state["hud_geom"]:
            hud_canvas.configure(width=cw, height=ch)
            hud_win.geometry(geom)
            state["hud_geom"] = geom
        alpha = max(0.20, min(1.0, float(cfg.get("overlay_opacity", 0.84))))
        if not state["hud_mapped"]:
            hud_win.deiconify()
            state["hud_mapped"] = True
            _apply_clickthrough_layered(hud_win, ckey, alpha)
            state["hud_alpha"] = alpha
        elif abs(alpha - state["hud_alpha"]) > 0.005:
            _apply_clickthrough_layered(hud_win, ckey, alpha)
            state["hud_alpha"] = alpha
        hud_canvas.update_idletasks()
        hud_win.update_idletasks()
        _refresh_layered_win(hud_win)

    def tick() -> None:
        if not state["running"]:
            return
        xh_dirty = False
        hud_dirty = False
        while True:
            try:
                msg = cmd_queue.get_nowait()
            except queue.Empty:
                break
            if msg is None or msg.get("cmd") == "stop":
                state["running"] = False
                try:
                    root.destroy()
                except tk.TclError:
                    pass
                return
            cmd = msg.get("cmd")
            if cmd == "init":
                state["crosshair"].update(msg.get("crosshair") or {})
                state["overlay"].update(msg.get("overlay") or {})
                state["show_xh"] = bool(msg.get("show_crosshair", False))
                state["show_hud"] = bool(msg.get("show_overlay", False))
                state["config_name"] = str(msg.get("config_name", ""))
                if msg.get("metrics"):
                    m0 = dict(msg["metrics"])
                    state["metrics"] = m0
                    g0 = m0.get("fps") if m0.get("fps") is not None else (m0.get("gpu_pct") if m0.get("gpu_pct") is not None else m0.get("cpu_pct"))
                    if g0 is not None:
                        state["history"].append(float(g0))
                state["elapsed"] = 0
                state["metric_base_elapsed"] = 0
                state["metric_base_mono"] = time.monotonic()
                xh_dirty = True
                hud_dirty = True
            elif cmd == "update_crosshair":
                state["crosshair"].update(msg.get("crosshair") or {})
                xh_dirty = True
            elif cmd == "update_overlay":
                state["overlay"].update(msg.get("overlay") or {})
                if "config_name" in msg:
                    state["config_name"] = str(msg.get("config_name", ""))
                hud_dirty = True
            elif cmd == "update_metrics":
                m = dict(msg.get("metrics") or {})
                state["metrics"] = m
                el_val = max(0, int(msg.get("elapsed_sec", 0)))
                state["elapsed"] = el_val
                state["metric_base_elapsed"] = el_val
                state["metric_base_mono"] = time.monotonic()
                gval = m.get("fps") if m.get("fps") is not None else (m.get("gpu_pct") if m.get("gpu_pct") is not None else m.get("cpu_pct"))
                if gval is not None:
                    state["history"].append(float(gval))
                hud_dirty = True
            elif cmd == "set_crosshair_visible":
                state["show_xh"] = bool(msg.get("visible", False))
                xh_dirty = True
            elif cmd == "set_overlay_visible":
                state["show_hud"] = bool(msg.get("visible", False))
                hud_dirty = True
            elif cmd == "set_focus":
                new_f = bool(msg.get("focused", True))
                if new_f != state["focused"]:
                    state["focused"] = new_f
                    xh_dirty = True
                    hud_dirty = True

        cur_screen = _screen_size(root)
        force_g = cur_screen != state["last_screen"]
        if force_g:
            state["last_screen"] = cur_screen
            xh_dirty = True
            hud_dirty = True

        xh_cfg = state["crosshair"]
        expand_max = max(0.0, float(xh_cfg.get("crosshair_expand_on_lmb", 0)))
        rmb_watch = bool(xh_cfg.get("crosshair_hide_on_rmb", False)) or bool(xh_cfg.get("crosshair_show_only_on_rmb", False))
        if state["show_xh"] and expand_max > 0:
            target_gap = expand_max if _key_down_win(0x01) else 0.0
            speed = max(0.5, float(xh_cfg.get("crosshair_expand_speed", 10)) * 0.35)
            cur_gap = float(state["dyn_gap"])
            if cur_gap < target_gap:
                state["dyn_gap"] = min(target_gap, cur_gap + speed)
                xh_dirty = True
            elif cur_gap > target_gap:
                state["dyn_gap"] = max(target_gap, cur_gap - speed * 0.75)
                xh_dirty = True
        elif state["dyn_gap"] != 0.0:
            state["dyn_gap"] = 0.0
            xh_dirty = True
        if state["show_xh"] and rmb_watch:
            xh_dirty = True

        now = time.monotonic()
        ov_cfg_cur = state["overlay"]
        if state["show_hud"] and (bool(ov_cfg_cur.get("overlay_show_session_time", False)) or bool(ov_cfg_cur.get("overlay_show_clock", False))):
            live_elapsed = int(state["metric_base_elapsed"]) + max(0, int(now - float(state["metric_base_mono"])))
            clk_key = f"{live_elapsed}:{datetime.now().strftime('%H:%M')}"
            if clk_key != state["last_clock_key"]:
                state["last_clock_key"] = clk_key
                state["elapsed"] = live_elapsed
                hud_dirty = True

        if xh_dirty:
            render_crosshair(force_geom=force_g)
        if hud_dirty:
            render_hud(force_geom=force_g)

        top_interval = max(0.1, float(xh_cfg.get("crosshair_topmost_interval_ms", 500)) / 1000.0)
        if now - state["last_topmost"] >= top_interval:
            state["last_topmost"] = now
            if state["xh_mapped"]:
                _raise_topmost_noactivate(xh_win)
            if state["hud_mapped"]:
                _raise_topmost_noactivate(hud_win)

        delay_ms = 16 if (state["show_xh"] and (expand_max > 0 or rmb_watch)) else 45
        root.after(delay_ms, tick)

    root.after(20, tick)
    root.mainloop()


if __name__ == "__main__":
    run_overlay_daemon()
