from __future__ import annotations

import ctypes
import re
import threading
import time
from typing import Any, Callable

from .constants import COLOR_PRESETS, is_windows
from .crosshair import CROSSHAIR_DEFAULTS, CROSSHAIR_KEYS, apply_crosshair_profile_data, sanitize_hex_color

MACRO_KEY_RE = re.compile(r"^macro_(\d+)$")
VALID_MACRO_MODES = ("once", "toggle", "hold")

MACRO_MODE_LABELS: dict[str, str] = {
    "once": "Однократно",
    "toggle": "Переключатель",
    "hold": "Удержание",
}

ACTION_SPECS: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("key_tap", "Клавиатура и мышь", "Нажать клавишу", "key", "E", "Одиночное нажатие клавиши или сочетания (например E, SPACE, CTRL+R)"),
    ("key_down", "Клавиатура и мышь", "Зажать клавишу", "key", "SHIFT", "Удерживает клавишу нажатой (при выходе автоматически отпускается)"),
    ("key_up", "Клавиатура и мышь", "Отпустить клавишу", "key", "SHIFT", "Отпускает ранее зажатую клавишу"),
    ("mouse_click", "Клавиатура и мышь", "Клик мышью", "mouse", "left", "Нажатие кнопки мыши: left, right, middle, x1, x2"),
    ("mouse_down", "Клавиатура и мышь", "Зажать кнопку мыши", "mouse", "left", "Удерживает кнопку мыши до отпускания или конца сессии"),
    ("mouse_up", "Клавиатура и мышь", "Отпустить кнопку мыши", "mouse", "left", "Отпускает кнопку мыши"),
    ("delay", "Клавиатура и мышь", "Пауза (мс)", "int", "80", "Задержка перед следующим шагом (1–10000 мс)"),
    ("crosshair_toggle", "Прицел", "Показать / скрыть прицел", "none", "", "Переключает видимость экранного прицела"),
    ("crosshair_show", "Прицел", "Показать прицел", "none", "", "Включает отображение прицела"),
    ("crosshair_hide", "Прицел", "Скрыть прицел", "none", "", "Скрывает отображение прицела"),
    ("crosshair_color", "Прицел", "Цвет прицела", "color", "#FF1E37", "Меняет основной цвет прицела (#RRGGBB)"),
    ("crosshair_color_cycle", "Прицел", "Цикл цветов прицела", "color_list", "#00FF66,#FF1E37,#00E5FF,#FFE600,#FFFFFF", "Переключает цвет по кругу через запятую"),
    ("crosshair_dot_color", "Прицел", "Цвет центральной точки", "color", "#FFFFFF", "Включает раздельный цвет и задаёт цвет точки"),
    ("crosshair_outline_color", "Прицел", "Цвет обводки прицела", "color", "#000000", "Меняет цвет контура прицела"),
    ("crosshair_size", "Прицел", "Длина линий прицела", "delta_int", "6", "Точное число (8) или сдвиг (+2 / -2)"),
    ("crosshair_gap", "Прицел", "Зазор прицела", "delta_int", "4", "Точное число (3) или сдвиг (+1 / -1)"),
    ("crosshair_thickness", "Прицел", "Толщина линий", "delta_int", "2", "Точное число (2) или сдвиг (+1 / -1)"),
    ("crosshair_dot_size", "Прицел", "Размер точки", "delta_int", "3", "Точное число (4) или сдвиг (+1 / -1)"),
    ("crosshair_circle_radius", "Прицел", "Радиус кольца", "delta_int", "14", "Точное число (18) или сдвиг (+4 / -4)"),
    ("crosshair_scale", "Прицел", "Масштаб прицела", "delta_float", "0.75", "Множитель 0.25–4.00 или сдвиг (+0.15 / -0.15)"),
    ("crosshair_alpha", "Прицел", "Прозрачность прицела", "delta_float", "0.85", "Значение 0.05–1.00 или сдвиг (+0.1 / -0.1)"),
    ("crosshair_style", "Прицел", "Стиль прицела", "crosshair_style", "dot", "Быстрая смена формы прицела"),
    ("crosshair_profile", "Прицел", "Сменить прицел целиком", "crosshair_profile", "", "Переключает все параметры на сохранённый слот из этого конфига"),
    ("crosshair_profile_next", "Прицел", "Следующий слот прицела", "none", "", "Переключает сохранённые слоты прицела по кругу"),
    ("crosshair_reset", "Прицел", "Сбросить прицел конфига", "none", "", "Возвращает исходный прицел из этого .Vconf"),
    ("color_brightness", "Цвета и яркость", "Яркость экрана", "delta_int", "15", "Значение от -50 до 50 или сдвиг (+10 / -10)"),
    ("color_gamma", "Цвета и яркость", "Гамма экрана", "delta_float", "1.35", "Значение 0.50–2.50 или сдвиг (+0.15 / -0.15)"),
    ("color_contrast", "Цвета и яркость", "Контраст экрана", "delta_float", "1.15", "Значение 0.50–2.00 или сдвиг (+0.10 / -0.10)"),
    ("color_vibrance", "Цвета и яркость", "Digital Vibrance (NVIDIA)", "delta_int", "80", "Значение 0–100 или сдвиг (+10 / -10)"),
    ("color_preset", "Цвета и яркость", "Цветовой пресет целиком", "color_preset", "Яркий FPS", "Применяет полный набор гаммы, яркости, контраста, RGB и Vibrance"),
    ("color_set", "Цвета и яркость", "Набор цветов целиком", "color_bundle", "gamma=1.30,brightness=12,contrast=1.12,r=1.00,g=1.00,b=1.00,vibrance=80", "Произвольные значения всех цветовых параметров одной командой"),
    ("color_reset", "Цвета и яркость", "Сбросить цвета", "none", "", "Возвращает исходные цвета экрана до активации макросов"),
    ("overlay_toggle", "Оверлей", "Показать / скрыть оверлей", "none", "", "Переключает видимость HUD-оверлея статистики"),
    ("overlay_mode", "Оверлей", "Режим оверлея", "overlay_preset", "advanced", "Переключает объём метрик: fps_only, basic, advanced"),
)

