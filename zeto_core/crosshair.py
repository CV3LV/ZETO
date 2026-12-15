from __future__ import annotations

import math
import re
from typing import Any

HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
PROFILE_KEY_RE = re.compile(r"^crosshair_profile_(\d+)$")
TRANSPARENT_KEY_DEFAULT = "#010203"

CROSSHAIR_STRETCH_FACTORS: dict[str, float] = {
    "none": 1.0,
    "4_3_to_16_9": 0.75,
    "5_4_to_16_9": 0.703125,
    "16_10_to_16_9": 0.9,
}

CROSSHAIR_SWATCHES: tuple[str, ...] = (
    "#00FF66",
    "#00E5FF",
    "#FFFFFF",
    "#FF1E37",
    "#FFE600",
    "#FF00CC",
    "#FF7A00",
    "#7CFF00",
    "#7C6CFF",
    "#000000",
)

CROSSHAIR_KEYS: tuple[str, ...] = (
    "crosshair_style",
    "crosshair_color",
    "crosshair_alpha",
    "crosshair_dual_color",
    "crosshair_dot_color",
    "crosshair_circle_color",
    "crosshair_outer_color",
    "crosshair_outline_color",
    "crosshair_shadow_color",
    "crosshair_inner_show",
    "crosshair_inner_length_x",
    "crosshair_inner_length_y",
    "crosshair_inner_thickness",
    "crosshair_inner_gap_x",
    "crosshair_inner_gap_y",
    "crosshair_t_style",
    "crosshair_hide_bottom",
    "crosshair_hide_left",
    "crosshair_hide_right",
    "crosshair_rounded_caps",
    "crosshair_rotation",
    "crosshair_taper",
    "crosshair_outer_show",
    "crosshair_outer_length_x",
    "crosshair_outer_length_y",
    "crosshair_outer_thickness",
    "crosshair_outer_gap_x",
    "crosshair_outer_gap_y",
    "crosshair_outer_t_style",
    "crosshair_dot_show",
    "crosshair_dot_size",
    "crosshair_dot_shape",
    "crosshair_circle_show",
    "crosshair_circle_radius_x",
    "crosshair_circle_radius_y",
    "crosshair_circle_thickness",
    "crosshair_circle_segments",
    "crosshair_diagonal_show",
    "crosshair_diagonal_length",
    "crosshair_diagonal_gap",
    "crosshair_diagonal_thickness",
    "crosshair_chevron_size",
    "crosshair_chevron_angle",
    "crosshair_brackets_width",
    "crosshair_brackets_height",
    "crosshair_brackets_hook",
    "crosshair_square_size",
    "crosshair_square_thickness",
    "crosshair_sniper_ticks",
    "crosshair_sniper_tick_step",
    "crosshair_sniper_tick_size",
    "crosshair_sniper_full_lines",
    "crosshair_outline_show",
    "crosshair_outline_thickness",
    "crosshair_shadow_show",
    "crosshair_shadow_offset_x",
    "crosshair_shadow_offset_y",
    "crosshair_offset_x",
    "crosshair_offset_y",
    "crosshair_scale",
    "crosshair_stretch_compensate",
    "crosshair_hide_on_rmb",
    "crosshair_show_only_on_rmb",
    "crosshair_expand_on_lmb",
    "crosshair_expand_speed",
)

