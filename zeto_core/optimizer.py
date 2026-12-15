from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
import base64
import configparser
import ctypes
import math
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time

from .constants import SCALING_MODE_LABELS, is_windows
from .database import Database
from .vconf import coerce_values

LogCallback = Callable[[str, str], None]

GUID_RE = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")

POWER_PLAN_GUIDS: dict[str, str] = {
    "balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
    "high_performance": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
    "ultimate_performance": "e9a42b02-d5df-448d-aa00-03f14749eb61",
}

PRIORITY_FLAGS: dict[str, int] = {
    "normal": 0x00000020,
    "above_normal": 0x00008000,
    "high": 0x00000080,
    "realtime": 0x00000100,
}

SCALING_TO_DMDFO: dict[str, int] = {
    "aspect_ratio": 0,
    "stretch": 1,
    "center": 2,
    "integer": 2,
}

SCALING_TO_REG: dict[str, int] = {
    "aspect_ratio": 4,
    "stretch": 3,
    "center": 2,
    "integer": 2,
}

SCALING_TO_CCD: dict[str, int] = {
    "aspect_ratio": 4,
    "stretch": 3,
    "center": 2,
    "integer": 2,
}

CCD_SCALING_LABELS: dict[int, str] = {
    1: "1:1 (identity)",
    2: "по центру",
    3: "растяг (stretched)",
    4: "сохранение пропорций",
    5: "пользовательский",
    128: "по умолчанию",
}

QDC_ONLY_ACTIVE_PATHS = 0x00000002
SDC_USE_SUPPLIED_DISPLAY_CONFIG = 0x00000020
SDC_APPLY = 0x00000080
SDC_NO_OPTIMIZATION = 0x00000100
SDC_SAVE_TO_DATABASE = 0x00000200
SDC_ALLOW_CHANGES = 0x00000400
DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE = 1
DISPLAYCONFIG_MODE_INFO_TYPE_TARGET = 2
DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME = 1
DISPLAYCONFIG_PATH_ACTIVE = 0x00000001
DISPLAYCONFIG_PATH_SUPPORT_VIRTUAL_MODE = 0x00000008
DISPLAYCONFIG_PATH_MODE_IDX_INVALID = 0xFFFFFFFF
DISPLAYCONFIG_PATH_SUB_IDX_INVALID = 0xFFFF
ERROR_SUCCESS = 0
ERROR_INSUFFICIENT_BUFFER = 122
INTERNAL_OUTPUT_TECHS = {6, 11, 13, 0x80000000}
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x00000001
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x00000004
IGPU_GUARD_INTERVAL_SEC = 2.5
IGPU_GUARD_MAX_ATTEMPTS = 3
BORDERLESS_RETRY_LIMIT = 8
AMD_IGPU_RE = re.compile(r"\b(vega\s*\d{1,2}|[678]\d0m|80[56]0s|r[2-7]\s+graphics)\b")
INTEL_DGPU_RE = re.compile(r"\barc(?:\(tm\)|\s)+((pro\s+)?[ab]\d{3})\b")

PROTECTED_PROCESSES = {
    "system",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "winlogon.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "dwm.exe",
    "fontdrvhost.exe",
    "memory compression",
    "audiodg.exe",
    "sihost.exe",
    "taskhostw.exe",
    "ctfmon.exe",
    "conhost.exe",
    "cmd.exe",
    "powershell.exe",
    "pwsh.exe",
    "windowsterminal.exe",
    "python.exe",
    "pythonw.exe",
    "securityhealthservice.exe",
    "msmpeng.exe",
    "nissrv.exe",
    "searchindexer.exe",
    "explorer.exe",
}

RTSS_PROFILE_DIRS = (
    Path(r"C:\Program Files (x86)\RivaTuner Statistics Server\Profiles"),
    Path(r"C:\Program Files\RivaTuner Statistics Server\Profiles"),
)

ENUM_CURRENT_SETTINGS = -1
EDS_RAWMODE = 0x00000002
CDS_FULLSCREEN = 0x00000004
CDS_RESET = 0x40000000
DISP_CHANGE_SUCCESSFUL = 0
DM_BITSPERPEL = 0x00040000
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
DM_DISPLAYFREQUENCY = 0x00400000
DM_DISPLAYFIXEDOUTPUT = 0x20000000

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_TERMINATE = 0x0001
PROCESS_SET_QUOTA = 0x0100
PROCESS_SET_INFORMATION = 0x0200
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_POWER_THROTTLING = 4
PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000
WS_EX_DLGMODALFRAME = 0x00000001
WS_EX_WINDOWEDGE = 0x00000100
WS_EX_CLIENTEDGE = 0x00000200
WS_EX_STATICEDGE = 0x00020000
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SM_CXSCREEN = 0
SM_CYSCREEN = 1

if is_windows():
    import winreg
else:
    winreg = None


class _POINTL(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class _RECTL(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_int32),
        ("top", ctypes.c_int32),
        ("right", ctypes.c_int32),
        ("bottom", ctypes.c_int32),
    ]


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]


class _DISPLAYCONFIG_RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", ctypes.c_uint32), ("Denominator", ctypes.c_uint32)]


class _DISPLAYCONFIG_2DREGION(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_uint32), ("cy", ctypes.c_uint32)]


class _DISPLAYCONFIG_VIDEO_SIGNAL_INFO(ctypes.Structure):
    _fields_ = [
        ("pixelRate", ctypes.c_uint64),
        ("hSyncFreq", _DISPLAYCONFIG_RATIONAL),
        ("vSyncFreq", _DISPLAYCONFIG_RATIONAL),
        ("activeSize", _DISPLAYCONFIG_2DREGION),
        ("totalSize", _DISPLAYCONFIG_2DREGION),
        ("videoStandard", ctypes.c_uint32),
        ("scanLineOrdering", ctypes.c_uint32),
    ]


class _DISPLAYCONFIG_TARGET_MODE(ctypes.Structure):
    _fields_ = [("targetVideoSignalInfo", _DISPLAYCONFIG_VIDEO_SIGNAL_INFO)]


class _DISPLAYCONFIG_SOURCE_MODE(ctypes.Structure):
    _fields_ = [
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("pixelFormat", ctypes.c_uint32),
        ("position", _POINTL),
    ]


class _DISPLAYCONFIG_DESKTOP_IMAGE_INFO(ctypes.Structure):
    _fields_ = [
        ("PathSourceSize", _POINTL),
        ("DesktopImageRegion", _RECTL),
        ("DesktopImageClip", _RECTL),
    ]


class _DISPLAYCONFIG_MODE_INFO_UNION(ctypes.Union):
    _fields_ = [
        ("targetMode", _DISPLAYCONFIG_TARGET_MODE),
        ("sourceMode", _DISPLAYCONFIG_SOURCE_MODE),
        ("desktopImageInfo", _DISPLAYCONFIG_DESKTOP_IMAGE_INFO),
    ]


class _DISPLAYCONFIG_MODE_INFO(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("infoType", ctypes.c_uint32),
        ("id", ctypes.c_uint32),
        ("adapterId", _LUID),
        ("u", _DISPLAYCONFIG_MODE_INFO_UNION),
    ]


class _DISPLAYCONFIG_PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
        ("modeInfoIdx", ctypes.c_uint32),
        ("statusFlags", ctypes.c_uint32),
    ]


class _DISPLAYCONFIG_PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
        ("modeInfoIdx", ctypes.c_uint32),
        ("outputTechnology", ctypes.c_uint32),
        ("rotation", ctypes.c_uint32),
        ("scaling", ctypes.c_uint32),
        ("refreshRate", _DISPLAYCONFIG_RATIONAL),
        ("scanLineOrdering", ctypes.c_uint32),
        ("targetAvailable", ctypes.c_int32),
        ("statusFlags", ctypes.c_uint32),
    ]


class _DISPLAYCONFIG_PATH_INFO(ctypes.Structure):
    _fields_ = [
        ("sourceInfo", _DISPLAYCONFIG_PATH_SOURCE_INFO),
        ("targetInfo", _DISPLAYCONFIG_PATH_TARGET_INFO),
        ("flags", ctypes.c_uint32),
    ]


class _DISPLAYCONFIG_DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int32),
        ("size", ctypes.c_uint32),
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
    ]


class _DISPLAYCONFIG_SOURCE_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", _DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("viewGdiDeviceName", ctypes.c_uint16 * 32),
    ]


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("DeviceName", ctypes.c_uint16 * 32),
        ("DeviceString", ctypes.c_uint16 * 128),
        ("StateFlags", ctypes.c_uint32),
        ("DeviceID", ctypes.c_uint16 * 128),
        ("DeviceKey", ctypes.c_uint16 * 128),
    ]


def _decode_utf16_array(arr: Any) -> str:
    raw = bytes(arr)
    text = raw.decode("utf-16-le", errors="ignore")
    return text.split("\x00", 1)[0].strip()


def _extract_path_mode_indices(path: _DISPLAYCONFIG_PATH_INFO) -> tuple[int | None, int | None]:
    virtual = bool(int(path.flags) & DISPLAYCONFIG_PATH_SUPPORT_VIRTUAL_MODE)
    raw_src = int(path.sourceInfo.modeInfoIdx)
    raw_tgt = int(path.targetInfo.modeInfoIdx)
    if virtual:
        src_raw = (raw_src >> 16) & 0xFFFF
        tgt_raw = (raw_tgt >> 16) & 0xFFFF
        src_idx = None if src_raw == DISPLAYCONFIG_PATH_SUB_IDX_INVALID else src_raw
        tgt_idx = None if tgt_raw == DISPLAYCONFIG_PATH_SUB_IDX_INVALID else tgt_raw
        return (src_idx, tgt_idx)
    src_idx = None if raw_src == DISPLAYCONFIG_PATH_MODE_IDX_INVALID else raw_src
    tgt_idx = None if raw_tgt == DISPLAYCONFIG_PATH_MODE_IDX_INVALID else raw_tgt
    return (src_idx, tgt_idx)


