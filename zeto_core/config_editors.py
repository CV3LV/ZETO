from __future__ import annotations

from typing import Any, Callable
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from .constants import (
    APP_NAME,
    COLOR_PRESETS,
    CONFIG_EXT,
    CROSSHAIR_STYLE_CHOICES,
    FIELD_MAP,
    OVERLAY_PRESET_CHOICES,
    PALETTE,
    get_base_dir,
)
from .crosshair import (
    CROSSHAIR_PRESETS,
    CROSSHAIR_SWATCHES,
    apply_crosshair_preset,
    apply_crosshair_profile_data,
    draw_crosshair,
    extract_crosshair_dict,
    parse_crosshair_profiles,
    replace_crosshair_profiles_in_extra,
    sanitize_hex_color,
    sanitize_profile_name,
)
from .macros import (
    ACTION_MAP,
    ACTION_SPECS,
    MACRO_MODE_LABELS,
    MACRO_TEMPLATES,
    VALID_MACRO_MODES,
    normalize_hotkey_str,
    parse_macros_from_extra,
    replace_macros_in_extra,
    sanitize_macro_name,
    serialize_macro,
    summarize_macro_steps,
    tk_key_event_to_hotkey,
)
from .overlay import (
    OVERLAY_DEFAULTS,
    OVERLAY_PRESET_PATCHES,
    OVERLAY_STYLE_PRESETS,
    SAMPLE_PREVIEW_HISTORY,
    SAMPLE_PREVIEW_METRICS,
    compute_overlay_origin,
    draw_hud_overlay,
    find_presentmon_exe,
)
from .widgets import (
    FONT_MONO,
    FONT_UI,
    RoundedBadge,
    RoundedButton,
    RoundedCard,
    RoundedEntry,
    ScrollableFrame,
    SmoothSlider,
    ToggleSwitch,
    WrapFrame,
    apply_dark_titlebar,
    bind_dynamic_wrap,
    center_modal,
    draw_rounded_rect,
    make_button,
    update_rounded_rect,
)

P = PALETTE

MOUSE_BUTTON_CHOICES: tuple[tuple[str, str], ...] = (
    ("left", "ЛКМ (left)"),
    ("right", "ПКМ (right)"),
    ("middle", "СКМ (middle)"),
    ("x1", "Боковая 1 (x1)"),
    ("x2", "Боковая 2 (x2)"),
)

CROSSHAIR_BACKGROUNDS: tuple[tuple[str, str, str], ...] = (
    ("Тёмный", "solid", "#0D1016"),
    ("Светлый", "solid", "#DCE2EC"),
    ("Песок", "solid", "#C8B08A"),
    ("Зелень", "solid", "#3B5940"),
    ("Сетка", "grid", "#1B202B"),
)


