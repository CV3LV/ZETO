from __future__ import annotations

import argparse
import ctypes
from datetime import datetime
import glob
import importlib.util
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import traceback
from typing import Any

from zeto_core.constants import APP_NAME, CONFIG_EXT, get_default_configs_dir, get_default_db_path, is_windows
from zeto_core.database import Database
from zeto_core.launcher import GameLauncher
from zeto_core.monitor import HardwareMonitor
from zeto_core.scanner import scan_all_games
from zeto_core.vconf import VconfManager

_SKIP_QT_MARKER = ".skip_qt_v311"
_PROBE_SNIPPET = (
    "import importlib.util, json, sys; "
    "fs = importlib.util.find_spec; "
    "print(json.dumps({"
    "'exe': sys.executable, "
    "'ver': list(sys.version_info[:3]), "
    "'bits': 64 if sys.maxsize > 2**32 else 32, "
    "'qt': bool(fs('PySide6') and fs('PySide6.QtWebEngineWidgets') and fs('PySide6.QtWebEngineCore')), "
    "'webview': bool(fs('webview')), "
    "'pip': bool(fs('pip')), "
    "'venv': bool(sys.prefix != getattr(sys, 'base_prefix', sys.prefix))"
    "}))"
)
_EXE_LINE_RE = re.compile(r"([A-Za-z]:\\[^\r\n\"*?<>|]+\.exe)", re.IGNORECASE)


def _base_dir() -> Path:
    return Path(__file__).resolve().parent


def _no_window_flags() -> int:
    return 0x08000000 if is_windows() else 0


def _norm_exe_key(path_str: str) -> str:
    return os.path.normcase(os.path.abspath(path_str))


def _sibling_exe(path_str: str, target_name: str) -> str:
    src = Path(path_str)
    cand = src.with_name(target_name)
    if cand.is_file():
        return str(cand)
    return str(src)


def _sibling_pythonw(path_str: str) -> str:
    if not is_windows():
        return path_str
    return _sibling_exe(path_str, "pythonw.exe")


def _is_windowsapps_stub(path_str: str) -> bool:
    low = path_str.replace("/", "\\").lower()
    if "\\windowsapps\\" not in low:
        return False
    try:
        return os.stat(path_str).st_size == 0
    except OSError:
        return True


def _parse_py_launcher_list(output: str) -> list[str]:
    found: list[str] = []
    for raw in str(output or "").splitlines():
        line = raw.strip()
        if not line or "not installed" in line.lower():
            continue
        match = _EXE_LINE_RE.search(line)
        if match:
            found.append(match.group(1).strip())
    return found


def _collect_python_candidates(base_dir: Path | None = None) -> list[str]:
    root = base_dir or _base_dir()
    raw: list[str] = []
    if is_windows():
        raw.append(str(root / ".venv" / "Scripts" / "python.exe"))
        raw.append(str(root / "venv" / "Scripts" / "python.exe"))
        for env_key in ("VIRTUAL_ENV", "CONDA_PREFIX"):
            val = os.environ.get(env_key, "").strip()
            if val:
                raw.append(str(Path(val) / "Scripts" / "python.exe"))
                raw.append(str(Path(val) / "python.exe"))
        cur = sys.executable
        if cur:
            raw.append(_sibling_exe(cur, "python.exe"))
            raw.append(cur)
        for cmd in (["py", "-0p"], ["where", "python"], ["where", "python3"]):
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=5,
                    creationflags=_no_window_flags(),
                )
            except Exception:
                continue
            if proc.returncode != 0:
                continue
            if cmd[0] == "py":
                raw.extend(_parse_py_launcher_list(proc.stdout))
            else:
                for line in proc.stdout.splitlines():
                    item = line.strip()
                    if item:
                        raw.append(item)
        patterns: list[str] = []
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            patterns.append(str(Path(local_app) / "Programs" / "Python" / "Python3*" / "python.exe"))
        prog_files = os.environ.get("ProgramFiles", "").strip()
        if prog_files:
            patterns.append(str(Path(prog_files) / "Python3*" / "python.exe"))
        prog_x86 = os.environ.get("ProgramFiles(x86)", "").strip()
        if prog_x86:
            patterns.append(str(Path(prog_x86) / "Python3*" / "python.exe"))
        patterns.append("C:\\Python3*\\python.exe")
        for pat in patterns:
            raw.extend(sorted(glob.glob(pat), reverse=True))
    else:
        raw.append(str(root / ".venv" / "bin" / "python3"))
        raw.append(str(root / "venv" / "bin" / "python3"))
        if sys.executable:
            raw.append(sys.executable)

    seen: set[str] = set()
    unique: list[str] = []
    for item in raw:
        if not item:
            continue
        if is_windows() and _is_windowsapps_stub(item):
            continue
        if not os.path.isfile(item):
            continue
        key = _norm_exe_key(item)
        if key in seen:
            continue
        seen.add(key)
        unique.append(os.path.abspath(item))
    return unique


