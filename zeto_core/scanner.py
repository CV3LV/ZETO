from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import json
import os
import re
import string

from .constants import is_windows

if is_windows():
    import winreg
else:
    winreg = None

IGNORED_STEAM_APPIDS = {
    "228980",
    "1070560",
    "1391110",
    "1628350",
    "1493710",
    "1887720",
    "2180100",
    "2348590",
    "250820",
}

IGNORED_NAME_KEYWORDS = (
    "redistributable",
    "steam linux runtime",
    "proton ",
    "directx",
    "vcredist",
    "dotnet",
    "easyanticheat",
    "battleye",
    "dedicated server",
    "sdk base",
)

BAD_EXE_TOKENS = (
    "unins",
    "setup",
    "install",
    "redist",
    "vcredist",
    "vc_redist",
    "dxsetup",
    "dotnet",
    "physx",
    "crash",
    "report",
    "bugsplat",
    "sentry",
    "dump",
    "updater",
    "update",
    "patcher",
    "helper",
    "cefprocess",
    "webhelper",
    "subprocess",
    "ue4prereq",
    "ueprereq",
    "unitycrashhandler",
    "easyanticheat",
    "eac_",
    "start_protected_game_helper",
    "battleye",
    "beservice",
    "vanguard",
    "activation",
    "cleanup",
    "configtool",
    "settings",
    "benchmark_helper",
    "modmanager",
    "console",
    "server",
    "editor",
    "tool",
    "node.exe",
    "7z",
)

SKIP_SUBDIRS = {
    "_commonredist",
    "commonredist",
    "redist",
    "directx",
    "support",
    "installers",
    "prerequisites",
    "__installer",
    "__pycache__",
    "crashreportclient",
    "easyanticheat",
    "battleye",
    "logs",
    "saves",
    "cache",
}

VDF_KV_RE = re.compile(r'^\s*"([^"]+)"\s+"([^"]*)"\s*$')
VDF_KEY_RE = re.compile(r'^\s*"([^"]+)"\s*$')
DRIVE_PATH_RE = re.compile(r"^[A-Za-z]:\\")


@dataclass
class DiscoveredGame:
    name: str
    exe_path: str
    working_dir: str
    source: str
    app_id: str = ""
    cover_path: str = ""
    launch_args: str = ""
    monitor_process: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "exe_path": self.exe_path,
            "working_dir": self.working_dir,
            "source": self.source,
            "app_id": self.app_id,
            "cover_path": self.cover_path,
            "launch_args": self.launch_args,
            "monitor_process": self.monitor_process,
        }


def _read_reg_value(root: Any, subkey: str, value_name: str) -> str:
    if winreg is None:
        return ""
    try:
        with winreg.OpenKey(root, subkey) as handle:
            val, _ = winreg.QueryValueEx(handle, value_name)
            return str(val).strip()
    except OSError:
        return ""


def _iter_reg_subkeys(root: Any, subkey: str) -> list[str]:
    if winreg is None:
        return []
    names: list[str] = []
    try:
        with winreg.OpenKey(root, subkey) as handle:
            idx = 0
            while True:
                try:
                    names.append(winreg.EnumKey(handle, idx))
                    idx += 1
                except OSError:
                    break
    except OSError:
        pass
    return names


def _available_drives() -> list[Path]:
    if not is_windows():
        return []
    drives: list[Path] = []
    for letter in string.ascii_uppercase:
        candidate = Path(f"{letter}:\\")
        try:
            if candidate.exists():
                drives.append(candidate)
        except OSError:
            continue
    return drives


def _is_ignored_title(name: str) -> bool:
    low = name.strip().lower()
    if not low:
        return True
    return any(token in low for token in IGNORED_NAME_KEYWORDS)


