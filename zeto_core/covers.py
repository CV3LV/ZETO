from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, quote_plus, urlparse
from urllib.request import Request, urlopen
import hashlib
import html
import io
import json
import os
import re
import ssl
import subprocess
import threading
import time

from .constants import get_default_cache_dir, is_windows
from .database import Database

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None
    ImageOps = None

COVER_WIDTH = 460
COVER_HEIGHT = 215
NATIVE_COVER_WIDTH = 360
NATIVE_COVER_HEIGHT = 132
REQUEST_TIMEOUT_SEC = 5.5
MAX_JSON_BYTES = 768 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MIN_IMAGE_BYTES = 256
MISS_TTL_SEC = 86400
INDEX_VERSION = 2
IDLE_EXIT_SEC = 3.0
MAX_WORKERS = 2
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ZETO/2.0 (Game Launcher Cover Cache)"

IMAGE_EXTS_ALL = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
IMAGE_EXTS_NATIVE = (".png", ".gif")
IMAGE_EXTS_PS = (".jpg", ".jpeg", ".png", ".gif", ".bmp")

COVER_SOURCE_CHOICES: tuple[tuple[str, str], ...] = (
    ("all", "Все источники"),
    ("steam", "Steam"),
    ("cheapshark", "CheapShark"),
    ("wikipedia", "Wikipedia"),
    ("steamgriddb", "SteamGridDB"),
)

COVER_SOURCE_BADGES: dict[str, str] = {
    "steam": "STEAM",
    "steam_suggest": "STEAM",
    "cheapshark": "CSHARK",
    "wikipedia": "WIKI",
    "steamgriddb": "SGDB",
    "alias": "STEAM",
    "local": "LOCAL",
}

STEAM_HEADER_URLS = (
    "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg",
    "https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg",
    "https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg",
    "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{app_id}/capsule_616x353.jpg",
)

KNOWN_TITLE_ALIASES: dict[str, tuple[tuple[str, ...], str]] = {
    "rocketleague": (("Rocket League",), "252950"),
    "fallguys": (("Fall Guys",), "1097150"),
    "csgo": (("Counter-Strike 2",), "730"),
    "cs2": (("Counter-Strike 2",), "730"),
    "counterstrike2": (("Counter-Strike 2",), "730"),
    "dota2": (("Dota 2",), "570"),
    "gtav": (("Grand Theft Auto V",), "271590"),
    "gta5": (("Grand Theft Auto V",), "271590"),
    "grandtheftautov": (("Grand Theft Auto V",), "271590"),
    "gtasa": (("Grand Theft Auto: San Andreas",), "12120"),
    "rdr2": (("Red Dead Redemption 2",), "1174180"),
    "pubg": (("PUBG: BATTLEGROUNDS",), "578080"),
    "tslgame": (("PUBG: BATTLEGROUNDS",), "578080"),
    "scpsl": (("SCP: Secret Laboratory",), "700330"),
    "scpsecretlaboratory": (("SCP: Secret Laboratory",), "700330"),
    "wallpaperengine": (("Wallpaper Engine",), "431960"),
    "wallpaper32": (("Wallpaper Engine",), "431960"),
    "wallpaper64": (("Wallpaper Engine",), "431960"),
    "soundpad": (("Soundpad",), "629520"),
    "garrysmod": (("Garry's Mod",), "4000"),
    "gmod": (("Garry's Mod",), "4000"),
    "rainbowsix": (("Tom Clancy's Rainbow Six Siege",), "359550"),
    "rainbowsixsiege": (("Tom Clancy's Rainbow Six Siege",), "359550"),
    "r6": (("Tom Clancy's Rainbow Six Siege",), "359550"),
    "r6s": (("Tom Clancy's Rainbow Six Siege",), "359550"),
    "apex": (("Apex Legends",), "1172470"),
    "r5apex": (("Apex Legends",), "1172470"),
    "apexlegends": (("Apex Legends",), "1172470"),
    "dbd": (("Dead by Daylight",), "381210"),
    "deadbydaylight": (("Dead by Daylight",), "381210"),
    "phasmophobia": (("Phasmophobia",), "739630"),
    "lethalcompany": (("Lethal Company",), "1966720"),
    "beamng": (("BeamNG.drive",), "284160"),
    "beamngdrive": (("BeamNG.drive",), "284160"),
    "ets2": (("Euro Truck Simulator 2",), "227300"),
    "ats": (("American Truck Simulator",), "270880"),
    "fh5": (("Forza Horizon 5",), "1551360"),
    "forzahorizon5": (("Forza Horizon 5",), "1551360"),
    "worldoftanks": (("World of Tanks",), "1407200"),
    "wot": (("World of Tanks",), "1407200"),
    "warthunder": (("War Thunder",), "236390"),
    "aces": (("War Thunder",), "236390"),
    "overwatch": (("Overwatch 2",), "2357570"),
    "overwatch2": (("Overwatch 2",), "2357570"),
    "warzone": (("Call of Duty: Warzone",), "1962663"),
    "stalcraft": (("STALCRAFT: X",), "1818450"),
    "valorant": (("Valorant",), ""),
    "valorantwin64shipping": (("Valorant",), ""),
    "leagueoflegends": (("League of Legends",), ""),
    "leagueclient": (("League of Legends",), ""),
    "fortnite": (("Fortnite",), ""),
    "fortniteclient": (("Fortnite",), ""),
    "minecraft": (("Minecraft",), ""),
    "minecraftlauncher": (("Minecraft",), ""),
    "genshinimpact": (("Genshin Impact",), ""),
    "genshin": (("Genshin Impact",), ""),
    "honkaistarrail": (("Honkai: Star Rail",), ""),
    "starrail": (("Honkai: Star Rail",), ""),
    "zenlesszonezero": (("Zenless Zone Zero",), ""),
    "wutheringwaves": (("Wuthering Waves",), ""),
    "escapefromtarkov": (("Escape from Tarkov",), ""),
    "eft": (("Escape from Tarkov",), ""),
    "roblox": (("Roblox",), ""),
    "robloxplayerbeta": (("Roblox",), ""),
    "worldofwarcraft": (("World of Warcraft",), ""),
    "hearthstone": (("Hearthstone",), ""),
    "osu": (("osu!",), ""),
    "sigame": (("SIGame", "Своя игра"), ""),
}

GENERIC_PARENT_DIRS = {
    "bin",
    "bin32",
    "bin64",
    "binaries",
    "win32",
    "win64",
    "windows",
    "windowsnoeditor",
    "x64",
    "x86",
    "x86_64",
    "game",
    "games",
    "steam",
    "steamapps",
    "common",
    "epic games",
    "riot games",
    "gog games",
    "gog galaxy",
    "ubisoft game launcher",
    "ea games",
    "origin games",
    "xboxgames",
    "content",
    "live",
    "release",
    "retail",
    "shipping",
    "client",
    "launcher",
    "engine",
    "data",
    "dist",
    "app",
    "application",
    "program files",
    "program files (x86)",
    "users",
    "desktop",
    "downloads",
    "repacks",
    "torrents",
    "игра",
    "игры",
}