ACTION_MAP: dict[str, tuple[str, str, str, str, str, str]] = {item[0]: item for item in ACTION_SPECS}

COLOR_PRESET_ALIASES: dict[str, str] = {
    "default": "Стандарт",
    "standard": "Стандарт",
    "bright": "Яркий FPS",
    "esports": "Яркий FPS",
    "fps": "Яркий FPS",
    "contrast": "Контраст",
    "warm": "Тёплый",
    "cold": "Холодный чёткий",
    "night": "Ночное зрение",
    "night_vision": "Ночное зрение",
    "dark": "Ночное зрение",
}

MACRO_TEMPLATES: tuple[tuple[str, dict[str, Any]], ...] = (
    (
        "Смена прицела",
        {
            "name": "Следующий прицел",
            "trigger": "MOUSE4",
            "mode": "once",
            "enabled": True,
            "repeat": 1,
            "actions": [("crosshair_profile_next", "")],
            "revert": [],
        },
    ),
    (
        "Ночное зрение",
        {
            "name": "Ночное зрение",
            "trigger": "ALT+1",
            "mode": "toggle",
            "enabled": True,
            "repeat": 1,
            "actions": [("color_preset", "Ночное зрение")],
            "revert": [],
        },
    ),
    (
        "Цикл цвета",
        {
            "name": "Цвет прицела",
            "trigger": "F8",
            "mode": "once",
            "enabled": True,
            "repeat": 1,
            "actions": [("crosshair_color_cycle", "#00FF66,#FF1E37,#00E5FF,#FFE600,#FFFFFF")],
            "revert": [],
        },
    ),
    (
        "Скрыть/показать HUD",
        {
            "name": "Оверлей статистики",
            "trigger": "ALT+R",
            "mode": "once",
            "enabled": True,
            "repeat": 1,
            "actions": [("overlay_toggle", "")],
            "revert": [],
        },
    ),
    (
        "Уменьшить прицел",
        {
            "name": "Точный прицел (удерж.)",
            "trigger": "MOUSE5",
            "mode": "hold",
            "enabled": True,
            "repeat": 1,
            "actions": [("crosshair_scale", "0.60"), ("crosshair_color", "#FF1E37")],
            "revert": [],
        },
    ),
    (
        "Серия клавиш",
        {
            "name": "Комбинация клавиш",
            "trigger": "F6",
            "mode": "once",
            "enabled": True,
            "repeat": 1,
            "actions": [("key_tap", "E"), ("delay", "80"), ("key_tap", "R")],
            "revert": [],
        },
    ),
)

VK_MAP: dict[str, int] = {
    "MOUSE1": 0x01,
    "LMB": 0x01,
    "MOUSE2": 0x02,
    "RMB": 0x02,
    "MOUSE3": 0x04,
    "MMB": 0x04,
    "MOUSE4": 0x05,
    "XMB1": 0x05,
    "XBUTTON1": 0x05,
    "MOUSE5": 0x06,
    "XMB2": 0x06,
    "XBUTTON2": 0x06,
    "BACKSPACE": 0x08,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "SHIFT": 0x10,
    "CTRL": 0x11,
    "CONTROL": 0x11,
    "ALT": 0x12,
    "PAUSE": 0x13,
    "CAPSLOCK": 0x14,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "SPACE": 0x20,
    "PAGEUP": 0x21,
    "PGUP": 0x21,
    "PAGEDOWN": 0x22,
    "PGDN": 0x22,
    "END": 0x23,
    "HOME": 0x24,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "INSERT": 0x2D,
    "INS": 0x2D,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "LWIN": 0x5B,
    "RWIN": 0x5C,
    "NUMLOCK": 0x90,
    "SCROLLLOCK": 0x91,
    "LSHIFT": 0xA0,
    "RSHIFT": 0xA1,
    "LCTRL": 0xA2,
    "RCTRL": 0xA3,
    "LALT": 0xA4,
    "RALT": 0xA5,
    "SEMICOLON": 0xBA,
    "PLUS": 0xBB,
    "EQUAL": 0xBB,
    "COMMA": 0xBC,
    "MINUS": 0xBD,
    "PERIOD": 0xBE,
    "DOT": 0xBE,
    "SLASH": 0xBF,
    "TILDE": 0xC0,
    "GRAVE": 0xC0,
    "LBRACKET": 0xDB,
    "BACKSLASH": 0xDC,
    "RBRACKET": 0xDD,
    "QUOTE": 0xDE,
    "NUMMUL": 0x6A,
    "NUMADD": 0x6B,
    "NUMSUB": 0x6D,
    "NUMDEC": 0x6E,
    "NUMDIV": 0x6F,
}
for _ch_code in range(ord("A"), ord("Z") + 1):
    VK_MAP[chr(_ch_code)] = _ch_code