def _configure_ccd_prototypes(user32: Any) -> None:
    user32.GetDisplayConfigBufferSizes.argtypes = [
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint32),
    ]
    user32.GetDisplayConfigBufferSizes.restype = ctypes.c_int32
    user32.QueryDisplayConfig.argtypes = [
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    user32.QueryDisplayConfig.restype = ctypes.c_int32
    user32.SetDisplayConfig.argtypes = [
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
    ]
    user32.SetDisplayConfig.restype = ctypes.c_int32
    user32.DisplayConfigGetDeviceInfo.argtypes = [ctypes.c_void_p]
    user32.DisplayConfigGetDeviceInfo.restype = ctypes.c_int32


def is_igpu_adapter_name(name: str) -> tuple[bool, str]:
    low = " ".join(str(name or "").lower().split())
    if not low:
        return (False, "unknown")
    if "intel" in low:
        if INTEL_DGPU_RE.search(low):
            return (False, "intel")
        if any(tok in low for tok in ("uhd", "iris", "hd graphics", "arc", "intel(r) graphics", "intel graphics", "gma")):
            return (True, "intel")
        return (False, "intel")
    if "amd" in low or "radeon" in low or "ati " in low:
        if any(tok in low for tok in ("rx ", "pro w", "pro wx", "firepro", "r9 ", "r7 2", "r7 3")):
            return (False, "amd")
        if low in ("amd radeon(tm) graphics", "amd radeon graphics") or "radeon(tm) graphics" in low or "radeon graphics" in low or AMD_IGPU_RE.search(low):
            return (True, "amd")
        return (False, "amd")
    if "adreno" in low or "qualcomm" in low:
        return (True, "qualcomm")
    if any(tok in low for tok in ("nvidia", "geforce", "rtx", "gtx", "quadro")):
        return (False, "nvidia")
    return (False, "other")


def format_aspect_label(width: int, height: int) -> str:
    if width <= 0 or height <= 0:
        return ""
    ratio = width / float(height)
    known = (
        (4 / 3, "4:3"),
        (5 / 4, "5:4"),
        (3 / 2, "3:2"),
        (16 / 10, "16:10"),
        (15 / 9, "15:9"),
        (16 / 9, "16:9"),
        (21 / 9, "21:9"),
        (32 / 9, "32:9"),
    )
    for target, label in known:
        if abs(ratio - target) <= 0.025:
            return label
    div = math.gcd(width, height) or 1
    return f"{width // div}:{height // div}"


def pick_nearest_supported_mode(
    modes: list[tuple[int, int, int]],
    want_w: int,
    want_h: int,
    native_w: int = 0,
    native_h: int = 0,
    prefer_hz: int = 0,
) -> tuple[int, int, int] | None:
    if not modes or want_w <= 0 or want_h <= 0:
        return None
    exact = [m for m in modes if m[0] == want_w and m[1] == want_h]
    if exact:
        exact.sort(key=lambda m: (1 if prefer_hz > 0 and m[2] == prefer_hz else 0, m[2]), reverse=True)
        return exact[0]

    filtered = [
        m
        for m in modes
        if m[0] >= 640 and m[1] >= 480 and (native_w <= 0 or m[0] <= native_w) and (native_h <= 0 or m[1] <= native_h)
    ]
    if not filtered:
        filtered = [m for m in modes if m[0] >= 640 and m[1] >= 480]
    if not filtered:
        return None

    want_ratio = want_w / float(want_h)
    want_area = float(want_w * want_h)
    native_ratio = (native_w / float(native_h)) if native_w > 0 and native_h > 0 else 0.0
    want_non_native_aspect = native_ratio > 0.0 and abs(want_ratio - native_ratio) > 0.05

    pool = filtered
    if want_non_native_aspect:
        narrow = [m for m in filtered if abs((m[0] / float(m[1])) - native_ratio) > 0.05]
        if narrow:
            pool = narrow

    def score(item: tuple[int, int, int]) -> tuple[float, int, int]:
        cw, ch, chz = item
        c_ratio = cw / float(ch)
        aspect_diff = abs(c_ratio - want_ratio)
        area_diff = abs(math.log(max(cw * ch, 1) / max(want_area, 1.0)))
        width_diff = abs(cw - want_w) / float(max(want_w, 1))
        hz_bonus = 1 if prefer_hz > 0 and chz == prefer_hz else 0
        return (aspect_diff * 4.5 + area_diff * 0.65 + width_diff * 0.3, -hz_bonus, -chz)

    return min(pool, key=score)


def suggest_laptop_stretch_resolution(
    native_w: int,
    native_h: int,
    modes: list[tuple[int, int, int]],
) -> tuple[int, int]:
    available = {(m[0], m[1]) for m in modes}
    candidates = (
        (2048, 1536),
        (1920, 1440),
        (1600, 1200),
        (1440, 1080),
        (1280, 1024),
        (1280, 960),
        (1152, 864),
        (1280, 800),
        (1024, 768),
        (800, 600),
    )
    native_ratio = (native_w / float(native_h)) if native_w > 0 and native_h > 0 else (16.0 / 9.0)
    for cw, ch in candidates:
        if (cw, ch) not in available:
            continue
        if native_w > 0 and native_h > 0 and (cw > native_w or ch > native_h):
            continue
        if abs((cw / float(ch)) - native_ratio) <= 0.05:
            continue
        if (cw, ch) == (1280, 1024) and (1280, 960) in available and (native_h <= 0 or 960 <= native_h):
            return (1280, 960)
        return (cw, ch)
    if modes and native_h > 0:
        picked = pick_nearest_supported_mode(modes, int(round(native_h * 4.0 / 3.0)), native_h, native_w, native_h)
        if picked is not None:
            return (picked[0], picked[1])
    if native_h > 0 and native_h < 960:
        return (1024, 768)
    return (1280, 960)


def _get_primary_gdi_adapter(user32: Any) -> tuple[str | None, str]:
    dev_idx = 0
    fallback: tuple[str | None, str] = (None, "")
    while dev_idx < 32:
        dev = _DISPLAY_DEVICEW()
        dev.cb = ctypes.sizeof(_DISPLAY_DEVICEW)
        if not user32.EnumDisplayDevicesW(None, dev_idx, ctypes.byref(dev), 0):
            break
        dev_idx += 1
        flags = int(dev.StateFlags)
        if not (flags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP):
            continue
        name = _decode_utf16_array(dev.DeviceName) or None
        desc = _decode_utf16_array(dev.DeviceString)
        if flags & DISPLAY_DEVICE_PRIMARY_DEVICE:
            return (name, desc)
        if fallback[0] is None:
            fallback = (name, desc)
    return fallback


def list_supported_resolutions(device_name: str | None = None, include_raw: bool = True) -> list[tuple[int, int, int]]:
    if not is_windows():
        return []
    user32 = ctypes.windll.user32
    dev = device_name
    if dev is None:
        dev, _ = _get_primary_gdi_adapter(user32)
    best_hz: dict[tuple[int, int], int] = {}
    flag_sets = (0, EDS_RAWMODE) if include_raw else (0,)
    for flags in flag_sets:
        idx = 0
        while idx < 2048:
            cand = DEVMODEW()
            cand.dmSize = ctypes.sizeof(DEVMODEW)
            if not user32.EnumDisplaySettingsExW(dev, idx, ctypes.byref(cand), flags):
                break
            idx += 1
            w = int(cand.dmPelsWidth)
            h = int(cand.dmPelsHeight)
            hz = int(cand.dmDisplayFrequency)
            bits = int(cand.dmBitsPerPel)
            if w < 640 or h < 480 or (bits and bits < 32):
                continue
            prev = best_hz.get((w, h), 0)
            if hz > prev:
                best_hz[(w, h)] = hz
    items = [(w, h, hz) for (w, h), hz in best_hz.items()]
    items.sort(key=lambda item: (item[0] * item[1], item[0], item[2]), reverse=True)
    return items


def detect_primary_display_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "device_name": None,
        "adapter_name": "",
        "is_igpu": False,
        "vendor": "unknown",
        "is_internal_panel": False,
        "width": 0,
        "height": 0,
        "native_width": 0,
        "native_height": 0,
        "refresh": 0,
        "scaling": 0,
    }
    if not is_windows():
        return info
    try:
        user32 = ctypes.windll.user32
        dev_name, adapter_name = _get_primary_gdi_adapter(user32)
        is_igpu, vendor = is_igpu_adapter_name(adapter_name)
        info["device_name"] = dev_name
        info["adapter_name"] = adapter_name
        info["is_igpu"] = is_igpu
        info["vendor"] = vendor
        cur = DEVMODEW()
        cur.dmSize = ctypes.sizeof(DEVMODEW)
        if user32.EnumDisplaySettingsW(dev_name, ENUM_CURRENT_SETTINGS, ctypes.byref(cur)):
            info["width"] = int(cur.dmPelsWidth)
            info["height"] = int(cur.dmPelsHeight)
            info["native_width"] = int(cur.dmPelsWidth)
            info["native_height"] = int(cur.dmPelsHeight)
            info["refresh"] = int(cur.dmDisplayFrequency)
        queried = SystemOptimizer._query_ccd_config_from_user32(user32, QDC_ONLY_ACTIVE_PATHS)
        if queried is not None:
            paths, modes = queried
            p_idx = SystemOptimizer._find_primary_ccd_path_index(user32, paths, modes, dev_name)
            if p_idx is not None:
                path = paths[p_idx]
                tech = int(path.targetInfo.outputTechnology) & 0xFFFFFFFF
                info["is_internal_panel"] = tech in INTERNAL_OUTPUT_TECHS
                info["scaling"] = int(path.targetInfo.scaling)
                _, tgt_idx = _extract_path_mode_indices(path)
                if tgt_idx is not None and tgt_idx < len(modes) and int(modes[tgt_idx].infoType) == DISPLAYCONFIG_MODE_INFO_TYPE_TARGET:
                    sig = modes[tgt_idx].targetMode.targetVideoSignalInfo.activeSize
                    if int(sig.cx) > 0 and int(sig.cy) > 0:
                        info["native_width"] = int(sig.cx)
                        info["native_height"] = int(sig.cy)
    except Exception:
        return info
    return info


class _DEVMODE_DISPLAY(ctypes.Structure):
    _fields_ = [
        ("dmPosition", _POINTL),
        ("dmDisplayOrientation", ctypes.c_uint32),
        ("dmDisplayFixedOutput", ctypes.c_uint32),
    ]


class _DEVMODE_PRINTER(ctypes.Structure):
    _fields_ = [
        ("dmOrientation", ctypes.c_int16),
        ("dmPaperSize", ctypes.c_int16),
        ("dmPaperLength", ctypes.c_int16),
        ("dmPaperWidth", ctypes.c_int16),
        ("dmScale", ctypes.c_int16),
        ("dmCopies", ctypes.c_int16),
        ("dmDefaultSource", ctypes.c_int16),
        ("dmPrintQuality", ctypes.c_int16),
    ]


class _DEVMODE_UNION(ctypes.Union):
    _fields_ = [("printer", _DEVMODE_PRINTER), ("display", _DEVMODE_DISPLAY)]


class DEVMODEW(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("dmDeviceName", ctypes.c_uint16 * 32),
        ("dmSpecVersion", ctypes.c_uint16),
        ("dmDriverVersion", ctypes.c_uint16),
        ("dmSize", ctypes.c_uint16),
        ("dmDriverExtra", ctypes.c_uint16),
        ("dmFields", ctypes.c_uint32),
        ("u", _DEVMODE_UNION),
        ("dmColor", ctypes.c_int16),
        ("dmDuplex", ctypes.c_int16),
        ("dmYResolution", ctypes.c_int16),
        ("dmTTOption", ctypes.c_int16),
        ("dmCollate", ctypes.c_int16),
        ("dmFormName", ctypes.c_uint16 * 32),
        ("dmLogPixels", ctypes.c_uint16),
        ("dmBitsPerPel", ctypes.c_uint32),
        ("dmPelsWidth", ctypes.c_uint32),
        ("dmPelsHeight", ctypes.c_uint32),
        ("dmDisplayFlags", ctypes.c_uint32),
        ("dmDisplayFrequency", ctypes.c_uint32),
        ("dmICMMethod", ctypes.c_uint32),
        ("dmICMIntent", ctypes.c_uint32),
        ("dmMediaType", ctypes.c_uint32),
        ("dmDitherType", ctypes.c_uint32),
        ("dmReserved1", ctypes.c_uint32),
        ("dmReserved2", ctypes.c_uint32),
        ("dmPanningWidth", ctypes.c_uint32),
        ("dmPanningHeight", ctypes.c_uint32),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("cntUsage", ctypes.c_uint32),
        ("th32ProcessID", ctypes.c_uint32),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", ctypes.c_uint32),
        ("cntThreads", ctypes.c_uint32),
        ("th32ParentProcessID", ctypes.c_uint32),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_uint32),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", ctypes.c_uint32),
        ("ControlMask", ctypes.c_uint32),
        ("StateMask", ctypes.c_uint32),
    ]


class NV_DISPLAY_DVC_INFO(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint32),
        ("currentLevel", ctypes.c_int32),
        ("minLevel", ctypes.c_int32),
        ("maxLevel", ctypes.c_int32),
    ]