def _has_spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _current_python_info(base_dir: Path | None = None) -> dict[str, Any]:
    root = base_dir or _base_dir()
    exe = _sibling_exe(sys.executable, "python.exe") if is_windows() else sys.executable
    local_venvs = {
        _norm_exe_key(str(root / ".venv")),
        _norm_exe_key(str(root / "venv")),
    }
    norm_exe = _norm_exe_key(exe)
    return {
        "exe": os.path.abspath(exe),
        "ver": [sys.version_info.major, sys.version_info.minor, sys.version_info.micro],
        "bits": 64 if sys.maxsize > 2**32 else 32,
        "qt": bool(_has_spec("PySide6") and _has_spec("PySide6.QtWebEngineWidgets") and _has_spec("PySide6.QtWebEngineCore")),
        "webview": bool(_has_spec("webview")),
        "pip": bool(_has_spec("pip")),
        "venv": bool(sys.prefix != getattr(sys, "base_prefix", sys.prefix)),
        "local_venv": any(norm_exe.startswith(v + os.sep.lower()) or norm_exe.startswith(v + "\\") for v in local_venvs),
    }


def _probe_python(exe_path: str, base_dir: Path | None = None, allow_self_cache: bool = True) -> dict[str, Any] | None:
    root = base_dir or _base_dir()
    if allow_self_cache and sys.executable:
        self_keys = {_norm_exe_key(sys.executable)}
        if is_windows():
            self_keys.add(_norm_exe_key(_sibling_exe(sys.executable, "python.exe")))
        if _norm_exe_key(exe_path) in self_keys:
            return _current_python_info(root)
    try:
        proc = subprocess.run(
            [exe_path, "-c", _PROBE_SNIPPET],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            creationflags=_no_window_flags(),
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if not lines:
        return None
    try:
        data = json.loads(lines[-1])
    except Exception:
        return None
    ver = data.get("ver")
    if not isinstance(ver, list) or len(ver) < 2 or tuple(ver[:2]) < (3, 8):
        return None
    resolved_exe = os.path.abspath(str(data.get("exe") or exe_path))
    local_venvs = {
        _norm_exe_key(str(root / ".venv")),
        _norm_exe_key(str(root / "venv")),
    }
    norm_exe = _norm_exe_key(resolved_exe)
    data["exe"] = resolved_exe
    data["ver"] = [int(ver[0]), int(ver[1]), int(ver[2]) if len(ver) > 2 else 0]
    data["bits"] = int(data.get("bits") or 0)
    data["qt"] = bool(data.get("qt"))
    data["webview"] = bool(data.get("webview"))
    data["pip"] = bool(data.get("pip"))
    data["venv"] = bool(data.get("venv"))
    data["local_venv"] = any(norm_exe.startswith(v + os.sep.lower()) or norm_exe.startswith(v + "\\") for v in local_venvs)
    return data


def _wheel_compat_score(info: dict[str, Any]) -> int:
    ver = tuple(info.get("ver", [0, 0])[:2])
    if (3, 9) <= ver <= (3, 13):
        return 2
    if ver == (3, 14):
        return 1
    return 0


def _engine_score(info: dict[str, Any], order: list[str]) -> int:
    total = len(order)
    for idx, eng in enumerate(order):
        if eng == "qt" and info.get("qt"):
            return (total - idx) * 10
        if eng == "webview" and info.get("webview"):
            return (total - idx) * 10
    return 0


def _rank_python_info(info: dict[str, Any], order: list[str]) -> tuple[int, int, int, int, int, int, tuple[int, ...]]:
    return (
        _engine_score(info, order),
        1 if info.get("bits") == 64 else 0,
        _wheel_compat_score(info),
        1 if info.get("pip") else 0,
        1 if info.get("local_venv") else 0,
        1 if info.get("venv") else 0,
        tuple(int(x) for x in info.get("ver", [0, 0, 0])),
    )


def _discover_pythons(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = base_dir or _base_dir()
    infos: list[dict[str, Any]] = []
    seen: set[str] = set()
    for cand in _collect_python_candidates(root):
        info = _probe_python(cand, root)
        if not info:
            continue
        key = _norm_exe_key(info["exe"])
        if key in seen:
            continue
        seen.add(key)
        infos.append(info)
    if not infos and sys.executable:
        infos.append(_current_python_info(root))
    return infos


def _pick_best_python(infos: list[dict[str, Any]], order: list[str]) -> dict[str, Any] | None:
    if not infos:
        return None
    return max(infos, key=lambda item: _rank_python_info(item, order))


def _format_python_info(info: dict[str, Any]) -> str:
    ver = ".".join(str(x) for x in info.get("ver", []))
    bits = info.get("bits", 0)
    flags = f"qt={'yes' if info.get('qt') else 'no'} webview={'yes' if info.get('webview') else 'no'} pip={'yes' if info.get('pip') else 'no'}"
    return f"Python {ver} ({bits}-bit) [{flags}] -> {info.get('exe', '')}"


def _read_ui_engine_setting() -> str:
    db_path = get_default_db_path()
    if not db_path.is_file():
        return "auto"
    try:
        conn = sqlite3.connect(str(db_path), timeout=2.0)
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = 'ui_engine'").fetchone()
            return str(row[0]).strip().lower() if row and row[0] else "auto"
        finally:
            conn.close()
    except Exception:
        return "auto"


def _append_install_log(log_path: Path, text: str) -> None:
    try:
        with log_path.open("a", encoding="utf-8", errors="replace") as fh:
            fh.write(text)
    except OSError:
        pass


def _run_logged_cmd(cmd: list[str], log_path: Path, stream_stdout: bool = True) -> tuple[int, str]:
    header = f"$ {' '.join(cmd)}\n"
    _append_install_log(log_path, header)
    chunks: list[str] = []
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            chunks.append(line)
            _append_install_log(log_path, line)
            if stream_stdout:
                try:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                except Exception:
                    pass
        rc = proc.wait()
        _append_install_log(log_path, f"[exit={rc}]\n\n")
        return rc, "".join(chunks)
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}\n"
        _append_install_log(log_path, msg + "\n")
        if stream_stdout:
            print(msg, end="")
        return 1, msg


def _install_package_into(info: dict[str, Any], pip_args: list[str], log_path: Path) -> tuple[bool, str]:
    exe = info["exe"]
    if not info.get("pip"):
        print(f"[ZETO] Включаю pip для {exe}...")
        _run_logged_cmd([exe, "-m", "ensurepip", "--upgrade"], log_path)
    cmd = [exe, "-m", "pip", "install", "--disable-pip-version-check", "--prefer-binary", *pip_args]
    rc, out = _run_logged_cmd(cmd, log_path)
    if rc == 0:
        return True, out
    low = out.lower()
    if not info.get("venv") and ("permissionerror" in low or "access is denied" in low or "winerror 5" in low):
        print("[ZETO] Повторяю установку с флагом --user...")
        rc2, out2 = _run_logged_cmd([*cmd[:5], "--user", *cmd[5:]], log_path)
        return rc2 == 0, out + "\n" + out2
    return False, out


def _summarize_pip_failure(output: str) -> str:
    lines = [ln.strip() for ln in str(output or "").splitlines() if ln.strip()]
    for prefix in ("ERROR:", "error:", "ModuleNotFoundError:", "OSError:"):
        for ln in reversed(lines):
            if ln.startswith(prefix):
                return ln
    return lines[-1] if lines else "Неизвестная ошибка pip."


def _write_launch_exe(out_path: str, py_exe: str) -> None:
    if not out_path:
        return
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_sibling_pythonw(py_exe) + "\r\n", encoding="utf-8")