for _d in range(10):
    VK_MAP[str(_d)] = 0x30 + _d
    VK_MAP[f"NUM{_d}"] = 0x60 + _d
for _fn in range(1, 25):
    VK_MAP[f"F{_fn}"] = 0x6F + _fn

MODIFIER_VKS: dict[str, int] = {
    "CTRL": 0x11,
    "CONTROL": 0x11,
    "LCTRL": 0xA2,
    "RCTRL": 0xA3,
    "SHIFT": 0x10,
    "LSHIFT": 0xA0,
    "RSHIFT": 0xA1,
    "ALT": 0x12,
    "LALT": 0xA4,
    "RALT": 0xA5,
}

EXTENDED_VKS = {
    0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
    0x2D, 0x2E, 0x5B, 0x5C, 0x6F, 0xA3, 0xA5,
}

TK_KEYSYM_MAP: dict[str, str] = {
    "Return": "ENTER",
    "Escape": "ESC",
    "BackSpace": "BACKSPACE",
    "Tab": "TAB",
    "space": "SPACE",
    "Delete": "DELETE",
    "Insert": "INSERT",
    "Home": "HOME",
    "End": "END",
    "Prior": "PGUP",
    "Next": "PGDN",
    "Up": "UP",
    "Down": "DOWN",
    "Left": "LEFT",
    "Right": "RIGHT",
    "Caps_Lock": "CAPSLOCK",
    "Num_Lock": "NUMLOCK",
    "Scroll_Lock": "SCROLLLOCK",
    "Pause": "PAUSE",
    "grave": "GRAVE",
    "asciitilde": "TILDE",
    "minus": "MINUS",
    "underscore": "MINUS",
    "equal": "EQUAL",
    "plus": "PLUS",
    "bracketleft": "LBRACKET",
    "bracketright": "RBRACKET",
    "backslash": "BACKSLASH",
    "semicolon": "SEMICOLON",
    "apostrophe": "QUOTE",
    "comma": "COMMA",
    "period": "PERIOD",
    "slash": "SLASH",
    "KP_0": "NUM0",
    "KP_1": "NUM1",
    "KP_2": "NUM2",
    "KP_3": "NUM3",
    "KP_4": "NUM4",
    "KP_5": "NUM5",
    "KP_6": "NUM6",
    "KP_7": "NUM7",
    "KP_8": "NUM8",
    "KP_9": "NUM9",
    "KP_Add": "NUMADD",
    "KP_Subtract": "NUMSUB",
    "KP_Multiply": "NUMMUL",
    "KP_Divide": "NUMDIV",
    "KP_Decimal": "NUMDEC",
    "KP_Enter": "ENTER",
}

MOUSE_BUTTON_FLAGS: dict[str, tuple[int, int, int]] = {
    "left": (0x0002, 0x0004, 0),
    "right": (0x0008, 0x0010, 0),
    "middle": (0x0020, 0x0040, 0),
    "x1": (0x0080, 0x0100, 1),
    "x2": (0x0080, 0x0100, 2),
}

MOUSE_LABELS: dict[str, str] = {
    "left": "ЛКМ (left)",
    "right": "ПКМ (right)",
    "middle": "СКМ (middle)",
    "x1": "Боковая 1 (x1)",
    "x2": "Боковая 2 (x2)",
}


def normalize_hotkey_str(raw: str) -> str:
    parts = [p.strip().upper() for p in str(raw or "").replace("-", "+").split("+") if p.strip()]
    if not parts:
        return ""
    mods: list[str] = []
    main = ""
    for part in parts:
        if part in ("CTRL", "CONTROL"):
            if "CTRL" not in mods:
                mods.append("CTRL")
        elif part in ("SHIFT",):
            if "SHIFT" not in mods:
                mods.append("SHIFT")
        elif part in ("ALT",):
            if "ALT" not in mods:
                mods.append("ALT")
        else:
            main = part
    if not main and mods:
        main = mods.pop()
    return "+".join([*mods, main]) if main else ""


def parse_hotkey(raw: str) -> tuple[tuple[int, ...], int] | None:
    norm = normalize_hotkey_str(raw)
    if not norm:
        return None
    parts = norm.split("+")
    mods: list[int] = []
    for p in parts[:-1]:
        vk = MODIFIER_VKS.get(p) or VK_MAP.get(p)
        if vk is None:
            return None
        if vk not in mods:
            mods.append(vk)
    main_vk = VK_MAP.get(parts[-1])
    if main_vk is None:
        return None
    return (tuple(mods), main_vk)


def tk_key_event_to_hotkey(event: Any) -> str | None:
    ks = str(getattr(event, "keysym", "") or "")
    if not ks or ks in ("Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R"):
        return None
    mapped = TK_KEYSYM_MAP.get(ks)
    if not mapped:
        up = ks.upper()
        if up in VK_MAP:
            mapped = up
        else:
            kc = int(getattr(event, "keycode", 0) or 0)
            if 0x41 <= kc <= 0x5A:
                mapped = chr(kc)
            elif 0x30 <= kc <= 0x39:
                mapped = chr(kc)
            else:
                return None
    state = int(getattr(event, "state", 0) or 0)
    mods: list[str] = []
    if state & 0x0004:
        mods.append("CTRL")
    if state & 0x0001 and mapped not in ("SHIFT",):
        mods.append("SHIFT")
    if state & 0x0008 or state & 0x20000:
        mods.append("ALT")
    return "+".join([*mods, mapped])