NOISE_BRACKETS_RE = re.compile(r"(\[[^\]]*\]|\([^)]*\)|\{[^}]*\})")
EDITION_SUFFIX_RE = re.compile(
    r"\b("
    r"repack|fitgirl|dodi|empress|codex|plaza|skidrow|flt|tenoke|rune|gog|portable|"
    r"definitive edition|enhanced edition|complete edition|goty|game of the year|"
    r"deluxe edition|ultimate edition|gold edition|standard edition|special edition|"
    r"collector'?s edition|director'?s cut|remastered|anniversary edition|legacy edition|"
    r"v?\d+\.\d+(?:\.\d+)*|build\s*\d+|win64|win32|shipping|x86_64|x64|x86|dx11|dx12|vulkan|retail"
    r")\b.*$",
    re.IGNORECASE,
)
CAMEL_SPLIT_1_RE = re.compile(r"([a-zа-яё])([A-ZА-ЯЁ])")
CAMEL_SPLIT_2_RE = re.compile(r"([A-ZА-ЯЁ]+)([A-ZА-ЯЁ][a-zа-яё])")
DIGIT_SPLIT_1_RE = re.compile(r"([a-zA-Zа-яА-ЯёЁ])(\d)")
DIGIT_SPLIT_2_RE = re.compile(r"(\d)([a-zA-Zа-яА-ЯёЁ])")
TRADEMARK_RE = re.compile(r"[™®©]")
NON_SLUG_RE = re.compile(r"[^a-z0-9]+")
COMPACT_RE = re.compile(r"[^a-z0-9а-яё]+", re.IGNORECASE)
TOKEN_RE = re.compile(r"[a-z0-9а-яё]+", re.IGNORECASE)
CYRILLIC_RE = re.compile(r"[а-яё]", re.IGNORECASE)
WIKI_DISAMBIG_RE = re.compile(r"\s*\([^)]*\)\s*$")
STEAM_SUGGEST_BLOCK_RE = re.compile(r"<a\b[^>]*data-ds-appid=\"(\d+)\"[^>]*>(.*?)</a>", re.IGNORECASE | re.DOTALL)
STEAM_SUGGEST_NAME_RE = re.compile(r"class=\"match_name[^\"]*\"[^>]*>(.*?)</div>", re.IGNORECASE | re.DOTALL)
STEAM_SUGGEST_IMG_RE = re.compile(r"<img[^>]+src=\"([^\"]+)\"", re.IGNORECASE)
HTML_TAG_RE = re.compile(r"<[^>]+>")
GAME_DESC_WORDS = (
    "video game",
    "game",
    "shooter",
    "battle royale",
    "role-playing",
    "sandbox",
    "moba",
    "mmorpg",
    "simulation",
    "strategy",
    "platformer",
    "racing",
    "survival",
    "horror",
    "software",
    "application",
    "utility",
    "видеоигр",
    "компьютерная игра",
    "игра",
    "шутер",
    "телеигра",
    "викторин",
    "программ",
)


@dataclass
class CoverCandidate:
    title: str
    source: str
    urls: list[str]
    thumb_url: str = ""
    subtitle: str = ""
    score: float = 0.0
    app_id: str = ""


def has_pillow() -> bool:
    return Image is not None and ImageOps is not None


def target_cover_size() -> tuple[int, int]:
    if has_pillow():
        return (COVER_WIDTH, COVER_HEIGHT)
    return (NATIVE_COVER_WIDTH, NATIVE_COVER_HEIGHT)


def is_cover_displayable(path_str: str) -> bool:
    raw = str(path_str or "").strip()
    if not raw:
        return False
    try:
        path = Path(raw)
        if not path.is_file() or path.stat().st_size < MIN_IMAGE_BYTES:
            return False
    except OSError:
        return False
    allowed = IMAGE_EXTS_ALL if has_pillow() else IMAGE_EXTS_NATIVE
    return path.suffix.lower() in allowed


def detect_image_ext(data: bytes) -> str:
    if len(data) < 12:
        return ""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(b"BM"):
        return ".bmp"
    return ""


def _can_process_ext(ext: str) -> bool:
    low = ext.lower()
    if has_pillow():
        return low in IMAGE_EXTS_ALL
    if is_windows():
        return low in IMAGE_EXTS_PS
    return low in IMAGE_EXTS_NATIVE


def _split_camel_and_digits(text: str) -> str:
    step = CAMEL_SPLIT_2_RE.sub(r"\1 \2", text)
    step = CAMEL_SPLIT_1_RE.sub(r"\1 \2", step)
    step = DIGIT_SPLIT_1_RE.sub(r"\1 \2", step)
    step = DIGIT_SPLIT_2_RE.sub(r"\1 \2", step)
    return re.sub(r"\s+", " ", step).strip()


def _compact_key(text: str) -> str:
    return COMPACT_RE.sub("", TRADEMARK_RE.sub("", str(text or "")).lower())


def lookup_known_alias(name: str, exe_path: str = "") -> tuple[list[str], str]:
    keys = [_compact_key(name)]
    if exe_path:
        try:
            p = Path(exe_path)
            keys.append(_compact_key(p.stem))
        except OSError:
            pass
    for key in keys:
        if key and key in KNOWN_TITLE_ALIASES:
            titles, app_id = KNOWN_TITLE_ALIASES[key]
            return (list(titles), app_id)
    return ([], "")


def _extract_folder_hints(exe_path: str) -> list[str]:
    if not exe_path:
        return []
    hints: list[str] = []
    try:
        parents = list(Path(exe_path).parents)
    except OSError:
        return []
    for parent in parents[:4]:
        folder = parent.name.strip()
        if not folder or len(folder) < 2 or folder.endswith(":"):
            continue
        if folder.lower() in GENERIC_PARENT_DIRS:
            continue
        if folder.lower() not in {h.lower() for h in hints}:
            hints.append(folder)
        if len(hints) >= 2:
            break
    return hints


def _clean_query_variants(raw: str) -> list[str]:
    base = TRADEMARK_RE.sub("", str(raw or "")).replace("_", " ").strip()
    if "." in base and " " not in base and not base.lower().endswith(".drive"):
        base = base.replace(".", " ")
    base = re.sub(r"\s+", " ", base).strip()
    if not base:
        return []
    out: list[str] = []
    seen: set[str] = set()

    def push(val: str) -> None:
        cleaned = re.sub(r"\s+", " ", val).strip(" -–—:.")
        if len(cleaned) < 2:
            return
        low = cleaned.lower()
        if low not in seen:
            seen.add(low)
            out.append(cleaned)

    push(base)
    no_brackets = NOISE_BRACKETS_RE.sub(" ", base)
    push(no_brackets)
    no_edition = EDITION_SUFFIX_RE.sub("", no_brackets or base)
    push(no_edition)
    split_ver = _split_camel_and_digits(no_edition or no_brackets or base)
    push(split_ver)
    split_base = _split_camel_and_digits(base)
    push(split_base)
    if ":" in (no_edition or base):
        head = (no_edition or base).split(":", 1)[0].strip()
        if len(head) >= 4:
            push(head)
    return out