def _bootstrap_gui_env(args: argparse.Namespace) -> int:
    root = _base_dir()
    cache_dir = root / "cache"
    marker = cache_dir / _SKIP_QT_MARKER
    log_path = root / "zeto_install.log"
    if args.force_tk_flag or (not args.qt and not args.webview and _read_ui_engine_setting() == "tk"):
        infos = _discover_pythons(root)
        best = _pick_best_python(infos, ["tk"])
        if best:
            _write_launch_exe(args.out_exe, best["exe"])
        return 0

    if args.qt:
        order = ["qt", "webview", "tk"]
    elif args.webview:
        order = ["webview", "qt", "tk"]
    else:
        order = _resolve_engine_order(_read_ui_engine_setting())

    primary = order[0]
    infos = _discover_pythons(root)
    best = _pick_best_python(infos, order)
    if not best:
        print("[ZETO] Не найден рабочий интерпретатор Python 3.8+.")
        return 1

    if (primary == "qt" and best.get("qt")) or (primary == "webview" and best.get("webview")):
        if marker.exists() and best.get("qt"):
            try:
                marker.unlink()
            except OSError:
                pass
        _write_launch_exe(args.out_exe, best["exe"])
        return 0

    force_install = bool(args.install_deps or args.qt or args.webview)
    if force_install and marker.exists():
        try:
            marker.unlink()
        except OSError:
            pass

    if marker.exists() and not force_install:
        if best.get("webview"):
            _write_launch_exe(args.out_exe, best["exe"])
            return 0
        print("[ZETO] PySide6 и PyWebView не установлены. Запускаю Tkinter.")
        print("[ZETO] Чтобы повторить установку, запустите: ZETO_gui.bat --install-deps")
        print(f"[ZETO] Лог прошлой попытки: {log_path}")
        _write_launch_exe(args.out_exe, best["exe"])
        return 0

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _append_install_log(log_path, f"=== ZETO bootstrap [{stamp}] order={order} ===\n")
    for item in infos:
        _append_install_log(log_path, "  " + _format_python_info(item) + "\n")
    _append_install_log(log_path, "\n")

    last_err = ""
    if primary == "qt":
        req_file = root / "requirements.txt"
        pip_args = ["-r", str(req_file)] if req_file.is_file() else ["PySide6>=6.6"]
        qt_targets = sorted(
            [it for it in infos if it.get("bits") == 64],
            key=lambda it: (
                _wheel_compat_score(it),
                1 if it.get("webview") else 0,
                1 if it.get("pip") else 0,
                1 if it.get("local_venv") else 0,
                1 if it.get("venv") else 0,
                tuple(it["ver"]),
            ),
            reverse=True,
        )
        if not qt_targets:
            last_err = "Найден только 32-битный Python. Для PySide6 нужен 64-битный Python 3.9+."
            print(f"[ZETO] {last_err}")
            _append_install_log(log_path, last_err + "\n\n")
        else:
            tried_minors: set[tuple[int, int]] = set()
            attempts = 0
            for target in qt_targets:
                minor = (target["ver"][0], target["ver"][1])
                if minor in tried_minors:
                    continue
                tried_minors.add(minor)
                attempts += 1
                print(f"[ZETO] Устанавливаю PySide6 (Qt6 WebEngine) в {_format_python_info(target)}")
                ok, out = _install_package_into(target, pip_args, log_path)
                if ok:
                    refreshed = _probe_python(target["exe"], root, allow_self_cache=False)
                    if refreshed and refreshed.get("qt"):
                        _write_launch_exe(args.out_exe, refreshed["exe"])
                        return 0
                    last_err = "pip завершился успешно, но PySide6.QtWebEngineWidgets недоступен."
                else:
                    last_err = _summarize_pip_failure(out)
                low = out.lower()
                no_wheel = "no matching distribution" in low or "could not find a version" in low
                if not no_wheel or attempts >= 2:
                    break

    existing_wv = [it for it in infos if it.get("webview")]
    if existing_wv:
        chosen_wv = max(existing_wv, key=lambda it: _rank_python_info(it, ["webview", "tk"]))
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            marker.write_text("skip\n", encoding="utf-8")
        except OSError:
            pass
        print(f"[ZETO] PySide6 не установлен ({last_err}). Запускаю PyWebView...")
        _write_launch_exe(args.out_exe, chosen_wv["exe"])
        return 0

    wv_targets = sorted(
        infos,
        key=lambda it: (
            _wheel_compat_score(it),
            1 if it.get("bits") == 64 else 0,
            1 if it.get("pip") else 0,
            1 if it.get("local_venv") else 0,
            tuple(it["ver"]),
        ),
        reverse=True,
    )
    wv_err = ""
    if wv_targets:
        target = wv_targets[0]
        print(f"[ZETO] Пробую установить резервный PyWebView в {_format_python_info(target)}")
        ok, out = _install_package_into(target, ["pywebview>=5.0"], log_path)
        if ok:
            refreshed = _probe_python(target["exe"], root, allow_self_cache=False)
            if refreshed and refreshed.get("webview"):
                try:
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    marker.write_text("skip\n", encoding="utf-8")
                except OSError:
                    pass
                _write_launch_exe(args.out_exe, refreshed["exe"])
                return 0
            wv_err = "pip завершился успешно, но модуль webview недоступен."
        else:
            wv_err = _summarize_pip_failure(out)

    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        marker.write_text("skip\n", encoding="utf-8")
    except OSError:
        pass
    print("")
    print("[ZETO] Не удалось автоматически установить PySide6 и PyWebView.")
    print(f"[ZETO] Выбранный Python: {_format_python_info(best)}")
    if last_err:
        print(f"[ZETO] Причина PySide6: {last_err}")
    if wv_err:
        print(f"[ZETO] Причина PyWebView: {wv_err}")
    print(f"[ZETO] Полный лог сохранён в: {log_path}")
    print("[ZETO] Для повторной попытки запустите: ZETO_gui.bat --install-deps")
    print("[ZETO] Сейчас откроется резервный интерфейс Tkinter.")
    _write_launch_exe(args.out_exe, best["exe"])
    return 2