class ColorSwatchPicker(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.StringVar,
        bg: str = P["surface"],
        fallback: str = "#00FF66",
        show_swatches: bool = False,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent, bg=bg)
        self._var = variable
        self._bg = bg
        self._fallback = fallback
        self._on_change = on_change
        self._rect_id = 0

        top = tk.Frame(self, bg=bg)
        top.pack(fill="x")

        self._swatch = tk.Canvas(top, width=34, height=26, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self._swatch.pack(side="left", padx=(0, 8))
        initial = sanitize_hex_color(self._var.get(), self._fallback)
        self._rect_id = draw_rounded_rect(self._swatch, 1, 1, 33, 25, 8, fill=initial, outline=P["border_strong"], width=1)
        self._swatch.bind("<Button-1>", lambda _e: self._pick_color())

        entry_box = RoundedEntry(top, textvariable=self._var, width=10, font_tuple=(FONT_MONO, 9), radius=8, outer_bg=bg)
        entry_box.pack(side="left")
        self.entry = entry_box.entry

        if show_swatches:
            strip = WrapFrame(self, bg=bg, hgap=5, vgap=5)
            strip.pack(fill="x", pady=(6, 0))
            for col in CROSSHAIR_SWATCHES:
                dot = tk.Canvas(strip, width=20, height=20, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
                draw_rounded_rect(dot, 1, 1, 19, 19, 99, fill=col, outline=P["border_strong"], width=1)
                dot.bind("<Button-1>", lambda _e, c=col: self._apply_color(c))
                strip.add_item(dot)

        self._trace_id = self._var.trace_add("write", lambda *_: self._sync_swatch())
        self.bind("<Destroy>", self._cleanup, add="+")

    def _cleanup(self, event: tk.Event[Any]) -> None:
        if event.widget is self and self._trace_id:
            try:
                self._var.trace_remove("write", self._trace_id)
            except tk.TclError:
                pass
            self._trace_id = ""

    def _sync_swatch(self) -> None:
        try:
            if not self._swatch.winfo_exists():
                return
            col = sanitize_hex_color(self._var.get(), self._fallback)
            self._swatch.itemconfigure(self._rect_id, fill=col)
        except tk.TclError:
            pass

    def _apply_color(self, hex_color: str) -> None:
        clean = sanitize_hex_color(hex_color, self._fallback)
        self._var.set(clean)
        self._sync_swatch()
        if self._on_change:
            self._on_change()

    def _pick_color(self) -> None:
        current = sanitize_hex_color(self._var.get(), self._fallback)
        chosen = colorchooser.askcolor(color=current, title="Выбор цвета", parent=self.winfo_toplevel())
        if chosen and chosen[1]:
            self._apply_color(str(chosen[1]).upper())


class HotkeyCaptureRow(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.StringVar,
        bg: str = P["surface"],
        quick_keys: tuple[str, ...] = (),
        on_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent, bg=bg)
        self._var = variable
        self._bg = bg
        self._on_change = on_change
        self._recording = False
        self._key_bind_id = ""
        self._top_widget: tk.Misc | None = None

        row = tk.Frame(self, bg=bg)
        row.pack(fill="x")
        entry_box = RoundedEntry(row, textvariable=self._var, width=14, font_tuple=(FONT_MONO, 9, "bold"), radius=8, outer_bg=bg)
        entry_box.pack(side="left", padx=(0, 6))
        self.entry = entry_box.entry

        self._rec_btn = make_button(row, "Записать", self._toggle_record, variant="secondary", padx=10, pady=4, font_size=8, radius=8, outer_bg=bg)
        self._rec_btn.pack(side="left", padx=(0, 4))

        clr_btn = make_button(row, "×", self._clear_key, variant="ghost", padx=7, pady=4, font_size=9, radius=8, outer_bg=bg)
        clr_btn.pack(side="left")

        if quick_keys:
            q_wrap = WrapFrame(self, bg=bg, hgap=4, vgap=4)
            q_wrap.pack(fill="x", pady=(5, 0))
            for qk in quick_keys:
                qb = make_button(q_wrap, qk, lambda k=qk: self._set_key(k), variant="chip", padx=7, pady=2, font_size=7, radius=99, outer_bg=bg)
                q_wrap.add_item(qb)

        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event: tk.Event[Any]) -> None:
        if event.widget is self:
            self._stop_record()

    def _set_key(self, raw: str) -> None:
        self._stop_record()
        self._var.set(normalize_hotkey_str(raw))
        if self._on_change:
            self._on_change()

    def _clear_key(self) -> None:
        self._stop_record()
        self._var.set("")
        if self._on_change:
            self._on_change()

    def _toggle_record(self) -> None:
        if self._recording:
            self._stop_record()
            return
        self._recording = True
        self._rec_btn.configure(text="Нажмите...", bg=P["accent"], fg=P["accent_text"])
        top = self.winfo_toplevel()
        self._top_widget = top
        self._key_bind_id = top.bind("<KeyPress>", self._handle_key, add="+")
        top.focus_set()

    def _stop_record(self) -> None:
        if not self._recording:
            return
        self._recording = False
        if self._top_widget is not None and self._key_bind_id:
            try:
                self._top_widget.unbind("<KeyPress>", self._key_bind_id)
            except tk.TclError:
                pass
        self._key_bind_id = ""
        self._top_widget = None
        try:
            if self._rec_btn.winfo_exists():
                self._rec_btn.configure(text="Записать", bg=P["surface_alt"], fg=P["text"])
        except tk.TclError:
            pass

    def _handle_key(self, event: tk.Event[Any]) -> str:
        if getattr(event, "keysym", "") == "Escape":
            self._stop_record()
            return "break"
        combo = tk_key_event_to_hotkey(event)
        if combo:
            self._set_key(combo)
        return "break"


class _StepRowState:
    def __init__(self, action: str, arg: str) -> None:
        self.action_var = tk.StringVar(value=action)
        self.display_var = tk.StringVar(value="")
        self.arg_var = tk.StringVar(value=arg)


class MacroEditorDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        profile_names: list[str],
        initial: dict[str, Any] | None = None,
        index: int = 1,
    ) -> None:
        super().__init__(parent)
        self.title("Редактор макроса" if initial is None else "Изменение макроса")
        self.configure(bg=P["bg"])
        self.transient(parent)
        self.grab_set()
        self.result: dict[str, Any] | None = None
        self._index = max(1, int(index))
        self._profile_names = list(profile_names)

        self._act_key_to_label: dict[str, str] = {}
        self._act_label_to_key: dict[str, str] = {}
        self._act_labels: list[str] = []
        for key, group, label, _, _, _ in ACTION_SPECS:
            disp = f"{group} · {label}"
            self._act_key_to_label[key] = disp
            self._act_label_to_key[disp] = key
            self._act_labels.append(disp)

        self._mode_key_to_label = dict(MACRO_MODE_LABELS)
        self._mode_label_to_key = {v: k for k, v in MACRO_MODE_LABELS.items()}

        self._style_key_to_label = dict(CROSSHAIR_STYLE_CHOICES)
        self._style_label_to_key = {v: k for k, v in CROSSHAIR_STYLE_CHOICES}
        self._ov_key_to_label = dict(OVERLAY_PRESET_CHOICES)
        self._ov_label_to_key = {v: k for k, v in OVERLAY_PRESET_CHOICES}
        self._mouse_key_to_label = dict(MOUSE_BUTTON_CHOICES)
        self._mouse_label_to_key = {v: k for k, v in MOUSE_BUTTON_CHOICES}

        data = initial or {
            "name": "Новый макрос",
            "trigger": "F6",
            "mode": "once",
            "enabled": True,
            "repeat": 1,
            "actions": [("key_tap", "E")],
            "revert": [],
        }

        self._name_var = tk.StringVar(value=str(data.get("name", "Новый макрос")))
        self._trigger_var = tk.StringVar(value=str(data.get("trigger", "")))
        mode_k = str(data.get("mode", "once"))
        if mode_k not in VALID_MACRO_MODES:
            mode_k = "once"
        self._mode_var = tk.StringVar(value=self._mode_key_to_label[mode_k])
        self._enabled_var = tk.BooleanVar(value=bool(data.get("enabled", True)))
        self._repeat_var = tk.StringVar(value=str(max(1, min(50, int(data.get("repeat", 1))))))

        self._action_rows: list[_StepRowState] = [
            self._make_row_state(act, arg) for act, arg in data.get("actions", [])
        ] or [self._make_row_state("key_tap", "E")]
        self._revert_rows: list[_StepRowState] = [
            self._make_row_state(act, arg) for act, arg in data.get("revert", [])
        ]

        self._preview_lbl: tk.Label | None = None
        self._actions_box: tk.Frame | None = None
        self._revert_box: tk.Frame | None = None
        self._mode_hint_lbl: tk.Label | None = None

        self._build_ui()
        apply_dark_titlebar(self)
        center_modal(self, parent, 740, 690, 520, 480)
        self.bind("<Escape>", lambda _e: self.destroy())

        for var in (self._name_var, self._trigger_var, self._mode_var, self._enabled_var, self._repeat_var):
            var.trace_add("write", lambda *_: self._refresh_preview())
        self._refresh_preview()

    def _make_row_state(self, action: str, arg: str) -> _StepRowState:
        act_key = action if action in ACTION_MAP else "key_tap"
        st = _StepRowState(act_key, str(arg))
        st.display_var.set(self._act_key_to_label[act_key])
        st.arg_var.trace_add("write", lambda *_: self._refresh_preview())
        return st

    def _build_ui(self) -> None:
        tk.Frame(self, bg=P["accent"], height=2).pack(fill="x")

        header = tk.Frame(self, bg=P["sidebar"], padx=18, pady=12)
        header.pack(fill="x")
        tk.Label(header, text="Конструктор макроса", bg=P["sidebar"], fg=P["text"], font=(FONT_UI, 12, "bold")).pack(side="left")
        RoundedBadge(header, f"macro_{self._index}", fill=P["accent_soft"], fg=P["accent_bright"], border=P["accent"], outer_bg=P["sidebar"]).pack(side="right")

        scroll = ScrollableFrame(self, bg=P["bg"])
        scroll.pack(fill="both", expand=True)
        body = scroll.inner

        base_card = RoundedCard(body, fill=P["surface"], border=P["border"], radius=14, inner_padx=14, inner_pady=12, outer_bg=P["bg"])
        base_card.pack(fill="x", padx=14, pady=(12, 0))
        bf = base_card.body

        r1 = tk.Frame(bf, bg=P["surface"])
        r1.pack(fill="x", pady=(0, 8))
        name_col = tk.Frame(r1, bg=P["surface"])
        name_col.pack(side="left", fill="x", expand=True, padx=(0, 14))
        tk.Label(name_col, text="Название", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="w", pady=(0, 3))
        RoundedEntry(name_col, textvariable=self._name_var, radius=9, outer_bg=P["surface"]).pack(fill="x")

        en_col = tk.Frame(r1, bg=P["surface"])
        en_col.pack(side="right")
        tk.Label(en_col, text="Активен", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="e", pady=(0, 5))
        ToggleSwitch(en_col, self._enabled_var, outer_bg=P["surface"]).pack(anchor="e")

        tk.Label(bf, text="Горячая клавиша или кнопка мыши", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="w", pady=(2, 3))
        HotkeyCaptureRow(
            bf,
            self._trigger_var,
            bg=P["surface"],
            quick_keys=("MOUSE4", "MOUSE5", "MMB", "F6", "F7", "F8", "ALT+1", "ALT+2"),
        ).pack(fill="x", pady=(0, 10))

        r2 = WrapFrame(bf, bg=P["surface"], hgap=14, vgap=6)
        r2.pack(fill="x")
        mode_box = tk.Frame(r2, bg=P["surface"])
        tk.Label(mode_box, text="Режим срабатывания", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="w", pady=(0, 3))
        ttk.Combobox(mode_box, textvariable=self._mode_var, values=list(self._mode_label_to_key.keys()), state="readonly", width=18, style="Dark.TCombobox").pack(anchor="w")
        r2.add_item(mode_box)

        rep_box = tk.Frame(r2, bg=P["surface"])
        tk.Label(rep_box, text="Повторов (1–50)", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="w", pady=(0, 3))
        RoundedEntry(rep_box, textvariable=self._repeat_var, width=8, font_tuple=(FONT_MONO, 9), radius=8, outer_bg=P["surface"]).pack(anchor="w")
        r2.add_item(rep_box)

        self._mode_hint_lbl = tk.Label(bf, text="", bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
        self._mode_hint_lbl.pack(fill="x", pady=(8, 0))
        bind_dynamic_wrap(self._mode_hint_lbl, bf, margin=12, min_width=160)

        act_card = RoundedCard(body, fill=P["surface"], border=P["border"], radius=14, inner_padx=14, inner_pady=12, outer_bg=P["bg"])
        act_card.pack(fill="x", padx=14, pady=(10, 0))
        af = act_card.body

        ah = tk.Frame(af, bg=P["surface"])
        ah.pack(fill="x", pady=(0, 6))
        tk.Label(ah, text="Действия по порядку", bg=P["surface"], fg=P["text"], font=(FONT_UI, 10, "bold")).pack(side="left")
        make_button(ah, "+ Шаг", lambda: self._add_step(self._action_rows, "key_tap", "E"), variant="primary", padx=10, pady=3, font_size=8, radius=8, outer_bg=P["surface"]).pack(side="right")

        quick_add = WrapFrame(af, bg=P["surface"], hgap=5, vgap=4)
        quick_add.pack(fill="x", pady=(0, 8))
        for qlbl, qact, qarg in (
            ("+ Клавиша", "key_tap", "E"),
            ("+ Пауза", "delay", "80"),
            ("+ Цвет прицела", "crosshair_color", "#FF1E37"),
            ("+ Размер прицела", "crosshair_size", "+2"),
            ("+ Слот прицела", "crosshair_profile_next", ""),
            ("+ Яркость", "color_brightness", "+15"),
            ("+ Пресет цвета", "color_preset", "Ночное зрение"),
            ("+ Оверлей", "overlay_toggle", ""),
        ):
            quick_add.add_item(
                make_button(quick_add, qlbl, lambda a=qact, v=qarg: self._add_step(self._action_rows, a, v), variant="chip", padx=8, pady=2, font_size=7, radius=99, outer_bg=P["surface"])
            )

        self._actions_box = tk.Frame(af, bg=P["surface"])
        self._actions_box.pack(fill="x")

        rev_card = RoundedCard(body, fill=P["surface"], border=P["border"], radius=14, inner_padx=14, inner_pady=12, outer_bg=P["bg"])
        rev_card.pack(fill="x", padx=14, pady=(10, 0))
        rf = rev_card.body

        rh = tk.Frame(rf, bg=P["surface"])
        rh.pack(fill="x", pady=(0, 4))
        tk.Label(rh, text="Свои действия при отключении / отпускании (необязательно)", bg=P["surface"], fg=P["text"], font=(FONT_UI, 9, "bold")).pack(side="left")
        make_button(rh, "+ Шаг отката", lambda: self._add_step(self._revert_rows, "crosshair_reset", ""), variant="secondary", padx=9, pady=3, font_size=7, radius=8, outer_bg=P["surface"]).pack(side="right")

        self._revert_box = tk.Frame(rf, bg=P["surface"])
        self._revert_box.pack(fill="x", pady=(4, 0))

        prev_card = RoundedCard(body, fill=P["surface_alt"], border=P["border"], radius=12, inner_padx=12, inner_pady=10, outer_bg=P["bg"])
        prev_card.pack(fill="x", padx=14, pady=(10, 14))
        pf = prev_card.body
        tk.Label(pf, text="Строка в .Vconf", bg=P["surface_alt"], fg=P["text_muted"], font=(FONT_MONO, 7, "bold")).pack(anchor="w")
        self._preview_lbl = tk.Label(pf, text="", bg=P["surface_alt"], fg=P["syn_num"], font=(FONT_MONO, 8), anchor="w", justify="left")
        self._preview_lbl.pack(fill="x", pady=(3, 0))
        bind_dynamic_wrap(self._preview_lbl, pf, margin=12, min_width=180)

        footer = tk.Frame(self, bg=P["sidebar"], padx=18, pady=12)
        footer.pack(fill="x", side="bottom")
        make_button(footer, "Отмена", self.destroy, variant="secondary", padx=14, pady=6, font_size=9, radius=9, outer_bg=P["sidebar"]).pack(side="right", padx=(8, 0))
        make_button(footer, "Сохранить макрос", self._save, variant="primary", padx=16, pady=6, font_size=9, bold=True, radius=9, outer_bg=P["sidebar"]).pack(side="right")

        self._render_steps(self._actions_box, self._action_rows, is_revert=False)
        self._render_steps(self._revert_box, self._revert_rows, is_revert=True)

    def _add_step(self, target: list[_StepRowState], action: str, arg: str) -> None:
        target.append(self._make_row_state(action, arg))
        self._rerender_all()

    def _move_step(self, target: list[_StepRowState], idx: int, delta: int) -> None:
        nxt = idx + delta
        if 0 <= nxt < len(target):
            target[idx], target[nxt] = target[nxt], target[idx]
            self._rerender_all()

    def _remove_step(self, target: list[_StepRowState], idx: int, is_revert: bool) -> None:
        if not is_revert and len(target) <= 1:
            return
        if 0 <= idx < len(target):
            target.pop(idx)
            self._rerender_all()

    def _rerender_all(self) -> None:
        if self._actions_box is not None:
            self._render_steps(self._actions_box, self._action_rows, is_revert=False)
        if self._revert_box is not None:
            self._render_steps(self._revert_box, self._revert_rows, is_revert=True)
        self._refresh_preview()

    def _on_action_selected(self, row: _StepRowState) -> None:
        new_key = self._act_label_to_key.get(row.display_var.get(), "key_tap")
        if new_key != row.action_var.get():
            row.action_var.set(new_key)
            default_arg = ACTION_MAP[new_key][4]
            if new_key == "crosshair_profile" and self._profile_names:
                default_arg = self._profile_names[0]
            row.arg_var.set(default_arg)
            self._rerender_all()

    def _build_arg_widget(self, parent: tk.Misc, row: _StepRowState, bg: str) -> None:
        spec = ACTION_MAP.get(row.action_var.get(), ACTION_SPECS[0])
        arg_kind = spec[3]
        if arg_kind == "none":
            tk.Label(parent, text="без параметра", bg=bg, fg=P["text_muted"], font=(FONT_UI, 8)).pack(side="left", padx=4)
        elif arg_kind == "color":
            ColorSwatchPicker(parent, row.arg_var, bg=bg, fallback=spec[4] or "#FF1E37", on_change=self._refresh_preview).pack(side="left")
        elif arg_kind == "mouse":
            disp_v = tk.StringVar(value=self._mouse_key_to_label.get(row.arg_var.get().lower(), self._mouse_key_to_label["left"]))
            cb = ttk.Combobox(parent, textvariable=disp_v, values=list(self._mouse_label_to_key.keys()), state="readonly", width=16, style="Dark.TCombobox")
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", lambda _e, dv=disp_v, rv=row.arg_var: rv.set(self._mouse_label_to_key.get(dv.get(), "left")))
        elif arg_kind == "crosshair_style":
            disp_v = tk.StringVar(value=self._style_key_to_label.get(row.arg_var.get().lower(), self._style_key_to_label["classic"]))
            cb = ttk.Combobox(parent, textvariable=disp_v, values=list(self._style_label_to_key.keys()), state="readonly", width=18, style="Dark.TCombobox")
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", lambda _e, dv=disp_v, rv=row.arg_var: rv.set(self._style_label_to_key.get(dv.get(), "classic")))
        elif arg_kind == "crosshair_profile":
            cb = ttk.Combobox(parent, textvariable=row.arg_var, values=self._profile_names, width=18, style="Dark.TCombobox")
            cb.pack(side="left")
        elif arg_kind == "color_preset":
            cb = ttk.Combobox(parent, textvariable=row.arg_var, values=list(COLOR_PRESETS.keys()), width=18, style="Dark.TCombobox")
            cb.pack(side="left")
        elif arg_kind == "overlay_preset":
            disp_v = tk.StringVar(value=self._ov_key_to_label.get(row.arg_var.get().lower(), self._ov_key_to_label["basic"]))
            cb = ttk.Combobox(parent, textvariable=disp_v, values=list(self._ov_label_to_key.keys()), state="readonly", width=16, style="Dark.TCombobox")
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", lambda _e, dv=disp_v, rv=row.arg_var: rv.set(self._ov_label_to_key.get(dv.get(), "basic")))
        else:
            width = 28 if arg_kind in ("color_bundle", "color_list") else 14
            RoundedEntry(parent, textvariable=row.arg_var, width=width, font_tuple=(FONT_MONO, 8), radius=8, outer_bg=bg).pack(side="left", fill="x", expand=(width >= 20))

    def _render_steps(self, container: tk.Frame, rows: list[_StepRowState], is_revert: bool) -> None:
        for child in container.winfo_children():
            child.destroy()
        if not rows:
            txt = "Если оставить пустым, при выключении ZETO сам вернёт предыдущие прицел и цвета." if is_revert else "Добавьте хотя бы один шаг."
            tk.Label(container, text=txt, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w").pack(fill="x", pady=4)
            return
        for idx, row in enumerate(rows):
            card = RoundedCard(container, fill=P["surface_alt"], border=P["border"], radius=10, inner_padx=10, inner_pady=7, outer_bg=P["surface"])
            card.pack(fill="x", pady=(0, 6))
            inner = card.body

            top = tk.Frame(inner, bg=P["surface_alt"])
            top.pack(fill="x")
            tk.Label(top, text=f"{idx + 1}.", bg=P["surface_alt"], fg=P["text_muted"], font=(FONT_MONO, 8, "bold"), width=3, anchor="w").pack(side="left")
            cb = ttk.Combobox(top, textvariable=row.display_var, values=self._act_labels, state="readonly", width=33, style="Dark.TCombobox")
            cb.pack(side="left", padx=(0, 8))
            cb.bind("<<ComboboxSelected>>", lambda _e, r=row: self._on_action_selected(r))

            arg_host = tk.Frame(top, bg=P["surface_alt"])
            arg_host.pack(side="left", fill="x", expand=True)
            self._build_arg_widget(arg_host, row, P["surface_alt"])

            btns = tk.Frame(top, bg=P["surface_alt"])
            btns.pack(side="right", padx=(6, 0))
            if idx > 0:
                make_button(btns, "↑", lambda t=rows, i=idx: self._move_step(t, i, -1), variant="ghost", padx=5, pady=2, font_size=8, radius=6, outer_bg=P["surface_alt"]).pack(side="left", padx=1)
            if idx < len(rows) - 1:
                make_button(btns, "↓", lambda t=rows, i=idx: self._move_step(t, i, 1), variant="ghost", padx=5, pady=2, font_size=8, radius=6, outer_bg=P["surface_alt"]).pack(side="left", padx=1)
            if is_revert or len(rows) > 1:
                make_button(btns, "×", lambda t=rows, i=idx, rev=is_revert: self._remove_step(t, i, rev), variant="ghost", padx=6, pady=2, font_size=8, radius=6, outer_bg=P["surface_alt"]).pack(side="left", padx=1)

            spec = ACTION_MAP.get(row.action_var.get())
            if spec and spec[5]:
                tk.Label(inner, text=spec[5], bg=P["surface_alt"], fg=P["text_muted"], font=(FONT_UI, 7), anchor="w").pack(fill="x", padx=(24, 0), pady=(3, 0))

    def _collect_dict(self) -> dict[str, Any]:
        mode_key = self._mode_label_to_key.get(self._mode_var.get(), "once")
        try:
            repeat = max(1, min(50, int(str(self._repeat_var.get()).strip() or "1")))
        except ValueError:
            repeat = 1
        actions = [(r.action_var.get(), r.arg_var.get().strip()) for r in self._action_rows if r.action_var.get() in ACTION_MAP]
        revert = [(r.action_var.get(), r.arg_var.get().strip()) for r in self._revert_rows if r.action_var.get() in ACTION_MAP]
        return {
            "name": sanitize_macro_name(self._name_var.get()),
            "trigger": normalize_hotkey_str(self._trigger_var.get()),
            "mode": mode_key,
            "enabled": bool(self._enabled_var.get()),
            "repeat": repeat,
            "actions": actions,
            "revert": revert,
        }

    def _refresh_preview(self) -> None:
        data = self._collect_dict()
        if self._mode_hint_lbl is not None:
            hints = {
                "once": "Однократно: выполняет список шагов при каждом нажатии клавиши.",
                "toggle": "Переключатель: первое нажатие включает, второе откатывает прицел и цвета обратно (или запускает «Шаги отката»).",
                "hold": "Удержание: активно, пока клавиша зажата; при отпускании автоматически возвращает прошлое состояние.",
            }
            self._mode_hint_lbl.configure(text=hints.get(data["mode"], ""))
        if self._preview_lbl is not None:
            self._preview_lbl.configure(text=serialize_macro(self._index, data))

    def _save(self) -> None:
        data = self._collect_dict()
        if not data["trigger"]:
            messagebox.showwarning(APP_NAME, "Укажите горячую клавишу или кнопку мыши для макроса.", parent=self)
            return
        if not data["actions"]:
            messagebox.showwarning(APP_NAME, "Добавьте хотя бы одно действие.", parent=self)
            return
        self.result = data
        self.destroy()


class EmbedCrosshairDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        configs: list[dict[str, Any]],
        initial_slot_name: str,
        crosshair_values: dict[str, Any],
        current_config_name: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Вшить прицел в конфиги")
        self.configure(bg=P["bg"])
        self.transient(parent)
        self.grab_set()
        self.result: dict[str, Any] | None = None
        self._configs = list(configs)
        self._xh = extract_crosshair_dict(apply_crosshair_profile_data({}, crosshair_values))
        self._slot_var = tk.StringVar(value=sanitize_profile_name(initial_slot_name) or "Мой прицел")
        self._set_active_var = tk.BooleanVar(value=True)
        self._enable_var = tk.BooleanVar(value=True)
        self._target_vars: list[tuple[str, tk.BooleanVar]] = []

        outer = tk.Frame(self, bg=P["bg"], padx=16, pady=14)
        outer.pack(fill="both", expand=True)

        hdr = RoundedCard(outer, fill=P["surface"], border=P["border"], radius=12, inner_padx=12, inner_pady=10, outer_bg=P["bg"])
        hdr.pack(fill="x", pady=(0, 10))
        hb = hdr.body
        prev = tk.Canvas(hb, width=52, height=52, bg=P["canvas_well"], bd=0, highlightthickness=1, highlightbackground=P["border_strong"])
        prev.pack(side="left", padx=(0, 12))
        draw_crosshair(prev, 26, 26, self._xh, zoom=1.1, screen_span=52)
        hright = tk.Frame(hb, bg=P["surface"])
        hright.pack(side="left", fill="x", expand=True)
        tk.Label(hright, text="Имя слота прицела:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8), anchor="w").pack(fill="x", pady=(0, 4))
        RoundedEntry(hright, textvariable=self._slot_var, width=26, radius=8, outer_bg=P["surface"]).pack(fill="x")

        bar = tk.Frame(outer, bg=P["bg"])
        bar.pack(fill="x", pady=(0, 6))
        tk.Label(bar, text=f"Выберите конфиги ({CONFIG_EXT}):", bg=P["bg"], fg=P["text"], font=(FONT_UI, 9, "bold")).pack(side="left")
        make_button(bar, "Снять все", lambda: self._set_all(False), variant="ghost", padx=7, pady=2, font_size=7, radius=7, outer_bg=P["bg"]).pack(side="right")
        make_button(bar, "Выбрать все", lambda: self._set_all(True), variant="secondary", padx=8, pady=2, font_size=7, radius=7, outer_bg=P["bg"]).pack(side="right", padx=(0, 4))

        list_shell = RoundedCard(outer, fill=P["surface"], border=P["border"], radius=12, pad_x=2, pad_y=2, stretch_body=True, outer_bg=P["bg"])
        list_shell.pack(fill="both", expand=True, pady=(0, 10))
        sf = ScrollableFrame(list_shell.body, bg=P["surface"])
        sf.pack(fill="both", expand=True, padx=6, pady=6)
        cur_low = (current_config_name or "").lower()
        for item in self._configs:
            cname = str(item["name"])
            is_cur = bool(cur_low and cname.lower() == cur_low)
            var = tk.BooleanVar(value=not is_cur or len(self._configs) == 1)
            self._target_vars.append((cname, var))
            row = tk.Frame(sf.inner, bg=P["surface_alt"], padx=10, pady=6)
            row.pack(fill="x", pady=(0, 4))
            cnt = len(item.get("profiles") or [])
            suffix = f"слотов: {cnt}" + (" · текущий" if is_cur else "")
            lbl_box = tk.Frame(row, bg=P["surface_alt"])
            lbl_box.pack(side="left", fill="x", expand=True)
            t_lbl = tk.Label(lbl_box, text=f"{cname}{CONFIG_EXT}", bg=P["surface_alt"], fg=P["text"], font=(FONT_UI, 9, "bold"), anchor="w", cursor="hand2")
            t_lbl.pack(fill="x")
            tk.Label(lbl_box, text=suffix, bg=P["surface_alt"], fg=P["text_muted"], font=(FONT_MONO, 7), anchor="w").pack(fill="x")
            sw = ToggleSwitch(row, var, width=36, height=20, outer_bg=P["surface_alt"])
            sw.pack(side="right")
            t_lbl.bind("<Button-1>", lambda _e, s=sw: s.toggle())

        opts = RoundedCard(outer, fill=P["surface"], border=P["border"], radius=11, inner_padx=12, inner_pady=8, outer_bg=P["bg"])
        opts.pack(fill="x", pady=(0, 10))
        for caption, ovar in (
            ("Также сделать основным прицелом в выбранных конфигах", self._set_active_var),
            ("Включить отображение прицела (crosshair_enabled=true)", self._enable_var),
        ):
            orow = tk.Frame(opts.body, bg=P["surface"], pady=2)
            orow.pack(fill="x")
            ol = tk.Label(orow, text=caption, bg=P["surface"], fg=P["text"], font=(FONT_UI, 8), anchor="w", cursor="hand2")
            ol.pack(side="left", fill="x", expand=True, padx=(0, 8))
            osw = ToggleSwitch(orow, ovar, width=36, height=20, outer_bg=P["surface"])
            osw.pack(side="right")
            ol.bind("<Button-1>", lambda _e, s=osw: s.toggle())

        foot = tk.Frame(outer, bg=P["bg"])
        foot.pack(fill="x")
        make_button(foot, "Отмена", self.destroy, variant="secondary", padx=12, pady=6, font_size=8, radius=9, outer_bg=P["bg"]).pack(side="right")
        make_button(foot, "Вшить в выбранные", self._confirm, variant="primary", padx=14, pady=6, font_size=8, bold=True, radius=9, outer_bg=P["bg"]).pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        center_modal(self, parent, 470, 510, min_w=340, min_h=340)
        apply_dark_titlebar(self)

    def _set_all(self, flag: bool) -> None:
        for _, var in self._target_vars:
            var.set(flag)

    def _confirm(self) -> None:
        targets = [name for name, var in self._target_vars if var.get()]
        if not targets:
            messagebox.showwarning(APP_NAME, "Выберите хотя бы один конфиг.", parent=self)
            return
        slot_name = sanitize_profile_name(self._slot_var.get())
        if not slot_name:
            messagebox.showwarning(APP_NAME, "Введите имя слота прицела.", parent=self)
            return
        self.result = {
            "slot_name": slot_name,
            "targets": targets,
            "set_as_active": bool(self._set_active_var.get()),
            "enable": bool(self._enable_var.get()),
        }
        self.destroy()


class ImportCrosshairDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, configs: list[dict[str, Any]]) -> None:
        super().__init__(parent)
        self.title("Импорт прицелов из конфига")
        self.configure(bg=P["bg"])
        self.transient(parent)
        self.grab_set()
        self.result: dict[str, Any] | None = None
        self._configs = {str(c["name"]): c for c in configs}
        names = list(self._configs.keys())
        self._src_var = tk.StringVar(value=names[0] if names else "")
        self._include_active_var = tk.BooleanVar(value=True)
        self._replace_active_var = tk.BooleanVar(value=False)
        self._enable_var = tk.BooleanVar(value=True)
        self._slot_checks: list[tuple[dict[str, Any], tk.BooleanVar]] = []

        outer = tk.Frame(self, bg=P["bg"], padx=16, pady=14)
        outer.pack(fill="both", expand=True)

        top = tk.Frame(outer, bg=P["bg"])
        top.pack(fill="x", pady=(0, 10))
        tk.Label(top, text="Источник:", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 9)).pack(side="left", padx=(0, 8))
        cb = ttk.Combobox(top, textvariable=self._src_var, values=names, state="readonly", style="Dark.TCombobox")
        cb.pack(side="left", fill="x", expand=True)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_items())

        list_shell = RoundedCard(outer, fill=P["surface"], border=P["border"], radius=12, pad_x=2, pad_y=2, stretch_body=True, outer_bg=P["bg"])
        list_shell.pack(fill="both", expand=True, pady=(0, 10))
        self._sf = ScrollableFrame(list_shell.body, bg=P["surface"])
        self._sf.pack(fill="both", expand=True, padx=6, pady=6)

        opts = RoundedCard(outer, fill=P["surface"], border=P["border"], radius=11, inner_padx=12, inner_pady=8, outer_bg=P["bg"])
        opts.pack(fill="x", pady=(0, 10))
        for caption, ovar in (
            ("Заменить основной прицел текущим основным из источника", self._replace_active_var),
            ("Включить прицел (crosshair_enabled=true)", self._enable_var),
        ):
            orow = tk.Frame(opts.body, bg=P["surface"], pady=2)
            orow.pack(fill="x")
            ol = tk.Label(orow, text=caption, bg=P["surface"], fg=P["text"], font=(FONT_UI, 8), anchor="w", cursor="hand2")
            ol.pack(side="left", fill="x", expand=True, padx=(0, 8))
            osw = ToggleSwitch(orow, ovar, width=36, height=20, outer_bg=P["surface"])
            osw.pack(side="right")
            ol.bind("<Button-1>", lambda _e, s=osw: s.toggle())

        foot = tk.Frame(outer, bg=P["bg"])
        foot.pack(fill="x")
        make_button(foot, "Отмена", self.destroy, variant="secondary", padx=12, pady=6, font_size=8, radius=9, outer_bg=P["bg"]).pack(side="right")
        make_button(foot, "Импортировать и сохранить", self._confirm, variant="primary", padx=14, pady=6, font_size=8, bold=True, radius=9, outer_bg=P["bg"]).pack(side="right", padx=(0, 8))

        self._rebuild_items()
        self.bind("<Escape>", lambda _e: self.destroy())
        center_modal(self, parent, 460, 480, min_w=340, min_h=320)
        apply_dark_titlebar(self)

    def _rebuild_items(self) -> None:
        for child in self._sf.inner.winfo_children():
            child.destroy()
        self._slot_checks.clear()
        info = self._configs.get(self._src_var.get())
        if not info:
            return
        src_name = str(info["name"])
        active_vals = dict(info.get("active") or {})
        self._add_row(f"Основной ({src_name})", "crosshair_* → добавить как слот", active_vals, self._include_active_var)
        for idx, prof in enumerate(info.get("profiles") or [], start=1):
            pv = apply_crosshair_profile_data({}, prof.get("values") or {})
            var = tk.BooleanVar(value=True)
            self._slot_checks.append((prof, var))
            self._add_row(str(prof.get("name", f"Слот {idx}")), f"crosshair_profile_{idx}", pv, var)

    def _add_row(self, title: str, subtitle: str, xh_vals: dict[str, Any], var: tk.BooleanVar) -> None:
        row = tk.Frame(self._sf.inner, bg=P["surface_alt"], padx=10, pady=6)
        row.pack(fill="x", pady=(0, 5))
        mini = tk.Canvas(row, width=32, height=32, bg=P["canvas_well"], bd=0, highlightthickness=1, highlightbackground=P["border_strong"])
        mini.pack(side="left", padx=(0, 10))
        draw_crosshair(mini, 16, 16, xh_vals, zoom=0.75, screen_span=32)
        box = tk.Frame(row, bg=P["surface_alt"])
        box.pack(side="left", fill="x", expand=True)
        tl = tk.Label(box, text=title, bg=P["surface_alt"], fg=P["text"], font=(FONT_UI, 9, "bold"), anchor="w", cursor="hand2")
        tl.pack(fill="x")
        tk.Label(box, text=subtitle, bg=P["surface_alt"], fg=P["text_muted"], font=(FONT_MONO, 7), anchor="w").pack(fill="x")
        sw = ToggleSwitch(row, var, width=36, height=20, outer_bg=P["surface_alt"])
        sw.pack(side="right")
        tl.bind("<Button-1>", lambda _e, s=sw: s.toggle())

    def _confirm(self) -> None:
        info = self._configs.get(self._src_var.get())
        if not info:
            return
        src_name = str(info["name"])
        slots: list[dict[str, Any]] = []
        if self._include_active_var.get():
            slots.append({"name": sanitize_profile_name(src_name) or "Импорт", "values": extract_crosshair_dict(info.get("active") or {})})
        for prof, var in self._slot_checks:
            if var.get():
                slots.append({"name": str(prof.get("name", "")), "values": dict(prof.get("values") or {})})
        active_copy = extract_crosshair_dict(info.get("active") or {}) if self._replace_active_var.get() else None
        if not slots and active_copy is None:
            messagebox.showwarning(APP_NAME, "Выберите хотя бы один прицел для импорта.", parent=self)
            return
        self.result = {
            "source_name": src_name,
            "slots": slots,
            "active": active_copy,
            "enable": bool(self._enable_var.get()),
        }
        self.destroy()