def sanitize_macro_name(raw_name: str) -> str:
    cleaned = str(raw_name or "").replace("|", " ").replace("=", " ").replace(";", " ").replace("\r", " ").replace("\n", " ").strip()
    return re.sub(r"\s+", " ", cleaned)[:44]


def _encode_actions(steps: list[tuple[str, str]]) -> str:
    parts: list[str] = []
    for act, arg in steps:
        clean_act = str(act).strip().lower()
        if not clean_act:
            continue
        clean_arg = str(arg or "").replace("|", "").replace(";", "").replace("\r", "").replace("\n", "").strip()
        parts.append(f"{clean_act}:{clean_arg}" if clean_arg else clean_act)
    return ";".join(parts)


def _decode_actions(raw: str) -> list[tuple[str, str]]:
    steps: list[tuple[str, str]] = []
    for token in str(raw or "").split(";"):
        item = token.strip()
        if not item:
            continue
        if ":" in item:
            act, arg = item.split(":", 1)
            steps.append((act.strip().lower(), arg.strip()))
        else:
            steps.append((item.lower(), ""))
    return steps


def parse_macro_value(raw_value: str) -> dict[str, Any] | None:
    parts = [p.strip() for p in str(raw_value or "").split("|") if p.strip()]
    if not parts or "=" in parts[0]:
        return None
    name = sanitize_macro_name(parts[0])
    if not name:
        return None
    data: dict[str, Any] = {
        "name": name,
        "trigger": "",
        "mode": "once",
        "enabled": True,
        "repeat": 1,
        "actions": [],
        "revert": [],
    }
    for token in parts[1:]:
        if "=" not in token:
            continue
        k, v = token.split("=", 1)
        key = k.strip().lower()
        val = v.strip()
        if key == "trigger":
            data["trigger"] = normalize_hotkey_str(val)
        elif key == "mode" and val.lower() in VALID_MACRO_MODES:
            data["mode"] = val.lower()
        elif key == "enabled":
            data["enabled"] = val.lower() not in ("false", "0", "no", "off")
        elif key == "repeat":
            try:
                data["repeat"] = max(1, min(50, int(val)))
            except ValueError:
                data["repeat"] = 1
        elif key == "actions":
            data["actions"] = _decode_actions(val)
        elif key == "revert":
            data["revert"] = _decode_actions(val)
    return data


def validate_macro_line(key: str, raw_value: str) -> tuple[str, str] | None:
    if not MACRO_KEY_RE.match(key):
        return ("error", f"{key}: ожидается имя macro_1, macro_2, ...")
    parsed = parse_macro_value(raw_value)
    if parsed is None:
        return ("error", f"{key}: укажите имя макроса перед символом '|'")
    if parsed["trigger"] and parse_hotkey(parsed["trigger"]) is None:
        return ("error", f"{key}: неизвестная клавиша '{parsed['trigger']}'")
    for act, _ in (*parsed["actions"], *parsed["revert"]):
        if act not in ACTION_MAP:
            return ("warning", f"{key}: неизвестное действие макроса '{act}'")
    return None


def serialize_macro(index: int, macro: dict[str, Any]) -> str:
    name = sanitize_macro_name(macro.get("name", f"Макрос {index}")) or f"Макрос {index}"
    trigger = normalize_hotkey_str(macro.get("trigger", ""))
    mode = str(macro.get("mode", "once")).lower()
    if mode not in VALID_MACRO_MODES:
        mode = "once"
    enabled = "true" if bool(macro.get("enabled", True)) else "false"
    try:
        repeat = max(1, min(50, int(macro.get("repeat", 1))))
    except (ValueError, TypeError):
        repeat = 1
    actions_s = _encode_actions(list(macro.get("actions", [])))
    revert_s = _encode_actions(list(macro.get("revert", [])))
    fields = [
        name,
        f"trigger={trigger}",
        f"mode={mode}",
        f"enabled={enabled}",
        f"repeat={repeat}",
        f"actions={actions_s}",
    ]
    if revert_s:
        fields.append(f"revert={revert_s}")
    return f"macro_{int(index)}=" + "|".join(fields)


def parse_macros_from_extra(extra_lines: list[str] | None) -> list[dict[str, Any]]:
    indexed: list[tuple[int, int, dict[str, Any]]] = []
    for order, line in enumerate(extra_lines or []):
        stripped = str(line).strip()
        if "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        m = MACRO_KEY_RE.match(key.strip())
        if not m:
            continue
        parsed = parse_macro_value(val.strip())
        if parsed is not None:
            indexed.append((int(m.group(1)), order, parsed))
    indexed.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in indexed]


def replace_macros_in_extra(extra_lines: list[str] | None, macros: list[dict[str, Any]]) -> list[str]:
    kept: list[str] = []
    for line in extra_lines or []:
        stripped = str(line).strip()
        if not stripped:
            continue
        if "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if MACRO_KEY_RE.match(key):
                continue
        kept.append(stripped)
    new_lines = [
        serialize_macro(idx, item)
        for idx, item in enumerate(macros, start=1)
        if sanitize_macro_name(item.get("name", ""))
    ]
    return [*kept, *new_lines]