def _maybe_reexec_python(order: list[str], raw_argv: list[str]) -> bool:
    if not is_windows() or os.environ.get("ZETO_PY_REEXEC") == "1":
        return False
    if not order or order[0] == "tk":
        return False
    cur = _current_python_info()
    cur_score = _engine_score(cur, order)
    if cur_score >= len(order) * 10:
        return False
    infos = _discover_pythons()
    best = _pick_best_python(infos, order)
    if not best:
        return False
    if _engine_score(best, order) <= cur_score:
        return False
    if _norm_exe_key(best["exe"]) == _norm_exe_key(cur["exe"]):
        return False
    env = os.environ.copy()
    env["ZETO_PY_REEXEC"] = "1"
    is_windowless = Path(sys.executable).name.lower() == "pythonw.exe"
    target_exe = _sibling_pythonw(best["exe"]) if is_windowless else best["exe"]
    cmd = [target_exe, str(Path(__file__).resolve()), *raw_argv]
    try:
        if is_windowless:
            subprocess.Popen(cmd, cwd=str(_base_dir()), env=env, close_fds=True)
        else:
            code = subprocess.call(cmd, cwd=str(_base_dir()), env=env)
            raise SystemExit(code)
        return True
    except SystemExit:
        raise
    except Exception:
        return False