CROSSHAIR_DEFAULTS: dict[str, Any] = {
    "crosshair_enabled": False,
    "crosshair_style": "classic",
    "crosshair_color": "#00FF66",
    "crosshair_alpha": 0.95,
    "crosshair_dual_color": False,
    "crosshair_dot_color": "#FFFFFF",
    "crosshair_circle_color": "#00FF66",
    "crosshair_outer_color": "#FFFFFF",
    "crosshair_outline_color": "#000000",
    "crosshair_shadow_color": "#000000",
    "crosshair_inner_show": True,
    "crosshair_inner_length_x": 6,
    "crosshair_inner_length_y": 6,
    "crosshair_inner_thickness": 2,
    "crosshair_inner_gap_x": 4,
    "crosshair_inner_gap_y": 4,
    "crosshair_t_style": False,
    "crosshair_hide_bottom": False,
    "crosshair_hide_left": False,
    "crosshair_hide_right": False,
    "crosshair_rounded_caps": False,
    "crosshair_rotation": 0,
    "crosshair_taper": 0,
    "crosshair_outer_show": False,
    "crosshair_outer_length_x": 4,
    "crosshair_outer_length_y": 4,
    "crosshair_outer_thickness": 2,
    "crosshair_outer_gap_x": 12,
    "crosshair_outer_gap_y": 12,
    "crosshair_outer_t_style": False,
    "crosshair_dot_show": False,
    "crosshair_dot_size": 2,
    "crosshair_dot_shape": "circle",
    "crosshair_circle_show": False,
    "crosshair_circle_radius_x": 14,
    "crosshair_circle_radius_y": 14,
    "crosshair_circle_thickness": 2,
    "crosshair_circle_segments": 1,
    "crosshair_diagonal_show": False,
    "crosshair_diagonal_length": 6,
    "crosshair_diagonal_gap": 8,
    "crosshair_diagonal_thickness": 1,
    "crosshair_chevron_size": 10,
    "crosshair_chevron_angle": 90,
    "crosshair_brackets_width": 16,
    "crosshair_brackets_height": 22,
    "crosshair_brackets_hook": 6,
    "crosshair_square_size": 14,
    "crosshair_square_thickness": 2,
    "crosshair_sniper_ticks": 0,
    "crosshair_sniper_tick_step": 14,
    "crosshair_sniper_tick_size": 5,
    "crosshair_sniper_full_lines": False,
    "crosshair_outline_show": True,
    "crosshair_outline_thickness": 1,
    "crosshair_shadow_show": False,
    "crosshair_shadow_offset_x": 1,
    "crosshair_shadow_offset_y": 1,
    "crosshair_offset_x": 0,
    "crosshair_offset_y": 0,
    "crosshair_scale": 1.0,
    "crosshair_stretch_compensate": "none",
    "crosshair_hide_on_rmb": False,
    "crosshair_show_only_on_rmb": False,
    "crosshair_expand_on_lmb": 0,
    "crosshair_expand_speed": 10,
    "crosshair_toggle_hotkey": "",
    "crosshair_only_when_focused": False,
    "crosshair_topmost_interval_ms": 500,
}