def format_action_summary(action: str, arg: str) -> str:
    spec = ACTION_MAP.get(action)
    label = spec[2] if spec else action
    if not arg:
        return label
    if action == "delay":
        return f"Пауза {arg} мс"
    if action == "mouse_click":
        return f"Клик {MOUSE_LABELS.get(arg.lower(), arg)}"
    return f"{label}: {arg}"


def summarize_macro_steps(steps: list[tuple[str, str]], limit: int = 3) -> str:
    if not steps:
        return "Нет действий"
    shown = [format_action_summary(a, v) for a, v in steps[:limit]]
    if len(steps) > limit:
        shown.append(f"+{len(steps) - limit}")
    return " → ".join(shown)


def apply_numeric_delta(current: float, raw_arg: str, lo: float, hi: float, as_int: bool = False) -> float | int:
    text = str(raw_arg or "").strip().replace(",", ".")
    if not text:
        return int(round(current)) if as_int else round(current, 2)
    is_delta = text[0] in ("+", "-")
    try:
        val = float(text)
    except ValueError:
        return int(round(current)) if as_int else round(current, 2)
    if is_delta and not (lo < 0 and text.startswith("-") and not text.startswith("--") and abs(val) > (hi - lo) * 0.6):
        out = current + val
    else:
        out = val
    out = max(lo, min(hi, out))
    return int(round(out)) if as_int else round(out, 2)


def parse_color_bundle(raw_arg: str, current: dict[str, Any]) -> dict[str, Any]:
    updated = dict(current)
    key_alias = {
        "gamma": ("gamma", 0.5, 2.5, False),
        "brightness": ("brightness", -50, 50, True),
        "bright": ("brightness", -50, 50, True),
        "contrast": ("contrast", 0.5, 2.0, False),
        "r": ("red_gain", 0.5, 1.5, False),
        "red": ("red_gain", 0.5, 1.5, False),
        "red_gain": ("red_gain", 0.5, 1.5, False),
        "g": ("green_gain", 0.5, 1.5, False),
        "green": ("green_gain", 0.5, 1.5, False),
        "green_gain": ("green_gain", 0.5, 1.5, False),
        "b": ("blue_gain", 0.5, 1.5, False),
        "blue": ("blue_gain", 0.5, 1.5, False),
        "blue_gain": ("blue_gain", 0.5, 1.5, False),
        "vibrance": ("digital_vibrance", 0, 100, True),
        "digital_vibrance": ("digital_vibrance", 0, 100, True),
    }
    for part in str(raw_arg or "").split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        meta = key_alias.get(k.strip().lower())
        if not meta:
            continue
        real_key, lo, hi, as_int = meta
        try:
            num = float(v.strip().replace(",", "."))
        except ValueError:
            continue
        clamped = max(lo, min(hi, num))
        updated[real_key] = int(round(clamped)) if as_int else round(clamped, 2)
    return updated


def resolve_color_preset(raw_name: str) -> dict[str, Any] | None:
    token = str(raw_name or "").strip()
    if not token:
        return None
    if token in COLOR_PRESETS:
        return dict(COLOR_PRESETS[token])
    low = token.lower()
    for name, vals in COLOR_PRESETS.items():
        if name.lower() == low:
            return dict(vals)
    aliased = COLOR_PRESET_ALIASES.get(low)
    if aliased and aliased in COLOR_PRESETS:
        return dict(COLOR_PRESETS[aliased])
    return None


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_uint32),
        ("wParamL", ctypes.c_uint16),
        ("wParamH", ctypes.c_uint16),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("union", _INPUT_UNION),
    ]


def _send_vk(vk: int, is_up: bool) -> None:
    if not is_windows():
        return
    try:
        user32 = ctypes.windll.user32
        scan = int(user32.MapVirtualKeyW(int(vk), 0)) & 0xFFFF
        flags = 0x0002 if is_up else 0x0000
        if vk in EXTENDED_VKS:
            flags |= 0x0001
        inp = _INPUT()
        inp.type = 1
        inp.union.ki = _KEYBDINPUT(wVk=int(vk) & 0xFFFF, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
    except Exception:
        pass


def _send_mouse(button: str, is_up: bool) -> None:
    if not is_windows():
        return
    spec = MOUSE_BUTTON_FLAGS.get(button.lower())
    if not spec:
        return
    down_f, up_f, data = spec
    try:
        inp = _INPUT()
        inp.type = 0
        inp.union.mi = _MOUSEINPUT(dx=0, dy=0, mouseData=data, dwFlags=up_f if is_up else down_f, time=0, dwExtraInfo=0)
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
    except Exception:
        pass


def _is_vk_down(vk: int) -> bool:
    if not is_windows():
        return False
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(int(vk)) & 0x8000)
    except Exception:
        return False


def is_hotkey_pressed(parsed: tuple[tuple[int, ...], int], probe: Callable[[int], bool] = _is_vk_down) -> bool:
    mods, main_vk = parsed
    if not probe(main_vk):
        return False
    for m_vk in mods:
        if not probe(m_vk):
            return False
    return True


def has_overlay_or_crosshair_macros(macros: list[dict[str, Any]]) -> tuple[bool, bool]:
    uses_xhair = False
    uses_hud = False
    for m in macros:
        if not m.get("enabled", True):
            continue
        for act, _ in (*m.get("actions", []), *m.get("revert", [])):
            if act.startswith("crosshair_"):
                uses_xhair = True
            elif act.startswith("overlay_"):
                uses_hud = True
    return uses_xhair, uses_hud


