from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
import ctypes
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time

from .constants import is_windows
from .database import Database

try:
    import psutil
except ImportError:
    psutil = None

SampleListener = Callable[[dict[str, Any]], None]

PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2
PDH_MAX_ARRAY_BYTES = 8 * 1024 * 1024
GPU_ENGTYPE_RE = re.compile(r"engtype_([^)_\s]+)", re.IGNORECASE)


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ctypes.c_uint32),
        ("dwHighDateTime", ctypes.c_uint32),
    ]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _PDH_VALUE_UNION(ctypes.Union):
    _fields_ = [
        ("longValue", ctypes.c_long),
        ("doubleValue", ctypes.c_double),
        ("largeValue", ctypes.c_int64),
    ]


class _PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [
        ("CStatus", ctypes.c_uint32),
        ("value", _PDH_VALUE_UNION),
    ]


class _PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
    _fields_ = [
        ("szName", ctypes.c_wchar_p),
        ("FmtValue", _PDH_FMT_COUNTERVALUE),
    ]


def _aggregate_gpu_engine_samples(items: list[tuple[str, float]]) -> float | None:
    if not items:
        return None
    buckets: dict[str, float] = {}
    for inst_name, val in items:
        if not math.isfinite(val) or val < 0.0:
            continue
        m = GPU_ENGTYPE_RE.search(inst_name or "")
        key = m.group(1).lower() if m else "other"
        buckets[key] = buckets.get(key, 0.0) + val
    if not buckets:
        return None
    peak = max(buckets.values())
    return round(max(0.0, min(100.0, peak)), 1)


def _filetime_to_int(ft: _FILETIME) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def _subprocess_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if is_windows() else 0