def compute_gamma_ramp(
    gamma: float,
    brightness: int,
    contrast: float,
    red_gain: float,
    green_gain: float,
    blue_gain: float,
) -> list[list[int]]:
    safe_gamma = max(0.5, min(2.5, float(gamma)))
    bright_offset = max(-50, min(50, int(brightness))) / 200.0
    safe_contrast = max(0.5, min(2.0, float(contrast)))
    gains = (
        max(0.5, min(1.5, float(red_gain))),
        max(0.5, min(1.5, float(green_gain))),
        max(0.5, min(1.5, float(blue_gain))),
    )
    inv_gamma = 1.0 / safe_gamma
    channels: list[list[int]] = []
    for gain in gains:
        table: list[int] = []
        for idx in range(256):
            x = idx / 255.0
            x = (x - 0.5) * safe_contrast + 0.5 + bright_offset
            x = max(0.0, min(1.0, x))
            x = (x ** inv_gamma) * gain
            x = max(0.0, min(1.0, x))
            table.append(int(round(x * 65535)))
        channels.append(table)
    return channels


def parse_affinity_mask(mode: str, custom_spec: str, cpu_count: int) -> int | None:
    count = max(1, int(cpu_count))
    full_mask = (1 << count) - 1
    if mode == "all":
        return None
    if mode == "physical_only":
        mask = 0
        for core in range(0, count, 2):
            mask |= 1 << core
        return mask or full_mask
    if mode == "no_core0":
        return (full_mask & ~1) if count > 1 else full_mask
    if mode == "custom":
        text = custom_spec.strip().lower()
        if not text:
            return None
        if text.startswith("0x"):
            try:
                parsed = int(text, 16) & full_mask
                return parsed if parsed > 0 else None
            except ValueError:
                return None
        mask = 0
        for part in text.split(","):
            token = part.strip()
            if not token:
                continue
            if "-" in token:
                bounds = token.split("-", 1)
                try:
                    start = int(bounds[0].strip())
                    end = int(bounds[1].strip())
                except ValueError:
                    continue
                if start > end:
                    start, end = end, start
                for core in range(max(0, start), min(count - 1, end) + 1):
                    mask |= 1 << core
            else:
                try:
                    core = int(token)
                except ValueError:
                    continue
                if 0 <= core < count:
                    mask |= 1 << core
        return mask if mask > 0 else None
    return None


def parse_env_vars(raw: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    if not raw.strip():
        return parsed
    for item in re.split(r"[;\n]+", raw):
        token = item.strip()
        if "=" not in token:
            continue
        key, value = token.split("=", 1)
        clean_key = key.strip()
        if clean_key:
            parsed[clean_key] = value.strip()
    return parsed


def split_cli_args(raw: str) -> list[str]:
    text = raw.strip()
    if not text:
        return []
    try:
        return shlex.split(text, posix=False)
    except ValueError:
        return text.split()


def detect_engine(exe_path: Path | None) -> str:
    if not exe_path:
        return "none"
    name_low = exe_path.name.lower()
    folder = exe_path.parent
    if "win64-shipping" in name_low or "win32-shipping" in name_low:
        return "unreal"
    check_dirs = [folder, folder.parent, folder.parent.parent]
    for directory in check_dirs:
        if not directory or not directory.exists():
            continue
        if (directory / "UnityPlayer.dll").is_file():
            return "unity"
        if (directory / "source2.dll").is_file() or (directory / "engine2.dll").is_file():
            return "source2"
        if (directory / "tier0.dll").is_file() or (directory / "bin" / "tier0.dll").is_file():
            return "source"
        if (directory / "Engine" / "Binaries").is_dir():
            return "unreal"
    return "none"


def build_launch_args(config: dict[str, Any], base_args: str, exe_path: Path | None) -> list[str]:
    v = coerce_values(config)
    engine = v["engine_preset"]
    if engine == "auto":
        engine = detect_engine(exe_path)

    args: list[str] = []
    mode = v["display_mode"]
    if v.get("igpu_stretch_mode") == "ccd_borderless" and mode in ("keep", "fullscreen"):
        mode = "borderless"
    width = int(v["resolution_width"])
    height = int(v["resolution_height"])
    hz = int(v["refresh_rate"])
    fps = int(v["fps_limit"])
    vsync = v["vsync"]
    api = v["render_api"]
    skip_intro = bool(v["skip_intro"])
    tex = v["texture_quality"]
    latency = v["low_latency"]

    if engine in ("source", "source2"):
        if mode == "fullscreen":
            args.append("-fullscreen")
        elif mode == "borderless":
            args.extend(["-windowed", "-noborder"])
        elif mode == "windowed":
            args.append("-windowed")
        if v["resolution_change"]:
            args.extend(["-w", str(width), "-h", str(height)])
        if hz > 0:
            args.extend(["-refresh", str(hz)])
        if fps > 0:
            args.extend(["+fps_max", str(fps)])
        if vsync == "off":
            args.extend(["+mat_vsync", "0"])
        elif vsync == "on":
            args.extend(["+mat_vsync", "1"])
        api_map = {"dx11": "-dx11", "dx12": "-dx12", "vulkan": "-vulkan", "opengl": "-gl"}
        if api in api_map:
            args.append(api_map[api])
        if skip_intro:
            args.append("-novid")
        if engine == "source":
            tex_map = {"low": "2", "medium": "1", "high": "0"}
            if tex in tex_map:
                args.extend(["+mat_picmip", tex_map[tex]])
        if latency in ("on", "ultra"):
            args.extend(["+engine_low_latency_sleep_after_client_tick", "true"])

    elif engine == "unreal":
        if mode == "fullscreen":
            args.append("-fullscreen")
        elif mode == "borderless":
            args.extend(["-windowed", "-noborder"])
        elif mode == "windowed":
            args.append("-windowed")
        if v["resolution_change"]:
            args.extend([f"-ResX={width}", f"-ResY={height}"])
        api_map = {"dx11": "-dx11", "dx12": "-dx12", "vulkan": "-vulkan", "opengl": "-opengl4"}
        if api in api_map:
            args.append(api_map[api])
        if vsync == "off":
            args.append("-novsync")
        elif vsync == "on":
            args.append("-vsync")
        if skip_intro:
            args.append("-nosplash")

    elif engine == "unity":
        if mode == "fullscreen":
            args.extend(["-screen-fullscreen", "1"])
        elif mode == "borderless":
            args.extend(["-screen-fullscreen", "0", "-popupwindow"])
        elif mode == "windowed":
            args.extend(["-screen-fullscreen", "0"])
        if v["resolution_change"]:
            args.extend(["-screen-width", str(width), "-screen-height", str(height)])
        api_map = {
            "dx11": "-force-d3d11",
            "dx12": "-force-d3d12",
            "vulkan": "-force-vulkan",
            "opengl": "-force-glcore",
        }
        if api in api_map:
            args.append(api_map[api])

    args.extend(split_cli_args(base_args))
    args.extend(split_cli_args(v["launch_args"]))
    return args


def _subprocess_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if is_windows() else 0


def _run_quiet(cmd: list[str], timeout: int = 12) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=_subprocess_flags(),
    )


def list_running_processes() -> list[tuple[int, str, str]]:
    if not is_windows():
        return []
    kernel32 = ctypes.windll.kernel32
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot in (-1, 0, ctypes.c_void_p(-1).value):
        return []
    items: list[tuple[int, str, str]] = []
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    try:
        if kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            while True:
                pid = int(entry.th32ProcessID)
                exe_name = str(entry.szExeFile)
                full_path = _query_process_path(pid)
                items.append((pid, exe_name, full_path))
                if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    break
    finally:
        kernel32.CloseHandle(snapshot)
    return items