def build_title_queries(name: str, exe_path: str = "") -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    def add_all(items: list[str]) -> None:
        for item in items:
            low = item.lower()
            if low not in seen:
                seen.add(low)
                candidates.append(item)

    alias_titles, _ = lookup_known_alias(name, exe_path)
    add_all(alias_titles)
    add_all(_clean_query_variants(name))
    for folder in _extract_folder_hints(exe_path):
        folder_aliases, _ = lookup_known_alias(folder)
        add_all(folder_aliases)
        add_all(_clean_query_variants(folder))
    return candidates[:8]


def _tokenize(text: str) -> list[str]:
    cleaned = TRADEMARK_RE.sub("", text).lower()
    tokens = [t for t in TOKEN_RE.findall(cleaned) if t]
    if len(tokens) > 1 and tokens[0] in ("the", "a", "an"):
        tokens = tokens[1:]
    return tokens


def _score_title_match(query: str, candidate: str) -> float:
    cand_clean = WIKI_DISAMBIG_RE.sub("", str(candidate or "")).strip() or str(candidate or "")
    q_norm = " ".join(_tokenize(query))
    c_norm = " ".join(_tokenize(cand_clean))
    if not q_norm or not c_norm:
        return 0.0
    if q_norm == c_norm:
        return 1.0
    q_compact = COMPACT_RE.sub("", q_norm)
    c_compact = COMPACT_RE.sub("", c_norm)
    if q_compact and q_compact == c_compact:
        return 0.98
    q_set = set(q_norm.split())
    c_set = set(c_norm.split())
    overlap = len(q_set & c_set)
    score = 0.0
    if overlap > 0:
        union = len(q_set | c_set)
        jaccard = overlap / float(union)
        coverage = overlap / float(len(q_set))
        score = jaccard * 0.62 + coverage * 0.38
        if c_norm.startswith(q_norm + " ") or c_norm.startswith(q_norm + ":"):
            score = min(0.96, score + 0.14)
        if len(c_set) > len(q_set) + 4:
            score -= 0.15
    if q_compact and c_compact:
        if len(q_compact) >= 5 and (c_compact.startswith(q_compact) or q_compact in c_compact):
            ratio = len(q_compact) / float(max(len(c_compact), 1))
            score = max(score, 0.58 + ratio * 0.34)
        seq = SequenceMatcher(None, q_compact, c_compact).ratio()
        if seq >= 0.78:
            score = max(score, seq * 0.88)
    return max(0.0, min(1.0, score))


def pick_best_steam_match(query: str, items: list[dict[str, Any]]) -> dict[str, Any] | None:
    best_item: dict[str, Any] | None = None
    best_score = 0.0
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("name", "")).strip()
        if not title:
            continue
        score = _score_title_match(query, title)
        if score > best_score:
            best_score = score
            best_item = item
    if best_item is not None and best_score >= 0.50:
        return best_item
    return None


def make_cache_stem(game: dict[str, Any]) -> str:
    app_id = str(game.get("app_id", "")).strip()
    source = str(game.get("source", "")).strip().lower()
    if app_id.isdigit() and source in ("steam", "manual", ""):
        return f"steam_{app_id}"
    name = str(game.get("name", "")).strip().lower()
    cleaned = TRADEMARK_RE.sub("", name)
    slug = NON_SLUG_RE.sub("_", cleaned).strip("_")[:36] or "game"
    digest = hashlib.sha1(f"{source}:{app_id}:{cleaned}".encode("utf-8", errors="ignore")).hexdigest()[:10]
    return f"game_{slug}_{digest}"


def _make_ssl_context() -> ssl.SSLContext:
    try:
        return ssl.create_default_context()
    except Exception:
        return ssl._create_unverified_context()


def _http_get_bytes(
    url: str,
    max_bytes: int,
    timeout: float = REQUEST_TIMEOUT_SEC,
    extra_headers: dict[str, str] | None = None,
) -> bytes | None:
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if extra_headers:
        headers.update(extra_headers)
    req = Request(url, headers=headers)
    try:
        with urlopen(req, timeout=timeout, context=_make_ssl_context()) as resp:
            status = getattr(resp, "status", 200)
            if status and int(status) >= 400:
                return None
            chunks: list[bytes] = []
            total = 0
            while True:
                part = resp.read(65536)
                if not part:
                    break
                total += len(part)
                if total > max_bytes:
                    return None
                chunks.append(part)
            return b"".join(chunks)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        return None


def _convert_via_windows_powershell(src_path: Path, dst_path: Path, width: int, height: int) -> bool:
    if not is_windows():
        return False
    script = (
        "Add-Type -AssemblyName System.Drawing; "
        "$img = [System.Drawing.Image]::FromFile($env:ZETO_IMG_SRC); "
        "try { "
        f"$tw = {int(width)}; $th = {int(height)}; "
        "$scale = [Math]::Max($tw / [double]$img.Width, $th / [double]$img.Height); "
        "$sw = [int][Math]::Round($img.Width * $scale); "
        "$sh = [int][Math]::Round($img.Height * $scale); "
        "$ox = [int](($tw - $sw) / 2); "
        "$oy = [int](($th - $sh) / 2); "
        "$bmp = New-Object System.Drawing.Bitmap($tw, $th); "
        "$bmp.SetResolution(96, 96); "
        "try { "
        "$g = [System.Drawing.Graphics]::FromImage($bmp); "
        "try { "
        "$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic; "
        "$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality; "
        "$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality; "
        "$g.DrawImage($img, $ox, $oy, $sw, $sh); "
        "} finally { $g.Dispose() } "
        "$bmp.Save($env:ZETO_IMG_DST, [System.Drawing.Imaging.ImageFormat]::Png); "
        "} finally { $bmp.Dispose() } "
        "} finally { $img.Dispose() }"
    )
    env = dict(os.environ)
    env["ZETO_IMG_SRC"] = str(src_path)
    env["ZETO_IMG_DST"] = str(dst_path)
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
            env=env,
            capture_output=True,
            timeout=14,
            creationflags=0x08000000,
        )
        return proc.returncode == 0 and dst_path.is_file() and dst_path.stat().st_size >= MIN_IMAGE_BYTES
    except (OSError, subprocess.SubprocessError):
        return False