def _safe_float(raw: str) -> float | None:
    text = raw.strip().replace(",", ".")
    if not text or text.lower() in ("n/a", "[n/a]", "not supported", "[not supported]", "none", "null"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _find_nvidia_smi() -> str | None:
    found = shutil.which("nvidia-smi")
    if found:
        return found
    if is_windows():
        candidates = (
            Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe",
            Path(r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"),
        )
        for item in candidates:
            if item.is_file():
                return str(item)
    return None


class _WinPdhSampler:
    def __init__(self) -> None:
        self.ready = False
        self._pdh: Any = None
        self._query = ctypes.c_void_p()
        self._counters: dict[str, ctypes.c_void_p] = {}
        self._array_counters: dict[str, ctypes.c_void_p] = {}
        self._primed = False
        if not is_windows():
            return
        try:
            pdh = ctypes.WinDLL("pdh.dll")
            pdh.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhOpenQueryW.restype = ctypes.c_uint32
            pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhAddEnglishCounterW.restype = ctypes.c_uint32
            pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            pdh.PdhCollectQueryData.restype = ctypes.c_uint32
            pdh.PdhGetFormattedCounterValue.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_uint32),
                ctypes.POINTER(_PDH_FMT_COUNTERVALUE),
            ]
            pdh.PdhGetFormattedCounterValue.restype = ctypes.c_uint32
            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_uint32),
                ctypes.POINTER(ctypes.c_uint32),
                ctypes.c_void_p,
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_uint32
            pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
            pdh.PdhCloseQuery.restype = ctypes.c_uint32

            if pdh.PdhOpenQueryW(None, None, ctypes.byref(self._query)) != 0:
                return
            self._pdh = pdh
            scalar_specs = {
                "disk_pct": r"\PhysicalDisk(_Total)\% Disk Time",
                "disk_read": r"\PhysicalDisk(_Total)\Disk Read Bytes/sec",
                "disk_write": r"\PhysicalDisk(_Total)\Disk Write Bytes/sec",
            }
            for key, path in scalar_specs.items():
                handle = ctypes.c_void_p()
                if pdh.PdhAddEnglishCounterW(self._query, path, None, ctypes.byref(handle)) == 0:
                    self._counters[key] = handle
            array_specs = {
                "gpu_eng": r"\GPU Engine(*)\Utilization Percentage",
                "gpu_vram_ded": r"\GPU Adapter Memory(*)\Dedicated Usage",
                "gpu_vram_shr": r"\GPU Adapter Memory(*)\Shared Usage",
            }
            for key, path in array_specs.items():
                handle = ctypes.c_void_p()
                if pdh.PdhAddEnglishCounterW(self._query, path, None, ctypes.byref(handle)) == 0:
                    self._array_counters[key] = handle
            if self._counters or self._array_counters:
                pdh.PdhCollectQueryData(self._query)
                self._primed = True
                self.ready = True
        except Exception:
            self.close()

    def _read_array(self, handle: ctypes.c_void_p) -> list[tuple[str, float]]:
        if self._pdh is None:
            return []
        buf_size = ctypes.c_uint32(0)
        item_count = ctypes.c_uint32(0)
        status = self._pdh.PdhGetFormattedCounterArrayW(handle, PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), None)
        if status != PDH_MORE_DATA or buf_size.value <= 0 or buf_size.value > PDH_MAX_ARRAY_BYTES:
            return []
        raw_buf = ctypes.create_string_buffer(buf_size.value)
        status = self._pdh.PdhGetFormattedCounterArrayW(handle, PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), ctypes.byref(raw_buf))
        if status != 0 or item_count.value <= 0:
            return []
        stride = ctypes.sizeof(_PDH_FMT_COUNTERVALUE_ITEM_W)
        max_items = min(int(item_count.value), buf_size.value // max(1, stride))
        base_addr = ctypes.addressof(raw_buf)
        rows: list[tuple[str, float]] = []
        for idx in range(max_items):
            entry = _PDH_FMT_COUNTERVALUE_ITEM_W.from_address(base_addr + idx * stride)
            if entry.FmtValue.CStatus in (0, 1):
                val = float(entry.FmtValue.value.doubleValue)
                if math.isfinite(val):
                    rows.append((str(entry.szName or ""), val))
        return rows

    def sample(self) -> dict[str, float]:
        result: dict[str, float] = {}
        if not self.ready or self._pdh is None:
            return result
        try:
            if self._pdh.PdhCollectQueryData(self._query) != 0:
                return result
            if not self._primed:
                self._primed = True
                return result
            for key, handle in self._counters.items():
                fmt_type = ctypes.c_uint32()
                val = _PDH_FMT_COUNTERVALUE()
                status = self._pdh.PdhGetFormattedCounterValue(handle, PDH_FMT_DOUBLE, ctypes.byref(fmt_type), ctypes.byref(val))
                if status == 0 and val.CStatus in (0, 1):
                    num = float(val.value.doubleValue)
                    if math.isfinite(num):
                        result[key] = num
            eng_h = self._array_counters.get("gpu_eng")
            if eng_h is not None:
                gpu_pct = _aggregate_gpu_engine_samples(self._read_array(eng_h))
                if gpu_pct is not None:
                    result["gpu_pct"] = gpu_pct
            ded_h = self._array_counters.get("gpu_vram_ded")
            if ded_h is not None:
                ded_rows = [v for _, v in self._read_array(ded_h) if v >= 0.0]
                if ded_rows:
                    result["vram_ded"] = sum(ded_rows)
            shr_h = self._array_counters.get("gpu_vram_shr")
            if shr_h is not None:
                shr_rows = [v for _, v in self._read_array(shr_h) if v >= 0.0]
                if shr_rows:
                    result["vram_shr"] = sum(shr_rows)
        except Exception:
            return {}
        return result

    def close(self) -> None:
        if self._pdh is not None and self._query.value:
            try:
                self._pdh.PdhCloseQuery(self._query)
            except Exception:
                pass
        self._query = ctypes.c_void_p()
        self._counters.clear()
        self._array_counters.clear()
        self.ready = False


PS_THERMAL_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$out = @{ sensors = @{}; vram_total_mb = $null; vram_used_mb = $null; gpu_pct = $null; gpu_name = '' }
foreach ($ns in @('root\LibreHardwareMonitor', 'root\OpenHardwareMonitor')) {
    $rows = Get-CimInstance -Namespace $ns -ClassName Sensor -Filter "SensorType='Temperature'"
    if ($rows) {
        foreach ($r in $rows) {
            if ($null -ne $r.Value -and $r.Value -gt 0 -and $r.Value -lt 140) {
                $k = [string]$r.Name
                if (-not $out.sensors.ContainsKey($k)) {
                    $out.sensors[$k] = [math]::Round([double]$r.Value, 1)
                }
            }
        }
        break
    }
}
if ($out.sensors.Count -eq 0) {
    $acpi = Get-CimInstance -Namespace 'root\wmi' -ClassName MSAcpi_ThermalZoneTemperature
    $idx = 1
    foreach ($z in $acpi) {
        $c = ($z.CurrentTemperature / 10.0) - 273.15
        if ($c -gt 5 -and $c -lt 130) {
            $out.sensors["Thermal Zone $idx"] = [math]::Round($c, 1)
            $idx++
        }
    }
}
if ($out.sensors.Count -eq 0) {
    $perf = Get-CimInstance -Namespace 'root\cimv2' -ClassName Win32_PerfFormattedData_Counters_ThermalZoneInformation
    foreach ($z in $perf) {
        $raw = $z.HighPrecisionTemperature
        if ($raw -and $raw -gt 2700) {
            $c = ($raw / 10.0) - 273.15
        } elseif ($z.Temperature -and $z.Temperature -gt 200) {
            $c = [double]$z.Temperature - 273.15
        } else {
            continue
        }
        if ($c -gt 5 -and $c -lt 130) {
            $label = ([string]$z.Name) -replace '^\\_TZ\.','TZ '
            if (-not $label) { $label = 'System Zone' }
            $out.sensors[$label] = [math]::Round($c, 1)
        }
    }
}
$disks = Get-PhysicalDisk
foreach ($d in $disks) {
    $rel = $d | Get-StorageReliabilityCounter
    if ($rel -and $rel.Temperature -and $rel.Temperature -gt 5 -and $rel.Temperature -lt 115) {
        $dname = "Disk: " + ($d.FriendlyName.Trim())
        if (-not $out.sensors.ContainsKey($dname)) {
            $out.sensors[$dname] = [math]::Round([double]$rel.Temperature, 1)
        }
    }
}
$out | ConvertTo-Json -Compress -Depth 3
"""

PS_GPU_STATIC_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$best = Get-CimInstance Win32_VideoController | Sort-Object AdapterRAM -Descending | Select-Object -First 1
if ($best) {
    $name = [string]$best.Name
    $mb = 0
    $regPaths = Get-ChildItem 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*'
    foreach ($rp in $regPaths) {
        $props = Get-ItemProperty $rp.PSPath
        if ($props.DriverDesc -eq $name -and $props.'HardwareInformation.qwMemorySize') {
            $mb = [math]::Round([double]$props.'HardwareInformation.qwMemorySize' / 1MB, 0)
            break
        }
    }
    if ($mb -le 0 -and $best.AdapterRAM) {
        $mb = [math]::Round([double]$best.AdapterRAM / 1MB, 0)
    }
    @{ name = $name; vram_total_mb = $mb } | ConvertTo-Json -Compress
}
"""


def _classify_sensors(sensors: dict[str, float]) -> dict[str, float | None]:
    cpu_temp: float | None = None
    gpu_temp: float | None = None
    vram_temp: float | None = None
    disk_temp: float | None = None
    board_temp: float | None = None

    for name, value in sensors.items():
        low = name.lower()
        if any(tok in low for tok in ("cpu package", "tctl", "tdie", "core max", "core average")):
            cpu_temp = value
        elif cpu_temp is None and ("cpu" in low or "processor" in low or low.startswith("core #") or low.startswith("tz ") or "thermal zone" in low):
            cpu_temp = value
        elif any(tok in low for tok in ("gpu memory", "vram", "memory junction", "mem temp")):
            vram_temp = value
        elif any(tok in low for tok in ("gpu core", "gpu edge", "gpu temp", "gpu")):
            if gpu_temp is None or "core" in low:
                gpu_temp = value
        elif any(tok in low for tok in ("disk", "nvme", "ssd", "hdd", "drive", "composite", "samsung", "kingston", "wd ", "crucial")):
            if disk_temp is None or value > disk_temp:
                disk_temp = value
        elif any(tok in low for tok in ("motherboard", "mainboard", "system", "vrm", "mos", "chipset", "pch", "acpitz")):
            if board_temp is None:
                board_temp = value

    return {
        "cpu_temp": cpu_temp,
        "gpu_temp": gpu_temp,
        "vram_temp": vram_temp,
        "disk_temp": disk_temp,
        "board_temp": board_temp,
    }


@dataclass
class _SlowCache:
    sensors: dict[str, float] = field(default_factory=dict)
    last_fetch: float = 0.0
    gpu_name: str = ""
    fallback_vram_total_mb: float | None = None
    gpu_probed: bool = False


class HardwareMonitor:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._lock = threading.RLock()
        self._sample_lock = threading.Lock()
        self._listeners: list[SampleListener] = []
        self._buffer: deque[dict[str, Any]] = deque(maxlen=360)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._game_paused = False
        self._primed = False
        self._prev_cpu_win: tuple[int, int, int] | None = None
        self._prev_cpu_linux: tuple[int, int] | None = None
        self._prev_disk_ps: tuple[float, int, int] | None = None
        self._pdh: _WinPdhSampler | None = None
        self._nvidia_smi = _find_nvidia_smi()
        self._nv_cache: dict[str, Any] = {}
        self._nv_last_ts = 0.0
        self._nv_running = False
        self._nv_done_event = threading.Event()
        self._slow = _SlowCache()
        self._slow_running = False
        self._last_prune = 0.0
        self._enabled = self.db.get_bool_setting("monitoring_enabled", True)
        self.latest: dict[str, Any] | None = None

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def game_paused(self) -> bool:
        with self._lock:
            return self._game_paused

    @property
    def gpu_name(self) -> str:
        with self._lock:
            return self._slow.gpu_name

    def add_listener(self, callback: SampleListener) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: SampleListener) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def start(self) -> None:
        with self._lock:
            if not self._enabled or self._game_paused:
                return
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.5)
        self.close_counters()

    def prepare_counters(self) -> None:
        with self._sample_lock:
            if self._primed:
                return
            if is_windows():
                with self._lock:
                    need_pdh = self._pdh is None
                if need_pdh:
                    pdh = _WinPdhSampler()
                    with self._lock:
                        if self._pdh is None:
                            self._pdh = pdh
                        else:
                            pdh.close()
            self._prime_counters()
            self._primed = True

    def close_counters(self) -> None:
        with self._sample_lock:
            with self._lock:
                if self._pdh is not None:
                    self._pdh.close()
                    self._pdh = None
            self._prev_cpu_win = None
            self._prev_cpu_linux = None
            self._prev_disk_ps = None
            self._primed = False

    def set_enabled(self, state: bool) -> None:
        flag = bool(state)
        self.db.set_setting("monitoring_enabled", flag)
        with self._lock:
            self._enabled = flag
        if flag:
            self.start()
        else:
            self.stop()

    def set_game_paused(self, paused: bool) -> None:
        flag = bool(paused)
        with self._lock:
            if self._game_paused == flag:
                return
            self._game_paused = flag
        if flag:
            self.stop()
        elif self.enabled:
            self.start()

    def _prime_counters(self) -> None:
        self._read_cpu_pct()
        if psutil is not None:
            try:
                dio = psutil.disk_io_counters()
                if dio:
                    self._prev_disk_ps = (time.monotonic(), int(dio.read_bytes), int(dio.write_bytes))
            except Exception:
                pass
        if is_windows() and not self._nvidia_smi and not self._slow.gpu_probed:
            self._slow.gpu_probed = True
            threading.Thread(target=self._probe_static_gpu_win, daemon=True).start()

    def _probe_static_gpu_win(self) -> None:
        try:
            res = subprocess.run(
                ["powershell", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", PS_GPU_STATIC_SCRIPT],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
                creationflags=_subprocess_flags(),
            )
            if res.returncode == 0 and res.stdout.strip():
                payload = json.loads(res.stdout.strip())
                with self._lock:
                    self._slow.gpu_name = str(payload.get("name", "")).strip()
                    mb = payload.get("vram_total_mb")
                    if mb and float(mb) > 0:
                        self._slow.fallback_vram_total_mb = float(mb)
        except Exception:
            pass

    def _read_cpu_pct(self) -> float:
        if is_windows():
            idle = _FILETIME()
            kernel = _FILETIME()
            user = _FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                return 0.0
            cur = (_filetime_to_int(idle), _filetime_to_int(kernel), _filetime_to_int(user))
            prev = self._prev_cpu_win
            self._prev_cpu_win = cur
            if prev is None:
                return 0.0
            d_idle = cur[0] - prev[0]
            d_total = (cur[1] - prev[1]) + (cur[2] - prev[2])
            if d_total <= 0:
                return 0.0
            busy = max(0.0, min(100.0, (1.0 - (d_idle / float(d_total))) * 100.0))
            return round(busy, 1)
        if psutil is not None:
            return round(float(psutil.cpu_percent(interval=None)), 1)
        try:
            first = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0].split()[1:]
            vals = [int(x) for x in first]
            idle_val = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total_val = sum(vals)
            prev_l = self._prev_cpu_linux
            self._prev_cpu_linux = (idle_val, total_val)
            if prev_l is None:
                return 0.0
            d_total = total_val - prev_l[1]
            d_idle = idle_val - prev_l[0]
            if d_total <= 0:
                return 0.0
            return round(max(0.0, min(100.0, (1.0 - d_idle / float(d_total)) * 100.0)), 1)
        except OSError:
            return 0.0

    def _read_ram(self) -> tuple[float, float, float]:
        if is_windows():
            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                total_mb = stat.ullTotalPhys / (1024.0 * 1024.0)
                used_mb = (stat.ullTotalPhys - stat.ullAvailPhys) / (1024.0 * 1024.0)
                pct = (used_mb / total_mb * 100.0) if total_mb > 0 else 0.0
                return round(pct, 1), round(used_mb, 0), round(total_mb, 0)
            return 0.0, 0.0, 0.0
        if psutil is not None:
            vm = psutil.virtual_memory()
            return round(float(vm.percent), 1), round(vm.used / (1024.0 * 1024.0), 0), round(vm.total / (1024.0 * 1024.0), 0)
        try:
            info: dict[str, int] = {}
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) >= 2:
                    info[parts[0].rstrip(":")] = int(parts[1])
            total_kb = info.get("MemTotal", 0)
            avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
            used_kb = max(0, total_kb - avail_kb)
            pct = (used_kb / float(total_kb) * 100.0) if total_kb > 0 else 0.0
            return round(pct, 1), round(used_kb / 1024.0, 0), round(total_kb / 1024.0, 0)
        except OSError:
            return 0.0, 0.0, 0.0

    def _read_nvidia(self) -> dict[str, Any]:
        if not self._nvidia_smi:
            return {}
        try:
            res = subprocess.run(
                [
                    self._nvidia_smi,
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,temperature.memory",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3,
                creationflags=_subprocess_flags(),
            )
            if res.returncode != 0:
                return {}
            line = next((ln.strip() for ln in res.stdout.splitlines() if ln.strip()), "")
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 5:
                return {}
            name = parts[0]
            gpu_pct = _safe_float(parts[1])
            vram_used = _safe_float(parts[2])
            vram_total = _safe_float(parts[3])
            gpu_temp = _safe_float(parts[4])
            vram_temp = _safe_float(parts[5]) if len(parts) > 5 else None
            vram_pct = round(vram_used / vram_total * 100.0, 1) if (vram_used is not None and vram_total and vram_total > 0) else None
            with self._lock:
                if name:
                    self._slow.gpu_name = name
            return {
                "gpu_pct": round(gpu_pct, 1) if gpu_pct is not None else None,
                "vram_used_mb": round(vram_used, 0) if vram_used is not None else None,
                "vram_total_mb": round(vram_total, 0) if vram_total is not None else None,
                "vram_pct": vram_pct,
                "gpu_temp": round(gpu_temp, 1) if gpu_temp is not None else None,
                "vram_temp": round(vram_temp, 1) if vram_temp is not None else None,
            }
        except Exception:
            return {}

    def _get_nvidia_fresh(self, wait_timeout: float = 0.35) -> dict[str, Any]:
        if not self._nvidia_smi:
            return {}
        now = time.monotonic()
        with self._lock:
            fresh_enough = self._nv_last_ts > 0.0 and (now - self._nv_last_ts) < 0.4
            if fresh_enough:
                return dict(self._nv_cache)
            already_running = self._nv_running
            if not already_running:
                self._nv_running = True
                self._nv_done_event.clear()
            done_ev = self._nv_done_event
        if not already_running:
            def worker() -> None:
                data = self._read_nvidia()
                with self._lock:
                    if data:
                        self._nv_cache = data
                    elif (time.monotonic() - self._nv_last_ts) > 5.0:
                        self._nv_cache = {}
                    self._nv_last_ts = time.monotonic()
                    self._nv_running = False
                    self._nv_done_event.set()
            threading.Thread(target=worker, daemon=True).start()
        if wait_timeout > 0.0:
            done_ev.wait(wait_timeout)
        with self._lock:
            return dict(self._nv_cache)

    def _refresh_thermals_async(self, interval: float) -> None:
        now = time.monotonic()
        with self._lock:
            if self._slow_running or (now - self._slow.last_fetch) < max(interval * 2.0, 4.0):
                return
            self._slow_running = True

        def worker() -> None:
            collected: dict[str, float] = {}
            try:
                if is_windows():
                    res = subprocess.run(
                        ["powershell", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", PS_THERMAL_SCRIPT],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=7,
                        creationflags=_subprocess_flags(),
                    )
                    if res.returncode == 0 and res.stdout.strip():
                        payload = json.loads(res.stdout.strip())
                        raw_sensors = payload.get("sensors")
                        if isinstance(raw_sensors, dict):
                            for k, v in raw_sensors.items():
                                try:
                                    num = float(v)
                                    if 5.0 <= num <= 135.0:
                                        collected[str(k)] = round(num, 1)
                                except (ValueError, TypeError):
                                    continue
                else:
                    thermal_root = Path("/sys/class/thermal")
                    if thermal_root.is_dir():
                        for zone in sorted(thermal_root.glob("thermal_zone*")):
                            try:
                                raw_t = int((zone / "temp").read_text(encoding="utf-8").strip())
                                c_val = raw_t / 1000.0 if raw_t > 200 else float(raw_t)
                                ztype = (zone / "type").read_text(encoding="utf-8").strip() if (zone / "type").is_file() else zone.name
                                if 5.0 <= c_val <= 135.0:
                                    collected[ztype] = round(c_val, 1)
                            except (OSError, ValueError):
                                continue
            except Exception:
                pass
            finally:
                with self._lock:
                    if collected or self._slow.last_fetch == 0.0:
                        self._slow.sensors = collected
                    self._slow.last_fetch = time.monotonic()
                    self._slow_running = False

        threading.Thread(target=worker, daemon=True).start()

    def collect_once(self) -> dict[str, Any]:
        interval = max(1, self.db.get_int_setting("monitor_interval_sec", 2))
        self.prepare_counters()
        self._refresh_thermals_async(float(interval))

        disk_pct = 0.0
        disk_read = 0.0
        disk_write = 0.0
        pdh_gpu_pct: float | None = None
        pdh_vram_ded: float | None = None
        pdh_vram_shr: float | None = None

        with self._sample_lock:
            cpu_pct = self._read_cpu_pct()
            ram_pct, ram_used, ram_total = self._read_ram()
            with self._lock:
                pdh = self._pdh
            if pdh is not None and pdh.ready:
                pdata = pdh.sample()
                if "disk_pct" in pdata:
                    disk_pct = round(max(0.0, min(100.0, pdata["disk_pct"])), 1)
                if "disk_read" in pdata:
                    disk_read = round(max(0.0, pdata["disk_read"] / (1024.0 * 1024.0)), 1)
                if "disk_write" in pdata:
                    disk_write = round(max(0.0, pdata["disk_write"] / (1024.0 * 1024.0)), 1)
                if "gpu_pct" in pdata:
                    pdh_gpu_pct = round(max(0.0, min(100.0, pdata["gpu_pct"])), 1)
                if "vram_ded" in pdata and pdata["vram_ded"] >= 0:
                    pdh_vram_ded = round(pdata["vram_ded"] / (1024.0 * 1024.0), 0)
                if "vram_shr" in pdata and pdata["vram_shr"] >= 0:
                    pdh_vram_shr = round(pdata["vram_shr"] / (1024.0 * 1024.0), 0)
            elif psutil is not None:
                try:
                    dio = psutil.disk_io_counters()
                    now_m = time.monotonic()
                    if dio and self._prev_disk_ps is not None:
                        dt = max(0.1, now_m - self._prev_disk_ps[0])
                        disk_read = round(max(0.0, (dio.read_bytes - self._prev_disk_ps[1]) / dt / (1024.0 * 1024.0)), 1)
                        disk_write = round(max(0.0, (dio.write_bytes - self._prev_disk_ps[2]) / dt / (1024.0 * 1024.0)), 1)
                        disk_pct = round(min(100.0, (disk_read + disk_write) / 5.0), 1)
                    if dio:
                        self._prev_disk_ps = (now_m, int(dio.read_bytes), int(dio.write_bytes))
                except Exception:
                    pass

        nv = self._get_nvidia_fresh(wait_timeout=0.35)
        gpu_pct = nv.get("gpu_pct")
        vram_used = nv.get("vram_used_mb")
        vram_total = nv.get("vram_total_mb")
        vram_pct = nv.get("vram_pct")

        if gpu_pct is None and pdh_gpu_pct is not None:
            gpu_pct = pdh_gpu_pct

        if vram_used is None:
            if pdh_vram_ded is not None and pdh_vram_ded > 0:
                vram_used = pdh_vram_ded
                with self._lock:
                    vram_total = self._slow.fallback_vram_total_mb
                if vram_total and vram_total > 0:
                    vram_pct = round(min(100.0, vram_used / vram_total * 100.0), 1)
            elif pdh_vram_shr is not None and pdh_vram_shr > 0:
                vram_used = pdh_vram_shr
                with self._lock:
                    fb_total = self._slow.fallback_vram_total_mb
                if fb_total and fb_total >= vram_used:
                    vram_total = fb_total
                    vram_pct = round(min(100.0, vram_used / fb_total * 100.0), 1)
            elif pdh_vram_ded is not None:
                vram_used = pdh_vram_ded
                with self._lock:
                    vram_total = self._slow.fallback_vram_total_mb
                if vram_total and vram_total > 0:
                    vram_pct = round(min(100.0, vram_used / vram_total * 100.0), 1)

        with self._lock:
            sensors = dict(self._slow.sensors)

        if nv.get("gpu_temp") is not None:
            sensors["GPU Core"] = float(nv["gpu_temp"])
        if nv.get("vram_temp") is not None:
            sensors["GPU Memory"] = float(nv["vram_temp"])

        classified = _classify_sensors(sensors)
        if nv.get("gpu_temp") is not None:
            classified["gpu_temp"] = float(nv["gpu_temp"])
        if nv.get("vram_temp") is not None:
            classified["vram_temp"] = float(nv["vram_temp"])

        sample = {
            "ts": int(time.time()),
            "mono": round(time.monotonic(), 3),
            "cpu_pct": cpu_pct,
            "ram_pct": ram_pct,
            "ram_used_mb": ram_used,
            "ram_total_mb": ram_total,
            "gpu_pct": gpu_pct,
            "vram_pct": vram_pct,
            "vram_used_mb": vram_used,
            "vram_total_mb": vram_total,
            "disk_pct": disk_pct,
            "disk_read_mbs": disk_read,
            "disk_write_mbs": disk_write,
            "cpu_temp": classified["cpu_temp"],
            "gpu_temp": classified["gpu_temp"],
            "vram_temp": classified["vram_temp"],
            "disk_temp": classified["disk_temp"],
            "board_temp": classified["board_temp"],
            "sensors": sensors,
        }
        return sample

    def _record_sample(self, sample: dict[str, Any]) -> None:
        with self._lock:
            self.latest = sample
            self._buffer.append(sample)
            listeners = list(self._listeners)
        if self.db.get_bool_setting("monitor_save_history", True):
            try:
                self.db.add_telemetry(sample)
                now_m = time.monotonic()
                if (now_m - self._last_prune) > 120.0:
                    self._last_prune = now_m
                    hours = max(1, self.db.get_int_setting("monitor_retention_hours", 24))
                    self.db.prune_telemetry(int(time.time()) - hours * 3600)
            except Exception:
                pass
        for cb in listeners:
            try:
                cb(sample)
            except Exception:
                continue

    def _loop(self) -> None:
        self.prepare_counters()
        if self._stop_event.wait(0.35):
            return
        while not self._stop_event.is_set():
            sample = self.collect_once()
            if self._stop_event.is_set():
                break
            self._record_sample(sample)
            interval = max(1, self.db.get_int_setting("monitor_interval_sec", 2))
            if self._stop_event.wait(float(interval)):
                break

    def get_history(self, range_seconds: int, max_points: int = 180) -> list[dict[str, Any]]:
        since = int(time.time()) - max(10, int(range_seconds))
        if self.db.get_bool_setting("monitor_save_history", True):
            stored = self.db.list_telemetry(since_ts=since, max_points=max_points)
            if stored:
                return stored
        with self._lock:
            return [s for s in self._buffer if int(s["ts"]) >= since][-max_points:]

    def clear_history(self) -> None:
        with self._lock:
            self._buffer.clear()
        self.db.clear_telemetry()