class _EditorHelpersMixin:
    def __init__(self, app: Any) -> None:
        self.app = app
        self._slider_meta: list[tuple[str, tk.Label, SmoothSlider, str, bool, Callable[[str], None]]] = []
        self._local_sync = False
        self._sliders_ready = False

    def _card(self, parent: tk.Misc, title: str, subtitle: str = "", accent_top: str = "") -> tk.Frame:
        shell = RoundedCard(
            parent,
            fill=P["surface"],
            border=P["border"],
            radius=12,
            inner_padx=16,
            inner_pady=13,
            accent_top=accent_top,
            outer_bg=P["bg"],
        )
        shell.pack(fill="x", padx=10, pady=(10, 0))
        body = shell.body
        if title:
            t_lbl = tk.Label(body, text=title, bg=P["surface"], fg=P["text"], font=(FONT_UI, 10, "bold"), anchor="w", justify="left")
            t_lbl.pack(fill="x")
            bind_dynamic_wrap(t_lbl, body, margin=24, min_width=130)
        if subtitle:
            s_lbl = tk.Label(body, text=subtitle, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
            s_lbl.pack(fill="x", pady=(2, 9))
            bind_dynamic_wrap(s_lbl, body, margin=24, min_width=130)
        elif title:
            tk.Frame(body, bg=P["surface"], height=7).pack()
        return body

    def _toggle(self, parent: tk.Misc, key: str, compact: bool = False, on_toggle: Callable[[], None] | None = None) -> ToggleSwitch:
        spec = FIELD_MAP[key]
        row = tk.Frame(parent, bg=P["surface"], pady=3 if compact else 4)
        row.pack(fill="x")
        left = tk.Frame(row, bg=P["surface"])
        left.pack(side="left", fill="x", expand=True, padx=(0, 10))
        lbl = tk.Label(left, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w", justify="left", cursor="hand2")
        lbl.pack(fill="x")
        bind_dynamic_wrap(lbl, left, margin=8, min_width=100)
        if spec.description and not compact:
            dl = tk.Label(left, text=spec.description, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
            dl.pack(fill="x")
            bind_dynamic_wrap(dl, left, margin=8, min_width=100)
        sw = ToggleSwitch(row, self.app._field_vars[key], command=on_toggle, outer_bg=P["surface"])
        sw.pack(side="right", anchor="center")
        lbl.bind("<Button-1>", lambda _e, s=sw: s.toggle())
        return sw

    def _choice(self, parent: tk.Misc, key: str, width: int = 20, on_select: Callable[[], None] | None = None) -> ttk.Combobox:
        spec = FIELD_MAP[key]
        row = tk.Frame(parent, bg=P["surface"], pady=4)
        row.pack(fill="x")
        left = tk.Frame(row, bg=P["surface"])
        left.pack(side="left", fill="x", expand=True, padx=(0, 10))
        lbl = tk.Label(left, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w")
        lbl.pack(fill="x")
        bind_dynamic_wrap(lbl, left, margin=8, min_width=100)
        if spec.description:
            dl = tk.Label(left, text=spec.description, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
            dl.pack(fill="x")
            bind_dynamic_wrap(dl, left, margin=8, min_width=100)
        labels = [c[1] for c in spec.choices]
        cb = ttk.Combobox(row, textvariable=self.app._field_vars[key], values=labels, state="readonly", width=width, style="Dark.TCombobox")
        cb.pack(side="right")
        if on_select is not None:
            cb.bind("<<ComboboxSelected>>", lambda _e: on_select())
        return cb

    def _enable_slider_input(self, _event: tk.Event[Any] | None = None) -> None:
        self._sliders_ready = True

    def _slider(self, parent: tk.Misc, key: str, suffix: str = "", label_width: int = 23) -> None:
        spec = FIELD_MAP[key]
        lo = float(spec.min_val if spec.min_val is not None else 0)
        hi = float(spec.max_val if spec.max_val is not None else 100)
        step = float(spec.step or 1.0)
        is_float = spec.kind == "float"

        row = tk.Frame(parent, bg=P["surface"], pady=3)
        row.pack(fill="x")
        tk.Label(row, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), width=label_width, anchor="w").pack(side="left")

        val_lbl = tk.Label(row, text="", bg=P["surface_alt"], fg=P["text"], font=(FONT_MONO, 8, "bold"), width=7, pady=2)
        val_lbl.pack(side="right", padx=(8, 0))

        def on_move(raw_v: str, k: str = key, flt: bool = is_float, lbl: tk.Label = val_lbl, sfx: str = suffix) -> None:
            if self._local_sync or not self._sliders_ready:
                return
            try:
                num = float(str(raw_v).replace(",", "."))
            except ValueError:
                return
            var = self.app._field_vars[k]
            if flt:
                rounded = round(num, 2)
                lbl.configure(text=f"{rounded:.2f}{sfx}")
                try:
                    if abs(float(var.get()) - rounded) < 1e-6:
                        return
                except (ValueError, tk.TclError):
                    pass
                var.set(rounded)
            else:
                ival = int(round(num))
                lbl.configure(text=f"{ival}{sfx}")
                try:
                    if int(round(float(str(var.get()).replace(",", ".")))) == ival:
                        return
                except (ValueError, tk.TclError):
                    pass
                var.set(str(ival))

        scale = SmoothSlider(
            row,
            from_=lo,
            to=hi,
            resolution=step,
            command=on_move,
            height=22,
            track_color=P["border_strong"],
            fill_color=P["accent"],
            thumb_color=P["info"],
            thumb_hover=P["text"],
            thumb_radius=5.2,
            outer_bg=P["surface"],
        )
        scale.bind("<ButtonPress-1>", self._enable_slider_input, add="+")
        scale.pack(side="left", fill="x", expand=True)
        self._slider_meta.append((key, val_lbl, scale, suffix, is_float, on_move))

    def _sync_sliders(self) -> None:
        self._local_sync = True
        try:
            for key, lbl, scale, suffix, is_float, cb in self._slider_meta:
                spec = FIELD_MAP[key]
                try:
                    raw = float(str(self.app._field_vars[key].get()).replace(",", "."))
                except (ValueError, tk.TclError):
                    raw = float(spec.default)
                try:
                    scale.configure(command="")
                except tk.TclError:
                    pass
                scale.set(raw)
                lbl.configure(text=f"{raw:.2f}{suffix}" if is_float else f"{int(round(raw))}{suffix}")
                try:
                    scale.configure(command=cb)
                except tk.TclError:
                    pass
        finally:
            self._local_sync = False
            self._sliders_ready = True

    def _color(self, parent: tk.Misc, key: str, show_swatches: bool = False) -> ColorSwatchPicker:
        spec = FIELD_MAP[key]
        row = tk.Frame(parent, bg=P["surface"], pady=4)
        row.pack(fill="x")
        if show_swatches:
            tk.Label(row, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(0, 4))
            picker = ColorSwatchPicker(row, self.app._field_vars[key], bg=P["surface"], fallback=str(spec.default), show_swatches=True)
            picker.pack(fill="x")
            return picker
        tk.Label(row, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w").pack(side="left", fill="x", expand=True)
        picker = ColorSwatchPicker(row, self.app._field_vars[key], bg=P["surface"], fallback=str(spec.default), show_swatches=False)
        picker.pack(side="right")
        return picker


class CrosshairTabBuilder(_EditorHelpersMixin):
    def __init__(self, app: Any) -> None:
        super().__init__(app)
        self._preview_canvas: tk.Canvas | None = None
        self._bg_index = 0
        self._zoom = 2.0
        self._bloom_active = False
        self._bloom_val = 0.0
        self._bloom_job: str | None = None
        self._bg_btns: dict[int, RoundedButton] = {}
        self._zoom_btns: dict[float, RoundedButton] = {}
        self._live_btn: RoundedButton | None = None
        self._status_badge: RoundedBadge | None = None
        self._slot_name_var = tk.StringVar()
        self._slots_box: tk.Frame | None = None
        self._slots_badge: RoundedBadge | None = None
        self._slot_feedback_lbl: tk.Label | None = None

    def build(self, parent: tk.Misc) -> None:
        top_card = self._card(parent, "Экранный прицел", "Полностью сохраняется в .Vconf вместе со слотами для переключения макросами")
        hero = WrapFrame(top_card, bg=P["surface"], hgap=16, vgap=10)
        hero.pack(fill="x")

        left_box = tk.Frame(hero, bg=P["surface"])
        self._preview_canvas = tk.Canvas(left_box, width=264, height=188, bg=P["canvas_well"], bd=0, highlightthickness=1, highlightbackground=P["border_strong"])
        self._preview_canvas.pack()

        bg_row = tk.Frame(left_box, bg=P["surface"])
        bg_row.pack(fill="x", pady=(6, 0))
        for idx, (lbl, _, _) in enumerate(CROSSHAIR_BACKGROUNDS):
            btn = make_button(bg_row, lbl, lambda i=idx: self._set_bg(i), variant="chip", padx=6, pady=2, font_size=7, radius=99, outer_bg=P["surface"])
            btn.pack(side="left", padx=(0, 3))
            self._bg_btns[idx] = btn

        ctrl_row = tk.Frame(left_box, bg=P["surface"])
        ctrl_row.pack(fill="x", pady=(5, 0))
        for z in (1.0, 2.0, 3.0):
            zb = make_button(ctrl_row, f"{int(z)}×", lambda zv=z: self._set_zoom(zv), variant="chip", padx=7, pady=2, font_size=7, radius=99, outer_bg=P["surface"])
            zb.pack(side="left", padx=(0, 3))
            self._zoom_btns[z] = zb
        bloom_btn = make_button(ctrl_row, "Тест ЛКМ", lambda: None, variant="secondary", padx=8, pady=2, font_size=7, radius=99, outer_bg=P["surface"])
        bloom_btn.pack(side="right")
        bloom_btn.bind("<ButtonPress-1>", lambda _e: self._set_bloom(True), add="+")
        bloom_btn.bind("<ButtonRelease-1>", lambda _e: self._set_bloom(False), add="+")
        bloom_btn.bind("<Leave>", lambda _e: self._set_bloom(False), add="+")
        hero.add_item(left_box)

        right_box = tk.Frame(hero, bg=P["surface"], width=320)
        st_row = tk.Frame(right_box, bg=P["surface"])
        st_row.pack(fill="x", pady=(0, 6))
        self._status_badge = RoundedBadge(st_row, "ВЫКЛ", fill=P["surface_alt"], fg=P["text_muted"], border=P["border"], outer_bg=P["surface"])
        self._status_badge.pack(side="left")
        self._live_btn = make_button(
            st_row,
            "Тест на экране",
            lambda: self.app._toggle_live_preview("crosshair"),
            variant="secondary",
            padx=11,
            pady=4,
            font_size=8,
            radius=9,
            outer_bg=P["surface"],
        )
        make_button(
            st_row,
            "Сохранить",
            self._save_crosshair_to_config,
            variant="primary",
            padx=11,
            pady=4,
            font_size=8,
            bold=True,
            radius=9,
            outer_bg=P["surface"],
        ).pack(side="right")
        self._live_btn.pack(side="right", padx=(0, 6))

        self._toggle(right_box, "crosshair_enabled")
        self._choice(right_box, "crosshair_style", width=18)
        tk.Label(right_box, text="Горячая клавиша вкл/выкл", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="w", pady=(6, 3))
        HotkeyCaptureRow(
            right_box,
            self.app._field_vars["crosshair_toggle_hotkey"],
            bg=P["surface"],
            quick_keys=("F7", "ALT+X", "INSERT", "MOUSE4"),
        ).pack(fill="x")
        hint = tk.Label(
            right_box,
            text="Для отображения поверх игры используйте режим «Без рамок» или «Оконный».",
            bg=P["surface"],
            fg=P["text_muted"],
            font=(FONT_UI, 7),
            anchor="w",
            justify="left",
            wraplength=300,
        )
        hint.pack(fill="x", pady=(8, 0))
        hero.add_item(right_box)

        c_pre = self._card(parent, "Готовые формы и пресеты", "Заполняет базовую геометрию в один клик — дальше можно донастроить вручную")
        pre_wrap = WrapFrame(c_pre, bg=P["surface"], hgap=6, vgap=6)
        pre_wrap.pack(fill="x")
        for pname in CROSSHAIR_PRESETS:
            pre_wrap.add_item(
                make_button(pre_wrap, pname, lambda n=pname: self._apply_preset(n), variant="secondary", padx=10, pady=4, font_size=8, radius=9, outer_bg=P["surface"])
            )

        c_slots = self._card(parent, "Вшитые прицелы в этом .Vconf", "Каждый слот записывается прямо внутрь файла .Vconf — их можно вшить в другие конфиги или переключать макросом")
        slot_tools = WrapFrame(c_slots, bg=P["surface"], hgap=6, vgap=6)
        slot_tools.pack(fill="x", pady=(0, 8))
        self._slots_badge = RoundedBadge(slot_tools, "0 вшито", fill=P["surface_alt"], fg=P["text_secondary"], border=P["border"], outer_bg=P["surface"])
        slot_tools.add_item(self._slots_badge)
        slot_tools.add_item(
            make_button(slot_tools, "Вшить в другие конфиги…", self._open_embed_current, variant="secondary", padx=10, pady=4, font_size=8, radius=8, outer_bg=P["surface"])
        )
        slot_tools.add_item(
            make_button(slot_tools, "Импорт из конфига…", self._open_import_from_config, variant="secondary", padx=10, pady=4, font_size=8, radius=8, outer_bg=P["surface"])
        )
        add_row = tk.Frame(c_slots, bg=P["surface"])
        add_row.pack(fill="x", pady=(0, 6))
        tk.Label(add_row, text="Имя слота:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(side="left", padx=(0, 6))
        slot_entry = RoundedEntry(add_row, textvariable=self._slot_name_var, width=18, radius=8, outer_bg=P["surface"])
        slot_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        slot_entry.entry.bind("<Return>", lambda _e: self._save_current_slot())
        make_button(add_row, "+ Вшить текущий", self._save_current_slot, variant="primary", padx=11, pady=5, font_size=8, bold=True, radius=9, outer_bg=P["surface"]).pack(side="right")
        self._slot_feedback_lbl = tk.Label(c_slots, text="", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8), anchor="w", justify="left")
        self._slot_feedback_lbl.pack(fill="x", pady=(0, 6))
        self._slots_box = tk.Frame(c_slots, bg=P["surface"])
        self._slots_box.pack(fill="x")

        c_col = self._card(parent, "Цвета и прозрачность")
        self._color(c_col, "crosshair_color", show_swatches=True)
        self._slider(c_col, "crosshair_alpha")
        self._toggle(c_col, "crosshair_dual_color")
        self._color(c_col, "crosshair_dot_color")
        self._color(c_col, "crosshair_circle_color")
        self._color(c_col, "crosshair_outer_color")
        self._color(c_col, "crosshair_outline_color")
        self._color(c_col, "crosshair_shadow_color")

        c_in = self._card(parent, "Внутренние линии")
        self._toggle(c_in, "crosshair_inner_show")
        self._slider(c_in, "crosshair_inner_length_x", " px")
        self._slider(c_in, "crosshair_inner_length_y", " px")
        self._slider(c_in, "crosshair_inner_thickness", " px")
        self._slider(c_in, "crosshair_inner_gap_x", " px")
        self._slider(c_in, "crosshair_inner_gap_y", " px")
        self._slider(c_in, "crosshair_rotation", "°")
        self._slider(c_in, "crosshair_taper", "%")
        sides = tk.Frame(c_in, bg=P["surface"])
        sides.pack(fill="x", pady=(4, 0))
        sides.columnconfigure(0, weight=1, uniform="xh_s")
        sides.columnconfigure(1, weight=1, uniform="xh_s")
        for idx, sk in enumerate(("crosshair_t_style", "crosshair_hide_bottom", "crosshair_hide_left", "crosshair_hide_right", "crosshair_rounded_caps")):
            cell = tk.Frame(sides, bg=P["surface"], padx=4)
            cell.grid(row=idx // 2, column=idx % 2, sticky="ew")
            self._toggle(cell, sk, compact=True)

        c_out = self._card(parent, "Внешние линии (двойной прицел)")
        self._toggle(c_out, "crosshair_outer_show")
        self._slider(c_out, "crosshair_outer_length_x", " px")
        self._slider(c_out, "crosshair_outer_length_y", " px")
        self._slider(c_out, "crosshair_outer_thickness", " px")
        self._slider(c_out, "crosshair_outer_gap_x", " px")
        self._slider(c_out, "crosshair_outer_gap_y", " px")
        self._toggle(c_out, "crosshair_outer_t_style", compact=True)

        c_dc = self._card(parent, "Центральная точка и кольцо")
        self._toggle(c_dc, "crosshair_dot_show")
        self._slider(c_dc, "crosshair_dot_size", " px")
        self._choice(c_dc, "crosshair_dot_shape", width=14)
        self._toggle(c_dc, "crosshair_circle_show")
        self._slider(c_dc, "crosshair_circle_radius_x", " px")
        self._slider(c_dc, "crosshair_circle_radius_y", " px")
        self._slider(c_dc, "crosshair_circle_thickness", " px")
        self._slider(c_dc, "crosshair_circle_segments")

        c_geo = self._card(parent, "Дополнительная геометрия", "Диагонали X, шеврон, скобки, квадрат и засечки Mil-Dot")
        self._toggle(c_geo, "crosshair_diagonal_show", compact=True)
        self._slider(c_geo, "crosshair_diagonal_length", " px")
        self._slider(c_geo, "crosshair_diagonal_gap", " px")
        self._slider(c_geo, "crosshair_diagonal_thickness", " px")
        self._slider(c_geo, "crosshair_chevron_size", " px")
        self._slider(c_geo, "crosshair_chevron_angle", "°")
        self._slider(c_geo, "crosshair_brackets_width", " px")
        self._slider(c_geo, "crosshair_brackets_height", " px")
        self._slider(c_geo, "crosshair_brackets_hook", " px")
        self._slider(c_geo, "crosshair_square_size", " px")
        self._slider(c_geo, "crosshair_square_thickness", " px")
        self._slider(c_geo, "crosshair_sniper_ticks")
        self._slider(c_geo, "crosshair_sniper_tick_step", " px")
        self._slider(c_geo, "crosshair_sniper_tick_size", " px")
        self._toggle(c_geo, "crosshair_sniper_full_lines", compact=True)

        c_fx = self._card(parent, "Обводка, тень и позиция")
        self._toggle(c_fx, "crosshair_outline_show", compact=True)
        self._slider(c_fx, "crosshair_outline_thickness", " px")
        self._toggle(c_fx, "crosshair_shadow_show", compact=True)
        self._slider(c_fx, "crosshair_shadow_offset_x", " px")
        self._slider(c_fx, "crosshair_shadow_offset_y", " px")
        self._slider(c_fx, "crosshair_offset_x", " px")
        self._slider(c_fx, "crosshair_offset_y", " px")
        self._slider(c_fx, "crosshair_scale", "×")
        self._choice(c_fx, "crosshair_stretch_compensate", width=18)

        c_dyn = self._card(parent, "Динамика и отображение")
        self._toggle(c_dyn, "crosshair_hide_on_rmb")
        self._toggle(c_dyn, "crosshair_show_only_on_rmb")
        self._slider(c_dyn, "crosshair_expand_on_lmb", " px")
        self._slider(c_dyn, "crosshair_expand_speed")
        self._toggle(c_dyn, "crosshair_only_when_focused")
        self._slider(c_dyn, "crosshair_topmost_interval_ms", " мс")

        tk.Frame(parent, bg=P["bg"], height=18).pack()
        self._update_pill_styles()

    def _set_bg(self, index: int) -> None:
        self._bg_index = index % len(CROSSHAIR_BACKGROUNDS)
        self._update_pill_styles()
        self.redraw_preview()

    def _set_zoom(self, zoom: float) -> None:
        self._zoom = float(zoom)
        self._update_pill_styles()
        self.redraw_preview()

    def _update_pill_styles(self) -> None:
        for idx, btn in self._bg_btns.items():
            active = idx == self._bg_index
            btn.configure(bg=P["accent"] if active else P["surface_alt"], fg=P["accent_text"] if active else P["text_secondary"])
        for z, btn in self._zoom_btns.items():
            active = abs(z - self._zoom) < 0.01
            btn.configure(bg=P["text"] if active else P["surface_alt"], fg=P["bg"] if active else P["text_secondary"])

    def _set_bloom(self, active: bool) -> None:
        self._bloom_active = active
        if self._bloom_job is None:
            self._tick_bloom()

    def _tick_bloom(self) -> None:
        self._bloom_job = None
        if self._preview_canvas is None or not self._preview_canvas.winfo_exists():
            return
        vals = self.app._collect_visual_values()
        target = float(vals.get("crosshair_expand_on_lmb", 0)) if self._bloom_active else 0.0
        speed = max(1.0, float(vals.get("crosshair_expand_speed", 10))) * 0.14
        diff = target - self._bloom_val
        if abs(diff) <= 0.25:
            self._bloom_val = target
            self.redraw_preview()
            return
        self._bloom_val += diff * min(0.8, speed * 0.28 + 0.12)
        self.redraw_preview()
        self._bloom_job = self._preview_canvas.after(20, self._tick_bloom)

    def _set_feedback(self, message: str, ok: bool = True) -> None:
        if self._slot_feedback_lbl is not None and self._slot_feedback_lbl.winfo_exists():
            self._slot_feedback_lbl.configure(text=message, fg=P["text"] if ok else P["warn"])

    def _save_crosshair_to_config(self) -> None:
        saved, msg = self.app._save_crosshair_now()
        self._set_feedback(msg, ok=saved)

    def _apply_preset(self, preset_name: str) -> None:
        vals = self.app._collect_visual_values()
        updated = apply_crosshair_preset(vals, preset_name)
        updated["crosshair_enabled"] = True
        self.app._apply_visual_values(updated)
        self.app._mark_config_dirty()
        self.app._sync_live_preview()
        self._set_feedback(f"Применён пресет «{preset_name}». Нажмите «Сохранить» или «+ Вшить текущий».", ok=False)

    def _save_current_slot(self) -> None:
        profiles = parse_crosshair_profiles(self.app._extra_lines)
        raw_name = self._slot_name_var.get().strip() or f"Прицел {len(profiles) + 1}"
        clean_name = sanitize_profile_name(raw_name) or f"Прицел {len(profiles) + 1}"
        xh = extract_crosshair_dict(self.app._collect_visual_values())
        existing = next((p for p in profiles if p["name"].lower() == clean_name.lower()), None)
        if existing is not None:
            existing["name"] = clean_name
            existing["values"] = xh
        else:
            profiles.append({"name": clean_name, "values": xh})
        self.app._extra_lines = replace_crosshair_profiles_in_extra(self.app._extra_lines, profiles)
        self._slot_name_var.set("")
        self.refresh_slots()
        saved, msg = self.app._commit_embedded_change(f"Слот «{clean_name}» вшит")
        self._set_feedback(msg, ok=saved)

    def _load_slot(self, idx: int) -> None:
        profiles = parse_crosshair_profiles(self.app._extra_lines)
        if 0 <= idx < len(profiles):
            prof_name = profiles[idx]["name"]
            vals = self.app._collect_visual_values()
            merged = apply_crosshair_profile_data(vals, profiles[idx]["values"])
            merged["crosshair_enabled"] = True
            self.app._apply_visual_values(merged)
            self.app._sync_live_preview()
            saved, msg = self.app._commit_embedded_change(f"Основной прицел: «{prof_name}»")
            self._set_feedback(msg, ok=saved)

    def _overwrite_slot(self, idx: int) -> None:
        profiles = parse_crosshair_profiles(self.app._extra_lines)
        if 0 <= idx < len(profiles):
            prof_name = profiles[idx]["name"]
            profiles[idx]["values"] = extract_crosshair_dict(self.app._collect_visual_values())
            self.app._extra_lines = replace_crosshair_profiles_in_extra(self.app._extra_lines, profiles)
            self.refresh_slots()
            saved, msg = self.app._commit_embedded_change(f"Слот «{prof_name}» обновлён")
            self._set_feedback(msg, ok=saved)

    def _embed_slot_to_configs(self, idx: int) -> None:
        profiles = parse_crosshair_profiles(self.app._extra_lines)
        if not (0 <= idx < len(profiles)):
            return
        prof = profiles[idx]
        self._run_embed_dialog(prof["name"], prof["values"])

    def _open_embed_current(self) -> None:
        default_name = self._slot_name_var.get().strip() or f"Прицел {self.app._cfg_name_var.get().strip() or 'ZETO'}"
        self._run_embed_dialog(default_name, extract_crosshair_dict(self.app._collect_visual_values()))

    def _run_embed_dialog(self, slot_name: str, xh_values: dict[str, Any]) -> None:
        configs = self.app.vconf.list_configs_with_crosshairs()
        if not configs:
            messagebox.showinfo(APP_NAME, f"Сначала сохраните хотя бы один конфиг {CONFIG_EXT}.", parent=self.app)
            return
        dlg = EmbedCrosshairDialog(self.app, configs, slot_name, xh_values, current_config_name=self.app._current_cfg_name)
        self.app.wait_window(dlg)
        if dlg.result is None:
            return
        res = dlg.result
        updated = self.app._embed_crosshair_targets(
            targets=res["targets"],
            slot_name=res["slot_name"],
            crosshair_values=xh_values,
            set_as_active=res["set_as_active"],
            enable_crosshair=res["enable"],
        )
        self.refresh_slots()
        if updated:
            joined = ", ".join(f"{n}{CONFIG_EXT}" for n in updated[:3])
            more = f" и ещё {len(updated) - 3}" if len(updated) > 3 else ""
            self._set_feedback(f"Прицел «{res['slot_name']}» вшит в {joined}{more}.", ok=True)

    def _open_import_from_config(self) -> None:
        configs = self.app.vconf.list_configs_with_crosshairs()
        cur_low = (self.app._current_cfg_name or "").lower()
        others = [c for c in configs if c["name"].lower() != cur_low]
        if not others:
            messagebox.showinfo(APP_NAME, f"Нет других сохранённых конфигов {CONFIG_EXT} для импорта.", parent=self.app)
            return
        dlg = ImportCrosshairDialog(self.app, others)
        self.app.wait_window(dlg)
        if dlg.result is None:
            return
        res = dlg.result
        saved, msg = self.app._import_crosshair_into_current(
            slots=res["slots"],
            active_crosshair=res["active"],
            enable_crosshair=res["enable"],
            source_name=res["source_name"],
        )
        self.refresh_slots()
        self._set_feedback(msg, ok=saved)

    def _delete_slot(self, idx: int) -> None:
        profiles = parse_crosshair_profiles(self.app._extra_lines)
        if 0 <= idx < len(profiles):
            removed = profiles.pop(idx)["name"]
            self.app._extra_lines = replace_crosshair_profiles_in_extra(self.app._extra_lines, profiles)
            self.refresh_slots()
            saved, msg = self.app._commit_embedded_change(f"Слот «{removed}» удалён")
            self._set_feedback(msg, ok=saved)

    def refresh_slots(self) -> None:
        profiles = parse_crosshair_profiles(self.app._extra_lines)
        if self._slots_badge is not None and self._slots_badge.winfo_exists():
            n = len(profiles)
            self._slots_badge.set_badge(
                f"{n} вшито",
                fill=P["accent_soft"] if n > 0 else P["surface_alt"],
                fg=P["accent_bright"] if n > 0 else P["text_secondary"],
                border=P["accent"] if n > 0 else P["border"],
            )
        if self._slots_box is None or not self._slots_box.winfo_exists():
            return
        for child in self._slots_box.winfo_children():
            child.destroy()
        if not profiles:
            tk.Label(
                self._slots_box,
                text="В этом конфиге пока нет вшитых слотов. Нажмите «+ Вшить текущий» — он сразу запишется в файл .Vconf.",
                bg=P["surface"],
                fg=P["text_muted"],
                font=(FONT_UI, 8),
                anchor="w",
                justify="left",
            ).pack(fill="x", pady=2)
            return
        for idx, prof in enumerate(profiles):
            row_card = RoundedCard(self._slots_box, fill=P["surface_alt"], border=P["border"], radius=10, inner_padx=10, inner_pady=6, outer_bg=P["surface"])
            row_card.pack(fill="x", pady=(0, 5))
            rf = row_card.body
            mini = tk.Canvas(rf, width=32, height=32, bg=P["canvas_well"], bd=0, highlightthickness=1, highlightbackground=P["border_strong"])
            mini.pack(side="left", padx=(0, 10))
            draw_crosshair(mini, 16, 16, apply_crosshair_profile_data({}, prof["values"]), zoom=0.75, screen_span=32)
            info = tk.Frame(rf, bg=P["surface_alt"])
            info.pack(side="left", fill="x", expand=True)
            tk.Label(info, text=prof["name"], bg=P["surface_alt"], fg=P["text"], font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x")
            tk.Label(info, text=f"crosshair_profile_{idx + 1}", bg=P["surface_alt"], fg=P["text_muted"], font=(FONT_MONO, 7), anchor="w").pack(fill="x")
            btns = tk.Frame(rf, bg=P["surface_alt"])
            btns.pack(side="right")
            make_button(btns, "Выбрать", lambda i=idx: self._load_slot(i), variant="secondary", padx=8, pady=3, font_size=7, radius=7, outer_bg=P["surface_alt"]).pack(side="left", padx=2)
            make_button(btns, "Обновить", lambda i=idx: self._overwrite_slot(i), variant="ghost", padx=6, pady=3, font_size=7, radius=7, outer_bg=P["surface_alt"]).pack(side="left", padx=2)
            make_button(btns, "В конфиги…", lambda i=idx: self._embed_slot_to_configs(i), variant="ghost", padx=6, pady=3, font_size=7, radius=7, outer_bg=P["surface_alt"]).pack(side="left", padx=2)
            make_button(btns, "×", lambda i=idx: self._delete_slot(i), variant="ghost", padx=6, pady=3, font_size=8, radius=7, outer_bg=P["surface_alt"]).pack(side="left", padx=2)

    def set_preview_running(self, active: bool) -> None:
        if self._live_btn is None or not self._live_btn.winfo_exists():
            return
        if active:
            self._live_btn.configure(text="Скрыть тест", bg=P["accent"], fg=P["accent_text"])
        else:
            self._live_btn.configure(text="Тест на экране", bg=P["surface_alt"], fg=P["text"])

    def redraw_preview(self) -> None:
        c = self._preview_canvas
        if c is None or not c.winfo_exists():
            return
        c.delete("all")
        w, h = 264, 188
        _, kind, col = CROSSHAIR_BACKGROUNDS[self._bg_index]
        c.configure(bg=col)
        if kind == "grid":
            step = 16
            for gx in range(0, w, step):
                c.create_line(gx, 0, gx, h, fill=P["canvas_guide_dark"])
            for gy in range(0, h, step):
                c.create_line(0, gy, w, gy, fill=P["canvas_guide_dark"])
        else:
            c.create_line(w // 2, 8, w // 2, h - 8, fill=P["canvas_guide_dark"] if col == "#0D1016" else P["canvas_guide_light"], dash=(2, 4))
            c.create_line(8, h // 2, w - 8, h // 2, fill=P["canvas_guide_dark"] if col == "#0D1016" else P["canvas_guide_light"], dash=(2, 4))
        vals = self.app._collect_visual_values()
        draw_crosshair(c, w / 2.0, h / 2.0, vals, dynamic_gap=self._bloom_val, zoom=self._zoom, screen_span=max(w, h))
        if self._status_badge is not None and self._status_badge.winfo_exists():
            on = bool(vals.get("crosshair_enabled", False))
            self._status_badge.set_badge(
                "ВКЛ В КОНФИГЕ" if on else "ВЫКЛ",
                fill=P["accent_soft"] if on else P["surface_alt"],
                fg=P["accent_bright"] if on else P["text_muted"],
                border=P["accent"] if on else P["border"],
            )

    def refresh(self) -> None:
        self._sync_sliders()
        self.redraw_preview()
        self.refresh_slots()


class MacrosTabBuilder(_EditorHelpersMixin):
    def __init__(self, app: Any) -> None:
        super().__init__(app)
        self._list_box: tk.Frame | None = None
        self._count_badge: RoundedBadge | None = None

    def build(self, parent: tk.Misc) -> None:
        c_top = self._card(parent, "Макросы профиля", "Клавиши, клики, изменение прицела (или смена слота), яркости/цветов и оверлея — всё хранится в .Vconf")
        bar = tk.Frame(c_top, bg=P["surface"])
        bar.pack(fill="x", pady=(0, 6))
        self._count_badge = RoundedBadge(bar, "0 макросов", fill=P["surface_alt"], fg=P["text_secondary"], border=P["border"], outer_bg=P["surface"])
        self._count_badge.pack(side="left")
        make_button(bar, "+ Новый макрос", self._create_macro, variant="primary", padx=13, pady=5, font_size=8, bold=True, radius=9, outer_bg=P["surface"]).pack(side="right")

        self._toggle(c_top, "macros_enabled")
        self._toggle(c_top, "macros_only_when_focused")

        c_tpl = self._card(parent, "Быстрые шаблоны", "Добавляет готовый макрос в текущий конфиг — нажмите «Изменить», чтобы подправить клавишу или шаги")
        tpl_wrap = WrapFrame(c_tpl, bg=P["surface"], hgap=6, vgap=6)
        tpl_wrap.pack(fill="x")
        for tname, tdata in MACRO_TEMPLATES:
            tpl_wrap.add_item(
                make_button(tpl_wrap, f"+ {tname}", lambda d=tdata: self._add_template(d), variant="secondary", padx=10, pady=4, font_size=8, radius=9, outer_bg=P["surface"])
            )

        self._list_box = tk.Frame(parent, bg=P["bg"])
        self._list_box.pack(fill="x", padx=10, pady=(10, 0))
        tk.Frame(parent, bg=P["bg"], height=18).pack()

    def _profile_names(self) -> list[str]:
        return [p["name"] for p in parse_crosshair_profiles(self.app._extra_lines)]

    def _save_macros(self, macros: list[dict[str, Any]], enable_if_added: bool = False) -> None:
        self.app._extra_lines = replace_macros_in_extra(self.app._extra_lines, macros)
        if enable_if_added and macros and not bool(self.app._field_vars["macros_enabled"].get()):
            self.app._field_vars["macros_enabled"].set(True)
        self.refresh()
        self.app._commit_embedded_change("Макросы обновлены")

    def _create_macro(self) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        dlg = MacroEditorDialog(self.app, self._profile_names(), initial=None, index=len(macros) + 1)
        self.app.wait_window(dlg)
        if dlg.result is not None:
            macros.append(dlg.result)
            self._save_macros(macros, enable_if_added=True)

    def _add_template(self, tpl: dict[str, Any]) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        copy_item = {
            "name": str(tpl["name"]),
            "trigger": str(tpl["trigger"]),
            "mode": str(tpl["mode"]),
            "enabled": True,
            "repeat": int(tpl.get("repeat", 1)),
            "actions": list(tpl.get("actions", [])),
            "revert": list(tpl.get("revert", [])),
        }
        macros.append(copy_item)
        self._save_macros(macros, enable_if_added=True)

    def _edit_macro(self, idx: int) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        if not (0 <= idx < len(macros)):
            return
        dlg = MacroEditorDialog(self.app, self._profile_names(), initial=macros[idx], index=idx + 1)
        self.app.wait_window(dlg)
        if dlg.result is not None:
            macros[idx] = dlg.result
            self._save_macros(macros)

    def _duplicate_macro(self, idx: int) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        if 0 <= idx < len(macros):
            src = macros[idx]
            dup = {
                "name": sanitize_macro_name(f"{src['name']} копия"),
                "trigger": src["trigger"],
                "mode": src["mode"],
                "enabled": src["enabled"],
                "repeat": src["repeat"],
                "actions": list(src["actions"]),
                "revert": list(src["revert"]),
            }
            macros.insert(idx + 1, dup)
            self._save_macros(macros)

    def _toggle_macro(self, idx: int, var: tk.BooleanVar) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        if 0 <= idx < len(macros):
            macros[idx]["enabled"] = bool(var.get())
            self._save_macros(macros)

    def _move_macro(self, idx: int, delta: int) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        nxt = idx + delta
        if 0 <= nxt < len(macros):
            macros[idx], macros[nxt] = macros[nxt], macros[idx]
            self._save_macros(macros)

    def _delete_macro(self, idx: int) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        if 0 <= idx < len(macros):
            macros.pop(idx)
            self._save_macros(macros)

    def refresh(self) -> None:
        macros = parse_macros_from_extra(self.app._extra_lines)
        if self._count_badge is not None and self._count_badge.winfo_exists():
            n = len(macros)
            word = "макрос" if n % 10 == 1 and n % 100 != 11 else ("макроса" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "макросов")
            self._count_badge.set_badge(
                f"{n} {word}",
                fill=P["accent_soft"] if n > 0 else P["surface_alt"],
                fg=P["accent_bright"] if n > 0 else P["text_secondary"],
                border=P["accent"] if n > 0 else P["border"],
            )
        box = self._list_box
        if box is None or not box.winfo_exists():
            return
        for child in box.winfo_children():
            child.destroy()
        if not macros:
            empty = RoundedCard(box, fill=P["surface"], border=P["border"], radius=14, inner_padx=18, inner_pady=18, outer_bg=P["bg"])
            empty.pack(fill="x")
            tk.Label(
                empty.body,
                text="В этом конфиге макросов пока нет. Нажмите «+ Новый макрос» или выберите готовый шаблон выше.",
                bg=P["surface"],
                fg=P["text_muted"],
                font=(FONT_UI, 9),
                anchor="w",
            ).pack(fill="x")
            return
        for idx, m in enumerate(macros):
            card = RoundedCard(box, fill=P["surface"], border=P["border"], radius=13, inner_padx=14, inner_pady=11, outer_bg=P["bg"])
            card.pack(fill="x", pady=(0, 8))
            body = card.body

            top = tk.Frame(body, bg=P["surface"])
            top.pack(fill="x")
            tk.Label(top, text=m["name"], bg=P["surface"], fg=P["text"], font=(FONT_UI, 10, "bold")).pack(side="left", padx=(0, 8))
            RoundedBadge(top, m["trigger"] or "—", fill=P["accent_soft"], fg=P["accent_bright"], border=P["accent"], outer_bg=P["surface"]).pack(side="left", padx=(0, 5))
            RoundedBadge(top, MACRO_MODE_LABELS.get(m["mode"], m["mode"]), fill=P["surface_alt"], fg=P["text_secondary"], border=P["border_strong"], outer_bg=P["surface"]).pack(side="left", padx=(0, 5))
            if int(m.get("repeat", 1)) > 1 and m["mode"] == "once":
                RoundedBadge(top, f"×{m['repeat']}", fill=P["surface_alt"], fg=P["text"], border=P["border"], outer_bg=P["surface"]).pack(side="left")

            ev = tk.BooleanVar(value=bool(m.get("enabled", True)))
            ToggleSwitch(top, ev, command=lambda i=idx, v=ev: self._toggle_macro(i, v), outer_bg=P["surface"]).pack(side="right")

            summary = summarize_macro_steps(list(m.get("actions", [])), limit=5)
            s_lbl = tk.Label(body, text=summary, bg=P["surface"], fg=P["text_secondary"], font=(FONT_MONO, 8), anchor="w", justify="left")
            s_lbl.pack(fill="x", pady=(6, 0))
            bind_dynamic_wrap(s_lbl, body, margin=18, min_width=160)

            if m.get("revert"):
                rev_txt = f"Откат: {summarize_macro_steps(list(m['revert']), limit=3)}"
                tk.Label(body, text=rev_txt, bg=P["surface"], fg=P["text_muted"], font=(FONT_MONO, 7), anchor="w").pack(fill="x", pady=(2, 0))

            foot = tk.Frame(body, bg=P["surface"])
            foot.pack(fill="x", pady=(8, 0))
            tk.Label(foot, text=f"macro_{idx + 1}", bg=P["surface"], fg=P["text_muted"], font=(FONT_MONO, 7)).pack(side="left")
            make_button(foot, "Удалить", lambda i=idx: self._delete_macro(i), variant="ghost", padx=8, pady=3, font_size=7, radius=7, outer_bg=P["surface"]).pack(side="right", padx=(3, 0))
            if idx < len(macros) - 1:
                make_button(foot, "↓", lambda i=idx: self._move_macro(i, 1), variant="ghost", padx=6, pady=3, font_size=7, radius=7, outer_bg=P["surface"]).pack(side="right", padx=1)
            if idx > 0:
                make_button(foot, "↑", lambda i=idx: self._move_macro(i, -1), variant="ghost", padx=6, pady=3, font_size=7, radius=7, outer_bg=P["surface"]).pack(side="right", padx=1)
            make_button(foot, "Копия", lambda i=idx: self._duplicate_macro(i), variant="secondary", padx=8, pady=3, font_size=7, radius=7, outer_bg=P["surface"]).pack(side="right", padx=3)
            make_button(foot, "Изменить", lambda i=idx: self._edit_macro(i), variant="secondary", padx=10, pady=3, font_size=7, radius=7, outer_bg=P["surface"]).pack(side="right", padx=2)


class OverlayTabBuilder(_EditorHelpersMixin):
    def __init__(self, app: Any) -> None:
        super().__init__(app)
        self._preview_canvas: tk.Canvas | None = None
        self._live_btn: RoundedButton | None = None
        self._status_badge: RoundedBadge | None = None

    def build(self, parent: tk.Misc) -> None:
        c_top = self._card(parent, "HUD-оверлей производительности", "Полупрозрачная панель в стиле NVIDIA Alt+R поверх экрана — все параметры пишутся в .Vconf")

        self._preview_canvas = tk.Canvas(c_top, height=164, bg=P["bg"], bd=0, highlightthickness=1, highlightbackground=P["border_strong"])
        self._preview_canvas.pack(fill="x", pady=(0, 10))
        self._preview_canvas.bind("<Configure>", lambda _e: self.redraw_preview())

        st_row = tk.Frame(c_top, bg=P["surface"])
        st_row.pack(fill="x", pady=(0, 6))
        self._status_badge = RoundedBadge(st_row, "ВЫКЛ", fill=P["surface_alt"], fg=P["text_muted"], border=P["border"], outer_bg=P["surface"])
        self._status_badge.pack(side="left")
        self._live_btn = make_button(
            st_row,
            "Тест на экране",
            lambda: self.app._toggle_live_preview("overlay"),
            variant="secondary",
            padx=12,
            pady=4,
            font_size=8,
            radius=9,
            outer_bg=P["surface"],
        )
        self._live_btn.pack(side="right")

        self._toggle(c_top, "overlay_enabled")
        tk.Label(c_top, text="Горячая клавиша вкл/выкл HUD", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="w", pady=(6, 3))
        HotkeyCaptureRow(
            c_top,
            self.app._field_vars["overlay_toggle_hotkey"],
            bg=P["surface"],
            quick_keys=("ALT+R", "ALT+O", "F9", "F10"),
        ).pack(fill="x")

        pm_path = find_presentmon_exe(get_base_dir())
        if pm_path is not None:
            fps_note = f"Найден PresentMon: {pm_path.name}. FPS также автоматически считывается из RivaTuner (RTSS), если он запущен."
        else:
            fps_note = "Для реального FPS запустите RivaTuner (RTSS) или положите PresentMon.exe рядом с ZETO (или в папку tools). Без них в поле FPS честно показывается «Н/Д», остальные метрики ПК работают сразу."
        note_lbl = tk.Label(c_top, text=fps_note, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
        note_lbl.pack(fill="x", pady=(8, 0))
        bind_dynamic_wrap(note_lbl, c_top, margin=24, min_width=160)

        c_pre = self._card(parent, "Готовые стили оверлея")
        pre_wrap = WrapFrame(c_pre, bg=P["surface"], hgap=6, vgap=6)
        pre_wrap.pack(fill="x")
        for pname, patch in OVERLAY_STYLE_PRESETS.items():
            pre_wrap.add_item(
                make_button(pre_wrap, pname, lambda pt=patch: self._apply_style_patch(pt), variant="secondary", padx=10, pady=4, font_size=8, radius=9, outer_bg=P["surface"])
            )

        c_pos = self._card(parent, "Положение и компоновка")
        self._choice(c_pos, "overlay_preset", width=18, on_select=self._on_preset_choice)
        self._choice(c_pos, "overlay_position", width=18)
        self._choice(c_pos, "overlay_layout", width=18)
        self._slider(c_pos, "overlay_margin_x", " px")
        self._slider(c_pos, "overlay_margin_y", " px")

        c_look = self._card(parent, "Внешний вид и цвета")
        self._slider(c_look, "overlay_opacity")
        self._slider(c_look, "overlay_scale", "×")
        self._slider(c_look, "overlay_font_size", " pt")
        self._slider(c_look, "overlay_corner_radius", " px")
        self._toggle(c_look, "overlay_show_accent_bar", compact=True)
        self._toggle(c_look, "overlay_border_show", compact=True)
        for ck in ("overlay_bg_color", "overlay_border_color", "overlay_text_color", "overlay_label_color", "overlay_accent_color"):
            self._color(c_look, ck)

        c_met = self._card(parent, "Отображаемые показатели", "Выберите только нужные датчики")
        grid = tk.Frame(c_met, bg=P["surface"])
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="ov_m")
        grid.columnconfigure(1, weight=1, uniform="ov_m")
        metric_keys = (
            "overlay_show_fps",
            "overlay_show_fps_1low",
            "overlay_show_frametime",
            "overlay_show_gpu_pct",
            "overlay_show_gpu_temp",
            "overlay_show_vram",
            "overlay_show_cpu_pct",
            "overlay_show_cpu_temp",
            "overlay_show_ram",
            "overlay_show_disk",
            "overlay_show_graph",
            "overlay_show_clock",
            "overlay_show_session_time",
            "overlay_show_config_name",
            "overlay_show_units",
            "overlay_temp_warnings",
        )
        for idx, mk in enumerate(metric_keys):
            cell = tk.Frame(grid, bg=P["surface"], padx=6)
            cell.grid(row=idx // 2, column=idx % 2, sticky="ew")
            self._toggle(cell, mk, compact=True)

        c_src = self._card(parent, "Источник FPS и поведение")
        self._choice(c_src, "overlay_fps_source", width=24)
        self._slider(c_src, "overlay_refresh_ms", " мс")
        self._toggle(c_src, "overlay_only_when_focused")

        tk.Frame(parent, bg=P["bg"], height=18).pack()

    def _apply_style_patch(self, patch: dict[str, Any]) -> None:
        vals = self.app._collect_visual_values()
        vals.update(patch)
        vals["overlay_enabled"] = True
        self.app._apply_visual_values(vals)
        self.app._mark_config_dirty()
        self.app._sync_live_preview()

    def _on_preset_choice(self) -> None:
        _, to_key = self.app._choice_maps["overlay_preset"]
        chosen = to_key.get(str(self.app._field_vars["overlay_preset"].get()), "basic")
        patch = OVERLAY_PRESET_PATCHES.get(chosen)
        if patch:
            vals = self.app._collect_visual_values()
            vals.update(patch)
            self.app._apply_visual_values(vals)
            self.app._mark_config_dirty()
            self.app._sync_live_preview()

    def set_preview_running(self, active: bool) -> None:
        if self._live_btn is None or not self._live_btn.winfo_exists():
            return
        if active:
            self._live_btn.configure(text="Скрыть тест", bg=P["accent"], fg=P["accent_text"])
        else:
            self._live_btn.configure(text="Тест на экране", bg=P["surface_alt"], fg=P["text"])

    def redraw_preview(self) -> None:
        c = self._preview_canvas
        if c is None or not c.winfo_exists():
            return
        c.delete("all")
        w = max(320, int(c.winfo_width() or 520))
        h = max(140, int(c.winfo_height() or 164))
        c.create_polygon(0, h, w * 0.42, 0, w, 0, w, h, fill=P["sidebar"], outline="")
        c.create_polygon(w * 0.56, h, w * 0.86, 0, w, 0, w, h, fill=P["surface"], outline="")
        for gx in range(36, w, 48):
            c.create_line(gx, 0, gx, h, fill=P["canvas_grid"])
        for gy in range(32, h, 36):
            c.create_line(0, gy, w, gy, fill=P["canvas_grid"])
        c.create_text(w // 2, h // 2, text="Предпросмотр игрового экрана", fill=P["border_hover"], font=(FONT_MONO, 8))

        vals = self.app._collect_visual_values()
        ov_cfg = {k: vals.get(k, OVERLAY_DEFAULTS[k]) for k in OVERLAY_DEFAULTS}
        cfg_name = str(self.app._cfg_name_var.get() or "ZETO").strip() or "ZETO"
        zoom = 0.85
        card_w, card_h = draw_hud_overlay(
            c,
            ov_cfg,
            SAMPLE_PREVIEW_METRICS,
            elapsed_sec=754,
            config_name=cfg_name,
            history=list(SAMPLE_PREVIEW_HISTORY),
            origin_x=0,
            origin_y=0,
            zoom=zoom,
            tag="hud_prev",
        )
        if card_w > w - 20 or card_h > h - 20:
            fit = min((w - 20) / max(1, card_w), (h - 20) / max(1, card_h), zoom)
            c.delete("hud_prev")
            card_w, card_h = draw_hud_overlay(
                c,
                ov_cfg,
                SAMPLE_PREVIEW_METRICS,
                elapsed_sec=754,
                config_name=cfg_name,
                history=list(SAMPLE_PREVIEW_HISTORY),
                origin_x=0,
                origin_y=0,
                zoom=max(0.45, fit * zoom),
                tag="hud_prev",
            )
        ox, oy = compute_overlay_origin(str(ov_cfg["overlay_position"]), w, h, card_w, card_h, 12, 12)
        c.move("hud_prev", ox, oy)

        if self._status_badge is not None and self._status_badge.winfo_exists():
            on = bool(vals.get("overlay_enabled", False))
            self._status_badge.set_badge(
                "ВКЛ В КОНФИГЕ" if on else "ВЫКЛ",
                fill=P["accent_soft"] if on else P["surface_alt"],
                fg=P["accent_bright"] if on else P["text_muted"],
                border=P["accent"] if on else P["border"],
            )

    def refresh(self) -> None:
        self._sync_sliders()
        self.redraw_preview()
