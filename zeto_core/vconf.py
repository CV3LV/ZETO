from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import re
import shutil

from .constants import (
    BUILTIN_PRESETS,
    BUILTIN_PRESET_EXTRAS,
    CONFIG_EXT,
    DEFAULT_CONFIG_VALUES,
    FIELD_MAP,
    FIELD_SPECS,
    SECTION_META,
)
from .crosshair import (
    PROFILE_KEY_RE,
    apply_crosshair_profile_data,
    extract_crosshair_dict,
    is_valid_hex_color,
    parse_crosshair_profiles,
    replace_crosshair_profiles_in_extra,
    sanitize_hex_color,
    sanitize_profile_name,
    validate_crosshair_profile_line,
)
from .database import Database
from .macros import (
    MACRO_KEY_RE,
    parse_macros_from_extra,
    validate_macro_line,
)

INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED_WIN_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    "COM1",
    "COM2",
    "COM3",
    "COM4",
    "COM5",
    "COM6",
    "COM7",
    "COM8",
    "COM9",
    "LPT1",
    "LPT2",
    "LPT3",
    "LPT4",
    "LPT5",
    "LPT6",
    "LPT7",
    "LPT8",
    "LPT9",
}


@dataclass(frozen=True)
class ParseDiagnostic:
    line_no: int
    level: str
    message: str


def normalize_config_name(raw_name: str) -> str:
    cleaned = raw_name.strip()
    if cleaned.lower().endswith(CONFIG_EXT.lower()):
        cleaned = cleaned[: -len(CONFIG_EXT)]
    cleaned = INVALID_FILENAME_RE.sub("_", cleaned).strip(" .")
    if not cleaned:
        raise ValueError("Введите корректное имя конфига.")
    if cleaned.upper() in RESERVED_WIN_NAMES:
        cleaned = f"{cleaned}_cfg"
    return cleaned


def _parse_bool(raw: str) -> bool | None:
    token = raw.strip().lower()
    if token in ("true", "1", "yes", "on"):
        return True
    if token in ("false", "0", "no", "off"):
        return False
    return None


def _format_value(kind: str, value: Any) -> str:
    if kind == "bool":
        return "true" if bool(value) else "false"
    if kind == "int":
        return str(int(round(float(value))))
    if kind == "float":
        return f"{float(value):.2f}"
    if kind == "color":
        return sanitize_hex_color(value, "#FFFFFF")
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def coerce_values(raw_values: dict[str, Any]) -> dict[str, Any]:
    result = dict(DEFAULT_CONFIG_VALUES)
    for spec in FIELD_SPECS:
        if spec.key not in raw_values:
            continue
        val = raw_values[spec.key]
        if spec.kind == "bool":
            if isinstance(val, bool):
                result[spec.key] = val
            else:
                parsed = _parse_bool(str(val))
                if parsed is not None:
                    result[spec.key] = parsed
        elif spec.kind == "int":
            try:
                num = int(round(float(str(val).replace(",", ".").strip())))
                if spec.min_val is not None:
                    num = max(int(spec.min_val), num)
                if spec.max_val is not None:
                    num = min(int(spec.max_val), num)
                result[spec.key] = num
            except (ValueError, TypeError):
                pass
        elif spec.kind == "float":
            try:
                num_f = float(str(val).replace(",", ".").strip())
                if spec.min_val is not None:
                    num_f = max(float(spec.min_val), num_f)
                if spec.max_val is not None:
                    num_f = min(float(spec.max_val), num_f)
                result[spec.key] = round(num_f, 2)
            except (ValueError, TypeError):
                pass
        elif spec.kind == "color":
            result[spec.key] = sanitize_hex_color(val, str(spec.default))
        elif spec.kind == "choice":
            token = str(val).strip()
            valid = {choice[0] for choice in spec.choices}
            if token in valid:
                result[spec.key] = token
        else:
            result[spec.key] = str(val).replace("\r", " ").replace("\n", " ").strip()
    return result


def is_dynamic_known_key(key: str) -> bool:
    return bool(PROFILE_KEY_RE.match(key) or MACRO_KEY_RE.match(key))