def _build_services() -> tuple[Database, VconfManager, HardwareMonitor, GameLauncher]:
    db = Database(get_default_db_path())
    stored_dir = db.get_setting("configs_dir", "").strip()
    configs_dir = Path(stored_dir) if stored_dir else get_default_configs_dir()
    vconf = VconfManager(db, configs_dir)
    monitor = HardwareMonitor(db)
    launcher = GameLauncher(db, vconf, monitor=monitor)
    return db, vconf, monitor, launcher


def _log_engine_note(engine: str, exc: BaseException) -> None:
    log_path = _base_dir() / "zeto_engine.log"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    py_ver = sys.version.split()[0]
    bits = 64 if sys.maxsize > 2**32 else 32
    line = f"[{stamp}] {engine}: {type(exc).__name__}: {exc} (py={py_ver}, bits={bits}, exe={sys.executable})\n"
    try:
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass


def _report_gui_error(exc: BaseException, extra_hint: str = "") -> None:
    details = traceback.format_exc()
    log_path = _base_dir() / "zeto_crash.log"
    try:
        log_path.write_text(details, encoding="utf-8")
    except OSError:
        log_path = Path.cwd() / "zeto_crash.log"
        try:
            log_path.write_text(details, encoding="utf-8")
        except OSError:
            pass
    if sys.stderr is not None:
        try:
            sys.stderr.write(details + "\n")
        except Exception:
            pass
    suffix = f"\n\n{extra_hint}" if extra_hint else ""
    msg = f"Не удалось открыть окно {APP_NAME}.\n\n{type(exc).__name__}: {exc}{suffix}\n\nПодробности сохранены в:\n{log_path}"
    if is_windows():
        try:
            ctypes.windll.user32.MessageBoxW(0, msg, f"{APP_NAME} — Ошибка запуска", 0x10)
        except Exception:
            pass