CROSSHAIR_PRESETS: dict[str, dict[str, Any]] = {
    "CS Classic": {
        "crosshair_style": "classic",
        "crosshair_color": "#00FF66",
        "crosshair_inner_show": True,
        "crosshair_inner_length_x": 7,
        "crosshair_inner_length_y": 7,
        "crosshair_inner_thickness": 2,
        "crosshair_inner_gap_x": 4,
        "crosshair_inner_gap_y": 4,
        "crosshair_t_style": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": False,
        "crosshair_circle_show": False,
        "crosshair_diagonal_show": False,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
        "crosshair_rotation": 0,
        "crosshair_taper": 0,
        "crosshair_sniper_full_lines": False,
    },
    "Valorant Mini": {
        "crosshair_style": "classic",
        "crosshair_color": "#00E5FF",
        "crosshair_inner_show": True,
        "crosshair_inner_length_x": 4,
        "crosshair_inner_length_y": 4,
        "crosshair_inner_thickness": 2,
        "crosshair_inner_gap_x": 2,
        "crosshair_inner_gap_y": 2,
        "crosshair_t_style": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": False,
        "crosshair_circle_show": False,
        "crosshair_diagonal_show": False,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
        "crosshair_rotation": 0,
        "crosshair_taper": 0,
        "crosshair_sniper_full_lines": False,
    },
    "Valorant Dual": {
        "crosshair_style": "classic",
        "crosshair_color": "#FFFFFF",
        "crosshair_dual_color": True,
        "crosshair_outer_color": "#FF1E37",
        "crosshair_inner_show": True,
        "crosshair_inner_length_x": 5,
        "crosshair_inner_length_y": 5,
        "crosshair_inner_thickness": 2,
        "crosshair_inner_gap_x": 3,
        "crosshair_inner_gap_y": 3,
        "crosshair_outer_show": True,
        "crosshair_outer_length_x": 3,
        "crosshair_outer_length_y": 3,
        "crosshair_outer_thickness": 2,
        "crosshair_outer_gap_x": 11,
        "crosshair_outer_gap_y": 11,
        "crosshair_dot_show": False,
        "crosshair_circle_show": False,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
        "crosshair_expand_on_lmb": 6,
    },
    "Точка": {
        "crosshair_style": "dot",
        "crosshair_color": "#FF1E37",
        "crosshair_dual_color": False,
        "crosshair_inner_show": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": True,
        "crosshair_dot_size": 4,
        "crosshair_dot_shape": "circle",
        "crosshair_circle_show": False,
        "crosshair_diagonal_show": False,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
        "crosshair_sniper_full_lines": False,
    },
    "T-образный": {
        "crosshair_style": "t_shape",
        "crosshair_color": "#FFE600",
        "crosshair_inner_show": True,
        "crosshair_inner_length_x": 7,
        "crosshair_inner_length_y": 6,
        "crosshair_inner_thickness": 2,
        "crosshair_inner_gap_x": 4,
        "crosshair_inner_gap_y": 4,
        "crosshair_t_style": True,
        "crosshair_dot_show": True,
        "crosshair_dot_size": 2,
        "crosshair_dot_shape": "square",
        "crosshair_circle_show": False,
        "crosshair_outer_show": False,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
    },
    "Кольцо + точка": {
        "crosshair_style": "circle_dot",
        "crosshair_color": "#00FF66",
        "crosshair_dual_color": True,
        "crosshair_dot_color": "#FF1E37",
        "crosshair_circle_color": "#FFFFFF",
        "crosshair_inner_show": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": True,
        "crosshair_dot_size": 3,
        "crosshair_dot_shape": "circle",
        "crosshair_circle_show": True,
        "crosshair_circle_radius_x": 14,
        "crosshair_circle_radius_y": 14,
        "crosshair_circle_thickness": 2,
        "crosshair_circle_segments": 1,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
    },
    "Дробовик": {
        "crosshair_style": "circle",
        "crosshair_color": "#FFFFFF",
        "crosshair_inner_show": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": True,
        "crosshair_dot_size": 2,
        "crosshair_circle_show": True,
        "crosshair_circle_radius_x": 26,
        "crosshair_circle_radius_y": 26,
        "crosshair_circle_thickness": 2,
        "crosshair_circle_segments": 4,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
    },
    "Крест X": {
        "crosshair_style": "cross_x",
        "crosshair_color": "#FF00CC",
        "crosshair_inner_show": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": True,
        "crosshair_dot_size": 2,
        "crosshair_dot_shape": "diamond",
        "crosshair_diagonal_show": True,
        "crosshair_diagonal_length": 8,
        "crosshair_diagonal_gap": 5,
        "crosshair_diagonal_thickness": 2,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
    },
    "Шеврон": {
        "crosshair_style": "chevron",
        "crosshair_color": "#FF1E37",
        "crosshair_inner_show": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": False,
        "crosshair_circle_show": False,
        "crosshair_chevron_size": 11,
        "crosshair_chevron_angle": 92,
        "crosshair_inner_thickness": 2,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
    },
    "Скобки": {
        "crosshair_style": "brackets",
        "crosshair_color": "#00E5FF",
        "crosshair_inner_show": False,
        "crosshair_outer_show": False,
        "crosshair_dot_show": True,
        "crosshair_dot_size": 3,
        "crosshair_brackets_width": 18,
        "crosshair_brackets_height": 22,
        "crosshair_brackets_hook": 6,
        "crosshair_inner_thickness": 2,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
    },
    "Снайпер Mil-Dot": {
        "crosshair_style": "sniper",
        "crosshair_color": "#FF1E37",
        "crosshair_inner_show": True,
        "crosshair_inner_length_x": 58,
        "crosshair_inner_length_y": 58,
        "crosshair_inner_thickness": 1,
        "crosshair_inner_gap_x": 3,
        "crosshair_inner_gap_y": 3,
        "crosshair_dot_show": True,
        "crosshair_dot_size": 2,
        "crosshair_dot_shape": "circle",
        "crosshair_sniper_ticks": 4,
        "crosshair_sniper_tick_step": 13,
        "crosshair_sniper_tick_size": 5,
        "crosshair_sniper_full_lines": False,
        "crosshair_outline_show": True,
        "crosshair_outline_thickness": 1,
    },
}


def sanitize_hex_color(value: Any, fallback: str = "#00FF66", avoid_key: str = "") -> str:
    raw = str(value or "").strip()
    if raw and not raw.startswith("#") and len(raw) in (3, 6):
        raw = "#" + raw
    if not HEX_COLOR_RE.match(raw):
        cleaned = fallback.upper()
    elif len(raw) == 4:
        cleaned = f"#{raw[1]*2}{raw[2]*2}{raw[3]*2}".upper()
    else:
        cleaned = raw.upper()
    if avoid_key and cleaned == avoid_key.upper():
        return "#020304"
    return cleaned


def is_valid_hex_color(value: str) -> bool:
    raw = str(value or "").strip()
    return bool(HEX_COLOR_RE.match(raw))


def sanitize_profile_name(raw_name: str) -> str:
    cleaned = str(raw_name or "").replace("|", " ").replace("=", " ").replace("\r", " ").replace("\n", " ").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:40]


def _coerce_profile_value(full_key: str, raw_val: str) -> Any:
    default = CROSSHAIR_DEFAULTS[full_key]
    if isinstance(default, bool):
        tok = raw_val.strip().lower()
        if tok in ("true", "1", "yes", "on"):
            return True
        if tok in ("false", "0", "no", "off"):
            return False
        return default
    if isinstance(default, int):
        try:
            return int(round(float(raw_val.replace(",", ".").strip())))
        except ValueError:
            return default
    if isinstance(default, float):
        try:
            return round(float(raw_val.replace(",", ".").strip()), 2)
        except ValueError:
            return default
    if "color" in full_key:
        return sanitize_hex_color(raw_val, str(default))
    return raw_val.strip()