def _normalize_tokens(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[a-z0-9а-яё]+", text.lower()) if len(tok) >= 2}


def pick_best_executable(folder: Path, title_hint: str = "", max_depth: int = 3) -> Path | None:
    if not folder.exists() or not folder.is_dir():
        return None
    title_tokens = _normalize_tokens(title_hint or folder.name)
    folder_compact = re.sub(r"[^a-z0-9]+", "", (title_hint or folder.name).lower())
    candidates: list[tuple[float, Path]] = []
    root_depth = len(folder.parts)

    for current_root, dirs, files in os.walk(folder):
        cur_path = Path(current_root)
        depth = len(cur_path.parts) - root_depth
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_SUBDIRS and not d.startswith(".")]
        if depth >= max_depth:
            dirs[:] = []

        for filename in files:
            if not filename.lower().endswith(".exe"):
                continue
            exe_path = cur_path / filename
            low_name = filename.lower()
            stem = exe_path.stem.lower()
            if any(bad in low_name for bad in BAD_EXE_TOKENS):
                continue
            try:
                size_bytes = exe_path.stat().st_size
            except OSError:
                continue
            if size_bytes < 120_000:
                continue

            score = min(size_bytes / (1024 * 1024), 120.0) * 0.6
            score -= depth * 14.0

            stem_compact = re.sub(r"[^a-z0-9]+", "", stem)
            if folder_compact and stem_compact == folder_compact:
                score += 80.0
            elif folder_compact and (folder_compact in stem_compact or stem_compact in folder_compact):
                score += 42.0

            exe_tokens = _normalize_tokens(stem)
            overlap = len(title_tokens & exe_tokens)
            score += overlap * 24.0

            if "win64-shipping" in low_name or "win64" in low_name:
                score += 28.0
            if "x64" in low_name:
                score += 12.0
            if "launcher" in low_name:
                score -= 18.0
            if low_name.startswith("un"):
                score -= 20.0

            candidates.append((score, exe_path))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def parse_simple_vdf_paths(vdf_path: Path) -> list[Path]:
    paths: list[Path] = []
    try:
        text = vdf_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return paths
    for line in text.splitlines():
        match = VDF_KV_RE.match(line)
        if not match:
            continue
        key, value = match.group(1).strip().lower(), match.group(2).strip()
        unescaped = value.replace("\\\\", "\\")
        if key == "path" and unescaped:
            paths.append(Path(unescaped))
        elif key.isdigit() and DRIVE_PATH_RE.match(unescaped):
            paths.append(Path(unescaped))
    return paths


def parse_acf_manifest(acf_path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    depth = 0
    try:
        text = acf_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return data
    for line in text.splitlines():
        stripped = line.strip()
        if stripped == "{":
            depth += 1
            continue
        if stripped == "}":
            depth = max(0, depth - 1)
            continue
        if depth == 1:
            match = VDF_KV_RE.match(stripped)
            if match:
                data[match.group(1).lower()] = match.group(2).replace("\\\\", "\\")
    return data


def _find_steam_roots() -> list[Path]:
    roots: list[Path] = []
    if winreg is not None:
        reg_candidates = (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        )
        for hive, subkey, value_name in reg_candidates:
            found = _read_reg_value(hive, subkey, value_name)
            if found:
                roots.append(Path(found.replace("/", "\\")))
    for drive in _available_drives():
        for rel in (
            r"Program Files (x86)\Steam",
            r"Program Files\Steam",
            "Steam",
            "SteamLibrary",
            r"Games\Steam",
            r"Games\SteamLibrary",
        ):
            candidate = drive / rel
            if candidate.exists():
                roots.append(candidate)
    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root).rstrip("\\/").lower()
        if key not in seen and root.exists():
            seen.add(key)
            unique.append(root)
    return unique


def _find_steam_cover(steam_roots: list[Path], app_id: str) -> str:
    if not app_id:
        return ""
    preferred_names = (
        f"{app_id}_header.jpg",
        f"{app_id}_header.png",
        f"{app_id}_library_hero.jpg",
        f"{app_id}_library_600x900.jpg",
        "header.jpg",
        "library_hero.jpg",
        "library_600x900.jpg",
    )
    for root in steam_roots:
        cache_dir = root / "appcache" / "librarycache"
        if not cache_dir.exists():
            continue
        for fname in preferred_names[:4]:
            candidate = cache_dir / fname
            if candidate.is_file():
                return str(candidate)
        app_dir = cache_dir / app_id
        if app_dir.is_dir():
            for fname in preferred_names[4:]:
                candidate = app_dir / fname
                if candidate.is_file():
                    return str(candidate)
            for child in app_dir.rglob("*.jpg"):
                if "header" in child.name.lower() or "hero" in child.name.lower():
                    return str(child)
    return ""