def _start_qt_gui(db: Database, vconf: VconfManager, monitor: HardwareMonitor, launcher: GameLauncher) -> None:
    from zeto_core.qt_shell import launch_qt_gui

    launch_qt_gui(db, vconf, monitor, launcher)


def _start_webview_gui(db: Database, vconf: VconfManager, monitor: HardwareMonitor, launcher: GameLauncher) -> None:
    from zeto_core.webui_app import launch_webview_gui

    launch_webview_gui(db, vconf, monitor, launcher)


def _start_tk_gui(db: Database, vconf: VconfManager, monitor: HardwareMonitor, launcher: GameLauncher) -> None:
    from zeto_core.gui import ZetoGuiApp

    app = ZetoGuiApp(db, vconf, monitor, launcher)
    app.mainloop()


def _resolve_engine_order(preferred: str) -> list[str]:
    key = str(preferred or "auto").strip().lower()
    if key == "qt":
        return ["qt", "webview", "tk"]
    if key == "webview":
        return ["webview", "qt", "tk"]
    if key == "tk":
        return ["tk"]
    return ["qt", "webview", "tk"]


def _start_gui(
    db: Database,
    vconf: VconfManager,
    monitor: HardwareMonitor,
    launcher: GameLauncher,
    force_tk: bool = False,
    force_webview: bool = False,
    force_qt: bool = False,
    raw_argv: list[str] | None = None,
) -> None:
    runners = {
        "qt": _start_qt_gui,
        "webview": _start_webview_gui,
        "tk": _start_tk_gui,
    }
    try:
        argv_pass = list(sys.argv[1:] if raw_argv is None else raw_argv)
        if force_tk:
            _start_tk_gui(db, vconf, monitor, launcher)
            return
        if force_qt:
            if _maybe_reexec_python(["qt"], argv_pass):
                return
            _start_qt_gui(db, vconf, monitor, launcher)
            return
        if force_webview:
            if _maybe_reexec_python(["webview"], argv_pass):
                return
            _start_webview_gui(db, vconf, monitor, launcher)
            return

        pref = db.get_setting("ui_engine", "auto")
        order = _resolve_engine_order(pref)
        if _maybe_reexec_python(order, argv_pass):
            return
        last_exc: BaseException | None = None
        for idx, eng in enumerate(order):
            try:
                runners[eng](db, vconf, monitor, launcher)
                return
            except (KeyboardInterrupt, SystemExit):
                raise
            except (ImportError, RuntimeError, OSError) as exc:
                last_exc = exc
                _log_engine_note(eng, exc)
                if idx == len(order) - 1:
                    raise
        if last_exc is not None:
            raise last_exc
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException as exc:
        monitor.stop()
        hint = ""
        if force_qt:
            hint = f"Установите PySide6 командой:\n\"{sys.executable}\" -m pip install \"PySide6>=6.6\""
        elif force_webview:
            hint = f"Установите PyWebView и WebView2 Runtime:\n\"{sys.executable}\" -m pip install \"pywebview>=5.0\""
        _report_gui_error(exc, extra_hint=hint)
        raise SystemExit(1)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="ZETO", add_help=True)
    parser.add_argument("target", nargs="?", default="")
    parser.add_argument("--cli", action="store_true")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--qt", action="store_true")
    parser.add_argument("--webview", action="store_true")
    parser.add_argument("--tk", dest="force_tk_flag", action="store_true")
    parser.add_argument("--bootstrap-gui", action="store_true")
    parser.add_argument("--install-deps", action="store_true")
    parser.add_argument("--out-exe", default="")
    parser.add_argument("--monitor", action="store_true")
    parser.add_argument("--run-game", default="")
    parser.add_argument("--config", default="")
    parser.add_argument("--apply-config", default="")
    parser.add_argument("--list-games", action="store_true")
    parser.add_argument("--list-configs", action="store_true")
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--restore", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    args = _parse_args(raw_argv)

    if args.bootstrap_gui:
        return _bootstrap_gui_env(args)

    db, vconf, monitor, launcher = _build_services()

    if args.list_games:
        for game in db.list_games():
            cfg = f"{game['default_config']}{CONFIG_EXT}" if game["default_config"] else "-"
            print(f"{game['id']}: {game['name']} [{game['source']}] ({cfg}) -> {game['exe_path']}")
        return 0

    if args.list_configs:
        for cfg in vconf.list_configs():
            print(f"{cfg['name']}{CONFIG_EXT} -> {cfg['file_path']}")
        return 0

    if args.scan:
        raw_dirs = db.get_setting("custom_scan_dirs", "")
        custom = [p.strip() for p in raw_dirs.splitlines() if p.strip()]
        existing = {g["exe_path"] for g in db.list_games()}
        found = scan_all_games(custom_folders=custom or None, existing_exe_paths=existing)
        added = 0
        for item in found:
            try:
                db.add_game(item.to_dict())
                added += 1
            except ValueError:
                continue
        print(f"Found: {len(found)}, added: {added}")
        return 0

    if args.restore:
        from zeto_core.cli import TerminalApp

        term = TerminalApp(db, vconf, launcher, monitor)
        launcher.restore_now(on_log=term.log_event)
        return 0

    if args.monitor:
        from zeto_core.cli import TerminalApp

        term = TerminalApp(db, vconf, launcher, monitor)
        term.run_live_monitor()
        return 0

    if args.run_game:
        from zeto_core.cli import TerminalApp

        game = db.find_game(args.run_game)
        if not game:
            print(f"Игра не найдена: {args.run_game}")
            return 1
        term = TerminalApp(db, vconf, launcher, monitor)
        cfg_arg = args.config.strip()
        cfg_path = Path(cfg_arg) if cfg_arg and Path(cfg_arg).is_file() else None
        cfg_name = "" if cfg_path else cfg_arg
        term.run_game_session(game, config_name=cfg_name, config_path=cfg_path)
        return 0

    if args.apply_config:
        from zeto_core.cli import TerminalApp

        term = TerminalApp(db, vconf, launcher, monitor)
        raw_cfg = args.apply_config.strip()
        cfg_path = Path(raw_cfg) if raw_cfg and Path(raw_cfg).is_file() else None
        term.run_standalone_session(config_name="" if cfg_path else raw_cfg, config_path=cfg_path)
        return 0

    if args.target:
        candidate = Path(args.target)
        if candidate.is_file() and candidate.suffix.lower() == CONFIG_EXT.lower():
            from zeto_core.cli import TerminalApp

            term = TerminalApp(db, vconf, launcher, monitor)
            term.run_standalone_session(config_path=candidate)
            return 0

    if args.cli and not (args.gui or args.qt or args.webview or args.force_tk_flag):
        from zeto_core.cli import TerminalApp

        term = TerminalApp(db, vconf, launcher, monitor)
        term.run(launch_gui_cb=lambda: _start_gui(db, vconf, monitor, launcher, raw_argv=raw_argv))
        return 0

    _start_gui(
        db,
        vconf,
        monitor,
        launcher,
        force_tk=args.force_tk_flag,
        force_webview=args.webview,
        force_qt=args.qt,
        raw_argv=raw_argv,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