def _format_profile_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value).replace("|", "").replace("\r", "").replace("\n", "").strip()


def extract_crosshair_dict(config: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in CROSSHAIR_KEYS:
        out[key] = config.get(key, CROSSHAIR_DEFAULTS[key])
    return out


def parse_crosshair_profile_value(raw_value: str) -> dict[str, Any] | None:
    parts = [p.strip() for p in str(raw_value or "").split("|") if p.strip()]
    if not parts:
        return None
    name = sanitize_profile_name(parts[0])
    if not name or "=" in parts[0]:
        return None
    values: dict[str, Any] = {}
    for token in parts[1:]:
        if "=" not in token:
            continue
        k_part, v_part = token.split("=", 1)
        short = k_part.strip()
        full_key = short if short in CROSSHAIR_DEFAULTS else f"crosshair_{short}"
        if full_key not in CROSSHAIR_KEYS:
            continue
        values[full_key] = _coerce_profile_value(full_key, v_part.strip())
    return {"name": name, "values": values}


def validate_crosshair_profile_line(key: str, raw_value: str) -> tuple[str, str] | None:
    if not PROFILE_KEY_RE.match(key):
        return ("error", f"{key}: ожидается имя crosshair_profile_1, crosshair_profile_2, ...")
    parts = [p.strip() for p in str(raw_value or "").split("|") if p.strip()]
    if not parts or "=" in parts[0] or not sanitize_profile_name(parts[0]):
        return ("error", f"{key}: укажите имя профиля перед символом '|'")
    for token in parts[1:]:
        if "=" not in token:
            return ("warning", f"{key}: пропущен фрагмент '{token}' (ожидается ключ=значение)")
        k_part = token.split("=", 1)[0].strip()
        full_key = k_part if k_part in CROSSHAIR_DEFAULTS else f"crosshair_{k_part}"
        if full_key not in CROSSHAIR_KEYS:
            return ("warning", f"{key}: неизвестный параметр прицела '{k_part}'")
    return None


def serialize_crosshair_profile(index: int, name: str, values: dict[str, Any]) -> str:
    clean_name = sanitize_profile_name(name) or f"Слот {index}"
    tokens = [clean_name]
    for full_key in CROSSHAIR_KEYS:
        val = values.get(full_key, CROSSHAIR_DEFAULTS[full_key])
        default = CROSSHAIR_DEFAULTS[full_key]
        if full_key in ("crosshair_style", "crosshair_color") or val != default:
            short = full_key[len("crosshair_"):]
            tokens.append(f"{short}={_format_profile_value(val)}")
    return f"crosshair_profile_{int(index)}=" + "|".join(tokens)


def parse_crosshair_profiles(extra_lines: list[str] | None) -> list[dict[str, Any]]:
    indexed: list[tuple[int, int, dict[str, Any]]] = []
    for order, line in enumerate(extra_lines or []):
        stripped = str(line).strip()
        if "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        m = PROFILE_KEY_RE.match(key.strip())
        if not m:
            continue
        parsed = parse_crosshair_profile_value(val.strip())
        if parsed is not None:
            indexed.append((int(m.group(1)), order, parsed))
    indexed.sort(key=lambda item: (item[0], item[1]))
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for _, _, item in indexed:
        low = item["name"].lower()
        if low in seen:
            continue
        seen.add(low)
        result.append(item)
    return result


def replace_crosshair_profiles_in_extra(extra_lines: list[str] | None, profiles: list[dict[str, Any]]) -> list[str]:
    kept: list[str] = []
    for line in extra_lines or []:
        stripped = str(line).strip()
        if not stripped:
            continue
        if "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if PROFILE_KEY_RE.match(key):
                continue
        kept.append(stripped)
    new_lines = [
        serialize_crosshair_profile(idx, item.get("name", f"Слот {idx}"), item.get("values", {}))
        for idx, item in enumerate(profiles, start=1)
        if sanitize_profile_name(item.get("name", ""))
    ]
    return [*new_lines, *kept]


def apply_crosshair_preset(base_config: dict[str, Any], preset_name: str) -> dict[str, Any]:
    preset = CROSSHAIR_PRESETS.get(preset_name)
    if not preset:
        return dict(base_config)
    updated = dict(base_config)
    for key in CROSSHAIR_KEYS:
        updated[key] = CROSSHAIR_DEFAULTS[key]
    updated.update(preset)
    return updated


def apply_crosshair_profile_data(base_config: dict[str, Any], profile_values: dict[str, Any]) -> dict[str, Any]:
    updated = dict(base_config)
    for key in CROSSHAIR_KEYS:
        updated[key] = CROSSHAIR_DEFAULTS[key]
    for key, val in profile_values.items():
        if key in CROSSHAIR_KEYS:
            updated[key] = val
    return updated


def _rot(dx: float, dy: float, cos_a: float, sin_a: float, sx: float, sy: float, cx: float, cy: float) -> tuple[float, float]:
    rx = (dx * cos_a - dy * sin_a) * sx
    ry = (dx * sin_a + dy * cos_a) * sy
    return (cx + rx, cy + ry)


def _arm_polygon(
    angle_rad: float,
    gap: float,
    length: float,
    thickness: float,
    taper_pct: float,
    extra: float,
    cos_r: float,
    sin_r: float,
    sx: float,
    sy: float,
    cx: float,
    cy: float,
) -> list[float]:
    ux = math.cos(angle_rad)
    uy = math.sin(angle_rad)
    px = -uy
    py = ux
    g0 = gap - extra
    g1 = gap + length + extra
    hw0 = max(0.5, thickness / 2.0 + extra)
    taper = max(0.0, min(1.0, taper_pct / 100.0))
    hw1 = max(0.4, (thickness / 2.0) * (1.0 - taper * 0.85) + extra)
    pts_local = (
        (ux * g0 + px * hw0, uy * g0 + py * hw0),
        (ux * g1 + px * hw1, uy * g1 + py * hw1),
        (ux * g1 - px * hw1, uy * g1 - py * hw1),
        (ux * g0 - px * hw0, uy * g0 - py * hw0),
    )
    flat: list[float] = []
    for lx, ly in pts_local:
        rx, ry = _rot(lx, ly, cos_r, sin_r, sx, sy, cx, cy)
        flat.extend([rx, ry])
    return flat


def compute_crosshair_box_size(config: dict[str, Any], max_dynamic: int = 0) -> int:
    if bool(config.get("crosshair_sniper_full_lines", False)):
        return 0
    scale = max(0.25, min(4.0, float(config.get("crosshair_scale", 1.0))))
    dyn = max(int(config.get("crosshair_expand_on_lmb", 0)), int(max_dynamic))
    radius = 12.0
    in_x = float(config.get("crosshair_inner_gap_x", 4)) + float(config.get("crosshair_inner_length_x", 6)) + dyn
    in_y = float(config.get("crosshair_inner_gap_y", 4)) + float(config.get("crosshair_inner_length_y", 6)) + dyn
    radius = max(radius, in_x, in_y)
    if bool(config.get("crosshair_outer_show", False)):
        ox = float(config.get("crosshair_outer_gap_x", 12)) + float(config.get("crosshair_outer_length_x", 4)) + dyn
        oy = float(config.get("crosshair_outer_gap_y", 12)) + float(config.get("crosshair_outer_length_y", 4)) + dyn
        radius = max(radius, ox, oy)
    if bool(config.get("crosshair_circle_show", False)) or config.get("crosshair_style") in ("circle", "circle_dot"):
        radius = max(
            radius,
            float(config.get("crosshair_circle_radius_x", 14)) + float(config.get("crosshair_circle_thickness", 2)) + dyn,
            float(config.get("crosshair_circle_radius_y", 14)) + float(config.get("crosshair_circle_thickness", 2)) + dyn,
        )
    if bool(config.get("crosshair_diagonal_show", False)) or config.get("crosshair_style") == "cross_x":
        radius = max(radius, float(config.get("crosshair_diagonal_gap", 8)) + float(config.get("crosshair_diagonal_length", 6)) + dyn)
    if config.get("crosshair_style") == "chevron":
        radius = max(radius, float(config.get("crosshair_chevron_size", 10)) * 1.4 + dyn)
    if config.get("crosshair_style") == "brackets":
        radius = max(radius, float(config.get("crosshair_brackets_width", 16)) + dyn, float(config.get("crosshair_brackets_height", 22)) * 0.7 + dyn)
    if config.get("crosshair_style") == "square":
        radius = max(radius, float(config.get("crosshair_square_size", 14)) + float(config.get("crosshair_square_thickness", 2)) + dyn)
    ticks = int(config.get("crosshair_sniper_ticks", 0))
    if ticks > 0:
        radius = max(radius, (ticks + 1) * float(config.get("crosshair_sniper_tick_step", 14)) + dyn)
    dot_r = float(config.get("crosshair_dot_size", 2))
    radius = max(radius, dot_r)
    outline = float(config.get("crosshair_outline_thickness", 1)) if bool(config.get("crosshair_outline_show", True)) else 0.0
    shadow = max(abs(int(config.get("crosshair_shadow_offset_x", 1))), abs(int(config.get("crosshair_shadow_offset_y", 1)))) if bool(config.get("crosshair_shadow_show", False)) else 0
    thickness_pad = max(
        float(config.get("crosshair_inner_thickness", 2)),
        float(config.get("crosshair_outer_thickness", 2)),
    )
    span = int(math.ceil((radius + thickness_pad + outline + shadow + 10.0) * 1.42 * scale)) * 2
    return max(84, min(900, span))


def draw_crosshair(
    canvas: Any,
    cx: float,
    cy: float,
    config: dict[str, Any],
    dynamic_gap: float = 0.0,
    zoom: float = 1.0,
    transparent_key: str = "",
    screen_span: int = 0,
    tag: str = "xhair",
) -> None:
    canvas.delete(tag)
    style = str(config.get("crosshair_style", "classic")).strip().lower()
    scale = max(0.25, min(4.0, float(config.get("crosshair_scale", 1.0)))) * max(0.25, float(zoom))
    stretch_key = str(config.get("crosshair_stretch_compensate", "none"))
    stretch_x = CROSSHAIR_STRETCH_FACTORS.get(stretch_key, 1.0)
    sx = scale * stretch_x
    sy = scale

    rot_deg = float(config.get("crosshair_rotation", 0)) % 360.0
    rot_rad = math.radians(rot_deg)
    cos_r = math.cos(rot_rad)
    sin_r = math.sin(rot_rad)
    dyn = max(0.0, float(dynamic_gap))

    main_col = sanitize_hex_color(config.get("crosshair_color", "#00FF66"), "#00FF66", transparent_key)
    dual = bool(config.get("crosshair_dual_color", False))
    dot_col = sanitize_hex_color(config.get("crosshair_dot_color", "#FFFFFF"), "#FFFFFF", transparent_key) if dual else main_col
    circle_col = sanitize_hex_color(config.get("crosshair_circle_color", main_col), main_col, transparent_key) if dual else main_col
    outer_col = sanitize_hex_color(config.get("crosshair_outer_color", "#FFFFFF"), "#FFFFFF", transparent_key) if dual else main_col
    outline_col = sanitize_hex_color(config.get("crosshair_outline_color", "#000000"), "#000000", transparent_key)
    shadow_col = sanitize_hex_color(config.get("crosshair_shadow_color", "#000000"), "#000000", transparent_key)

    show_outline = bool(config.get("crosshair_outline_show", True))
    outline_w = max(0.8, float(config.get("crosshair_outline_thickness", 1))) if show_outline else 0.0
    show_shadow = bool(config.get("crosshair_shadow_show", False))
    sh_dx = float(config.get("crosshair_shadow_offset_x", 1)) * sx
    sh_dy = float(config.get("crosshair_shadow_offset_y", 1)) * sy

    inner_show = bool(config.get("crosshair_inner_show", True))
    if style in ("classic", "t_shape", "sniper") and "crosshair_inner_show" not in config:
        inner_show = True
    outer_show = bool(config.get("crosshair_outer_show", False))
    dot_show = bool(config.get("crosshair_dot_show", False)) or style in ("dot", "circle_dot")
    circle_show = bool(config.get("crosshair_circle_show", False)) or style in ("circle", "circle_dot")
    diag_show = bool(config.get("crosshair_diagonal_show", False)) or style == "cross_x"
    chevron_show = style == "chevron"
    brackets_show = style == "brackets"
    square_show = style == "square"
    t_style = bool(config.get("crosshair_t_style", False)) or style == "t_shape"
    rounded_caps = bool(config.get("crosshair_rounded_caps", False))
    taper = float(config.get("crosshair_taper", 0))
    full_lines = bool(config.get("crosshair_sniper_full_lines", False))

    in_lx = float(config.get("crosshair_inner_length_x", 6))
    in_ly = float(config.get("crosshair_inner_length_y", 6))
    in_th = max(1.0, float(config.get("crosshair_inner_thickness", 2)))
    in_gx = float(config.get("crosshair_inner_gap_x", 4)) + dyn
    in_gy = float(config.get("crosshair_inner_gap_y", 4)) + dyn
    if full_lines and screen_span > 0:
        half_span = (screen_span / max(0.25, scale)) * 0.6
        in_lx = max(in_lx, half_span)
        in_ly = max(in_ly, half_span)

    out_lx = float(config.get("crosshair_outer_length_x", 4))
    out_ly = float(config.get("crosshair_outer_length_y", 4))
    out_th = max(1.0, float(config.get("crosshair_outer_thickness", 2)))
    out_gx = float(config.get("crosshair_outer_gap_x", 12)) + dyn
    out_gy = float(config.get("crosshair_outer_gap_y", 12)) + dyn
    out_t = bool(config.get("crosshair_outer_t_style", False))

    hide_top = t_style
    hide_bottom = bool(config.get("crosshair_hide_bottom", False))
    hide_left = bool(config.get("crosshair_hide_left", False))
    hide_right = bool(config.get("crosshair_hide_right", False))

    def draw_polyline(local_pts: list[tuple[float, float]], thickness: float, color: str, ox: float, oy: float, extra: float, closed: bool = False) -> None:
        flat: list[float] = []
        for lx, ly in local_pts:
            rx, ry = _rot(lx, ly, cos_r, sin_r, sx, sy, cx + ox, cy + oy)
            flat.extend([rx, ry])
        w_px = max(1.0, (thickness + extra * 2.0) * scale)
        if closed:
            canvas.create_polygon(*flat, fill="", outline=color, width=w_px, joinstyle="round" if rounded_caps else "miter", tags=(tag,))
        else:
            canvas.create_line(*flat, fill=color, width=w_px, capstyle="round" if rounded_caps else "butt", joinstyle="round" if rounded_caps else "miter", tags=(tag,))

    def draw_circle_pass(color: str, ox: float, oy: float, extra: float) -> None:
        rx_val = (float(config.get("crosshair_circle_radius_x", 14)) + dyn)
        ry_val = (float(config.get("crosshair_circle_radius_y", 14)) + dyn)
        th_val = max(1.0, float(config.get("crosshair_circle_thickness", 2)))
        segs = max(1, min(4, int(config.get("crosshair_circle_segments", 1))))
        if rx_val <= 0 or ry_val <= 0:
            return
        w_px = max(1.0, (th_val + extra * 2.0) * scale)
        steps = 48
        if segs == 1:
            pts: list[float] = []
            for i in range(steps):
                a = (2.0 * math.pi * i) / steps
                px, py = _rot(math.cos(a) * rx_val, math.sin(a) * ry_val, cos_r, sin_r, sx, sy, cx + ox, cy + oy)
                pts.extend([px, py])
            canvas.create_polygon(*pts, fill="", outline=color, width=w_px, smooth=False, tags=(tag,))
        else:
            arc_deg = 360.0 / segs
            gap_deg = 34.0 if segs == 4 else (42.0 if segs == 3 else 50.0)
            span_deg = max(12.0, arc_deg - gap_deg)
            for s_idx in range(segs):
                start_d = s_idx * arc_deg + gap_deg / 2.0 - rot_deg
                sub_steps = 16
                pts = []
                for i in range(sub_steps + 1):
                    a = math.radians(start_d + (span_deg * i) / sub_steps)
                    px, py = _rot(math.cos(a) * rx_val, math.sin(a) * ry_val, 1.0, 0.0, sx, sy, cx + ox, cy + oy)
                    pts.extend([px, py])
                canvas.create_line(*pts, fill=color, width=w_px, capstyle="round" if rounded_caps else "butt", tags=(tag,))

    def draw_arm_set(
        arms: list[tuple[float, float, float]],
        thickness: float,
        color: str,
        ox: float,
        oy: float,
        extra: float,
        use_taper: float,
    ) -> None:
        for angle_deg, gap_v, len_v in arms:
            if len_v <= 0:
                continue
            rad = math.radians(angle_deg)
            if rounded_caps and use_taper <= 0:
                ux, uy = math.cos(rad), math.sin(rad)
                draw_polyline([(ux * gap_v, uy * gap_v), (ux * (gap_v + len_v), uy * (gap_v + len_v))], thickness, color, ox, oy, extra)
            else:
                poly = _arm_polygon(rad, gap_v, len_v, thickness, use_taper, extra, cos_r, sin_r, sx, sy, cx + ox, cy + oy)
                canvas.create_polygon(*poly, fill=color, outline="", tags=(tag,))

    def draw_dot_pass(color: str, ox: float, oy: float, extra: float) -> None:
        size = max(1.0, float(config.get("crosshair_dot_size", 2)))
        shape = str(config.get("crosshair_dot_shape", "circle")).lower()
        r = size / 2.0 + extra
        bcx, bcy = cx + ox, cy + oy
        if shape == "square":
            pts = [(-r, -r), (r, -r), (r, r), (-r, r)]
            flat: list[float] = []
            for lx, ly in pts:
                px, py = _rot(lx, ly, cos_r, sin_r, sx, sy, bcx, bcy)
                flat.extend([px, py])
            canvas.create_polygon(*flat, fill=color, outline="", tags=(tag,))
        elif shape == "diamond":
            rd = r * 1.25
            pts = [(0.0, -rd), (rd, 0.0), (0.0, rd), (-rd, 0.0)]
            flat = []
            for lx, ly in pts:
                px, py = _rot(lx, ly, cos_r, sin_r, sx, sy, bcx, bcy)
                flat.extend([px, py])
            canvas.create_polygon(*flat, fill=color, outline="", tags=(tag,))
        else:
            canvas.create_oval(bcx - r * sx, bcy - r * sy, bcx + r * sx, bcy + r * sy, fill=color, outline="", tags=(tag,))

    def render_layer(override_color: str | None, ox: float, oy: float, extra: float) -> None:
        c_main = override_color or main_col
        c_out = override_color or outer_col
        c_cir = override_color or circle_col
        c_dot = override_color or dot_col

        if circle_show:
            draw_circle_pass(c_cir, ox, oy, extra)

        if square_show:
            hs = float(config.get("crosshair_square_size", 14)) + dyn
            sth = max(1.0, float(config.get("crosshair_square_thickness", 2)))
            draw_polyline([(-hs, -hs), (hs, -hs), (hs, hs), (-hs, hs)], sth, c_cir, ox, oy, extra, closed=True)

        if brackets_show:
            bw = float(config.get("crosshair_brackets_width", 16)) + dyn
            bh = float(config.get("crosshair_brackets_height", 22)) / 2.0 + dyn * 0.4
            hook = max(2.0, float(config.get("crosshair_brackets_hook", 6)))
            draw_polyline([(-bw + hook, -bh), (-bw, -bh), (-bw, bh), (-bw + hook, bh)], in_th, c_main, ox, oy, extra)
            draw_polyline([(bw - hook, -bh), (bw, -bh), (bw, bh), (bw - hook, bh)], in_th, c_main, ox, oy, extra)

        if chevron_show:
            c_sz = max(3.0, float(config.get("crosshair_chevron_size", 10)))
            half_ang = math.radians(max(15.0, min(75.0, float(config.get("crosshair_chevron_angle", 90)) / 2.0)))
            dx = math.sin(half_ang) * c_sz
            dy = math.cos(half_ang) * c_sz
            draw_polyline([(-dx, dy + dyn * 0.5), (0.0, dyn * 0.5), (dx, dy + dyn * 0.5)], in_th, c_main, ox, oy, extra)

        if outer_show:
            o_arms: list[tuple[float, float, float]] = []
            if not out_t:
                o_arms.append((270.0, out_gy, out_ly))
            o_arms.append((90.0, out_gy, out_ly))
            o_arms.append((180.0, out_gx, out_lx))
            o_arms.append((0.0, out_gx, out_lx))
            draw_arm_set(o_arms, out_th, c_out, ox, oy, extra, 0.0)

        if diag_show:
            d_len = float(config.get("crosshair_diagonal_length", 6))
            d_gap = float(config.get("crosshair_diagonal_gap", 8)) + dyn
            d_th = max(1.0, float(config.get("crosshair_diagonal_thickness", 1)))
            d_arms = [(45.0, d_gap, d_len), (135.0, d_gap, d_len), (225.0, d_gap, d_len), (315.0, d_gap, d_len)]
            draw_arm_set(d_arms, d_th, c_main, ox, oy, extra, taper)

        if inner_show:
            i_arms: list[tuple[float, float, float]] = []
            if not hide_top:
                i_arms.append((270.0, in_gy, in_ly))
            if not hide_bottom:
                i_arms.append((90.0, in_gy, in_ly))
            if not hide_left:
                i_arms.append((180.0, in_gx, in_lx))
            if not hide_right:
                i_arms.append((0.0, in_gx, in_lx))
            draw_arm_set(i_arms, in_th, c_main, ox, oy, extra, taper)

        ticks = max(0, min(12, int(config.get("crosshair_sniper_ticks", 0))))
        if ticks > 0:
            step = max(4.0, float(config.get("crosshair_sniper_tick_step", 14)))
            tsz = max(2.0, float(config.get("crosshair_sniper_tick_size", 5))) / 2.0
            t_th = max(1.0, min(in_th, 2.0))
            for idx in range(1, ticks + 1):
                dist = idx * step + dyn
                if not hide_right:
                    draw_polyline([(dist, -tsz), (dist, tsz)], t_th, c_main, ox, oy, extra)
                if not hide_left:
                    draw_polyline([(-dist, -tsz), (-dist, tsz)], t_th, c_main, ox, oy, extra)
                if not hide_bottom:
                    draw_polyline([(-tsz, dist), (tsz, dist)], t_th, c_main, ox, oy, extra)
                if not hide_top:
                    draw_polyline([(-tsz, -dist), (tsz, -dist)], t_th, c_main, ox, oy, extra)

        if dot_show:
            draw_dot_pass(c_dot, ox, oy, extra)

    if show_shadow:
        render_layer(shadow_col, sh_dx, sh_dy, outline_w if show_outline else 0.0)
    if show_outline and outline_w > 0:
        render_layer(outline_col, 0.0, 0.0, outline_w)
    render_layer(None, 0.0, 0.0, 0.0)