def scan_steam() -> list[DiscoveredGame]:
    results: list[DiscoveredGame] = []
    steam_roots = _find_steam_roots()
    libraries: list[Path] = []
    seen_libs: set[str] = set()

    for root in steam_roots:
        for lib in [root] + parse_simple_vdf_paths(root / "steamapps" / "libraryfolders.vdf"):
            key = str(lib).rstrip("\\/").lower()
            if key not in seen_libs and (lib / "steamapps").is_dir():
                seen_libs.add(key)
                libraries.append(lib)

    for lib in libraries:
        steamapps = lib / "steamapps"
        for manifest in steamapps.glob("appmanifest_*.acf"):
            meta = parse_acf_manifest(manifest)
            app_id = meta.get("appid", "").strip()
            name = meta.get("name", "").strip()
            install_dir = meta.get("installdir", "").strip()
            if not name or not install_dir or app_id in IGNORED_STEAM_APPIDS or _is_ignored_title(name):
                continue
            game_dir = steamapps / "common" / install_dir
            exe_path = pick_best_executable(game_dir, name)
            if not exe_path:
                continue
            cover = _find_steam_cover(steam_roots, app_id)
            results.append(
                DiscoveredGame(
                    name=name,
                    exe_path=str(exe_path),
                    working_dir=str(exe_path.parent),
                    source="steam",
                    app_id=app_id,
                    cover_path=cover,
                    monitor_process=exe_path.name,
                )
            )
    return results


def scan_epic() -> list[DiscoveredGame]:
    results: list[DiscoveredGame] = []
    program_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    manifests_dir = program_data / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    if not manifests_dir.is_dir():
        return results
    for item_file in manifests_dir.glob("*.item"):
        try:
            payload = json.loads(item_file.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("bIsIncompleteInstall"):
            continue
        name = str(payload.get("DisplayName", "")).strip()
        install_loc = str(payload.get("InstallLocation", "")).strip()
        launch_exe = str(payload.get("LaunchExecutable", "")).strip()
        if not name or not install_loc or _is_ignored_title(name):
            continue
        base = Path(install_loc)
        exe_path = (base / launch_exe) if launch_exe else None
        if not exe_path or not exe_path.is_file():
            exe_path = pick_best_executable(base, name)
        if not exe_path:
            continue
        results.append(
            DiscoveredGame(
                name=name,
                exe_path=str(exe_path),
                working_dir=str(exe_path.parent),
                source="epic",
                app_id=str(payload.get("AppName", "")).strip(),
                monitor_process=exe_path.name,
            )
        )
    return results


def scan_gog() -> list[DiscoveredGame]:
    results: list[DiscoveredGame] = []
    if winreg is None:
        return results
    for base_key in (r"SOFTWARE\WOW6432Node\GOG.com\Games", r"SOFTWARE\GOG.com\Games"):
        for sub in _iter_reg_subkeys(winreg.HKEY_LOCAL_MACHINE, base_key):
            full_key = f"{base_key}\\{sub}"
            name = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, full_key, "gameName")
            exe_raw = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, full_key, "exe")
            path_raw = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, full_key, "path")
            if not name or _is_ignored_title(name):
                continue
            exe_path = Path(exe_raw) if exe_raw else None
            if (not exe_path or not exe_path.is_file()) and path_raw:
                exe_path = pick_best_executable(Path(path_raw), name)
            if not exe_path or not exe_path.is_file():
                continue
            results.append(
                DiscoveredGame(
                    name=name,
                    exe_path=str(exe_path),
                    working_dir=str(exe_path.parent),
                    source="gog",
                    app_id=_read_reg_value(winreg.HKEY_LOCAL_MACHINE, full_key, "gameID") or sub,
                    monitor_process=exe_path.name,
                )
            )
    return results


def scan_ubisoft() -> list[DiscoveredGame]:
    results: list[DiscoveredGame] = []
    if winreg is None:
        return results
    installs_key = r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs"
    uninstall_base = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    for game_id in _iter_reg_subkeys(winreg.HKEY_LOCAL_MACHINE, installs_key):
        install_dir = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, f"{installs_key}\\{game_id}", "InstallDir")
        if not install_dir:
            continue
        folder = Path(install_dir.replace("/", "\\"))
        name = _read_reg_value(
            winreg.HKEY_LOCAL_MACHINE,
            f"{uninstall_base}\\Uplay Install {game_id}",
            "DisplayName",
        ) or folder.name
        if _is_ignored_title(name):
            continue
        exe_path = pick_best_executable(folder, name)
        if not exe_path:
            continue
        results.append(
            DiscoveredGame(
                name=name,
                exe_path=str(exe_path),
                working_dir=str(exe_path.parent),
                source="ubisoft",
                app_id=game_id,
                monitor_process=exe_path.name,
            )
        )
    return results