def _save_normalized_image(
    cache_dir: Path,
    stem: str,
    raw: bytes,
    raw_ext: str,
    size: tuple[int, int] | None = None,
) -> Path | None:
    if not _can_process_ext(raw_ext):
        return None
    tw, th = size if size is not None else target_cover_size()
    cache_dir.mkdir(parents=True, exist_ok=True)
    stamp = f"{os.getpid()}_{threading.get_ident()}"
    if has_pillow() and Image is not None and ImageOps is not None:
        tmp_out = cache_dir / f".{stem}_{stamp}.tmp"
        final_out = cache_dir / f"{stem}.jpg"
        try:
            with Image.open(io.BytesIO(raw)) as img:
                resample = getattr(Image, "Resampling", Image).LANCZOS
                fitted = ImageOps.fit(img.convert("RGB"), (tw, th), method=resample)
                fitted.save(tmp_out, format="JPEG", quality=88, optimize=True)
            os.replace(tmp_out, final_out)
            return final_out
        except Exception:
            try:
                tmp_out.unlink(missing_ok=True)
            except OSError:
                pass
            return None

    if is_windows() and raw_ext.lower() in IMAGE_EXTS_PS:
        tmp_in = cache_dir / f".{stem}_{stamp}_in{raw_ext.lower()}"
        tmp_png = cache_dir / f".{stem}_{stamp}_out.png"
        final_png = cache_dir / f"{stem}.png"
        try:
            tmp_in.write_bytes(raw)
            if _convert_via_windows_powershell(tmp_in, tmp_png, tw, th):
                os.replace(tmp_png, final_png)
                return final_png
        except OSError:
            pass
        finally:
            try:
                tmp_in.unlink(missing_ok=True)
                tmp_png.unlink(missing_ok=True)
            except OSError:
                pass
        if raw_ext.lower() not in IMAGE_EXTS_NATIVE:
            return None

    if raw_ext.lower() not in IMAGE_EXTS_NATIVE:
        return None
    tmp_raw = cache_dir / f".{stem}_{stamp}.tmp"
    final_raw = cache_dir / f"{stem}{raw_ext.lower()}"
    try:
        tmp_raw.write_bytes(raw)
        os.replace(tmp_raw, final_raw)
        return final_raw
    except OSError:
        try:
            tmp_raw.unlink(missing_ok=True)
        except OSError:
            pass
        return None


def _convert_local_file_to_cache(cache_dir: Path, stem: str, src_path: Path, size: tuple[int, int] | None = None) -> Path | None:
    try:
        if not src_path.is_file():
            return None
        file_size = src_path.stat().st_size
        if file_size < MIN_IMAGE_BYTES or file_size > MAX_IMAGE_BYTES * 2:
            return None
        raw = src_path.read_bytes()
    except OSError:
        return None
    ext = detect_image_ext(raw) or src_path.suffix.lower()
    if not ext:
        return None
    return _save_normalized_image(cache_dir, stem, raw, ext, size=size)


def _find_local_steam_cover_file(app_id: str) -> Path | None:
    if not is_windows() or not app_id or not app_id.isdigit():
        return None
    try:
        from .scanner import _find_steam_cover, _find_steam_roots

        found = _find_steam_cover(_find_steam_roots(), app_id)
        if found:
            path = Path(found)
            if path.is_file():
                return path
    except Exception:
        return None
    return None


def _parse_steam_suggest_html(body: str, query: str) -> list[CoverCandidate]:
    results: list[CoverCandidate] = []
    seen_ids: set[str] = set()
    for match in STEAM_SUGGEST_BLOCK_RE.finditer(body):
        app_id = match.group(1).strip()
        if not app_id or app_id in seen_ids:
            continue
        seen_ids.add(app_id)
        inner = match.group(2)
        name_m = STEAM_SUGGEST_NAME_RE.search(inner)
        if not name_m:
            continue
        title = html.unescape(HTML_TAG_RE.sub("", name_m.group(1))).strip()
        if not title:
            continue
        urls = [tpl.format(app_id=app_id) for tpl in STEAM_HEADER_URLS]
        thumb = ""
        img_m = STEAM_SUGGEST_IMG_RE.search(inner)
        if img_m:
            thumb = html.unescape(img_m.group(1)).strip()
            if thumb.startswith(("https://", "http://")):
                urls.append(thumb)
        results.append(
            CoverCandidate(
                title=title,
                source="steam_suggest",
                urls=urls,
                thumb_url=urls[0],
                subtitle=f"Steam App {app_id}",
                score=_score_title_match(query, title),
                app_id=app_id,
            )
        )
    return results


def _search_steam_store_candidates(query: str, lang: str = "english", cc: str = "US") -> list[CoverCandidate]:
    url = f"https://store.steampowered.com/api/storesearch/?term={quote_plus(query)}&l={lang}&cc={cc}"
    raw = _http_get_bytes(url, MAX_JSON_BYTES)
    if not raw:
        return []
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return []
    items = payload.get("items")
    if not isinstance(items, list):
        return []
    results: list[CoverCandidate] = []
    for item in items[:10]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("name", "")).strip()
        if not title:
            continue
        app_id = str(item.get("id", "")).strip()
        urls: list[str] = []
        if app_id.isdigit():
            urls.extend(tpl.format(app_id=app_id) for tpl in STEAM_HEADER_URLS)
        tiny = str(item.get("tiny_image", "")).strip()
        if tiny.startswith(("https://", "http://")):
            urls.append(tiny)
        if not urls:
            continue
        kind = str(item.get("type", "app")).strip()
        sub = f"Steam App {app_id}" if app_id.isdigit() else f"Steam ({kind})"
        results.append(
            CoverCandidate(
                title=title,
                source="steam",
                urls=urls,
                thumb_url=urls[0],
                subtitle=sub,
                score=_score_title_match(query, title) + 0.03,
                app_id=app_id if app_id.isdigit() else "",
            )
        )
    return results


def _search_steam_suggest_candidates(query: str, lang: str = "english", cc: str = "US") -> list[CoverCandidate]:
    url = f"https://store.steampowered.com/search/suggest?term={quote_plus(query)}&f=games&cc={cc}&realm=1&l={lang}&use_search_spellcheck=1"
    raw = _http_get_bytes(url, MAX_JSON_BYTES)
    if not raw:
        return []
    return _parse_steam_suggest_html(raw.decode("utf-8", errors="replace"), query)


def _search_cheapshark_candidates(query: str) -> list[CoverCandidate]:
    url = f"https://www.cheapshark.com/api/1.0/games?title={quote_plus(query)}&limit=10"
    raw = _http_get_bytes(url, MAX_JSON_BYTES)
    if not raw:
        return []
    try:
        items = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return []
    if not isinstance(items, list):
        return []
    results: list[CoverCandidate] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("external", "")).strip()
        if not title:
            continue
        app_id = str(item.get("steamAppID") or "").strip()
        urls: list[str] = []
        if app_id.isdigit():
            urls.extend(tpl.format(app_id=app_id) for tpl in STEAM_HEADER_URLS)
        thumb = str(item.get("thumb") or "").strip()
        if thumb.startswith(("https://", "http://")):
            if "capsule_sm_120" not in thumb or not urls:
                urls.append(thumb)
        if not urls:
            continue
        sub = f"Steam App {app_id} (через CheapShark)" if app_id.isdigit() else "CheapShark"
        results.append(
            CoverCandidate(
                title=title,
                source="cheapshark",
                urls=urls,
                thumb_url=urls[0],
                subtitle=sub,
                score=_score_title_match(query, title),
                app_id=app_id if app_id.isdigit() else "",
            )
        )
    return results