def _query_process_path(pid: int) -> str:
    if not is_windows() or pid <= 4:
        return ""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = ctypes.c_uint32(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(handle)


def find_pids_by_name(exe_name: str) -> list[int]:
    target = exe_name.strip().lower()
    if not target:
        return []
    return [pid for pid, name, _ in list_running_processes() if name.lower() == target]


def get_foreground_pid() -> int | None:
    if not is_windows():
        return None
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        val = int(pid.value)
        return val if val > 0 else None
    except Exception:
        return None


def is_pid_alive(pid: int) -> bool:
    if not is_windows() or pid <= 0:
        return False
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        exit_code = ctypes.c_uint32()
        if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return exit_code.value == 259
        return False
    finally:
        kernel32.CloseHandle(handle)


class _NvApiVibrance:
    def __init__(self) -> None:
        self.ready = False
        self._enum_display: Any = None
        self._get_dvc: Any = None
        self._set_dvc: Any = None
        if not is_windows():
            return
        try:
            dll = ctypes.WinDLL("nvapi64.dll")
            query = dll.nvapi_QueryInterface
            query.argtypes = [ctypes.c_uint32]
            query.restype = ctypes.c_void_p

            init_ptr = query(0x0150E828)
            enum_ptr = query(0x9ABDD40D)
            get_ptr = query(0x4085DE45)
            set_ptr = query(0x172409B4)
            if not all((init_ptr, enum_ptr, get_ptr, set_ptr)):
                return

            init_fn = ctypes.CFUNCTYPE(ctypes.c_int)(init_ptr)
            if init_fn() != 0:
                return
            self._enum_display = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(enum_ptr)
            self._get_dvc = ctypes.CFUNCTYPE(
                ctypes.c_int,
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.POINTER(NV_DISPLAY_DVC_INFO),
            )(get_ptr)
            self._set_dvc = ctypes.CFUNCTYPE(
                ctypes.c_int,
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
            )(set_ptr)
            self.ready = True
        except OSError:
            self.ready = False

    def apply_percent(self, percent: int) -> list[dict[str, int]]:
        saved: list[dict[str, int]] = []
        if not self.ready:
            return saved
        for idx in range(8):
            handle = ctypes.c_void_p()
            if self._enum_display(idx, ctypes.byref(handle)) != 0:
                break
            info = NV_DISPLAY_DVC_INFO()
            info.version = ctypes.sizeof(NV_DISPLAY_DVC_INFO) | (1 << 16)
            if self._get_dvc(handle, 0, ctypes.byref(info)) != 0:
                continue
            saved.append({"index": idx, "level": int(info.currentLevel)})
            clamped = max(0, min(100, int(percent)))
            target = int(round(info.minLevel + (info.maxLevel - info.minLevel) * (clamped / 100.0)))
            self._set_dvc(handle, 0, target)
        return saved

    def restore(self, saved: list[dict[str, int]]) -> bool:
        if not self.ready or not saved:
            return False
        restored_any = False
        for item in saved:
            handle = ctypes.c_void_p()
            idx = int(item.get("index", 0))
            level = int(item.get("level", 0))
            if self._enum_display(idx, ctypes.byref(handle)) == 0:
                if self._set_dvc(handle, 0, level) == 0:
                    restored_any = True
        return restored_any


class SystemOptimizer:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._timer_active = False

    def _emit(self, log: LogCallback | None, level: str, message: str) -> None:
        if log:
            log(level, message)

    def _persist_snapshot(self, snapshot: dict[str, Any]) -> None:
        if snapshot:
            self.db.save_restore_state(snapshot, active=True)

    def _get_reg_value(self, hive: Any, subkey: str, name: str) -> tuple[bool, Any, int]:
        if winreg is None:
            return False, None, 0
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                val, reg_type = winreg.QueryValueEx(key, name)
                return True, val, reg_type
        except OSError:
            return False, None, 0

    def _set_reg_value(self, hive: Any, subkey: str, name: str, value: Any, reg_type: int) -> None:
        if winreg is None:
            return
        with winreg.CreateKeyEx(hive, subkey, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, reg_type, value)

    def _delete_reg_value(self, hive: Any, subkey: str, name: str) -> None:
        if winreg is None:
            return
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, name)
        except OSError:
            pass

    def _record_reg_backup(self, snapshot: dict[str, Any], subkey: str, name: str, bucket: str = "registry", hive: Any = None) -> None:
        if winreg is None:
            return
        target_hive = winreg.HKEY_CURRENT_USER if hive is None else hive
        backups = snapshot.setdefault(bucket, [])
        for entry in backups:
            if entry["subkey"] == subkey and entry["name"] == name:
                return
        existed, val, reg_type = self._get_reg_value(target_hive, subkey, name)
        backups.append({"subkey": subkey, "name": name, "existed": existed, "value": val, "type": reg_type})

    @staticmethod
    def _query_ccd_config_from_user32(
        user32: Any,
        flags: int = QDC_ONLY_ACTIVE_PATHS,
    ) -> tuple[Any, Any] | None:
        _configure_ccd_prototypes(user32)
        for _ in range(3):
            num_paths = ctypes.c_uint32(0)
            num_modes = ctypes.c_uint32(0)
            rc = int(user32.GetDisplayConfigBufferSizes(flags, ctypes.byref(num_paths), ctypes.byref(num_modes)))
            if rc != ERROR_SUCCESS or num_paths.value == 0 or num_modes.value == 0:
                return None
            paths = (_DISPLAYCONFIG_PATH_INFO * num_paths.value)()
            modes = (_DISPLAYCONFIG_MODE_INFO * num_modes.value)()
            rc = int(
                user32.QueryDisplayConfig(
                    flags,
                    ctypes.byref(num_paths),
                    ctypes.byref(paths),
                    ctypes.byref(num_modes),
                    ctypes.byref(modes),
                    None,
                )
            )
            if rc == ERROR_SUCCESS:
                if num_paths.value != len(paths):
                    trimmed_p = (_DISPLAYCONFIG_PATH_INFO * num_paths.value)()
                    ctypes.memmove(trimmed_p, paths, ctypes.sizeof(trimmed_p))
                    paths = trimmed_p
                if num_modes.value != len(modes):
                    trimmed_m = (_DISPLAYCONFIG_MODE_INFO * num_modes.value)()
                    ctypes.memmove(trimmed_m, modes, ctypes.sizeof(trimmed_m))
                    modes = trimmed_m
                return (paths, modes)
            if rc != ERROR_INSUFFICIENT_BUFFER:
                return None
        return None

    @staticmethod
    def _find_primary_ccd_path_index(
        user32: Any,
        paths: Any,
        modes: Any,
        primary_dev: str | None,
    ) -> int | None:
        if len(paths) == 0:
            return None
        origin_idx: int | None = None
        internal_idx: int | None = None
        for idx in range(len(paths)):
            path = paths[idx]
            if not (int(path.flags) & DISPLAYCONFIG_PATH_ACTIVE):
                continue
            if primary_dev:
                req = _DISPLAYCONFIG_SOURCE_DEVICE_NAME()
                req.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME
                req.header.size = ctypes.sizeof(_DISPLAYCONFIG_SOURCE_DEVICE_NAME)
                req.header.adapterId = path.sourceInfo.adapterId
                req.header.id = path.sourceInfo.id
                try:
                    if int(user32.DisplayConfigGetDeviceInfo(ctypes.byref(req))) == ERROR_SUCCESS:
                        gdi_name = _decode_utf16_array(req.viewGdiDeviceName)
                        if gdi_name.lower() == primary_dev.lower():
                            return idx
                except Exception:
                    pass
            src_idx, _ = _extract_path_mode_indices(path)
            if origin_idx is None and src_idx is not None and src_idx < len(modes):
                if int(modes[src_idx].infoType) == DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                    pos = modes[src_idx].sourceMode.position
                    if int(pos.x) == 0 and int(pos.y) == 0:
                        origin_idx = idx
            tech = int(path.targetInfo.outputTechnology) & 0xFFFFFFFF
            if internal_idx is None and tech in INTERNAL_OUTPUT_TECHS:
                internal_idx = idx
        if origin_idx is not None:
            return origin_idx
        if internal_idx is not None:
            return internal_idx
        return 0

    @staticmethod
    def _read_ccd_path_metrics(paths: Any, modes: Any, p_idx: int) -> tuple[int, int, int, int, int]:
        path = paths[p_idx]
        src_idx, tgt_idx = _extract_path_mode_indices(path)
        src_w = 0
        src_h = 0
        tgt_w = 0
        tgt_h = 0
        if src_idx is not None and src_idx < len(modes) and int(modes[src_idx].infoType) == DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
            src_w = int(modes[src_idx].sourceMode.width)
            src_h = int(modes[src_idx].sourceMode.height)
        if tgt_idx is not None and tgt_idx < len(modes) and int(modes[tgt_idx].infoType) == DISPLAYCONFIG_MODE_INFO_TYPE_TARGET:
            sig = modes[tgt_idx].targetMode.targetVideoSignalInfo.activeSize
            tgt_w = int(sig.cx)
            tgt_h = int(sig.cy)
        return (src_w, src_h, tgt_w, tgt_h, int(path.targetInfo.scaling))

    def _snapshot_ccd(self, paths: Any, modes: Any, snapshot: dict[str, Any]) -> None:
        if "display_ccd" in snapshot:
            return
        snapshot["display_ccd"] = {
            "num_paths": len(paths),
            "num_modes": len(modes),
            "paths_b64": base64.b64encode(ctypes.string_at(ctypes.byref(paths), ctypes.sizeof(paths))).decode("ascii"),
            "modes_b64": base64.b64encode(ctypes.string_at(ctypes.byref(modes), ctypes.sizeof(modes))).decode("ascii"),
        }

    def _apply_ccd_scaling_only(self, user32: Any, desired_scaling: int, primary_dev: str | None) -> tuple[bool, int]:
        queried = self._query_ccd_config_from_user32(user32, QDC_ONLY_ACTIVE_PATHS)
        if queried is None:
            return (False, 0)
        paths, modes = queried
        p_idx = self._find_primary_ccd_path_index(user32, paths, modes, primary_dev)
        if p_idx is None:
            return (False, 0)
        paths[p_idx].targetInfo.scaling = desired_scaling
        flag_attempts = (
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_NO_OPTIMIZATION | SDC_SAVE_TO_DATABASE,
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_NO_OPTIMIZATION,
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES | SDC_NO_OPTIMIZATION | SDC_SAVE_TO_DATABASE,
        )
        for sdc_flags in flag_attempts:
            rc = int(user32.SetDisplayConfig(len(paths), ctypes.byref(paths), len(modes), ctypes.byref(modes), sdc_flags))
            if rc == ERROR_SUCCESS:
                verify = self._query_ccd_config_from_user32(user32, QDC_ONLY_ACTIVE_PATHS)
                if verify is None:
                    return (True, desired_scaling)
                vp, vm = verify
                v_idx = self._find_primary_ccd_path_index(user32, vp, vm, primary_dev)
                if v_idx is None:
                    return (True, desired_scaling)
                actual_scaling = int(vp[v_idx].targetInfo.scaling)
                if actual_scaling == desired_scaling:
                    return (True, actual_scaling)
        verify = self._query_ccd_config_from_user32(user32, QDC_ONLY_ACTIVE_PATHS)
        if verify is not None:
            vp, vm = verify
            v_idx = self._find_primary_ccd_path_index(user32, vp, vm, primary_dev)
            if v_idx is not None:
                actual = int(vp[v_idx].targetInfo.scaling)
                return (actual == desired_scaling, actual)
        return (False, 0)

    def _apply_ccd_display_mode(
        self,
        user32: Any,
        want_w: int,
        want_h: int,
        change_res: bool,
        scaling_mode: str,
        primary_dev: str | None,
        restore_flag: bool,
        snapshot: dict[str, Any],
    ) -> tuple[bool, bool, int]:
        queried = self._query_ccd_config_from_user32(user32, QDC_ONLY_ACTIVE_PATHS)
        if queried is None:
            return (False, False, 0)
        orig_paths, orig_modes = queried
        if restore_flag:
            self._snapshot_ccd(orig_paths, orig_modes, snapshot)
        p_idx = self._find_primary_ccd_path_index(user32, orig_paths, orig_modes, primary_dev)
        if p_idx is None:
            return (False, False, 0)
        desired_scaling = SCALING_TO_CCD.get(scaling_mode, 0)
        flag_attempts = (
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_NO_OPTIMIZATION | SDC_SAVE_TO_DATABASE,
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_NO_OPTIMIZATION,
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES | SDC_NO_OPTIMIZATION | SDC_SAVE_TO_DATABASE,
        )
        res_ok = not change_res
        scale_ok = desired_scaling == 0
        actual_scaling = int(orig_paths[p_idx].targetInfo.scaling)

        for sdc_flags in flag_attempts:
            paths = (_DISPLAYCONFIG_PATH_INFO * len(orig_paths))()
            modes = (_DISPLAYCONFIG_MODE_INFO * len(orig_modes))()
            ctypes.memmove(paths, orig_paths, ctypes.sizeof(orig_paths))
            ctypes.memmove(modes, orig_modes, ctypes.sizeof(orig_modes))
            src_idx, _ = _extract_path_mode_indices(paths[p_idx])
            if change_res:
                if src_idx is None or src_idx >= len(modes) or int(modes[src_idx].infoType) != DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                    return (False, False, actual_scaling)
                modes[src_idx].sourceMode.width = want_w
                modes[src_idx].sourceMode.height = want_h
            if desired_scaling:
                paths[p_idx].targetInfo.scaling = desired_scaling
            rc = int(user32.SetDisplayConfig(len(paths), ctypes.byref(paths), len(modes), ctypes.byref(modes), sdc_flags))
            if rc != ERROR_SUCCESS:
                continue
            verify = self._query_ccd_config_from_user32(user32, QDC_ONLY_ACTIVE_PATHS)
            if verify is None:
                return (True, desired_scaling > 0, desired_scaling)
            vp, vm = verify
            v_idx = self._find_primary_ccd_path_index(user32, vp, vm, primary_dev)
            if v_idx is None:
                return (True, desired_scaling > 0, desired_scaling)
            sw, sh, tw, th, actual_scaling = self._read_ccd_path_metrics(vp, vm, v_idx)
            res_ok = (not change_res) or (sw == want_w and sh == want_h)
            scale_ok = (desired_scaling == 0) or (actual_scaling == desired_scaling)
            if res_ok and not scale_ok and desired_scaling and (tw <= 0 or sw < tw or sh < th):
                scale_ok, actual_scaling = self._apply_ccd_scaling_only(user32, desired_scaling, primary_dev)
            if res_ok and scale_ok:
                return (True, True, actual_scaling)
            if res_ok:
                break
        return (res_ok, scale_ok, actual_scaling)

    def _restore_ccd_display_mode(self, user32: Any, ccd_data: dict[str, Any]) -> bool:
        try:
            num_paths = int(ccd_data.get("num_paths", 0))
            num_modes = int(ccd_data.get("num_modes", 0))
            paths_raw = base64.b64decode(str(ccd_data.get("paths_b64", "")).encode("ascii"))
            modes_raw = base64.b64decode(str(ccd_data.get("modes_b64", "")).encode("ascii"))
        except Exception:
            return False
        if num_paths <= 0 or num_modes <= 0:
            return False
        if len(paths_raw) != num_paths * ctypes.sizeof(_DISPLAYCONFIG_PATH_INFO):
            return False
        if len(modes_raw) != num_modes * ctypes.sizeof(_DISPLAYCONFIG_MODE_INFO):
            return False
        _configure_ccd_prototypes(user32)
        paths_buf = ctypes.create_string_buffer(paths_raw, len(paths_raw))
        modes_buf = ctypes.create_string_buffer(modes_raw, len(modes_raw))
        for sdc_flags in (
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_NO_OPTIMIZATION | SDC_SAVE_TO_DATABASE,
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES | SDC_NO_OPTIMIZATION | SDC_SAVE_TO_DATABASE,
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES,
        ):
            rc = int(user32.SetDisplayConfig(num_paths, paths_buf, num_modes, modes_buf, sdc_flags))
            if rc == ERROR_SUCCESS:
                return True
        return False

    def ensure_display_scaling(
        self,
        snapshot: dict[str, Any],
        pids: list[int],
        guard_state: dict[str, Any],
        log: LogCallback | None = None,
        force_borderless: bool = False,
        user32_override: Any = None,
    ) -> None:
        if user32_override is None and not is_windows():
            return
        guard = snapshot.get("display_guard") if isinstance(snapshot, dict) else None
        need_borderless = bool(force_borderless or (isinstance(guard, dict) and guard.get("force_borderless")))
        if need_borderless and pids and not guard_state.get("borderless_done"):
            bl_tries = int(guard_state.get("borderless_attempts", 0))
            if bl_tries < BORDERLESS_RETRY_LIMIT:
                guard_state["borderless_attempts"] = bl_tries + 1
                if self._force_borderless(pids, log):
                    guard_state["borderless_done"] = True
        if not isinstance(guard, dict) or guard_state.get("gave_up"):
            return
        desired = int(guard.get("scaling", 0))
        if desired <= 0:
            return
        now = time.monotonic()
        if now - float(guard_state.get("last_check", 0.0)) < IGPU_GUARD_INTERVAL_SEC:
            return
        guard_state["last_check"] = now
        user32 = user32_override if user32_override is not None else ctypes.windll.user32
        primary_dev = guard.get("device_name")
        queried = self._query_ccd_config_from_user32(user32, QDC_ONLY_ACTIVE_PATHS)
        if queried is None:
            return
        paths, modes = queried
        p_idx = self._find_primary_ccd_path_index(user32, paths, modes, primary_dev)
        if p_idx is None:
            return
        sw, sh, tw, th, actual = self._read_ccd_path_metrics(paths, modes, p_idx)
        if tw > 0 and th > 0 and sw >= tw and sh >= th:
            return
        if actual == desired:
            return
        attempts = int(guard_state.get("attempts", 0)) + 1
        guard_state["attempts"] = attempts
        ok, new_actual = self._apply_ccd_scaling_only(user32, desired, primary_dev)
        if ok:
            self._emit(log, "OK", f"Контроль iGPU повторно закрепил масштаб CCD ({CCD_SCALING_LABELS.get(desired, desired)}).")
        elif attempts >= IGPU_GUARD_MAX_ATTEMPTS:
            guard_state["gave_up"] = True
            actual_txt = CCD_SCALING_LABELS.get(new_actual, str(new_actual))
            self._emit(log, "WARN", f"Драйвер удерживает масштаб «{actual_txt}» после {IGPU_GUARD_MAX_ATTEMPTS} попыток; авто-переприменение остановлено.")

    def preview_display_config(self, config: dict[str, Any], log: LogCallback | None = None) -> dict[str, Any]:
        snapshot: dict[str, Any] = {}
        if not is_windows():
            self._emit(log, "SKIP", "Проверка растяга доступна только на Windows.")
            return snapshot
        v = coerce_values(config)
        self._apply_display_mode(
            int(v["resolution_width"]),
            int(v["resolution_height"]),
            int(v["refresh_rate"]),
            bool(v["resolution_change"]),
            str(v["scaling_mode"]),
            str(v["scaling_performer"]),
            bool(v["override_scaling_mode"]),
            True,
            snapshot,
            log,
            igpu_stretch_mode=str(v.get("igpu_stretch_mode", "auto")),
            igpu_nearest_res=bool(v.get("igpu_nearest_res", False)),
        )
        return snapshot

    def _collect_scaling_reg_subkeys(self, base_path: str, max_depth: int = 3, max_keys: int = 500) -> list[str]:
        if winreg is None:
            return []
        found: list[str] = []
        queue: list[tuple[str, int]] = [(base_path, 0)]
        visited = 0
        while queue and visited < max_keys:
            cur_path, depth = queue.pop(0)
            visited += 1
            if depth > 0:
                found.append(cur_path)
            if depth >= max_depth:
                continue
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cur_path, 0, winreg.KEY_READ) as key:
                    idx = 0
                    while visited + len(queue) < max_keys:
                        try:
                            child = winreg.EnumKey(key, idx)
                            idx += 1
                            queue.append((f"{cur_path}\\{child}", depth + 1))
                        except OSError:
                            break
            except OSError:
                continue
        return found

    def _apply_driver_scaling_registry(
        self,
        scaling_mode: str,
        restore_flag: bool,
        snapshot: dict[str, Any],
        log: LogCallback | None,
    ) -> int:
        if winreg is None or scaling_mode not in SCALING_TO_REG:
            return 0
        target_val = SCALING_TO_REG[scaling_mode]
        base_path = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers\Configuration"
        updated = 0
        denied = False
        subkeys = self._collect_scaling_reg_subkeys(base_path, max_depth=3, max_keys=500)
        for sub in subkeys:
            existed, current_val, reg_type = self._get_reg_value(winreg.HKEY_LOCAL_MACHINE, sub, "Scaling")
            if not existed or reg_type != winreg.REG_DWORD:
                continue
            if int(current_val) == target_val:
                continue
            try:
                if restore_flag:
                    self._record_reg_backup(snapshot, sub, "Scaling", bucket="hklm_registry", hive=winreg.HKEY_LOCAL_MACHINE)
                self._set_reg_value(winreg.HKEY_LOCAL_MACHINE, sub, "Scaling", target_val, winreg.REG_DWORD)
                updated += 1
            except PermissionError:
                denied = True
                break
            except OSError:
                continue

        if updated:
            self._persist_snapshot(snapshot)
            self._emit(log, "OK", f"Обновлён параметр масштабирования драйвера Windows ({updated} узл.).")
        elif denied:
            self._emit(log, "SKIP", "Реестр GraphicsDrivers пропущен без прав администратора (Windows CCD при этом работает).")
        return updated

    def _find_display_mode(
        self,
        width: int,
        height: int,
        refresh: int,
        bits: int,
        raw: bool,
        preferred_dmdfo: int | None = None,
        device_name: str | None = None,
    ) -> DEVMODEW | None:
        user32 = ctypes.windll.user32
        flags = EDS_RAWMODE if raw else 0
        best: DEVMODEW | None = None
        best_rank: tuple[int, int, int] = (-1, -1, -1)
        idx = 0
        while idx < 2048:
            cand = DEVMODEW()
            cand.dmSize = ctypes.sizeof(DEVMODEW)
            if not user32.EnumDisplaySettingsExW(device_name, idx, ctypes.byref(cand), flags):
                break
            idx += 1
            if int(cand.dmPelsWidth) != width or int(cand.dmPelsHeight) != height:
                continue
            if bits and int(cand.dmBitsPerPel) != bits:
                continue
            hz = int(cand.dmDisplayFrequency)
            if refresh > 0 and hz != refresh:
                continue
            dfo = int(cand.u.display.dmDisplayFixedOutput)
            dfo_match = 1 if (preferred_dmdfo is not None and dfo == preferred_dmdfo) else 0
            rank = (1 if refresh > 0 and hz == refresh else 0, dfo_match, hz)
            if rank > best_rank:
                best_rank = rank
                best = cand
        return best

    def _format_stretch_suggestions(self, modes: list[tuple[int, int, int]], native_w: int, native_h: int) -> str:
        native_ratio = (native_w / float(native_h)) if native_w > 0 and native_h > 0 else (16.0 / 9.0)
        picks: list[str] = []
        for mw, mh, _ in modes:
            if native_w > 0 and native_h > 0 and (mw > native_w or mh > native_h):
                continue
            if abs((mw / float(mh)) - native_ratio) <= 0.05:
                continue
            picks.append(f"{mw}x{mh} ({format_aspect_label(mw, mh)})")
            if len(picks) >= 4:
                break
        return ", ".join(picks)

    def _apply_display_mode(
        self,
        width: int,
        height: int,
        refresh: int,
        change_res: bool,
        scaling_mode: str,
        scaling_performer: str,
        override_scaling: bool,
        restore_flag: bool,
        snapshot: dict[str, Any],
        log: LogCallback | None,
        igpu_stretch_mode: str = "auto",
        igpu_nearest_res: bool = False,
    ) -> None:
        user32 = ctypes.windll.user32
        disp_info = detect_primary_display_info()
        primary_dev = disp_info.get("device_name")
        current = DEVMODEW()
        current.dmSize = ctypes.sizeof(DEVMODEW)
        if not user32.EnumDisplaySettingsW(primary_dev, ENUM_CURRENT_SETTINGS, ctypes.byref(current)):
            primary_dev = None
            if not user32.EnumDisplaySettingsW(None, ENUM_CURRENT_SETTINGS, ctypes.byref(current)):
                self._emit(log, "WARN", "Не удалось прочитать текущий режим дисплея.")
                return

        cur_w = int(current.dmPelsWidth)
        cur_h = int(current.dmPelsHeight)
        cur_hz = int(current.dmDisplayFrequency)
        native_w = int(disp_info.get("native_width") or cur_w)
        native_h = int(disp_info.get("native_height") or cur_h)
        is_laptop_or_igpu = bool(disp_info.get("is_igpu") or disp_info.get("is_internal_panel"))
        effective_igpu = (
            igpu_stretch_mode in ("ccd_force", "ccd_borderless")
            or (igpu_stretch_mode == "auto" and is_laptop_or_igpu and scaling_mode != "keep")
        )
        preferred_dmdfo = SCALING_TO_DMDFO.get(scaling_mode)

        if scaling_mode != "keep" and (override_scaling or scaling_performer == "gpu" or effective_igpu):
            self._apply_driver_scaling_registry(scaling_mode, restore_flag, snapshot, log)

        want_w = int(width) if change_res else cur_w
        want_h = int(height) if change_res else cur_h
        want_hz = int(refresh) if refresh > 0 else cur_hz
        want_bits = int(current.dmBitsPerPel) or 32

        matched = self._find_display_mode(want_w, want_h, refresh, want_bits, raw=False, preferred_dmdfo=preferred_dmdfo, device_name=primary_dev)
        if matched is None and (change_res or refresh > 0):
            matched = self._find_display_mode(want_w, want_h, refresh, want_bits, raw=True, preferred_dmdfo=preferred_dmdfo, device_name=primary_dev)

        supported_modes: list[tuple[int, int, int]] = []
        if change_res and (matched is None or (want_w == native_w and want_h == native_h)):
            supported_modes = list_supported_resolutions(primary_dev, include_raw=True)
        if change_res and matched is None and igpu_nearest_res and supported_modes:
            nearest = pick_nearest_supported_mode(supported_modes, want_w, want_h, native_w, native_h, prefer_hz=refresh)
            if nearest is not None and (nearest[0] != want_w or nearest[1] != want_h):
                self._emit(log, "INFO", f"Режим {want_w}x{want_h} не поддерживается iGPU — выбран ближайший доступный {nearest[0]}x{nearest[1]} ({format_aspect_label(nearest[0], nearest[1])}).")
                want_w, want_h = nearest[0], nearest[1]
                matched = self._find_display_mode(want_w, want_h, refresh, want_bits, raw=False, preferred_dmdfo=preferred_dmdfo, device_name=primary_dev)
                if matched is None:
                    matched = self._find_display_mode(want_w, want_h, refresh, want_bits, raw=True, preferred_dmdfo=preferred_dmdfo, device_name=primary_dev)

        def save_display_snapshot() -> None:
            if restore_flag and "display" not in snapshot:
                snapshot["display"] = {
                    "device_name": primary_dev or "",
                    "width": cur_w,
                    "height": cur_h,
                    "frequency": cur_hz,
                    "bits": want_bits,
                    "fixed_output": int(current.u.display.dmDisplayFixedOutput),
                }

        ccd_res_ok = False
        ccd_scale_ok = False
        ccd_actual = 0
        if effective_igpu:
            adapter_tag = str(disp_info.get("adapter_name") or "встроенная графика")
            panel_tag = ", встроенная панель" if disp_info.get("is_internal_panel") else ""
            mode_tag = "CCD + без рамок" if igpu_stretch_mode == "ccd_borderless" else "CCD"
            self._emit(log, "INFO", f"Режим встройки/ноутбука ({mode_tag}): {adapter_tag}{panel_tag}.")
            save_display_snapshot()
            ccd_res_ok, ccd_scale_ok, ccd_actual = self._apply_ccd_display_mode(
                user32,
                want_w,
                want_h,
                change_res,
                scaling_mode,
                primary_dev,
                restore_flag,
                snapshot,
            )

        need_cds = (not effective_igpu) or (not ccd_res_ok) or (not ccd_scale_ok and scaling_mode in SCALING_TO_DMDFO) or (refresh > 0 and want_hz != cur_hz)
        cds_ok = False
        code = DISP_CHANGE_SUCCESSFUL
        target = DEVMODEW()
        source_dm = matched if matched is not None else current
        ctypes.memmove(ctypes.byref(target), ctypes.byref(source_dm), ctypes.sizeof(DEVMODEW))
        target.dmSize = ctypes.sizeof(DEVMODEW)

        if need_cds:
            fields = 0
            if change_res or scaling_mode != "keep":
                target.dmPelsWidth = want_w
                target.dmPelsHeight = want_h
                target.dmBitsPerPel = want_bits
                fields |= DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL
            if refresh > 0:
                target.dmDisplayFrequency = want_hz
                fields |= DM_DISPLAYFREQUENCY
            if preferred_dmdfo is not None:
                target.u.display.dmDisplayFixedOutput = preferred_dmdfo
                fields |= DM_DISPLAYFIXEDOUTPUT
            if not fields and not effective_igpu:
                return
            if fields:
                target.dmFields = fields
                if effective_igpu:
                    flags = CDS_RESET
                else:
                    flags = (CDS_FULLSCREEN | CDS_RESET) if scaling_mode != "keep" else (CDS_FULLSCREEN if restore_flag else 0)
                code = user32.ChangeDisplaySettingsExW(primary_dev, ctypes.byref(target), None, flags, None)
                if code != DISP_CHANGE_SUCCESSFUL and (fields & DM_DISPLAYFIXEDOUTPUT) and (fields & DM_DISPLAYFREQUENCY):
                    target.dmFields = fields & ~DM_DISPLAYFREQUENCY
                    code = user32.ChangeDisplaySettingsExW(primary_dev, ctypes.byref(target), None, flags, None)
                if code != DISP_CHANGE_SUCCESSFUL and (fields & DM_DISPLAYFIXEDOUTPUT):
                    target.dmFields = fields & ~DM_DISPLAYFIXEDOUTPUT
                    fallback_flag = CDS_RESET if effective_igpu else (CDS_FULLSCREEN if restore_flag else 0)
                    code = user32.ChangeDisplaySettingsExW(primary_dev, ctypes.byref(target), None, fallback_flag, None)
                    if code == DISP_CHANGE_SUCCESSFUL and not effective_igpu:
                        self._emit(log, "WARN", "Разрешение применено, но драйвер не принял флаг DMDisplayFixedOutput напрямую.")
                cds_ok = code == DISP_CHANGE_SUCCESSFUL
                if cds_ok and effective_igpu and scaling_mode in SCALING_TO_CCD:
                    ccd_scale_ok, ccd_actual = self._apply_ccd_scaling_only(user32, SCALING_TO_CCD[scaling_mode], primary_dev)

        applied = (effective_igpu and ccd_res_ok) or cds_ok
        if applied:
            save_display_snapshot()
            desired_ccd = SCALING_TO_CCD.get(scaling_mode, 0)
            if effective_igpu and desired_ccd:
                snapshot["display_guard"] = {
                    "device_name": primary_dev,
                    "width": want_w,
                    "height": want_h,
                    "scaling": desired_ccd,
                    "force_borderless": igpu_stretch_mode == "ccd_borderless",
                }
            if restore_flag or "display_guard" in snapshot:
                self._persist_snapshot(snapshot)
            after_dm = DEVMODEW()
            after_dm.dmSize = ctypes.sizeof(DEVMODEW)
            if user32.EnumDisplaySettingsW(primary_dev, ENUM_CURRENT_SETTINGS, ctypes.byref(after_dm)):
                shown_w = int(after_dm.dmPelsWidth)
                shown_h = int(after_dm.dmPelsHeight)
                shown_hz = int(after_dm.dmDisplayFrequency)
            else:
                shown_w, shown_h, shown_hz = want_w, want_h, want_hz
            scale_note = f", масштаб: {SCALING_MODE_LABELS.get(scaling_mode, scaling_mode)}" if scaling_mode != "keep" else ""
            if effective_igpu and scaling_mode != "keep":
                scale_note += " (iGPU CCD)"
            elif scaling_performer == "gpu" and scaling_mode != "keep":
                scale_note += " (ГП)"
            elif scaling_performer == "display" and scaling_mode != "keep":
                scale_note += " (дисплей)"
            self._emit(log, "OK", f"Режим экрана переключён на {shown_w}x{shown_h} @{shown_hz}Hz{scale_note}.")
            if scaling_mode == "stretch" and shown_w >= native_w and shown_h >= native_h:
                hints = self._format_stretch_suggestions(supported_modes or list_supported_resolutions(primary_dev), native_w, native_h)
                hint_suffix = f" Например: {hints}." if hints else ""
                self._emit(log, "INFO", f"Выбрано родное разрешение матрицы ({native_w}x{native_h}) — для растяга включите смену разрешения на более низкое.{hint_suffix}")
            elif effective_igpu and desired_ccd and not ccd_scale_ok and (shown_w < native_w or shown_h < native_h):
                actual_txt = CCD_SCALING_LABELS.get(ccd_actual, str(ccd_actual))
                self._emit(log, "WARN", f"Разрешение изменено, но драйвер сообщил масштаб «{actual_txt}». Попробуйте режим «Ноутбук iGPU + без рамок» или включите «Растянуть» в Intel Graphics Command Center / AMD Adrenalin.")
            if igpu_stretch_mode == "ccd_borderless":
                self._emit(log, "INFO", "Окно игры будет принудительно растянуто без рамок поверх экрана iGPU.")
            if scaling_mode == "integer":
                self._emit(log, "INFO", "Целочисленное масштабирование сопоставлено с центром 1:1; для пиксельного апскейла оно должно быть доступно в драйвере GPU.")
        else:
            if not supported_modes:
                supported_modes = list_supported_resolutions(primary_dev, include_raw=True)
            hints = self._format_stretch_suggestions(supported_modes, native_w, native_h)
            if hints:
                self._emit(log, "WARN", f"Драйвер не принял режим {want_w}x{want_h} (код {code}). Доступные для растяга режимы экрана: {hints}. Включите «Подбирать ближайшее доступное разрешение» или выберите один из них.")
            else:
                self._emit(log, "WARN", f"Монитор или драйвер не принял режим {want_w}x{want_h} (код {code}). Для создания нестандартного разрешения на встройке используйте Intel/AMD панель или CRU.")

    def _apply_gamma(self, config: dict[str, Any], snapshot: dict[str, Any], log: LogCallback | None) -> None:
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        hdc = user32.GetDC(None)
        if not hdc:
            self._emit(log, "WARN", "Не удалось получить контекст дисплея для гаммы.")
            return
        try:
            ramp_type = (ctypes.c_uint16 * 256) * 3
            original = ramp_type()
            if gdi32.GetDeviceGammaRamp(hdc, ctypes.byref(original)):
                snapshot["gamma_ramp"] = [[int(original[c][i]) for i in range(256)] for c in range(3)]
                self._persist_snapshot(snapshot)
            computed = compute_gamma_ramp(
                config["gamma"],
                config["brightness"],
                config["contrast"],
                config["red_gain"],
                config["green_gain"],
                config["blue_gain"],
            )
            new_ramp = ramp_type()
            for c in range(3):
                for i in range(256):
                    new_ramp[c][i] = computed[c][i]
            if gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(new_ramp)):
                self._emit(
                    log,
                    "OK",
                    f"Применён цветовой профиль (гамма {config['gamma']:.2f}, яркость {config['brightness']}, контраст {config['contrast']:.2f}).",
                )
            else:
                self._emit(log, "WARN", "Драйвер отклонил изменение gamma ramp.")
        finally:
            user32.ReleaseDC(None, hdc)

    def apply_live_color(
        self,
        color_values: dict[str, Any],
        snapshot: dict[str, Any],
        log: LogCallback | None = None,
    ) -> bool:
        if not is_windows():
            return False
        applied = False
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        hdc = user32.GetDC(None)
        if hdc:
            try:
                ramp_type = (ctypes.c_uint16 * 256) * 3
                if "gamma_ramp" not in snapshot:
                    original = ramp_type()
                    if gdi32.GetDeviceGammaRamp(hdc, ctypes.byref(original)):
                        snapshot["gamma_ramp"] = [[int(original[c][i]) for i in range(256)] for c in range(3)]
                        self._persist_snapshot(snapshot)
                gamma = float(color_values.get("gamma", 1.0))
                brightness = int(round(float(color_values.get("brightness", 0))))
                contrast = float(color_values.get("contrast", 1.0))
                red_gain = float(color_values.get("red_gain", 1.0))
                green_gain = float(color_values.get("green_gain", 1.0))
                blue_gain = float(color_values.get("blue_gain", 1.0))
                computed = compute_gamma_ramp(gamma, brightness, contrast, red_gain, green_gain, blue_gain)
                new_ramp = ramp_type()
                for c in range(3):
                    for i in range(256):
                        new_ramp[c][i] = computed[c][i]
                if gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(new_ramp)):
                    applied = True
            except Exception as exc:
                self._emit(log, "WARN", f"Не удалось обновить гамму макросом: {exc}")
            finally:
                user32.ReleaseDC(None, hdc)
        if "digital_vibrance" in color_values:
            dvc_val = max(0, min(100, int(round(float(color_values["digital_vibrance"])))))
            if "nvidia_dvc" in snapshot or dvc_val != 50:
                try:
                    nvapi = _NvApiVibrance()
                    if nvapi.ready:
                        saved_dvc = nvapi.apply_percent(dvc_val)
                        if saved_dvc and "nvidia_dvc" not in snapshot:
                            snapshot["nvidia_dvc"] = saved_dvc
                            self._persist_snapshot(snapshot)
                        if saved_dvc is not None:
                            applied = True
                except Exception:
                    pass
        return applied

    def restore_live_color(
        self,
        snapshot: dict[str, Any],
        baseline_config: dict[str, Any] | None = None,
        log: LogCallback | None = None,
    ) -> bool:
        if not is_windows():
            return False
        if baseline_config is not None and bool(baseline_config.get("gamma_enabled", False)):
            return self.apply_live_color(baseline_config, snapshot, log=log)
        restored = False
        if snapshot.get("gamma_ramp"):
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            hdc = user32.GetDC(None)
            if hdc:
                try:
                    saved_ramp = snapshot["gamma_ramp"]
                    ramp_type = (ctypes.c_uint16 * 256) * 3
                    raw = ramp_type()
                    for c in range(3):
                        for i in range(256):
                            raw[c][i] = int(saved_ramp[c][i])
                    if gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(raw)):
                        restored = True
                except Exception as exc:
                    self._emit(log, "WARN", f"Не удалось вернуть исходную гамму: {exc}")
                finally:
                    user32.ReleaseDC(None, hdc)
        if snapshot.get("nvidia_dvc"):
            try:
                nvapi = _NvApiVibrance()
                if nvapi.restore(snapshot["nvidia_dvc"]):
                    restored = True
            except Exception:
                pass
        return restored

    def _apply_power_plan(self, plan_key: str, snapshot: dict[str, Any], log: LogCallback | None) -> None:
        target_guid = POWER_PLAN_GUIDS.get(plan_key)
        if not target_guid:
            return
        current_res = _run_quiet(["powercfg", "/getactivescheme"])
        match = GUID_RE.search(current_res.stdout)
        prev_guid = match.group(0).lower() if match else ""
        if prev_guid == target_guid:
            self._emit(log, "SKIP", "Нужная схема питания уже активна.")
            return
        activate_guid = target_guid
        set_res = _run_quiet(["powercfg", "/setactive", activate_guid])
        if set_res.returncode != 0 and plan_key == "ultimate_performance":
            list_res = _run_quiet(["powercfg", "/list"])
            found_ult = None
            for line in list_res.stdout.splitlines():
                if "ultimate" in line.lower() or "максимальн" in line.lower():
                    m = GUID_RE.search(line)
                    if m:
                        found_ult = m.group(0)
                        break
            if not found_ult:
                dup_res = _run_quiet(["powercfg", "-duplicatescheme", target_guid])
                m = GUID_RE.search(dup_res.stdout)
                if m:
                    found_ult = m.group(0)
            if found_ult:
                activate_guid = found_ult
                set_res = _run_quiet(["powercfg", "/setactive", activate_guid])
        if set_res.returncode == 0:
            if prev_guid:
                snapshot["power_plan"] = prev_guid
                self._persist_snapshot(snapshot)
            self._emit(log, "OK", f"Схема питания переключена ({plan_key}).")
        else:
            self._emit(log, "WARN", "Windows не разрешила сменить схему питания (возможно, активен Modern Standby).")

    def _apply_compat_layers(
        self,
        exe_path: Path,
        disable_fso: bool,
        dpi_override: str,
        snapshot: dict[str, Any],
        log: LogCallback | None,
    ) -> None:
        if winreg is None:
            return
        subkey = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"
        exe_key = str(exe_path)
        self._record_reg_backup(snapshot, subkey, exe_key)
        existed, current_val, _ = self._get_reg_value(winreg.HKEY_CURRENT_USER, subkey, exe_key)
        tokens = [tok for tok in (str(current_val).split() if existed and current_val else []) if tok != "~"]
        if disable_fso and "DISABLEDXMAXIMIZEDWINDOWEDMODE" not in tokens:
            tokens.append("DISABLEDXMAXIMIZEDWINDOWEDMODE")
        if dpi_override == "application":
            tokens = [t for t in tokens if t not in ("DPIUNAWARE", "GDIDPISCALING")]
            if "HIGHDPIAWARE" not in tokens:
                tokens.append("HIGHDPIAWARE")
        elif dpi_override == "system":
            tokens = [t for t in tokens if t not in ("HIGHDPIAWARE", "GDIDPISCALING")]
            if "DPIUNAWARE" not in tokens:
                tokens.append("DPIUNAWARE")
        if tokens:
            try:
                self._set_reg_value(winreg.HKEY_CURRENT_USER, subkey, exe_key, "~ " + " ".join(tokens), winreg.REG_SZ)
                self._persist_snapshot(snapshot)
                self._emit(log, "OK", f"Применены флаги совместимости ({', '.join(tokens)}).")
            except OSError:
                self._emit(log, "WARN", "Не удалось записать AppCompatFlags.")

    def _apply_rtss_limit(self, exe_path: Path, fps_limit: int, snapshot: dict[str, Any], log: LogCallback | None) -> None:
        profile_dir = next((d for d in RTSS_PROFILE_DIRS if d.is_dir()), None)
        if not profile_dir:
            self._emit(log, "SKIP", "RTSS не найден — лимит кадров в RivaTuner пропущен.")
            return
        profile_file = profile_dir / f"{exe_path.name}.cfg"
        existed = profile_file.is_file()
        prev_content = ""
        if existed:
            try:
                prev_content = profile_file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                self._emit(log, "WARN", "Нет доступа к профилю RTSS.")
                return
        parser = configparser.ConfigParser()
        parser.optionxform = str
        if prev_content:
            parser.read_string(prev_content)
        if not parser.has_section("Framerate"):
            parser.add_section("Framerate")
        parser.set("Framerate", "Limit", str(int(fps_limit)))
        try:
            with profile_file.open("w", encoding="utf-8") as handle:
                parser.write(handle, space_around_delimiters=False)
            snapshot["rtss_profile"] = {
                "path": str(profile_file),
                "existed": existed,
                "content": prev_content,
            }
            self._persist_snapshot(snapshot)
            self._emit(log, "OK", f"Установлен лимит {fps_limit} FPS в профиле RTSS.")
        except OSError:
            self._emit(log, "WARN", "Недостаточно прав для записи профиля RTSS.")

    def _trim_ram(self, log: LogCallback | None) -> None:
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        own_pid = os.getpid()
        trimmed = 0
        for pid, name, _ in list_running_processes():
            if pid <= 4 or pid == own_pid or name.lower() in PROTECTED_PROCESSES:
                continue
            handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, False, pid)
            if not handle:
                continue
            try:
                if psapi.EmptyWorkingSet(handle):
                    trimmed += 1
            finally:
                kernel32.CloseHandle(handle)
        self._emit(log, "OK", f"Выполнена очистка working set ({trimmed} процессов).")

    def _kill_background_processes(
        self,
        raw_list: str,
        remember_restart: bool,
        snapshot: dict[str, Any],
        log: LogCallback | None,
    ) -> None:
        targets = {item.strip().lower() for item in raw_list.split(",") if item.strip()}
        if not targets:
            return
        kernel32 = ctypes.windll.kernel32
        own_pid = os.getpid()
        closed_names: set[str] = set()
        restart_paths: list[str] = list(snapshot.get("restart_processes", []))
        seen_paths = {p.lower() for p in restart_paths}

        for pid, name, full_path in list_running_processes():
            low = name.lower()
            if pid == own_pid or low not in targets or low in PROTECTED_PROCESSES:
                continue
            handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
            if not handle:
                continue
            try:
                if kernel32.TerminateProcess(handle, 0):
                    closed_names.add(name)
                    if remember_restart and full_path and full_path.lower() not in seen_paths:
                        restart_paths.append(full_path)
                        seen_paths.add(full_path.lower())
            finally:
                kernel32.CloseHandle(handle)

        if closed_names:
            if remember_restart and restart_paths:
                snapshot["restart_processes"] = restart_paths
                self._persist_snapshot(snapshot)
            self._emit(log, "OK", f"Завершены процессы: {', '.join(sorted(closed_names))}.")
        else:
            self._emit(log, "SKIP", "Указанные фоновые процессы не были запущены.")

    def _clear_temp(self, log: LogCallback | None) -> None:
        temp_dir = Path(tempfile.gettempdir())
        removed = 0
        for entry in temp_dir.iterdir():
            try:
                if entry.is_file() or entry.is_symlink():
                    entry.unlink()
                    removed += 1
                elif entry.is_dir():
                    shutil.rmtree(entry, ignore_errors=False)
                    removed += 1
            except OSError:
                continue
        self._emit(log, "OK", f"Очистка %TEMP%: удалено объектов — {removed}.")

    def apply_pre_launch(
        self,
        config: dict[str, Any],
        exe_path: Path | None,
        restore_enabled: bool,
        log: LogCallback | None = None,
    ) -> dict[str, Any]:
        v = coerce_values(config)
        snapshot: dict[str, Any] = {}

        if v["pre_launch_cmd"]:
            try:
                subprocess.run(v["pre_launch_cmd"], shell=True, timeout=30, creationflags=_subprocess_flags())
                self._emit(log, "OK", "Команда до запуска выполнена.")
            except Exception as exc:
                self._emit(log, "WARN", f"Ошибка команды до запуска: {exc}")

        if not is_windows():
            self._emit(log, "SKIP", "Системные оптимизации Windows пропущены на текущей ОС.")
            return snapshot

        if v["resolution_change"] or v["refresh_rate"] > 0 or v["scaling_mode"] != "keep":
            self._apply_display_mode(
                v["resolution_width"],
                v["resolution_height"],
                v["refresh_rate"],
                bool(v["resolution_change"]),
                str(v["scaling_mode"]),
                str(v["scaling_performer"]),
                bool(v["override_scaling_mode"]),
                bool(restore_enabled and v["restore_display_on_exit"]),
                snapshot,
                log,
                igpu_stretch_mode=str(v.get("igpu_stretch_mode", "auto")),
                igpu_nearest_res=bool(v.get("igpu_nearest_res", False)),
            )

        if v["gamma_enabled"]:
            self._apply_gamma(v, snapshot, log)
            if int(v["digital_vibrance"]) != 50:
                nvapi = _NvApiVibrance()
                if nvapi.ready:
                    saved_dvc = nvapi.apply_percent(int(v["digital_vibrance"]))
                    if saved_dvc:
                        snapshot["nvidia_dvc"] = saved_dvc
                        self._persist_snapshot(snapshot)
                        self._emit(log, "OK", f"Digital Vibrance установлен на {v['digital_vibrance']}%.")
                else:
                    self._emit(log, "SKIP", "NVIDIA NvAPI недоступен — Digital Vibrance пропущен.")

        if v["power_plan"] != "keep":
            self._apply_power_plan(v["power_plan"], snapshot, log)

        if v["game_mode"] != "keep" and winreg is not None:
            subkey = r"Software\Microsoft\GameBar"
            self._record_reg_backup(snapshot, subkey, "AutoGameModeEnabled")
            try:
                val = 1 if v["game_mode"] == "on" else 0
                self._set_reg_value(winreg.HKEY_CURRENT_USER, subkey, "AutoGameModeEnabled", val, winreg.REG_DWORD)
                self._persist_snapshot(snapshot)
                self._emit(log, "OK", f"Игровой режим Windows: {'вкл' if val else 'выкл'}.")
            except OSError:
                self._emit(log, "WARN", "Не удалось изменить параметр Game Mode.")

        if v["disable_game_dvr"] and winreg is not None:
            dvr_targets = (
                (r"System\GameConfigStore", "GameDVR_Enabled"),
                (r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled"),
            )
            ok_any = False
            for subkey, key_name in dvr_targets:
                self._record_reg_backup(snapshot, subkey, key_name)
                try:
                    self._set_reg_value(winreg.HKEY_CURRENT_USER, subkey, key_name, 0, winreg.REG_DWORD)
                    ok_any = True
                except OSError:
                    continue
            if ok_any:
                self._persist_snapshot(snapshot)
                self._emit(log, "OK", "Фоновая запись Game DVR временно отключена.")

        if exe_path and (v["disable_fullscreen_optimizations"] or v["dpi_override"] != "keep"):
            self._apply_compat_layers(
                exe_path,
                bool(v["disable_fullscreen_optimizations"]),
                v["dpi_override"],
                snapshot,
                log,
            )

        if exe_path and v["rtss_sync"] and int(v["fps_limit"]) > 0:
            self._apply_rtss_limit(exe_path, int(v["fps_limit"]), snapshot, log)

        if v["timer_resolution_1ms"]:
            try:
                if ctypes.windll.winmm.timeBeginPeriod(1) == 0:
                    self._timer_active = True
                    snapshot["timer_1ms"] = True
                    self._persist_snapshot(snapshot)
                    self._emit(log, "OK", "Системный таймер переведён на 1 мс.")
            except Exception:
                self._emit(log, "WARN", "Не удалось изменить системный таймер.")

        if v["kill_processes"]:
            self._kill_background_processes(
                v["kill_processes"],
                bool(v["restart_killed_on_exit"] and restore_enabled),
                snapshot,
                log,
            )

        if v["trim_ram_before_launch"]:
            self._trim_ram(log)

        if v["flush_dns"]:
            res = _run_quiet(["ipconfig", "/flushdns"])
            if res.returncode == 0:
                self._emit(log, "OK", "Кэш DNS очищен.")
            else:
                self._emit(log, "WARN", "Не удалось очистить кэш DNS.")

        if v["clear_temp"]:
            self._clear_temp(log)

        if v["suspend_explorer"]:
            res = _run_quiet(["taskkill", "/f", "/im", "explorer.exe"])
            if res.returncode == 0:
                snapshot["restart_explorer"] = True
                self._persist_snapshot(snapshot)
                self._emit(log, "OK", "Процесс explorer.exe временно остановлен.")
            else:
                self._emit(log, "WARN", "Не удалось остановить explorer.exe.")

        if restore_enabled and snapshot:
            self._persist_snapshot(snapshot)
        return snapshot

    def _force_borderless(self, pids: list[int], log: LogCallback | None) -> bool:
        user32 = ctypes.windll.user32
        target_set = set(pids)
        screen_w = int(user32.GetSystemMetrics(SM_CXSCREEN))
        screen_h = int(user32.GetSystemMetrics(SM_CYSCREEN))
        if screen_w <= 0 or screen_h <= 0:
            return False
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        get_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        updated = False

        enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def callback(hwnd: int, _lparam: int) -> bool:
            nonlocal updated
            if not user32.IsWindowVisible(hwnd):
                return True
            win_pid = ctypes.c_uint32()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
            if win_pid.value not in target_set:
                return True
            rect = _RECTL()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                if (int(rect.right) - int(rect.left)) < 200 or (int(rect.bottom) - int(rect.top)) < 150:
                    return True
            style = int(get_long(hwnd, GWL_STYLE))
            new_style = style & ~(WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
            set_long(hwnd, GWL_STYLE, new_style)
            ex_style = int(get_long(hwnd, GWL_EXSTYLE))
            new_ex = ex_style & ~(WS_EX_DLGMODALFRAME | WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_STATICEDGE)
            set_long(hwnd, GWL_EXSTYLE, new_ex)
            user32.SetWindowPos(hwnd, 0, 0, 0, screen_w, screen_h, SWP_FRAMECHANGED | SWP_SHOWWINDOW)
            updated = True
            return True

        user32.EnumWindows(enum_proc_type(callback), 0)
        if updated:
            self._emit(log, "OK", f"Окно переведено в режим без рамок ({screen_w}x{screen_h}).")
        return updated

    def apply_process_tuning(self, pids: list[int], config: dict[str, Any], log: LogCallback | None = None) -> bool:
        if not is_windows() or not pids:
            return False
        v = coerce_values(config)
        kernel32 = ctypes.windll.kernel32
        prio_flag = PRIORITY_FLAGS.get(v["process_priority"], PRIORITY_FLAGS["normal"])
        affinity_mask = parse_affinity_mask(v["cpu_affinity"], v["cpu_affinity_mask"], os.cpu_count() or 1)
        prio_applied = False
        aff_applied = False
        eco_applied = False

        for pid in pids:
            handle = kernel32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION, False, pid)
            if not handle:
                continue
            try:
                if v["process_priority"] != "normal":
                    if kernel32.SetPriorityClass(handle, prio_flag):
                        prio_applied = True
                if affinity_mask is not None:
                    if kernel32.SetProcessAffinityMask(handle, ctypes.c_size_t(affinity_mask)):
                        aff_applied = True
                if v["disable_cpu_throttling"]:
                    state = PROCESS_POWER_THROTTLING_STATE(
                        PROCESS_POWER_THROTTLING_CURRENT_VERSION,
                        PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
                        0,
                    )
                    if kernel32.SetProcessInformation(
                        handle,
                        PROCESS_POWER_THROTTLING,
                        ctypes.byref(state),
                        ctypes.sizeof(state),
                    ):
                        eco_applied = True
            finally:
                kernel32.CloseHandle(handle)

        if v["process_priority"] != "normal":
            status = "OK" if prio_applied else "WARN"
            msg = f"Приоритет процесса: {v['process_priority']}." if prio_applied else "Не удалось изменить приоритет (возможна защита античита или нужны права администратора)."
            self._emit(log, status, msg)
        if affinity_mask is not None:
            status = "OK" if aff_applied else "WARN"
            msg = f"Маска ядер CPU применена ({hex(affinity_mask)})." if aff_applied else "Не удалось применить affinity mask."
            self._emit(log, status, msg)
        if v["disable_cpu_throttling"] and eco_applied:
            self._emit(log, "OK", "EcoQoS энергосбережение для процесса отключено.")
        if v["force_borderless_window"] or v.get("igpu_stretch_mode") == "ccd_borderless":
            return self._force_borderless(pids, log)
        return False

    def restore(self, snapshot: dict[str, Any] | None = None, log: LogCallback | None = None) -> bool:
        data = snapshot
        if data is None:
            active, stored, _ = self.db.load_restore_state()
            if not active and not stored:
                self._emit(log, "SKIP", "Нет сохранённого состояния для восстановления.")
                return False
            data = stored

        if not data:
            self.db.clear_restore_state()
            return False

        if not is_windows():
            self.db.clear_restore_state()
            self._emit(log, "OK", "Состояние сессии очищено.")
            return True

        if data.get("hklm_registry") and winreg is not None:
            for item in reversed(data["hklm_registry"]):
                try:
                    if item.get("existed"):
                        self._set_reg_value(winreg.HKEY_LOCAL_MACHINE, item["subkey"], item["name"], item["value"], int(item["type"]))
                    else:
                        self._delete_reg_value(winreg.HKEY_LOCAL_MACHINE, item["subkey"], item["name"])
                except OSError:
                    continue
            self._emit(log, "OK", "Параметры масштабирования драйвера восстановлены.")

        ccd_restored = False
        if data.get("display_ccd"):
            user32 = ctypes.windll.user32
            ccd_restored = self._restore_ccd_display_mode(user32, data["display_ccd"])

        if data.get("display"):
            user32 = ctypes.windll.user32
            disp = data["display"]
            dev_name = str(disp.get("device_name") or "") or None
            want_w = int(disp["width"])
            want_h = int(disp["height"])
            want_hz = int(disp["frequency"])

            def matches_saved() -> bool:
                chk = DEVMODEW()
                chk.dmSize = ctypes.sizeof(DEVMODEW)
                if not user32.EnumDisplaySettingsW(dev_name, ENUM_CURRENT_SETTINGS, ctypes.byref(chk)):
                    return False
                return int(chk.dmPelsWidth) == want_w and int(chk.dmPelsHeight) == want_h and (want_hz <= 0 or int(chk.dmDisplayFrequency) == want_hz)

            if ccd_restored and matches_saved():
                self._emit(log, "OK", f"Экран и масштабирование CCD возвращены к {want_w}x{want_h} @{want_hz}Hz.")
            else:
                code = user32.ChangeDisplaySettingsExW(dev_name, None, None, 0, None)
                if code != DISP_CHANGE_SUCCESSFUL or not matches_saved():
                    dm = DEVMODEW()
                    dm.dmSize = ctypes.sizeof(DEVMODEW)
                    dm.dmPelsWidth = want_w
                    dm.dmPelsHeight = want_h
                    dm.dmDisplayFrequency = want_hz
                    dm.dmBitsPerPel = int(disp.get("bits", 32))
                    dm.u.display.dmDisplayFixedOutput = int(disp.get("fixed_output", 0))
                    dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYFREQUENCY | DM_BITSPERPEL | DM_DISPLAYFIXEDOUTPUT
                    code = user32.ChangeDisplaySettingsExW(dev_name, ctypes.byref(dm), None, CDS_RESET, None)
                if code == DISP_CHANGE_SUCCESSFUL:
                    if data.get("display_ccd") and not ccd_restored:
                        self._restore_ccd_display_mode(user32, data["display_ccd"])
                    self._emit(log, "OK", f"Экран возвращён к {want_w}x{want_h} @{want_hz}Hz.")
                else:
                    self._emit(log, "WARN", f"Не удалось автоматически сбросить экран (код {code}).")
        elif ccd_restored:
            self._emit(log, "OK", "Конфигурация масштабирования CCD восстановлена.")

        if data.get("gamma_ramp"):
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            hdc = user32.GetDC(None)
            if hdc:
                try:
                    saved_ramp = data["gamma_ramp"]
                    ramp_type = (ctypes.c_uint16 * 256) * 3
                    raw = ramp_type()
                    for c in range(3):
                        for i in range(256):
                            raw[c][i] = int(saved_ramp[c][i])
                    if gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(raw)):
                        self._emit(log, "OK", "Цветовой профиль и гамма восстановлены.")
                finally:
                    user32.ReleaseDC(None, hdc)

        if data.get("nvidia_dvc"):
            nvapi = _NvApiVibrance()
            if nvapi.restore(data["nvidia_dvc"]):
                self._emit(log, "OK", "Digital Vibrance восстановлен.")

        if data.get("power_plan"):
            res = _run_quiet(["powercfg", "/setactive", str(data["power_plan"])])
            if res.returncode == 0:
                self._emit(log, "OK", "Исходная схема питания восстановлена.")

        if data.get("registry") and winreg is not None:
            for item in reversed(data["registry"]):
                try:
                    if item.get("existed"):
                        self._set_reg_value(winreg.HKEY_CURRENT_USER, item["subkey"], item["name"], item["value"], int(item["type"]))
                    else:
                        self._delete_reg_value(winreg.HKEY_CURRENT_USER, item["subkey"], item["name"])
                except OSError:
                    continue
            self._emit(log, "OK", "Параметры реестра HKCU возвращены в исходное состояние.")

        if data.get("rtss_profile"):
            rtss = data["rtss_profile"]
            p = Path(rtss["path"])
            try:
                if rtss.get("existed"):
                    p.write_text(str(rtss.get("content", "")), encoding="utf-8")
                elif p.exists():
                    p.unlink()
                self._emit(log, "OK", "Профиль RTSS восстановлен.")
            except OSError:
                self._emit(log, "WARN", "Не удалось откатить профиль RTSS.")

        if self._timer_active or data.get("timer_1ms"):
            if self._timer_active:
                try:
                    ctypes.windll.winmm.timeEndPeriod(1)
                except Exception:
                    pass
                self._timer_active = False
            self._emit(log, "OK", "Системный таймер сброшен.")

        if data.get("restart_explorer"):
            if not find_pids_by_name("explorer.exe"):
                try:
                    subprocess.Popen(["explorer.exe"])
                    self._emit(log, "OK", "Оболочка explorer.exe перезапущена.")
                except OSError:
                    self._emit(log, "WARN", "Не удалось запустить explorer.exe автоматически.")

        restarted: list[str] = []
        for exe_str in data.get("restart_processes", []):
            exe = Path(exe_str)
            if exe.is_file() and not find_pids_by_name(exe.name):
                try:
                    subprocess.Popen([str(exe)], cwd=str(exe.parent))
                    restarted.append(exe.name)
                except OSError:
                    continue
        if restarted:
            self._emit(log, "OK", f"Перезапущены процессы: {', '.join(restarted)}.")

        self.db.clear_restore_state()
        return True

    def run_post_exit(self, config: dict[str, Any], log: LogCallback | None = None) -> None:
        v = coerce_values(config)
        if v["post_exit_cmd"]:
            try:
                subprocess.run(v["post_exit_cmd"], shell=True, timeout=30, creationflags=_subprocess_flags())
                self._emit(log, "OK", "Команда после выхода выполнена.")
            except Exception as exc:
                self._emit(log, "WARN", f"Ошибка команды после выхода: {exc}")