def parse_vconf_text(text: str) -> tuple[dict[str, Any], list[str], list[ParseDiagnostic]]:
    values = dict(DEFAULT_CONFIG_VALUES)
    extra_lines: list[str] = []
    diagnostics: list[ParseDiagnostic] = []
    seen_keys: dict[str, int] = {}
    cleaned_text = text.lstrip("\ufeff")

    for line_no, raw_line in enumerate(cleaned_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        if "=" not in stripped:
            diagnostics.append(ParseDiagnostic(line_no, "error", "Ожидается формат ключ=значение"))
            extra_lines.append(stripped)
            continue
        key_part, val_part = stripped.split("=", 1)
        key = key_part.strip()
        val_str = val_part.strip()
        if not key:
            diagnostics.append(ParseDiagnostic(line_no, "error", "Пустое имя параметра"))
            extra_lines.append(stripped)
            continue
        if key in seen_keys:
            diagnostics.append(
                ParseDiagnostic(line_no, "warning", f"Повтор параметра '{key}' (строка {seen_keys[key]})")
            )
        seen_keys[key] = line_no

        spec = FIELD_MAP.get(key)
        if not spec:
            if PROFILE_KEY_RE.match(key):
                issue = validate_crosshair_profile_line(key, val_str)
                if issue is not None:
                    diagnostics.append(ParseDiagnostic(line_no, issue[0], issue[1]))
                extra_lines.append(f"{key}={val_str}")
                continue
            if MACRO_KEY_RE.match(key):
                issue = validate_macro_line(key, val_str)
                if issue is not None:
                    diagnostics.append(ParseDiagnostic(line_no, issue[0], issue[1]))
                extra_lines.append(f"{key}={val_str}")
                continue
            diagnostics.append(ParseDiagnostic(line_no, "warning", f"Неизвестный параметр '{key}' (будет сохранён)"))
            extra_lines.append(f"{key}={val_str}")
            continue

        if spec.kind == "bool":
            parsed = _parse_bool(val_str)
            if parsed is None:
                diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: ожидается true или false"))
            else:
                values[key] = parsed
        elif spec.kind == "int":
            try:
                num = int(val_str)
                if spec.min_val is not None and num < spec.min_val:
                    diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: минимум {int(spec.min_val)}"))
                elif spec.max_val is not None and num > spec.max_val:
                    diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: максимум {int(spec.max_val)}"))
                else:
                    values[key] = num
            except ValueError:
                diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: требуется целое число"))
        elif spec.kind == "float":
            try:
                num_f = float(val_str.replace(",", "."))
                if spec.min_val is not None and num_f < spec.min_val:
                    diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: минимум {spec.min_val}"))
                elif spec.max_val is not None and num_f > spec.max_val:
                    diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: максимум {spec.max_val}"))
                else:
                    values[key] = round(num_f, 2)
            except ValueError:
                diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: требуется число"))
        elif spec.kind == "color":
            if not is_valid_hex_color(val_str):
                diagnostics.append(ParseDiagnostic(line_no, "error", f"{key}: ожидается HEX-цвет (например #00FF66)"))
            else:
                values[key] = sanitize_hex_color(val_str, str(spec.default))
        elif spec.kind == "choice":
            valid = [choice[0] for choice in spec.choices]
            if val_str not in valid:
                diagnostics.append(
                    ParseDiagnostic(line_no, "error", f"{key}: допустимо {', '.join(valid)}")
                )
            else:
                values[key] = val_str
        else:
            values[key] = val_str

    return values, extra_lines, diagnostics


def serialize_vconf(values: dict[str, Any], extra_lines: list[str] | None = None) -> str:
    normalized = coerce_values(values)
    profile_lines: list[str] = []
    macro_lines: list[str] = []
    other_lines: list[str] = []
    for raw in extra_lines or []:
        line = str(raw).strip()
        if not line:
            continue
        if "=" in line:
            key = line.split("=", 1)[0].strip()
            if PROFILE_KEY_RE.match(key):
                profile_lines.append(line)
                continue
            if MACRO_KEY_RE.match(key):
                macro_lines.append(line)
                continue
        other_lines.append(line)

    blocks: list[str] = []
    for section_key, _, _ in SECTION_META:
        lines = [
            f"{spec.key}={_format_value(spec.kind, normalized[spec.key])}"
            for spec in FIELD_SPECS
            if spec.section == section_key
        ]
        if section_key == "crosshair" and profile_lines:
            lines.extend(profile_lines)
        elif section_key == "macros" and macro_lines:
            lines.extend(macro_lines)
        if lines:
            blocks.append("\n".join(lines))
    if other_lines:
        blocks.append("\n".join(other_lines))
    return "\n\n".join(blocks) + "\n"


def summarize_config(values: dict[str, Any], extra_lines: list[str] | None = None) -> str:
    v = coerce_values(values)
    parts: list[str] = []
    if v["resolution_change"]:
        res = f"{v['resolution_width']}x{v['resolution_height']}"
        if v["refresh_rate"] > 0:
            res += f" @{v['refresh_rate']}Hz"
        parts.append(res)
    elif v["refresh_rate"] > 0:
        parts.append(f"{v['refresh_rate']}Hz")
    if v["scaling_mode"] != "keep":
        scale_short = {
            "aspect_ratio": "Формат",
            "stretch": "Растяг",
            "center": "По центру",
            "integer": "Целочисл.",
        }
        tag = scale_short.get(v["scaling_mode"], v["scaling_mode"])
        if v.get("igpu_stretch_mode") == "ccd_borderless":
            tag += " (iGPU без рамок)"
        elif v.get("igpu_stretch_mode") == "ccd_force":
            tag += " (iGPU CCD)"
        elif v["scaling_performer"] == "gpu":
            tag += " (ГП)"
        elif v["scaling_performer"] == "display":
            tag += " (экран)"
        parts.append(tag)
    if v["display_mode"] != "keep":
        mode_labels = {"fullscreen": "Полный экран", "borderless": "Без рамок", "windowed": "Окно"}
        parts.append(mode_labels.get(v["display_mode"], v["display_mode"]))
    if v["fps_limit"] > 0:
        parts.append(f"FPS {v['fps_limit']}")
    if v["gamma_enabled"]:
        parts.append(f"Гамма {v['gamma']:.2f}")
    if v.get("crosshair_enabled"):
        prof_cnt = len(parse_crosshair_profiles(extra_lines)) if extra_lines else 0
        parts.append(f"Прицел (+{prof_cnt})" if prof_cnt else "Прицел")
    if v.get("overlay_enabled"):
        parts.append("HUD-оверлей")
    if v.get("macros_enabled"):
        m_cnt = len([m for m in parse_macros_from_extra(extra_lines) if m.get("enabled", True)]) if extra_lines else 0
        parts.append(f"Макросы: {m_cnt}" if m_cnt else "Макросы")
    if v["process_priority"] != "normal":
        prio_labels = {"above_normal": "Выше среднего", "high": "Высокий CPU", "realtime": "Realtime"}
        parts.append(prio_labels.get(v["process_priority"], v["process_priority"]))
    if v["power_plan"] != "keep":
        plan_labels = {
            "high_performance": "Высокая произв.",
            "ultimate_performance": "Макс. произв.",
            "balanced": "Баланс питания",
        }
        parts.append(plan_labels.get(v["power_plan"], v["power_plan"]))
    if v["kill_processes"]:
        count = len([p for p in v["kill_processes"].split(",") if p.strip()])
        if count:
            parts.append(f"−{count} фон.")
    if v["suspend_explorer"]:
        parts.append("Без explorer")
    return " · ".join(parts) if parts else "Базовые настройки без изменений"


def count_active_overrides(values: dict[str, Any], extra_lines: list[str] | None = None) -> int:
    v = coerce_values(values)
    ignored = {"description", "category", "restore_display_on_exit", "restart_killed_on_exit", "wait_for_exit"}
    count = 0
    for spec in FIELD_SPECS:
        if spec.key in ignored:
            continue
        if v[spec.key] != spec.default:
            count += 1
    if extra_lines:
        count += len(parse_crosshair_profiles(extra_lines)) + len(parse_macros_from_extra(extra_lines))
    return count


class VconfManager:
    def __init__(self, db: Database, configs_dir: Path) -> None:
        self.db = db
        self.configs_dir = Path(configs_dir)
        self.configs_dir.mkdir(parents=True, exist_ok=True)
        self.ensure_defaults()
        self.sync()

    def set_configs_dir(self, new_dir: Path) -> None:
        self.configs_dir = Path(new_dir)
        self.configs_dir.mkdir(parents=True, exist_ok=True)
        self.db.set_setting("configs_dir", str(self.configs_dir))
        self.sync()

    def _iter_files(self) -> list[Path]:
        if not self.configs_dir.exists():
            return []
        files = [
            item
            for item in self.configs_dir.iterdir()
            if item.is_file() and item.suffix.lower() == CONFIG_EXT.lower()
        ]
        files.sort(key=lambda p: p.stem.lower())
        return files

    def get_path(self, name: str) -> Path:
        clean = normalize_config_name(name)
        exact = self.configs_dir / f"{clean}{CONFIG_EXT}"
        if exact.exists():
            return exact
        for item in self._iter_files():
            if item.stem.lower() == clean.lower():
                return item
        return exact

    def ensure_defaults(self) -> None:
        if self._iter_files():
            return
        for preset_name, overrides in BUILTIN_PRESETS.items():
            values = dict(DEFAULT_CONFIG_VALUES)
            values.update(overrides)
            extras = list(BUILTIN_PRESET_EXTRAS.get(preset_name, ()))
            target = self.configs_dir / f"{preset_name}{CONFIG_EXT}"
            target.write_text(serialize_vconf(values, extra_lines=extras), encoding="utf-8")

    def sync(self) -> list[dict[str, Any]]:
        active_names: set[str] = set()
        for path in self._iter_files():
            try:
                raw = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            values, _, _ = parse_vconf_text(raw)
            name = path.stem
            active_names.add(name)
            self.db.upsert_config(
                name=name,
                file_path=str(path),
                description=str(values.get("description", "")),
                category=str(values.get("category", "custom")),
            )
        self.db.prune_missing_configs(active_names)
        return self.db.list_configs()

    def list_configs(self) -> list[dict[str, Any]]:
        return self.sync()

    def list_names(self) -> list[str]:
        return [item["name"] for item in self.sync()]

    def exists(self, name: str) -> bool:
        try:
            return self.get_path(name).exists()
        except ValueError:
            return False

    def read_text(self, name: str) -> str:
        path = self.get_path(name)
        if not path.exists():
            raise FileNotFoundError(f"Конфиг '{name}{CONFIG_EXT}' не найден.")
        return path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")

    def load(self, name: str) -> tuple[dict[str, Any], list[str], list[ParseDiagnostic], str]:
        text = self.read_text(name)
        values, extra, diagnostics = parse_vconf_text(text)
        return values, extra, diagnostics, text

    def load_from_path(self, path: Path) -> tuple[str, dict[str, Any], list[str], list[ParseDiagnostic]]:
        target = Path(path)
        if not target.exists():
            raise FileNotFoundError(f"Файл '{target}' не найден.")
        text = target.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
        values, extra, diagnostics = parse_vconf_text(text)
        return target.stem, values, extra, diagnostics

    def save_text(self, name: str, raw_text: str) -> tuple[str, Path, list[ParseDiagnostic]]:
        clean = normalize_config_name(name)
        values, _, diagnostics = parse_vconf_text(raw_text)
        content = raw_text.lstrip("\ufeff").replace("\r\n", "\n")
        if content and not content.endswith("\n"):
            content += "\n"
        path = self.configs_dir / f"{clean}{CONFIG_EXT}"
        path.write_text(content, encoding="utf-8")
        self.db.upsert_config(
            name=clean,
            file_path=str(path),
            description=str(values.get("description", "")),
            category=str(values.get("category", "custom")),
        )
        return clean, path, diagnostics

    def save_values(
        self,
        name: str,
        values: dict[str, Any],
        extra_lines: list[str] | None = None,
    ) -> tuple[str, Path]:
        clean = normalize_config_name(name)
        text = serialize_vconf(values, extra_lines=extra_lines)
        saved_name, path, _ = self.save_text(clean, text)
        return saved_name, path

    def create_from_preset(self, name: str, preset_key: str) -> tuple[str, Path]:
        values = dict(DEFAULT_CONFIG_VALUES)
        if preset_key in BUILTIN_PRESETS:
            values.update(BUILTIN_PRESETS[preset_key])
        extras = list(BUILTIN_PRESET_EXTRAS.get(preset_key, ()))
        return self.save_values(name, values, extra_lines=extras)

    def rename(self, old_name: str, new_name: str) -> tuple[str, Path]:
        old_path = self.get_path(old_name)
        if not old_path.exists():
            raise FileNotFoundError(f"Конфиг '{old_name}{CONFIG_EXT}' не найден.")
        clean_new = normalize_config_name(new_name)
        new_path = self.configs_dir / f"{clean_new}{CONFIG_EXT}"
        if old_path.resolve() != new_path.resolve() and new_path.exists():
            raise FileExistsError(f"Конфиг '{clean_new}{CONFIG_EXT}' уже существует.")
        old_path.rename(new_path)
        self.db.rename_config_references(old_path.stem, clean_new, str(new_path))
        self.sync()
        return clean_new, new_path

    def duplicate(self, source_name: str, new_name: str | None = None) -> tuple[str, Path]:
        text = self.read_text(source_name)
        if new_name:
            target_name = normalize_config_name(new_name)
        else:
            index = 1
            while True:
                candidate = f"{source_name}_copy" if index == 1 else f"{source_name}_copy_{index}"
                if not self.exists(candidate):
                    target_name = candidate
                    break
                index += 1
        if self.exists(target_name):
            raise FileExistsError(f"Конфиг '{target_name}{CONFIG_EXT}' уже существует.")
        saved, path, _ = self.save_text(target_name, text)
        return saved, path

    def delete(self, name: str) -> None:
        path = self.get_path(name)
        stem = path.stem
        if path.exists():
            path.unlink()
        self.db.delete_config_record(stem)

    def import_file(self, source_path: Path) -> tuple[str, Path]:
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError("Выбранный файл не существует.")
        base_name = normalize_config_name(src.stem)
        target_name = base_name
        index = 1
        while self.exists(target_name):
            target_name = f"{base_name}_{index}"
            index += 1
        raw = src.read_text(encoding="utf-8", errors="replace")
        saved, path, _ = self.save_text(target_name, raw)
        return saved, path

    def export_file(self, name: str, destination: Path) -> Path:
        src = self.get_path(name)
        if not src.exists():
            raise FileNotFoundError(f"Конфиг '{name}{CONFIG_EXT}' не найден.")
        dest = Path(destination)
        if dest.suffix.lower() != CONFIG_EXT.lower():
            dest = dest.with_suffix(CONFIG_EXT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return dest
    def embed_crosshair_into_config(
        self,
        target_name: str,
        slot_name: str,
        crosshair_values: dict[str, Any],
        set_as_active: bool = False,
        enable_crosshair: bool = False,
    ) -> tuple[str, Path, int]:
        values, extra, _, _ = self.load(target_name)
        profiles = parse_crosshair_profiles(extra)
        xh = extract_crosshair_dict(crosshair_values)
        clean_slot = sanitize_profile_name(slot_name) or f"Прицел {len(profiles) + 1}"
        existing = next((item for item in profiles if item["name"].lower() == clean_slot.lower()), None)
        if existing is not None:
            existing["name"] = clean_slot
            existing["values"] = xh
        else:
            profiles.append({"name": clean_slot, "values": xh})
        new_extra = replace_crosshair_profiles_in_extra(extra, profiles)
        if set_as_active:
            values = apply_crosshair_profile_data(values, xh)
        if enable_crosshair:
            values["crosshair_enabled"] = True
        saved_name, path = self.save_values(target_name, values, extra_lines=new_extra)
        return saved_name, path, len(profiles)

    def embed_crosshair_slots_into_config(
        self,
        target_name: str,
        slots: list[dict[str, Any]],
        active_crosshair: dict[str, Any] | None = None,
        enable_crosshair: bool = False,
    ) -> tuple[str, Path, int]:
        values, extra, _, _ = self.load(target_name)
        profiles = parse_crosshair_profiles(extra)
        added_or_updated = 0
        for item in slots:
            raw_vals = item.get("values")
            if not isinstance(raw_vals, dict):
                continue
            xh = extract_crosshair_dict(apply_crosshair_profile_data({}, raw_vals))
            clean_slot = sanitize_profile_name(str(item.get("name", ""))) or f"Прицел {len(profiles) + 1}"
            existing = next((p for p in profiles if p["name"].lower() == clean_slot.lower()), None)
            if existing is not None:
                existing["name"] = clean_slot
                existing["values"] = xh
            else:
                profiles.append({"name": clean_slot, "values": xh})
            added_or_updated += 1
        new_extra = replace_crosshair_profiles_in_extra(extra, profiles)
        if active_crosshair is not None:
            values = apply_crosshair_profile_data(values, extract_crosshair_dict(active_crosshair))
        if enable_crosshair:
            values["crosshair_enabled"] = True
        saved_name, path = self.save_values(target_name, values, extra_lines=new_extra)
        return saved_name, path, added_or_updated

    def list_configs_with_crosshairs(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in self.sync():
            name = str(item["name"])
            try:
                values, extra, _, _ = self.load(name)
            except OSError:
                continue
            out.append(
                {
                    "name": name,
                    "crosshair_enabled": bool(values.get("crosshair_enabled", False)),
                    "active": extract_crosshair_dict(values),
                    "profiles": parse_crosshair_profiles(extra),
                }
            )
        return out