def _search_wikipedia_candidates(query: str, lang: str = "en", add_game_hint: bool = True) -> list[CoverCandidate]:
    term = query
    if add_game_hint:
        low = query.lower()
        if lang == "ru" and "игр" not in low:
            term = f"{query} игра"
        elif lang == "en" and "game" not in low:
            term = f"{query} video game"
    url = (
        f"https://{lang}.wikipedia.org/w/api.php"
        f"?action=query&format=json&formatversion=2&generator=search&gsrnamespace=0&gsrlimit=6"
        f"&gsrsearch={quote_plus(term)}&prop=pageimages|description&piprop=thumbnail|original"
        f"&pithumbsize=640&pilimit=max&redirects=1"
    )
    raw = _http_get_bytes(url, MAX_JSON_BYTES, extra_headers={"Accept": "application/json"})
    if not raw:
        return []
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return []
    pages = payload.get("query", {}).get("pages")
    if not isinstance(pages, list):
        return []
    pages_sorted = sorted((p for p in pages if isinstance(p, dict)), key=lambda p: int(p.get("index", 99)))
    results: list[CoverCandidate] = []
    for page in pages_sorted:
        title = str(page.get("title", "")).strip()
        if not title:
            continue
        thumb_obj = page.get("thumbnail") if isinstance(page.get("thumbnail"), dict) else {}
        orig_obj = page.get("original") if isinstance(page.get("original"), dict) else {}
        urls: list[str] = []
        dims = ""
        is_landscape = False
        for obj in (thumb_obj, orig_obj):
            src = str(obj.get("source", "")).strip()
            if not src.startswith(("https://", "http://")):
                continue
            low_path = urlparse(src).path.lower()
            if low_path.endswith(".svg") or "flag_of_" in low_path or "commons-logo" in low_path:
                continue
            if not has_pillow() and low_path.endswith(".webp"):
                continue
            if src not in urls:
                urls.append(src)
            if not dims and obj.get("width") and obj.get("height"):
                ow = int(obj["width"])
                oh = int(obj["height"])
                dims = f"{ow}x{oh}"
                is_landscape = ow >= oh
        if not urls:
            continue
        desc = str(page.get("description", "")).strip()
        desc_low = f"{title} {desc}".lower()
        base_score = _score_title_match(query, title)
        if any(word in desc_low for word in GAME_DESC_WORDS):
            base_score = min(0.95, base_score + 0.08)
        else:
            base_score = max(0.0, base_score - 0.14)
        if is_landscape:
            base_score = min(0.97, base_score + 0.04)
        sub_parts = [f"Wikipedia ({lang.upper()})"]
        if dims:
            sub_parts.append(dims)
        if desc:
            sub_parts.append(desc[:42])
        results.append(
            CoverCandidate(
                title=title,
                source="wikipedia",
                urls=urls,
                thumb_url=urls[0],
                subtitle=" · ".join(sub_parts),
                score=base_score,
            )
        )
    return results


def _search_steamgriddb_candidates(query: str, api_key: str) -> list[CoverCandidate]:
    token = str(api_key or "").strip()
    if not token:
        return []
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    search_url = f"https://www.steamgriddb.com/api/v2/search/autocomplete/{quote(query, safe='')}"
    raw = _http_get_bytes(search_url, MAX_JSON_BYTES, extra_headers=headers)
    if not raw:
        return []
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return []
    games = payload.get("data")
    if not payload.get("success") or not isinstance(games, list):
        return []
    results: list[CoverCandidate] = []
    for entry in games[:4]:
        if not isinstance(entry, dict):
            continue
        sgdb_id = entry.get("id")
        title = str(entry.get("name", "")).strip()
        if not sgdb_id or not title:
            continue
        base_score = _score_title_match(query, title) + 0.05
        endpoints = (
            (f"https://www.steamgriddb.com/api/v2/grids/game/{sgdb_id}?dimensions=460x215,920x430&types=static", "Grid"),
            (f"https://www.steamgriddb.com/api/v2/heroes/game/{sgdb_id}?types=static", "Hero"),
        )
        added_for_game = 0
        for art_url, kind in endpoints:
            if added_for_game >= 4:
                break
            art_raw = _http_get_bytes(art_url, MAX_JSON_BYTES, extra_headers=headers)
            if not art_raw:
                continue
            try:
                art_payload = json.loads(art_raw.decode("utf-8", errors="replace"))
            except ValueError:
                continue
            arts = art_payload.get("data")
            if not isinstance(arts, list):
                continue
            for art in arts[:3]:
                if not isinstance(art, dict):
                    continue
                full_u = str(art.get("url", "")).strip()
                thumb_u = str(art.get("thumb", "")).strip()
                urls = [u for u in (full_u, thumb_u) if u.startswith(("https://", "http://"))]
                if not urls:
                    continue
                aw = art.get("width")
                ah = art.get("height")
                dim = f" {aw}x{ah}" if aw and ah else ""
                results.append(
                    CoverCandidate(
                        title=title,
                        source="steamgriddb",
                        urls=urls,
                        thumb_url=thumb_u or full_u,
                        subtitle=f"SteamGridDB {kind}{dim}",
                        score=min(1.0, base_score),
                    )
                )
                added_for_game += 1
                if added_for_game >= 4:
                    break
    return results


def _dedupe_candidates(items: list[CoverCandidate], limit: int = 24) -> list[CoverCandidate]:
    seen_keys: set[str] = set()
    ordered = sorted(items, key=lambda c: c.score, reverse=True)
    unique: list[CoverCandidate] = []
    for cand in ordered:
        if cand.app_id and cand.source in ("steam", "steam_suggest", "cheapshark", "alias"):
            key = f"steam:{cand.app_id}"
        else:
            key = f"{cand.source}:{cand.urls[0] if cand.urls else cand.title.lower()}"
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique.append(cand)
        if len(unique) >= limit:
            break
    return unique