class MacroRunner:
    def __init__(
        self,
        base_config: dict[str, Any],
        crosshair_profiles: list[dict[str, Any]],
        macros: list[dict[str, Any]],
        on_crosshair_update: Callable[[dict[str, Any]], None],
        on_crosshair_toggle: Callable[[bool | None], None],
        on_color_apply: Callable[[dict[str, Any]], None],
        on_color_reset: Callable[[], None],
        on_overlay_toggle: Callable[[bool | None], None],
        on_overlay_mode: Callable[[str], None],
        is_target_focused: Callable[[], bool] | None = None,
        log: Callable[[str, str], None] | None = None,
        macros_enabled: bool = True,
        only_when_focused: bool = False,
        crosshair_hotkey: str = "",
        overlay_hotkey: str = "",
        key_sender: Callable[[int, bool], None] | None = None,
        mouse_sender: Callable[[str, bool], None] | None = None,
    ) -> None:
        self._base_xhair = {k: base_config.get(k, CROSSHAIR_DEFAULTS[k]) for k in CROSSHAIR_KEYS}
        self._cur_xhair = dict(self._base_xhair)
        self._color_keys = ("gamma", "brightness", "contrast", "red_gain", "green_gain", "blue_gain", "digital_vibrance")
        self._base_color = {k: base_config.get(k) for k in self._color_keys}
        self._cur_color = dict(self._base_color)
        self._profiles = list(crosshair_profiles)
        self._profile_idx = -1
        self._color_cycle_idx: dict[str, int] = {}
        self._macros = [m for m in macros if m.get("enabled", True) and m.get("trigger")] if macros_enabled else []
        self._on_crosshair_update = on_crosshair_update
        self._on_crosshair_toggle = on_crosshair_toggle
        self._on_color_apply = on_color_apply
        self._on_color_reset = on_color_reset
        self._on_overlay_toggle = on_overlay_toggle
        self._on_overlay_mode = on_overlay_mode
        self._is_focused = is_target_focused
        self._log = log
        self._only_when_focused = bool(only_when_focused)
        self._xhair_hk = parse_hotkey(crosshair_hotkey)
        self._overlay_hk = parse_hotkey(overlay_hotkey)
        self._send_key_fn = key_sender or _send_vk
        self._send_mouse_fn = mouse_sender or _send_mouse
        self._stop = threading.Event()
        self._state_lock = threading.Lock()
        self._held_keys: set[int] = set()
        self._held_mouse: set[str] = set()
        self._toggle_active: dict[int, bool] = {}
        self._toggle_snapshots: dict[int, tuple[dict[str, Any], dict[str, Any], bool, bool]] = {}
        self._thread: threading.Thread | None = None

    def has_any_binding(self) -> bool:
        return bool(self._macros or self._xhair_hk or self._overlay_hk)

    def start(self) -> bool:
        if not self.has_any_binding():
            return False
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._release_all_inputs()

    def _release_all_inputs(self) -> None:
        with self._state_lock:
            keys = list(self._held_keys)
            buttons = list(self._held_mouse)
            self._held_keys.clear()
            self._held_mouse.clear()
        for vk in keys:
            self._send_key_fn(vk, True)
        for btn in buttons:
            self._send_mouse_fn(btn, True)

    def _emit(self, level: str, text: str) -> None:
        if self._log:
            self._log(level, text)

    def execute_steps(self, steps: list[tuple[str, str]], macro_key: str = "") -> tuple[bool, bool]:
        touched_xhair = False
        touched_color = False
        for action, arg in steps:
            if self._stop.is_set():
                break
            act = action.lower().strip()
            if act == "delay":
                try:
                    ms = max(1, min(10000, int(round(float(arg)))))
                except ValueError:
                    ms = 50
                self._stop.wait(ms / 1000.0)
            elif act == "key_tap":
                parsed = parse_hotkey(arg)
                if parsed:
                    mods, main_vk = parsed
                    for mv in mods:
                        self._send_key_fn(mv, False)
                    self._send_key_fn(main_vk, False)
                    self._stop.wait(0.018)
                    self._send_key_fn(main_vk, True)
                    for mv in reversed(mods):
                        self._send_key_fn(mv, True)
            elif act == "key_down":
                parsed = parse_hotkey(arg)
                if parsed:
                    for vk in (*parsed[0], parsed[1]):
                        self._send_key_fn(vk, False)
                        with self._state_lock:
                            self._held_keys.add(vk)
            elif act == "key_up":
                parsed = parse_hotkey(arg)
                if parsed:
                    for vk in reversed((*parsed[0], parsed[1])):
                        self._send_key_fn(vk, True)
                        with self._state_lock:
                            self._held_keys.discard(vk)
            elif act == "mouse_click":
                btn = arg.lower() if arg.lower() in MOUSE_BUTTON_FLAGS else "left"
                self._send_mouse_fn(btn, False)
                self._stop.wait(0.018)
                self._send_mouse_fn(btn, True)
            elif act == "mouse_down":
                btn = arg.lower() if arg.lower() in MOUSE_BUTTON_FLAGS else "left"
                self._send_mouse_fn(btn, False)
                with self._state_lock:
                    self._held_mouse.add(btn)
            elif act == "mouse_up":
                btn = arg.lower() if arg.lower() in MOUSE_BUTTON_FLAGS else "left"
                self._send_mouse_fn(btn, True)
                with self._state_lock:
                    self._held_mouse.discard(btn)
            elif act == "crosshair_toggle":
                self._on_crosshair_toggle(None)
            elif act == "crosshair_show":
                self._on_crosshair_toggle(True)
            elif act == "crosshair_hide":
                self._on_crosshair_toggle(False)
            elif act == "crosshair_color":
                with self._state_lock:
                    self._cur_xhair["crosshair_color"] = sanitize_hex_color(arg, self._cur_xhair["crosshair_color"])
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_color_cycle":
                palette = [sanitize_hex_color(c, "") for c in arg.split(",") if c.strip()]
                palette = [c for c in palette if c]
                if palette:
                    ckey = f"{macro_key}:{arg}"
                    with self._state_lock:
                        idx = self._color_cycle_idx.get(ckey, 0) % len(palette)
                        self._color_cycle_idx[ckey] = idx + 1
                        self._cur_xhair["crosshair_color"] = palette[idx]
                        snap = dict(self._cur_xhair)
                    self._on_crosshair_update(snap)
                    touched_xhair = True
            elif act == "crosshair_dot_color":
                with self._state_lock:
                    self._cur_xhair["crosshair_dual_color"] = True
                    self._cur_xhair["crosshair_dot_color"] = sanitize_hex_color(arg, self._cur_xhair["crosshair_dot_color"])
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_outline_color":
                with self._state_lock:
                    self._cur_xhair["crosshair_outline_show"] = True
                    self._cur_xhair["crosshair_outline_color"] = sanitize_hex_color(arg, "#000000")
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_size":
                with self._state_lock:
                    self._cur_xhair["crosshair_inner_length_x"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_inner_length_x"]), arg, 0, 120, True))
                    self._cur_xhair["crosshair_inner_length_y"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_inner_length_y"]), arg, 0, 120, True))
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_gap":
                with self._state_lock:
                    self._cur_xhair["crosshair_inner_gap_x"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_inner_gap_x"]), arg, -20, 100, True))
                    self._cur_xhair["crosshair_inner_gap_y"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_inner_gap_y"]), arg, -20, 100, True))
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_thickness":
                with self._state_lock:
                    self._cur_xhair["crosshair_inner_thickness"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_inner_thickness"]), arg, 1, 30, True))
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_dot_size":
                with self._state_lock:
                    self._cur_xhair["crosshair_dot_show"] = True
                    self._cur_xhair["crosshair_dot_size"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_dot_size"]), arg, 1, 30, True))
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_circle_radius":
                with self._state_lock:
                    self._cur_xhair["crosshair_circle_show"] = True
                    self._cur_xhair["crosshair_circle_radius_x"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_circle_radius_x"]), arg, 2, 200, True))
                    self._cur_xhair["crosshair_circle_radius_y"] = int(apply_numeric_delta(float(self._cur_xhair["crosshair_circle_radius_y"]), arg, 2, 200, True))
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_scale":
                with self._state_lock:
                    self._cur_xhair["crosshair_scale"] = float(apply_numeric_delta(float(self._cur_xhair["crosshair_scale"]), arg, 0.25, 4.0, False))
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_alpha":
                with self._state_lock:
                    self._cur_xhair["crosshair_alpha"] = float(apply_numeric_delta(float(self._cur_xhair["crosshair_alpha"]), arg, 0.05, 1.0, False))
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_style":
                with self._state_lock:
                    self._cur_xhair["crosshair_style"] = arg.strip().lower()
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "crosshair_profile":
                target = arg.strip().lower()
                found = next((p for p in self._profiles if p["name"].lower() == target), None)
                if found is not None:
                    with self._state_lock:
                        self._cur_xhair = apply_crosshair_profile_data(self._cur_xhair, found["values"])
                        snap = dict(self._cur_xhair)
                    self._on_crosshair_update(snap)
                    self._on_crosshair_toggle(True)
                    touched_xhair = True
            elif act == "crosshair_profile_next":
                if self._profiles:
                    with self._state_lock:
                        self._profile_idx = (self._profile_idx + 1) % (len(self._profiles) + 1)
                        if self._profile_idx == len(self._profiles):
                            self._cur_xhair = dict(self._base_xhair)
                            chosen_name = "Основной"
                        else:
                            prof = self._profiles[self._profile_idx]
                            self._cur_xhair = apply_crosshair_profile_data(self._cur_xhair, prof["values"])
                            chosen_name = prof["name"]
                        snap = dict(self._cur_xhair)
                    self._on_crosshair_update(snap)
                    self._on_crosshair_toggle(True)
                    self._emit("INFO", f"Прицел переключён: {chosen_name}.")
                    touched_xhair = True
            elif act == "crosshair_reset":
                with self._state_lock:
                    self._cur_xhair = dict(self._base_xhair)
                    snap = dict(self._cur_xhair)
                self._on_crosshair_update(snap)
                touched_xhair = True
            elif act == "color_brightness":
                with self._state_lock:
                    self._cur_color["brightness"] = int(apply_numeric_delta(float(self._cur_color["brightness"]), arg, -50, 50, True))
                    csnap = dict(self._cur_color)
                self._on_color_apply(csnap)
                touched_color = True
            elif act == "color_gamma":
                with self._state_lock:
                    self._cur_color["gamma"] = float(apply_numeric_delta(float(self._cur_color["gamma"]), arg, 0.5, 2.5, False))
                    csnap = dict(self._cur_color)
                self._on_color_apply(csnap)
                touched_color = True
            elif act == "color_contrast":
                with self._state_lock:
                    self._cur_color["contrast"] = float(apply_numeric_delta(float(self._cur_color["contrast"]), arg, 0.5, 2.0, False))
                    csnap = dict(self._cur_color)
                self._on_color_apply(csnap)
                touched_color = True
            elif act == "color_vibrance":
                with self._state_lock:
                    self._cur_color["digital_vibrance"] = int(apply_numeric_delta(float(self._cur_color["digital_vibrance"]), arg, 0, 100, True))
                    csnap = dict(self._cur_color)
                self._on_color_apply(csnap)
                touched_color = True
            elif act == "color_preset":
                preset_vals = resolve_color_preset(arg)
                if preset_vals:
                    with self._state_lock:
                        self._cur_color.update(preset_vals)
                        csnap = dict(self._cur_color)
                    self._on_color_apply(csnap)
                    touched_color = True
            elif act == "color_set":
                with self._state_lock:
                    self._cur_color = parse_color_bundle(arg, self._cur_color)
                    csnap = dict(self._cur_color)
                self._on_color_apply(csnap)
                touched_color = True
            elif act == "color_reset":
                with self._state_lock:
                    self._cur_color = dict(self._base_color)
                self._on_color_reset()
                touched_color = True
            elif act == "overlay_toggle":
                self._on_overlay_toggle(None)
            elif act == "overlay_mode":
                self._on_overlay_mode(arg.strip().lower())
        return touched_xhair, touched_color

    def _activate_stateful(self, idx: int, macro: dict[str, Any]) -> None:
        with self._state_lock:
            prev_x = dict(self._cur_xhair)
            prev_c = dict(self._cur_color)
            self._toggle_active[idx] = True
        tx, tc = self.execute_steps(list(macro.get("actions", [])), macro_key=f"m{idx}")
        with self._state_lock:
            self._toggle_snapshots[idx] = (prev_x, prev_c, tx, tc)
        self._emit("INFO", f"Макрос «{macro['name']}» активирован.")

    def _deactivate_stateful(self, idx: int, macro: dict[str, Any]) -> None:
        with self._state_lock:
            self._toggle_active[idx] = False
            snap = self._toggle_snapshots.pop(idx, None)
        revert_steps = list(macro.get("revert", []))
        if revert_steps:
            self.execute_steps(revert_steps, macro_key=f"m{idx}_rev")
        elif snap is not None:
            prev_x, prev_c, tx, tc = snap
            if tx:
                with self._state_lock:
                    self._cur_xhair = dict(prev_x)
                self._on_crosshair_update(prev_x)
            if tc:
                with self._state_lock:
                    self._cur_color = dict(prev_c)
                if prev_c == self._base_color:
                    self._on_color_reset()
                else:
                    self._on_color_apply(prev_c)
        self._emit("INFO", f"Макрос «{macro['name']}» отключён.")

    def _run_once(self, idx: int, macro: dict[str, Any]) -> None:
        repeat = max(1, min(50, int(macro.get("repeat", 1))))
        steps = list(macro.get("actions", []))
        for _ in range(repeat):
            if self._stop.is_set():
                break
            self.execute_steps(steps, macro_key=f"m{idx}")

    def _loop(self) -> None:
        compiled: list[tuple[int, tuple[tuple[int, ...], int], dict[str, Any]]] = []
        for idx, macro in enumerate(self._macros):
            hk = parse_hotkey(macro.get("trigger", ""))
            if hk is not None:
                compiled.append((idx, hk, macro))
        prev_down: dict[int, bool] = {}
        prev_xh = False
        prev_ov = False
        while not self._stop.is_set():
            focused = True
            if self._only_when_focused and self._is_focused is not None:
                focused = self._is_focused()
            if self._xhair_hk is not None:
                now_xh = is_hotkey_pressed(self._xhair_hk)
                if now_xh and not prev_xh:
                    self._on_crosshair_toggle(None)
                prev_xh = now_xh
            if self._overlay_hk is not None:
                now_ov = is_hotkey_pressed(self._overlay_hk)
                if now_ov and not prev_ov:
                    self._on_overlay_toggle(None)
                prev_ov = now_ov
            for idx, hk, macro in compiled:
                now_down = is_hotkey_pressed(hk)
                was_down = prev_down.get(idx, False)
                prev_down[idx] = now_down
                mode = str(macro.get("mode", "once"))
                if now_down and not was_down and focused:
                    if mode == "once":
                        threading.Thread(target=self._run_once, args=(idx, macro), daemon=True).start()
                    elif mode == "toggle":
                        if self._toggle_active.get(idx, False):
                            threading.Thread(target=self._deactivate_stateful, args=(idx, macro), daemon=True).start()
                        else:
                            threading.Thread(target=self._activate_stateful, args=(idx, macro), daemon=True).start()
                    elif mode == "hold" and not self._toggle_active.get(idx, False):
                        threading.Thread(target=self._activate_stateful, args=(idx, macro), daemon=True).start()
                elif not now_down and was_down and mode == "hold" and self._toggle_active.get(idx, False):
                    threading.Thread(target=self._deactivate_stateful, args=(idx, macro), daemon=True).start()
            self._stop.wait(0.016)