def scan_ea() -> list[DiscoveredGame]:
    results: list[DiscoveredGame] = []
    if winreg is None:
        return results
    for base_key in (r"SOFTWARE\WOW6432Node\EA Games", r"SOFTWARE\EA Games"):
        for sub in _iter_reg_subkeys(winreg.HKEY_LOCAL_MACHINE, base_key):
            full_key = f"{base_key}\\{sub}"
            name = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, full_key, "DisplayName") or sub
            install_dir = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, full_key, "Install Dir")
            if not install_dir or _is_ignored_title(name):
                continue
            folder = Path(install_dir)
            exe_path = pick_best_executable(folder, name)
            if not exe_path:
                continue
            results.append(
                DiscoveredGame(
                    name=name,
                    exe_path=str(exe_path),
                    working_dir=str(exe_path.parent),
                    source="ea",
                    monitor_process=exe_path.name,
                )
            )
    return results


def scan_riot() -> list[DiscoveredGame]:
    results: list[DiscoveredGame] = []
    candidates: list[Path] = []
    program_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    installs_file = program_data / "Riot Games" / "RiotClientInstalls.json"
    if installs_file.is_file():
        try:
            payload = json.loads(installs_file.read_text(encoding="utf-8", errors="replace"))
            for val in payload.values():
                if isinstance(val, str) and val.lower().endswith(".exe"):
                    parent = Path(val).parent.parent
                    if parent.is_dir():
                        candidates.append(parent)
        except (OSError, json.JSONDecodeError):
            pass
    for drive in _available_drives():
        riot_dir = drive / "Riot Games"
        if riot_dir.is_dir():
            candidates.append(riot_dir)

    seen_dirs: set[str] = set()
    for base in candidates:
        key = str(base).lower()
        if key in seen_dirs:
            continue
        seen_dirs.add(key)
        try:
            subdirs = [d for d in base.iterdir() if d.is_dir() and d.name.lower() != "riot client"]
        except OSError:
            continue
        for sub in subdirs:
            exe_path = pick_best_executable(sub, sub.name, max_depth=4)
            if not exe_path:
                continue
            results.append(
                DiscoveredGame(
                    name=sub.name,
                    exe_path=str(exe_path),
                    working_dir=str(exe_path.parent),
                    source="riot",
                    monitor_process=exe_path.name,
                )
            )
    return results


def scan_custom_folders(folders: list[str]) -> list[DiscoveredGame]:
    results: list[DiscoveredGame] = []
    for raw_folder in folders:
        text = raw_folder.strip()
        if not text:
            continue
        root = Path(text)
        if not root.is_dir():
            continue
        try:
            children = [item for item in root.iterdir() if item.is_dir() and item.name.lower() not in SKIP_SUBDIRS]
        except OSError:
            continue
        for sub in children:
            if _is_ignored_title(sub.name):
                continue
            exe_path = pick_best_executable(sub, sub.name, max_depth=3)
            if not exe_path:
                continue
            results.append(
                DiscoveredGame(
                    name=sub.name,
                    exe_path=str(exe_path),
                    working_dir=str(exe_path.parent),
                    source="folder",
                    monitor_process=exe_path.name,
                )
            )
    return results


def scan_all_games(custom_folders: list[str] | None = None, existing_exe_paths: set[str] | None = None) -> list[DiscoveredGame]:
    existing = {p.strip().lower() for p in (existing_exe_paths or set()) if p.strip()}
    discovered: list[DiscoveredGame] = []
    scanners = (
        scan_steam,
        scan_epic,
        scan_gog,
        scan_ubisoft,
        scan_ea,
        scan_riot,
    )
    for scanner_fn in scanners:
        try:
            discovered.extend(scanner_fn())
        except Exception:
            continue
    if custom_folders:
        try:
            discovered.extend(scan_custom_folders(custom_folders))
        except Exception:
            pass
    elif is_windows():
        default_dirs = [str(drive / "Games") for drive in _available_drives() if (drive / "Games").is_dir()]
        if default_dirs:
            discovered.extend(scan_custom_folders(default_dirs))

    unique: list[DiscoveredGame] = []
    seen_exes: set[str] = set(existing)
    for item in discovered:
        norm = str(Path(item.exe_path)).lower()
        if norm in seen_exes:
            continue
        seen_exes.add(norm)
        unique.append(item)
    unique.sort(key=lambda g: g.name.lower())
    return unique