class CoverCacheManager:
    def __init__(self, db: Database, cache_dir: Path | None = None) -> None:
        self.db = db
        self.cache_dir = Path(cache_dir) if cache_dir is not None else get_default_cache_dir()
        self._index_path = self.cache_dir / "index.json"
        self._enabled = self.db.get_bool_setting("fetch_covers_online", True)
        self._paused = False
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._queue: deque[tuple[int, bool, Callable[[int, str, bool], None] | None]] = deque()
        self._queued_ids: set[int] = set()
        self._inflight_ids: set[int] = set()
        self._workers: list[threading.Thread] = []
        self._stop_event = threading.Event()
        self._listeners: list[Callable[[int, str], None]] = []
        self._misses: dict[str, float] = {}
        self._index_loaded = False
        self._generation = 0

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused

    def get_steamgriddb_key(self) -> str:
        return str(self.db.get_setting("steamgriddb_api_key", "") or "").strip()

    def set_steamgriddb_key(self, key: str) -> None:
        self.db.set_setting("steamgriddb_api_key", str(key or "").strip())

    def add_listener(self, callback: Callable[[int, str], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[int, str], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def _notify_listeners(self, game_id: int, saved_path: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb(game_id, saved_path)
            except Exception:
                continue

    def set_enabled(self, flag: bool) -> None:
        enabled = bool(flag)
        self.db.set_setting("fetch_covers_online", enabled)
        with self._cond:
            self._enabled = enabled
            if not enabled:
                self._queue.clear()
                self._queued_ids.clear()
            self._cond.notify_all()

    def set_paused(self, flag: bool) -> None:
        with self._cond:
            self._paused = bool(flag)
            self._cond.notify_all()

    def stop(self) -> None:
        self._stop_event.set()
        with self._cond:
            self._queue.clear()
            self._queued_ids.clear()
            self._cond.notify_all()

    def pending_count(self) -> int:
        with self._lock:
            return len(self._queued_ids) + len(self._inflight_ids)

    def is_cached_cover(self, path_str: str) -> bool:
        raw = str(path_str or "").strip()
        if not raw:
            return False
        try:
            target = Path(raw).resolve()
            root = self.cache_dir.resolve()
            return root in target.parents
        except OSError:
            return False

    def get_cache_stats(self) -> tuple[int, int]:
        if not self.cache_dir.is_dir():
            return (0, 0)
        count = 0
        total_bytes = 0
        try:
            for entry in self.cache_dir.iterdir():
                if entry.is_file() and entry.suffix.lower() in IMAGE_EXTS_ALL and not entry.name.startswith("."):
                    count += 1
                    try:
                        total_bytes += entry.stat().st_size
                    except OSError:
                        continue
        except OSError:
            pass
        return (count, total_bytes)

    def reset_misses(self) -> None:
        with self._lock:
            self._misses.clear()
            self._index_loaded = True
            try:
                self._index_path.unlink(missing_ok=True)
            except OSError:
                pass

    def clear_cache(self) -> tuple[int, int]:
        with self._lock:
            self._generation += 1
            self._queue.clear()
            self._queued_ids.clear()
            self._misses.clear()
            self._index_loaded = True
        removed = 0
        freed = 0
        if self.cache_dir.is_dir():
            try:
                for entry in list(self.cache_dir.iterdir()):
                    if not entry.is_file():
                        continue
                    try:
                        size = entry.stat().st_size
                        entry.unlink()
                        if entry.suffix.lower() in IMAGE_EXTS_ALL:
                            removed += 1
                            freed += size
                    except OSError:
                        continue
            except OSError:
                pass
        for game in self.db.list_games():
            if self.is_cached_cover(game.get("cover_path", "")):
                self.db.update_game(int(game["id"]), {"cover_path": ""})
        return (removed, freed)

    def _ensure_index_loaded(self) -> None:
        if self._index_loaded:
            return
        self._index_loaded = True
        if not self._index_path.is_file():
            return
        try:
            payload = json.loads(self._index_path.read_text(encoding="utf-8"))
            if int(payload.get("version", 1)) < INDEX_VERSION:
                self._misses = {}
                try:
                    self._index_path.unlink(missing_ok=True)
                except OSError:
                    pass
                return
            raw_misses = payload.get("misses", {})
            if isinstance(raw_misses, dict):
                now = time.time()
                self._misses = {
                    str(k): float(v)
                    for k, v in raw_misses.items()
                    if isinstance(v, (int, float)) and (now - float(v)) < MISS_TTL_SEC
                }
        except (OSError, ValueError, TypeError):
            self._misses = {}

    def _save_index(self) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_dir / f".index_{os.getpid()}_{threading.get_ident()}.tmp"
            tmp.write_text(json.dumps({"version": INDEX_VERSION, "misses": self._misses}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self._index_path)
        except OSError:
            pass

    def _is_recent_miss(self, stem: str) -> bool:
        with self._lock:
            self._ensure_index_loaded()
            ts = self._misses.get(stem)
            if ts is None:
                return False
            if (time.time() - ts) >= MISS_TTL_SEC:
                self._misses.pop(stem, None)
                return False
            return True

    def _record_miss(self, stem: str) -> None:
        with self._lock:
            self._ensure_index_loaded()
            self._misses[stem] = time.time()
            self._save_index()

    def _clear_miss(self, stem: str) -> None:
        with self._lock:
            self._ensure_index_loaded()
            if stem in self._misses:
                self._misses.pop(stem, None)
                self._save_index()

    def _cleanup_siblings(self, stem: str, keep_path: Path) -> None:
        for other_ext in IMAGE_EXTS_ALL:
            sibling = self.cache_dir / f"{stem}{other_ext}"
            if sibling != keep_path and sibling.is_file():
                try:
                    sibling.unlink()
                except OSError:
                    pass

    def find_cached_file(self, stem: str) -> Path | None:
        if not self.cache_dir.is_dir():
            return None
        preferred = IMAGE_EXTS_ALL if has_pillow() else IMAGE_EXTS_NATIVE
        for ext in preferred:
            candidate = self.cache_dir / f"{stem}{ext}"
            try:
                if candidate.is_file() and candidate.stat().st_size >= MIN_IMAGE_BYTES:
                    return candidate
            except OSError:
                continue
        if not has_pillow():
            for ext in IMAGE_EXTS_ALL:
                candidate = self.cache_dir / f"{stem}{ext}"
                try:
                    if not (candidate.is_file() and candidate.stat().st_size >= MIN_IMAGE_BYTES):
                        continue
                except OSError:
                    continue
                if is_windows() and ext in IMAGE_EXTS_PS:
                    tw, th = target_cover_size()
                    tmp_png = self.cache_dir / f".{stem}_{threading.get_ident()}_conv.png"
                    final_png = self.cache_dir / f"{stem}.png"
                    if _convert_via_windows_powershell(candidate, tmp_png, tw, th):
                        try:
                            os.replace(tmp_png, final_png)
                            return final_png
                        except OSError:
                            pass
                    try:
                        tmp_png.unlink(missing_ok=True)
                    except OSError:
                        pass
                return candidate
        return None

    def enqueue_game(
        self,
        game_id: int,
        force: bool = False,
        allow_when_disabled: bool = False,
        on_done: Callable[[int, str, bool], None] | None = None,
    ) -> bool:
        if self._stop_event.is_set():
            return False
        gid = int(game_id)
        with self._cond:
            if not self._enabled and not allow_when_disabled:
                return False
            if gid in self._queued_ids or gid in self._inflight_ids:
                return False
            self._queued_ids.add(gid)
            self._queue.append((gid, bool(force), on_done))
            self._ensure_worker_locked()
            self._cond.notify()
            return True

    def enqueue_missing(self, games: list[dict[str, Any]] | None = None, reset_misses: bool = False) -> int:
        if self._stop_event.is_set() or not self.enabled:
            return 0
        if reset_misses:
            self.reset_misses()
        items = games if games is not None else self.db.list_games()
        local_first: list[dict[str, Any]] = []
        remote_next: list[dict[str, Any]] = []
        for game in items:
            existing = str(game.get("cover_path", "")).strip()
            if is_cover_displayable(existing):
                continue
            if existing and Path(existing).is_file():
                local_first.append(game)
            else:
                stem = make_cache_stem(game)
                if not reset_misses and self._is_recent_miss(stem):
                    continue
                remote_next.append(game)
        queued = 0
        for game in (*local_first, *remote_next):
            if self.enqueue_game(int(game["id"]), force=reset_misses):
                queued += 1
        return queued

    def _ensure_worker_locked(self) -> None:
        self._workers = [w for w in self._workers if w.is_alive()]
        needed = min(MAX_WORKERS, len(self._queue))
        while len(self._workers) < needed:
            idx = len(self._workers) + 1
            worker = threading.Thread(target=self._worker_loop, name=f"zeto-cover-fetcher-{idx}", daemon=True)
            self._workers.append(worker)
            worker.start()

    def _worker_loop(self) -> None:
        me = threading.current_thread()
        try:
            while not self._stop_event.is_set():
                with self._cond:
                    while not self._stop_event.is_set() and (not self._queue or self._paused):
                        wait_sec = 0.8 if self._paused and self._queue else IDLE_EXIT_SEC
                        self._cond.wait(timeout=wait_sec)
                        if not self._queue:
                            return
                        if not self._enabled and all(cb is None for _, _, cb in self._queue):
                            self._queue.clear()
                            self._queued_ids.clear()
                            return
                    if self._stop_event.is_set():
                        return
                    gid, force, on_done = self._queue.popleft()
                    self._queued_ids.discard(gid)
                    self._inflight_ids.add(gid)

                with self._lock:
                    gen = self._generation
                saved_str = ""
                found = False
                try:
                    saved = self.fetch_for_game(gid, force=force, expected_gen=gen)
                    if saved is not None:
                        saved_str = str(saved)
                        found = True
                except Exception:
                    saved_str = ""
                    found = False
                finally:
                    with self._lock:
                        self._inflight_ids.discard(gid)

                if found and not self._stop_event.is_set():
                    self._notify_listeners(gid, saved_str)
                if on_done is not None and not self._stop_event.is_set():
                    try:
                        on_done(gid, saved_str, found)
                    except Exception:
                        pass
        finally:
            with self._lock:
                self._workers = [w for w in self._workers if w is not me and w.is_alive()]

    def _download_from_urls(self, urls: list[str]) -> tuple[bytes, str] | None:
        seen: set[str] = set()
        for url in urls:
            clean_url = str(url or "").strip()
            if not clean_url or clean_url in seen or self._stop_event.is_set():
                continue
            seen.add(clean_url)
            raw = _http_get_bytes(clean_url, MAX_IMAGE_BYTES)
            if not raw or len(raw) < MIN_IMAGE_BYTES:
                continue
            ext = detect_image_ext(raw)
            if ext and _can_process_ext(ext):
                return (raw, ext)
        return None

    def search_candidates(self, query: str, source: str = "all", limit: int = 24) -> list[CoverCandidate]:
        cleaned = re.sub(r"\s+", " ", str(query or "")).strip()
        if not cleaned:
            return []
        queries = build_title_queries(cleaned)
        if not queries:
            queries = [cleaned]
        primary_q = queries[0]
        src = str(source or "all").strip().lower()
        found: list[CoverCandidate] = []

        if src in ("all", "steam"):
            alias_titles, alias_app_id = lookup_known_alias(cleaned)
            if alias_app_id:
                label = alias_titles[0] if alias_titles else cleaned
                urls = [tpl.format(app_id=alias_app_id) for tpl in STEAM_HEADER_URLS]
                found.append(
                    CoverCandidate(
                        title=label,
                        source="alias",
                        urls=urls,
                        thumb_url=urls[0],
                        subtitle=f"Steam App {alias_app_id}",
                        score=1.0,
                        app_id=alias_app_id,
                    )
                )

        if src in ("all", "steamgriddb"):
            sgdb_key = self.get_steamgriddb_key()
            if sgdb_key:
                found.extend(_search_steamgriddb_candidates(primary_q, sgdb_key))

        if src in ("all", "steam"):
            for q in queries[:2]:
                if self._stop_event.is_set():
                    break
                found.extend(_search_steam_store_candidates(q, lang="english", cc="US"))
                found.extend(_search_steam_suggest_candidates(q, lang="english", cc="US"))
                if CYRILLIC_RE.search(q):
                    found.extend(_search_steam_store_candidates(q, lang="russian", cc="KZ"))

        if src in ("all", "cheapshark") and not self._stop_event.is_set():
            found.extend(_search_cheapshark_candidates(primary_q))

        if src in ("all", "wikipedia") and not self._stop_event.is_set():
            if CYRILLIC_RE.search(primary_q):
                found.extend(_search_wikipedia_candidates(primary_q, lang="ru", add_game_hint=True))
                found.extend(_search_wikipedia_candidates(primary_q, lang="ru", add_game_hint=False))
            else:
                found.extend(_search_wikipedia_candidates(primary_q, lang="en", add_game_hint=True))
                if not found:
                    found.extend(_search_wikipedia_candidates(primary_q, lang="en", add_game_hint=False))
            for alt_q in queries[1:3]:
                if CYRILLIC_RE.search(alt_q) and not self._stop_event.is_set():
                    found.extend(_search_wikipedia_candidates(alt_q, lang="ru", add_game_hint=True))

        return _dedupe_candidates(found, limit=limit)

    def download_preview_file(self, urls: list[str], preview_size: tuple[int, int] = (348, 128)) -> Path | None:
        result = self._download_from_urls(urls)
        if result is None:
            return None
        raw, ext = result
        stamp = f".preview_{os.getpid()}_{threading.get_ident()}"
        return _save_normalized_image(self.cache_dir, stamp, raw, ext, size=preview_size)

    def _commit_bytes_for_game(self, game_id: int, stem: str, raw: bytes, ext: str) -> Path | None:
        saved = _save_normalized_image(self.cache_dir, stem, raw, ext)
        if saved is None:
            return None
        self._cleanup_siblings(stem, saved)
        self._clear_miss(stem)
        self.db.update_game(int(game_id), {"cover_path": str(saved)})
        self._notify_listeners(int(game_id), str(saved))
        return saved

    def save_cover_from_urls(self, game_id: int, urls: list[str], app_id: str = "") -> Path | None:
        game = self.db.get_game(int(game_id))
        if not game:
            return None
        result = self._download_from_urls(urls)
        if result is None:
            return None
        raw, ext = result
        stem = f"steam_{app_id}" if app_id and app_id.isdigit() else make_cache_stem(game)
        orig_stem = make_cache_stem(game)
        saved = self._commit_bytes_for_game(int(game_id), stem, raw, ext)
        if saved is not None and orig_stem != stem:
            self._clear_miss(orig_stem)
        return saved

    def import_local_cover(self, game_id: int, file_path: str | Path) -> Path | None:
        game = self.db.get_game(int(game_id))
        if not game:
            return None
        src = Path(file_path)
        stem = make_cache_stem(game)
        saved = _convert_local_file_to_cache(self.cache_dir, stem, src)
        if saved is None:
            return None
        self._cleanup_siblings(stem, saved)
        self._clear_miss(stem)
        self.db.update_game(int(game_id), {"cover_path": str(saved)})
        self._notify_listeners(int(game_id), str(saved))
        return saved

    def _search_steam_urls(self, name: str) -> tuple[str, list[str]]:
        for query in build_title_queries(name):
            if self._stop_event.is_set():
                return ("", [])
            url = f"https://store.steampowered.com/api/storesearch/?term={quote_plus(query)}&l=english&cc=US"
            raw = _http_get_bytes(url, MAX_JSON_BYTES)
            if not raw:
                continue
            try:
                payload = json.loads(raw.decode("utf-8", errors="replace"))
            except ValueError:
                continue
            items = payload.get("items")
            if not isinstance(items, list) or not items:
                continue
            match = pick_best_steam_match(query, items)
            if not match:
                continue
            found_id = str(match.get("id", "")).strip()
            urls: list[str] = []
            if found_id.isdigit():
                urls.extend(tpl.format(app_id=found_id) for tpl in STEAM_HEADER_URLS)
            tiny = str(match.get("tiny_image", "")).strip()
            if tiny.startswith(("https://", "http://")):
                urls.append(tiny)
            if urls:
                return (found_id, urls)
        return ("", [])

    def _find_best_online_result(self, game: dict[str, Any], force: bool) -> tuple[str, tuple[bytes, str] | None, Path | None]:
        name = str(game.get("name", "")).strip()
        exe_path = str(game.get("exe_path", "")).strip()
        app_id = str(game.get("app_id", "")).strip()
        source = str(game.get("source", "")).strip().lower()
        stem = make_cache_stem(game)

        direct_ids: list[str] = []
        if app_id.isdigit() and source in ("steam", "manual", ""):
            direct_ids.append(app_id)
        _, alias_app_id = lookup_known_alias(name, exe_path)
        if alias_app_id and alias_app_id not in direct_ids:
            direct_ids.append(alias_app_id)

        for did in direct_ids:
            urls = [tpl.format(app_id=did) for tpl in STEAM_HEADER_URLS]
            downloaded = self._download_from_urls(urls)
            if downloaded is not None:
                return (f"steam_{did}", downloaded, None)

        queries = build_title_queries(name, exe_path)
        if not queries:
            return (stem, None, None)

        sgdb_key = self.get_steamgriddb_key()
        if sgdb_key:
            for q in queries[:2]:
                sgdb_cands = [c for c in _search_steamgriddb_candidates(q, sgdb_key) if c.score >= 0.55]
                sgdb_cands.sort(key=lambda c: c.score, reverse=True)
                for cand in sgdb_cands[:3]:
                    downloaded = self._download_from_urls(cand.urls)
                    if downloaded is not None:
                        return (stem, downloaded, None)

        steam_found_id, steam_urls = self._search_steam_urls(queries[0])
        if not steam_urls and len(queries) > 1:
            for alt_q in queries[1:3]:
                steam_found_id, steam_urls = self._search_steam_urls(alt_q)
                if steam_urls:
                    break
        if steam_urls:
            resolved_stem = f"steam_{steam_found_id}" if steam_found_id.isdigit() else stem
            if steam_found_id.isdigit() and not force:
                alt_cached = self.find_cached_file(resolved_stem)
                if alt_cached is not None and is_cover_displayable(str(alt_cached)):
                    return (resolved_stem, None, alt_cached)
            downloaded = self._download_from_urls(steam_urls)
            if downloaded is not None:
                return (resolved_stem, downloaded, None)

        for q in queries[:2]:
            sugg = [c for c in _search_steam_suggest_candidates(q) if c.score >= 0.50]
            sugg.sort(key=lambda c: c.score, reverse=True)
            for cand in sugg[:2]:
                resolved_stem = f"steam_{cand.app_id}" if cand.app_id else stem
                downloaded = self._download_from_urls(cand.urls)
                if downloaded is not None:
                    return (resolved_stem, downloaded, None)

        for q in queries[:2]:
            cs_cands = [c for c in _search_cheapshark_candidates(q) if c.score >= 0.55]
            cs_cands.sort(key=lambda c: c.score, reverse=True)
            for cand in cs_cands[:2]:
                resolved_stem = f"steam_{cand.app_id}" if cand.app_id else stem
                downloaded = self._download_from_urls(cand.urls)
                if downloaded is not None:
                    return (resolved_stem, downloaded, None)

        for q in queries[:3]:
            langs = ("ru", "en") if CYRILLIC_RE.search(q) else ("en",)
            for lang in langs:
                wiki_cands = [c for c in _search_wikipedia_candidates(q, lang=lang, add_game_hint=True) if c.score >= 0.50]
                wiki_cands.sort(key=lambda c: c.score, reverse=True)
                for cand in wiki_cands[:2]:
                    downloaded = self._download_from_urls(cand.urls)
                    if downloaded is not None:
                        return (stem, downloaded, None)

        return (stem, None, None)

    def fetch_for_game(self, game_id: int, force: bool = False, expected_gen: int | None = None) -> Path | None:
        game = self.db.get_game(game_id)
        if not game:
            return None
        original_cover = str(game.get("cover_path", "")).strip()
        if not force and is_cover_displayable(original_cover):
            return Path(original_cover)

        stem = make_cache_stem(game)
        if not force:
            cached = self.find_cached_file(stem)
            if cached is not None and is_cover_displayable(str(cached)):
                self._apply_cover_if_unchanged(game_id, original_cover, cached)
                return cached

        if original_cover and not is_cover_displayable(original_cover):
            src_local = Path(original_cover)
            if src_local.is_file() and not self.is_cached_cover(original_cover):
                converted = _convert_local_file_to_cache(self.cache_dir, stem, src_local)
                if converted is not None:
                    self._cleanup_siblings(stem, converted)
                    self._clear_miss(stem)
                    self._apply_cover_if_unchanged(game_id, original_cover, converted)
                    return converted

        app_id = str(game.get("app_id", "")).strip()
        source = str(game.get("source", "")).strip().lower()
        if not force and app_id.isdigit() and source in ("steam", "manual", ""):
            local_steam = _find_local_steam_cover_file(app_id)
            if local_steam is not None:
                converted = _convert_local_file_to_cache(self.cache_dir, stem, local_steam)
                if converted is not None:
                    self._cleanup_siblings(stem, converted)
                    self._clear_miss(stem)
                    self._apply_cover_if_unchanged(game_id, original_cover, converted)
                    return converted

        if not force and self._is_recent_miss(stem):
            return None

        resolved_stem, result, alt_cached = self._find_best_online_result(game, force)
        if alt_cached is not None:
            self._clear_miss(stem)
            self._apply_cover_if_unchanged(game_id, original_cover, alt_cached)
            return alt_cached
        if result is None:
            self._record_miss(stem)
            return None

        if self._stop_event.is_set():
            return None
        if expected_gen is not None:
            with self._lock:
                if expected_gen != self._generation:
                    return None
        raw, ext = result
        saved = _save_normalized_image(self.cache_dir, resolved_stem, raw, ext)
        if saved is None:
            self._record_miss(stem)
            return None
        self._cleanup_siblings(resolved_stem, saved)
        self._clear_miss(stem)
        self._apply_cover_if_unchanged(game_id, original_cover, saved)
        return saved

    def _apply_cover_if_unchanged(self, game_id: int, expected_cover: str, new_path: Path) -> None:
        latest = self.db.get_game(game_id)
        if not latest:
            return
        current = str(latest.get("cover_path", "")).strip()
        if (
            current == expected_cover
            or not current
            or self.is_cached_cover(current)
            or not is_cover_displayable(current)
        ):
            self.db.update_game(game_id, {"cover_path": str(new_path)})
