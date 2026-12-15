from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .constants import (
    APP_NAME,
    APP_VERSION,
    BUILTIN_PRESETS,
    BUILTIN_PRESET_EXTRAS,
    CARD_ACCENTS,
    COLOR_PRESETS,
    COMMON_BACKGROUND_APPS,
    CONFIG_EXT,
    DEFAULT_CONFIG_VALUES,
    FIELD_MAP,
    FIELD_SPECS,
    FPS_QUICK_VALUES,
    MONITOR_INTERVAL_CHOICES,
    MONITOR_RANGES,
    MONITOR_RETENTION_CHOICES,
    PALETTE,
    REFRESH_PRESETS,
    RESOLUTION_PRESETS,
    SNIPPET_INSERTS,
    SOURCE_LABELS,
    is_windows,
)
from .config_editors import CrosshairTabBuilder, MacrosTabBuilder, OverlayTabBuilder
from .crosshair import (
    apply_crosshair_profile_data,
    extract_crosshair_dict,
    parse_crosshair_profiles,
    replace_crosshair_profiles_in_extra,
    sanitize_profile_name,
)
from .covers import (
    COVER_SOURCE_BADGES,
    COVER_SOURCE_CHOICES,
    CoverCacheManager,
    CoverCandidate,
    build_title_queries,
    has_pillow,
    is_cover_displayable,
    target_cover_size,
)
from .database import Database
from .launcher import ActiveSession, GameLauncher
from .monitor import HardwareMonitor
from .optimizer import (
    compute_gamma_ramp,
    detect_primary_display_info,
    format_aspect_label,
    list_supported_resolutions,
    suggest_laptop_stretch_resolution,
)
from .overlay import FpsSampler, OVERLAY_DEFAULTS, OverlayController, compact_overlay_metrics
from .scanner import DiscoveredGame, scan_all_games
from .vconf import (
    VconfManager,
    coerce_values,
    count_active_overrides,
    is_dynamic_known_key,
    normalize_config_name,
    parse_vconf_text,
    serialize_vconf,
    summarize_config,
)
from .widgets import (
    DarkDropdown,
    FONT_MONO,
    FONT_UI,
    KpiMetricCard,
    MetricChartCanvas,
    RoundedBadge,
    RoundedButton,
    RoundedCard,
    RoundedEntry,
    ScalingPreviewCanvas,
    ScrollableFrame,
    SegmentedToggle,
    SmoothSlider,
    StatusPill,
    ToggleSwitch,
    WrapFrame,
    apply_dark_titlebar,
    bind_dynamic_wrap,
    bind_recursive,
    center_modal,
    clamp_window_geometry,
    clear_unused_grid_columns,
    create_app_icon_image,
    draw_brand_mark,
    draw_icon,
    draw_rounded_rect,
    draw_top_corner_masks,
    enable_dpi_awareness,
    get_work_area,
    is_descendant,
    make_button,
    mix_hex,
    open_path_in_explorer,
    parse_geometry,
    set_window_appwindow,
)

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:
    Image = None
    ImageOps = None
    ImageTk = None

P = PALETTE


def _make_initials(title: str) -> str:
    words = [w for w in title.replace(":", " ").replace("-", " ").split() if w]
    if not words:
        return "ZT"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _format_playtime(seconds: int) -> str:
    sec = max(0, int(seconds))
    if sec < 60:
        return f"{sec} сек"
    minutes = sec // 60
    if minutes < 60:
        return f"{minutes} мин"
    return f"{sec / 3600.0:.1f} ч"


def _format_timer(seconds: int) -> str:
    sec = max(0, int(seconds))
    hours, rem = divmod(sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _series_stats(rows: list[dict[str, Any]], key: str, unit: str = "%") -> str:
    vals = [float(r[key]) for r in rows if r.get(key) is not None]
    if not vals:
        return "Мин —  ·  Сред —  ·  Макс —"
    avg = sum(vals) / len(vals)
    return f"Мин {min(vals):.0f}{unit}  ·  Сред {avg:.0f}{unit}  ·  Макс {max(vals):.0f}{unit}"


def _temp_color(val: float) -> str:
    if val >= 85.0:
        return P["accent_bright"]
    if val >= 70.0:
        return P["warn"]
    return P["text"]


class LaunchConfigDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, game: dict[str, Any], vconf: VconfManager, global_default: str) -> None:
        super().__init__(parent)
        self.title("Запуск игры")
        self.configure(bg=P["bg"])
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()
        self.result: tuple[str, bool, bool] | None = None

        configs = vconf.list_configs()
        self._items: list[tuple[str, str, str]] = [("", "Без конфига", "Чистый запуск игры без системных изменений")]
        for cfg in configs:
            name = cfg["name"]
            try:
                vals, extra, _, _ = vconf.load(name)
                summary = summarize_config(vals, extra)
            except OSError:
                summary = cfg.get("description", "")
            self._items.append((name, f"{name}{CONFIG_EXT}", summary))

        preselect = game.get("default_config") or global_default or ""
        self.selected_var = tk.StringVar(value=preselect if any(k == preselect for k, _, _ in self._items) else "")
        self.save_default_var = tk.BooleanVar(value=False)
        self.dont_ask_var = tk.BooleanVar(value=False)

        tk.Frame(self, bg=P["border"], height=1).pack(fill="x")
        body = tk.Frame(self, bg=P["bg"], padx=22, pady=18)
        body.pack(fill="both", expand=True)

        tk.Label(body, text=_truncate(game["name"], 44), bg=P["bg"], fg=P["text"], font=(FONT_UI, 13, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=f"Выберите профиль запуска {CONFIG_EXT}", bg=P["bg"], fg=P["text_muted"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(2, 12))

        list_wrap = tk.Frame(body, bg=P["border_strong"], padx=1, pady=1)
        list_wrap.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(
            list_wrap,
            bg=P["surface"],
            fg=P["text"],
            selectbackground=P["accent"],
            selectforeground=P["accent_text"],
            activestyle="none",
            bd=0,
            highlightthickness=0,
            font=(FONT_UI, 10),
            height=9,
        )
        sb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.listbox.yview, style="Dark.Vertical.TScrollbar")
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        active_idx = 0
        for idx, (key, display, _) in enumerate(self._items):
            suffix = "  (основной)" if key and key == game.get("default_config") else ""
            self.listbox.insert("end", f"  {display}{suffix}")
            if key == self.selected_var.get():
                active_idx = idx
        self.listbox.selection_set(active_idx)
        self.listbox.activate(active_idx)
        self.listbox.see(active_idx)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        self.listbox.bind("<Double-Button-1>", lambda _e: self._confirm())

        self.summary_label = tk.Label(
            body,
            text="",
            bg=P["surface_alt"],
            fg=P["text_secondary"],
            font=(FONT_UI, 9),
            anchor="w",
            justify="left",
            wraplength=360,
            padx=12,
            pady=9,
            highlightthickness=1,
            highlightbackground=P["border"],
        )
        self.summary_label.pack(fill="x", pady=(12, 10))
        bind_dynamic_wrap(self.summary_label, body, margin=72, min_width=180)
        self._update_summary(active_idx)

        cb_style = {
            "bg": P["bg"],
            "fg": P["text_secondary"],
            "activebackground": P["bg"],
            "activeforeground": P["text"],
            "selectcolor": P["surface_alt"],
            "font": (FONT_UI, 9),
            "anchor": "w",
            "justify": "left",
            "cursor": "hand2",
        }
        cb1 = tk.Checkbutton(body, text="Назначить выбранный конфиг основным для игры", variable=self.save_default_var, **cb_style)
        cb1.pack(fill="x")
        cb2 = tk.Checkbutton(body, text="Больше не спрашивать для этой игры (можно менять ПКМ)", variable=self.dont_ask_var, **cb_style)
        cb2.pack(fill="x", pady=(2, 12))
        bind_dynamic_wrap(cb1, body, margin=60, min_width=180)
        bind_dynamic_wrap(cb2, body, margin=60, min_width=180)

        footer = tk.Frame(body, bg=P["bg"])
        footer.pack(fill="x")
        make_button(footer, "Отмена", self.destroy, variant="secondary", padx=16).pack(side="right")
        make_button(footer, "Запустить", self._confirm, variant="primary", padx=22).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda _e: self._confirm())
        self.bind("<Escape>", lambda _e: self.destroy())
        center_modal(self, parent, 480, 456, min_w=340, min_h=320)
        apply_dark_titlebar(self)

    def _on_select(self, _event: tk.Event[Any]) -> None:
        sel = self.listbox.curselection()
        if sel:
            self._update_summary(int(sel[0]))

    def _update_summary(self, idx: int) -> None:
        key, _, summary = self._items[idx]
        self.selected_var.set(key)
        self.summary_label.configure(text=summary or "Базовые настройки")

    def _confirm(self) -> None:
        self.result = (self.selected_var.get(), self.save_default_var.get(), self.dont_ask_var.get())
        self.destroy()


class GameEditorDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, config_names: list[str], game: dict[str, Any] | None = None) -> None:
        super().__init__(parent)
        self.is_edit = game is not None
        self.title("Редактировать игру" if self.is_edit else "Добавить игру")
        self.configure(bg=P["bg"])
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()
        self.result: dict[str, Any] | None = None
        self.deleted = False

        src = game or {}
        self.name_var = tk.StringVar(value=src.get("name", ""))
        self.exe_var = tk.StringVar(value=src.get("exe_path", ""))
        self.workdir_var = tk.StringVar(value=src.get("working_dir", ""))
        self.args_var = tk.StringVar(value=src.get("launch_args", ""))
        self.monitor_var = tk.StringVar(value=src.get("monitor_process", ""))
        self.cover_var = tk.StringVar(value=src.get("cover_path", ""))
        self.appid_var = tk.StringVar(value=src.get("app_id", ""))
        self.config_var = tk.StringVar(value=src.get("default_config") or "(не назначен)")
        ask_map = {"inherit": "По общей настройке", "always": "Всегда спрашивать", "never": "Сразу запускать"}
        self._ask_reverse = {v: k for k, v in ask_map.items()}
        self.ask_var = tk.StringVar(value=ask_map.get(src.get("ask_on_launch", "inherit"), "По общей настройке"))
        self.accent_var = tk.StringVar(value=src.get("accent_color") or CARD_ACCENTS[0])
        self._swatch_buttons: dict[str, tk.Button] = {}

        tk.Frame(self, bg=P["border"], height=1).pack(fill="x")

        footer = tk.Frame(self, bg=P["bg"], padx=20, pady=12)
        footer.pack(fill="x", side="bottom")
        tk.Frame(self, bg=P["border"], height=1).pack(fill="x", side="bottom")
        if self.is_edit:
            make_button(footer, "Удалить", self._delete, variant="danger", padx=12).pack(side="left")
        make_button(footer, "Отмена", self.destroy, variant="secondary", padx=14).pack(side="right")
        make_button(footer, "Сохранить", self._save, variant="primary", padx=16).pack(side="right", padx=(0, 8))

        scroll = ScrollableFrame(self, bg=P["bg"])
        scroll.pack(fill="both", expand=True, padx=(16, 4), pady=(14, 4))
        body = tk.Frame(scroll.inner, bg=P["bg"], padx=6, pady=2)
        body.pack(fill="x")

        tk.Label(
            body,
            text="Карточка игры" if self.is_edit else "Новая игра в библиотеке",
            bg=P["bg"],
            fg=P["text"],
            font=(FONT_UI, 13, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        self._entry_row(body, "Исполняемый файл (.exe)", self.exe_var, browse_cmd=self._pick_exe)
        self._entry_row(body, "Название игры", self.name_var)
        self._entry_row(body, "Рабочая папка", self.workdir_var, browse_cmd=self._pick_workdir)

        two_col = tk.Frame(body, bg=P["bg"])
        two_col.pack(fill="x", pady=(0, 10))
        left = tk.Frame(two_col, bg=P["bg"])
        tk.Label(left, text=f"Основной конфиг {CONFIG_EXT}", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(0, 4))
        ttk.Combobox(left, textvariable=self.config_var, values=["(не назначен)", *config_names], state="readonly", style="Dark.TCombobox").pack(fill="x")

        right = tk.Frame(two_col, bg=P["bg"])
        tk.Label(right, text="Выбор при запуске", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(0, 4))
        ttk.Combobox(right, textvariable=self.ask_var, values=list(ask_map.values()), state="readonly", style="Dark.TCombobox").pack(fill="x")

        self._entry_row(body, "Аргументы запуска", self.args_var)

        two_col2 = tk.Frame(body, bg=P["bg"])
        two_col2.pack(fill="x", pady=(0, 10))
        mon_frame = tk.Frame(two_col2, bg=P["bg"])
        tk.Label(mon_frame, text="Отслеживаемый процесс (.exe)", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(0, 4))
        self._styled_entry(mon_frame, self.monitor_var).pack(fill="x", ipady=5)

        app_frame = tk.Frame(two_col2, bg=P["bg"])
        tk.Label(app_frame, text="App ID (опционально)", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(0, 4))
        self._styled_entry(app_frame, self.appid_var).pack(fill="x", ipady=5)

        self._pair_stacked: bool | None = None

        def sync_pairs(event: tk.Event[Any] | None = None) -> None:
            w = int(event.width) if event is not None and getattr(event, "width", 0) else 500
            if w <= 1:
                return
            stacked = w < 380
            if stacked == self._pair_stacked:
                return
            self._pair_stacked = stacked
            if stacked:
                two_col.columnconfigure(0, weight=1)
                clear_unused_grid_columns(two_col, 1, 2)
                left.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 8))
                right.grid(row=1, column=0, sticky="ew", padx=0, pady=0)
                two_col2.columnconfigure(0, weight=1)
                clear_unused_grid_columns(two_col2, 1, 2)
                mon_frame.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 8))
                app_frame.grid(row=1, column=0, sticky="ew", padx=0, pady=0)
            else:
                two_col.columnconfigure(0, weight=1)
                two_col.columnconfigure(1, weight=1)
                left.grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=0)
                right.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=0)
                two_col2.columnconfigure(0, weight=2)
                two_col2.columnconfigure(1, weight=1)
                mon_frame.grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=0)
                app_frame.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=0)

        sync_pairs()
        body.bind("<Configure>", sync_pairs, add="+")

        cover_hint = "Обложка (PNG/JPG/WEBP)" if Image is not None else "Обложка (PNG/GIF)"
        self._entry_row(body, cover_hint, self.cover_var, browse_cmd=self._pick_cover, clear_cmd=lambda: self.cover_var.set(""))

        tk.Label(body, text="Акцент карточки (если нет обложки)", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(2, 6))
        swatch_row = WrapFrame(body, bg=P["bg"], hgap=8, vgap=8)
        swatch_row.pack(fill="x", pady=(0, 12))
        for color in CARD_ACCENTS:
            btn = tk.Button(
                swatch_row,
                bg=color,
                activebackground=color,
                width=3,
                height=1,
                relief="flat",
                bd=0,
                cursor="hand2",
                command=lambda c=color: self._select_accent(c),
            )
            swatch_row.add_item(btn)
            self._swatch_buttons[color] = btn
        self._select_accent(self.accent_var.get())

        self.bind("<Escape>", lambda _e: self.destroy())
        center_modal(self, parent, 540, 566, min_w=340, min_h=340)
        apply_dark_titlebar(self)

    def _styled_entry(self, parent: tk.Misc, var: tk.StringVar) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=var,
            bg=P["input"],
            fg=P["text"],
            insertbackground=P["text"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=P["border_strong"],
            highlightcolor=P["accent"],
            font=(FONT_UI, 9),
        )

    def _entry_row(
        self,
        parent: tk.Misc,
        label: str,
        var: tk.StringVar,
        browse_cmd: Callable[[], None] | None = None,
        clear_cmd: Callable[[], None] | None = None,
    ) -> None:
        tk.Label(parent, text=label, bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(0, 4))
        row = tk.Frame(parent, bg=P["bg"])
        row.pack(fill="x", pady=(0, 10))
        self._styled_entry(row, var).pack(side="left", fill="x", expand=True, ipady=5)
        if browse_cmd:
            make_button(row, "Обзор", browse_cmd, variant="secondary", padx=10, pady=4).pack(side="left", padx=(6, 0))
        if clear_cmd:
            make_button(row, "×", clear_cmd, variant="secondary", padx=8, pady=4).pack(side="left", padx=(4, 0))

    def _select_accent(self, color: str) -> None:
        self.accent_var.set(color)
        for col, btn in self._swatch_buttons.items():
            selected = col.lower() == color.lower()
            btn.configure(highlightthickness=2 if selected else 1, highlightbackground=P["text"] if selected else P["border"])

    def _pick_exe(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Выберите файл игры",
            filetypes=[("Исполняемые файлы", "*.exe"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        p = Path(path)
        self.exe_var.set(str(p))
        if not self.name_var.get().strip():
            self.name_var.set(p.stem)
        if not self.workdir_var.get().strip():
            self.workdir_var.set(str(p.parent))
        if not self.monitor_var.get().strip():
            self.monitor_var.set(p.name)

    def _pick_workdir(self) -> None:
        folder = filedialog.askdirectory(parent=self, title="Выберите рабочую папку")
        if folder:
            self.workdir_var.set(folder)

    def _pick_cover(self) -> None:
        if Image is not None:
            types = [("Изображения", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("Все файлы", "*.*")]
        elif is_windows():
            types = [("Изображения", "*.png *.jpg *.jpeg *.bmp *.gif"), ("Все файлы", "*.*")]
        else:
            types = [("Изображения", "*.png *.gif"), ("Все файлы", "*.*")]
        path = filedialog.askopenfilename(parent=self, title="Выберите обложку", filetypes=types)
        if path:
            self.cover_var.set(path)

    def _delete(self) -> None:
        if messagebox.askyesno(APP_NAME, f"Удалить эту игру из библиотеки {APP_NAME}?", parent=self):
            self.deleted = True
            self.destroy()

    def _save(self) -> None:
        name = self.name_var.get().strip()
        exe = self.exe_var.get().strip()
        if not name or not exe:
            messagebox.showwarning(APP_NAME, "Укажите название игры и путь к .exe файлу.", parent=self)
            return
        cfg = self.config_var.get()
        self.result = {
            "name": name,
            "exe_path": exe,
            "working_dir": self.workdir_var.get().strip() or str(Path(exe).parent),
            "launch_args": self.args_var.get().strip(),
            "monitor_process": self.monitor_var.get().strip() or Path(exe).name,
            "cover_path": self.cover_var.get().strip(),
            "app_id": self.appid_var.get().strip(),
            "default_config": "" if cfg == "(не назначен)" else cfg,
            "ask_on_launch": self._ask_reverse.get(self.ask_var.get(), "inherit"),
            "accent_color": self.accent_var.get(),
        }
        self.destroy()


class ScanDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, custom_folders: list[str], existing_exes: set[str]) -> None:
        super().__init__(parent)
        self.title("Автопоиск игр")
        self.configure(bg=P["bg"])
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()
        self.selected_games: list[DiscoveredGame] = []
        self._found: list[DiscoveredGame] = []
        self._vars: list[tk.BooleanVar] = []

        tk.Frame(self, bg=P["border"], height=1).pack(fill="x")
        body = tk.Frame(self, bg=P["bg"], padx=22, pady=18)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="Автоопределение установленных игр", bg=P["bg"], fg=P["text"], font=(FONT_UI, 12, "bold"), anchor="w").pack(fill="x")
        self.status_lbl = tk.Label(
            body,
            text="Проверка библиотек Steam, Epic Games, GOG, Ubisoft, EA и Riot...",
            bg=P["bg"],
            fg=P["text_muted"],
            font=(FONT_UI, 9),
            anchor="w",
            justify="left",
        )
        self.status_lbl.pack(fill="x", pady=(4, 10))
        bind_dynamic_wrap(self.status_lbl, body, margin=48, min_width=180)

        self.progress = ttk.Progressbar(body, mode="indeterminate", style="Dark.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(0, 12))
        self.progress.start(12)

        wrap = tk.Frame(body, bg=P["border_strong"], padx=1, pady=1)
        wrap.pack(fill="both", expand=True)
        self.scroll = ScrollableFrame(wrap, bg=P["surface"])
        self.scroll.pack(fill="both", expand=True)

        footer = WrapFrame(body, bg=P["bg"], hgap=6, vgap=6)
        footer.pack(fill="x", pady=(12, 0))
        footer.add_item(make_button(footer, "Выбрать все", lambda: self._set_all(True), variant="secondary", padx=10))
        footer.add_item(make_button(footer, "Снять все", lambda: self._set_all(False), variant="secondary", padx=10))
        self.add_btn = make_button(footer, "Добавить выбранные", self._confirm, variant="primary", padx=14)
        self.add_btn.configure(state="disabled")
        footer.add_item(self.add_btn)
        footer.add_item(make_button(footer, "Закрыть", self.destroy, variant="secondary", padx=14))

        center_modal(self, parent, 594, 474, min_w=360, min_h=320)
        apply_dark_titlebar(self)

        def worker() -> None:
            items = scan_all_games(custom_folders=custom_folders or None, existing_exe_paths=existing_exes)
            if self.winfo_exists():
                self.after(0, lambda: self._populate(items))

        threading.Thread(target=worker, daemon=True).start()

    def _populate(self, items: list[DiscoveredGame]) -> None:
        self.progress.stop()
        self.progress.pack_forget()
        self._found = items
        if not items:
            self.status_lbl.configure(text="Новых игр не найдено. Дополнительные папки можно указать в разделе «Настройки».")
            empty_lbl = tk.Label(
                self.scroll.inner,
                text="Все доступные игры уже в библиотеке или находятся в нестандартных папках.",
                bg=P["surface"],
                fg=P["text_muted"],
                font=(FONT_UI, 9),
                justify="center",
                padx=16,
                pady=40,
            )
            empty_lbl.pack(fill="x")
            bind_dynamic_wrap(empty_lbl, self.scroll.inner, margin=36, min_width=160)
            return
        self.status_lbl.configure(text=f"Найдено новых игр: {len(items)}. Отметьте те, что нужно добавить.")
        for item in items:
            var = tk.BooleanVar(value=True)
            self._vars.append(var)
            row = tk.Frame(self.scroll.inner, bg=P["surface"], padx=10, pady=6)
            row.pack(fill="x")
            tag = SOURCE_LABELS.get(item.source, item.source.upper())
            tk.Checkbutton(
                row,
                text=f" {item.name}",
                variable=var,
                bg=P["surface"],
                fg=P["text"],
                activebackground=P["surface"],
                activeforeground=P["text"],
                selectcolor=P["surface_alt"],
                font=(FONT_UI, 9, "bold"),
                anchor="w",
                cursor="hand2",
            ).pack(side="left", fill="x", expand=True)
            tk.Label(row, text=tag, bg=P["accent_soft"], fg=P["text"], font=(FONT_UI, 7, "bold"), padx=6, pady=2).pack(side="right")
            tk.Label(self.scroll.inner, text=_truncate(item.exe_path, 76), bg=P["surface"], fg=P["text_muted"], font=(FONT_MONO, 8), anchor="w", padx=32).pack(fill="x", pady=(0, 4))
            tk.Frame(self.scroll.inner, bg=P["border"], height=1).pack(fill="x", padx=10)
        self.add_btn.configure(state="normal")

    def _set_all(self, state: bool) -> None:
        for var in self._vars:
            var.set(state)

    def _confirm(self) -> None:
        self.selected_games = [item for item, var in zip(self._found, self._vars) if var.get()]
        self.destroy()


class LogDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, title: str, lines: list[str]) -> None:
        super().__init__(parent)
        self.title(title)
        self.configure(bg=P["bg"])
        self.resizable(True, True)
        self.transient(parent)

        tk.Frame(self, bg=P["border"], height=1).pack(fill="x")
        body = tk.Frame(self, bg=P["bg"], padx=16, pady=14)
        body.pack(fill="both", expand=True)

        wrap = tk.Frame(body, bg=P["border_strong"], padx=1, pady=1)
        wrap.pack(fill="both", expand=True)
        self.text = tk.Text(
            wrap,
            bg=P["input"],
            fg=P["text_secondary"],
            font=(FONT_MONO, 9),
            relief="flat",
            bd=0,
            padx=12,
            pady=10,
            wrap="word",
        )
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.text.yview, style="Dark.Vertical.TScrollbar")
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self.text.tag_configure("ok", foreground=P["text"])
        self.text.tag_configure("warn", foreground=P["warn"])
        self.text.tag_configure("err", foreground=P["accent_bright"])
        self.text.tag_configure("info", foreground=P["text_secondary"])
        self.set_lines(lines)

        footer = tk.Frame(body, bg=P["bg"])
        footer.pack(fill="x", pady=(10, 0))
        make_button(footer, "Копировать", self._copy, variant="secondary", padx=12).pack(side="left")
        make_button(footer, "Закрыть", self.destroy, variant="primary", padx=16).pack(side="right")

        center_modal(self, parent, 680, 424, min_w=360, min_h=260)
        apply_dark_titlebar(self)

    def set_lines(self, lines: list[str]) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for line in lines:
            self._insert_colored(line)
        self.text.see("end")
        self.text.configure(state="disabled")

    def append_line(self, line: str) -> None:
        if not self.winfo_exists():
            return
        self.text.configure(state="normal")
        self._insert_colored(line)
        self.text.see("end")
        self.text.configure(state="disabled")

    def _insert_colored(self, line: str) -> None:
        tag = None
        if "[OK]" in line:
            tag = "ok"
        elif "[WARN]" in line:
            tag = "warn"
        elif "[ERR]" in line:
            tag = "err"
        elif "[INFO]" in line:
            tag = "info"
        if tag:
            self.text.insert("end", line + "\n", tag)
        else:
            self.text.insert("end", line + "\n")

    def _copy(self) -> None:
        content = self.text.get("1.0", "end-1c")
        self.clipboard_clear()
        self.clipboard_append(content)


class CoverPickerDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, game: dict[str, Any], covers: CoverCacheManager) -> None:
        super().__init__(parent)
        self.game = game
        self.covers = covers
        self.saved_path: str = ""
        self._candidates: list[CoverCandidate] = []
        self._search_seq = 0
        self._preview_seq = 0
        self._preview_photo: Any = None
        self._preview_tmp: Path | None = None
        self._closed = False
        self._source_to_label = {k: v for k, v in COVER_SOURCE_CHOICES}
        self._label_to_source = {v: k for k, v in COVER_SOURCE_CHOICES}

        P = PALETTE
        self.title(f"Подбор обложки — {game.get('name', 'Игра')}")
        self.configure(bg=P["bg"])
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._close)
        apply_dark_titlebar(self)

        head = tk.Frame(self, bg=P["bg"], padx=16, pady=12)
        head.pack(fill="x")
        tk.Label(head, text="Гибкий подбор шапки игры", bg=P["bg"], fg=P["text"], font=(FONT_UI, 12, "bold")).pack(anchor="w")
        sub = tk.Label(
            head,
            text="Измените запрос (например разделите слова), выберите источник, вставьте прямую ссылку на картинку или укажите файл с ПК.",
            bg=P["bg"],
            fg=P["text_secondary"],
            font=(FONT_UI, 8),
            anchor="w",
            justify="left",
        )
        sub.pack(fill="x", pady=(3, 0))
        bind_dynamic_wrap(sub, head, margin=12, min_width=220)

        bar = WrapFrame(self, bg=P["bg"], hgap=8, vgap=6)
        bar.pack(fill="x", padx=16, pady=(0, 8))
        hints = build_title_queries(str(game.get("name", "")), str(game.get("exe_path", "")))
        self.query_var = tk.StringVar(value=hints[0] if hints else str(game.get("name", "")))
        q_entry = tk.Entry(
            bar,
            textvariable=self.query_var,
            bg=P["input"],
            fg=P["text"],
            insertbackground=P["accent"],
            relief="flat",
            width=30,
            highlightthickness=1,
            highlightbackground=P["border_strong"],
            font=(FONT_UI, 9),
        )
        q_entry.pack_propagate(False)
        q_entry.bind("<Return>", lambda _e: self._start_search())
        bar.add_item(q_entry)

        self.source_var = tk.StringVar(value=self._source_to_label["all"])
        src_box = ttk.Combobox(
            bar,
            textvariable=self.source_var,
            values=[v for _, v in COVER_SOURCE_CHOICES],
            state="readonly",
            width=16,
            style="Dark.TCombobox",
        )
        bar.add_item(src_box)
        self.search_btn = make_button(bar, "Найти", self._start_search, variant="primary", padx=14, pady=5, font_size=9)
        bar.add_item(self.search_btn)

        self.status_lbl = tk.Label(self, text="Готово к поиску.", bg=P["bg"], fg=P["text_secondary"], font=(FONT_MONO, 8), anchor="w")
        self.status_lbl.pack(fill="x", padx=16, pady=(0, 6))

        body = tk.Frame(self, bg=P["bg"], padx=16)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=0)
        body.rowconfigure(0, weight=1)

        list_wrap = tk.Frame(body, bg=P["border"], padx=1, pady=1)
        list_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.listbox = tk.Listbox(
            list_wrap,
            bg=P["input"],
            fg=P["text"],
            selectbackground=P["accent"],
            selectforeground=P["accent_text"],
            relief="flat",
            bd=0,
            font=(FONT_MONO, 8),
            activestyle="none",
        )
        sb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        self.listbox.bind("<Double-Button-1>", lambda _e: self._apply_selected())

        prev_col = tk.Frame(body, bg=P["surface"], padx=10, pady=10, highlightthickness=1, highlightbackground=P["border"])
        prev_col.grid(row=0, column=1, sticky="ns")
        tk.Label(prev_col, text="Предпросмотр шапки", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8, "bold")).pack(anchor="w", pady=(0, 6))
        self.prev_w = 320
        self.prev_h = 118
        self.prev_canvas = tk.Canvas(prev_col, width=self.prev_w, height=self.prev_h, bg=P["canvas_well"], bd=0, highlightthickness=1, highlightbackground=P["border_strong"])
        self.prev_canvas.pack()
        self._draw_preview_placeholder("Выберите вариант слева")
        self.prev_title_lbl = tk.Label(prev_col, text="", bg=P["surface"], fg=P["text"], font=(FONT_UI, 9, "bold"), anchor="w", justify="left", wraplength=self.prev_w)
        self.prev_title_lbl.pack(fill="x", pady=(8, 2))
        self.prev_sub_lbl = tk.Label(prev_col, text="", bg=P["surface"], fg=P["text_muted"], font=(FONT_MONO, 8), anchor="w", justify="left", wraplength=self.prev_w)
        self.prev_sub_lbl.pack(fill="x")

        url_card = tk.Frame(self, bg=P["surface"], padx=12, pady=8, highlightthickness=1, highlightbackground=P["border"])
        url_card.pack(fill="x", padx=16, pady=(10, 8))
        tk.Label(url_card, text="Или вставьте прямую ссылку на изображение (JPG / PNG / GIF):", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8)).pack(anchor="w", pady=(0, 4))
        url_row = tk.Frame(url_card, bg=P["surface"])
        url_row.pack(fill="x")
        self.url_var = tk.StringVar()
        url_entry = tk.Entry(
            url_row,
            textvariable=self.url_var,
            bg=P["input"],
            fg=P["text"],
            insertbackground=P["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=P["border_strong"],
            font=(FONT_MONO, 8),
        )
        url_entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 8))
        url_entry.bind("<Return>", lambda _e: self._apply_direct_url())
        self.url_btn = make_button(url_row, "Загрузить URL", self._apply_direct_url, variant="secondary", padx=12, pady=4, font_size=8)
        self.url_btn.pack(side="right")

        foot = WrapFrame(self, bg=P["bg"], hgap=8, vgap=6, align="right")
        foot.pack(fill="x", padx=16, pady=(0, 12))
        foot.add_item(make_button(foot, "Файл с ПК...", self._pick_local_file, variant="secondary", padx=12, pady=6, font_size=8))
        foot.add_item(make_button(foot, "Отмена", self._close, variant="secondary", padx=14, pady=6, font_size=9))
        self.apply_btn = make_button(foot, "Применить", self._apply_selected, variant="primary", padx=16, pady=6, font_size=9)
        foot.add_item(self.apply_btn)

        center_modal(self, parent, 760, 500, min_w=540, min_h=380)
        q_entry.focus_set()
        if self.query_var.get().strip():
            self.after(60, self._start_search)

    def _cleanup_preview_tmp(self) -> None:
        if self._preview_tmp is not None:
            try:
                self._preview_tmp.unlink(missing_ok=True)
            except OSError:
                pass
            self._preview_tmp = None

    def _close(self) -> None:
        self._closed = True
        self._cleanup_preview_tmp()
        self.destroy()

    def _draw_preview_placeholder(self, text: str) -> None:
        P = PALETTE
        self._preview_photo = None
        self.prev_canvas.delete("all")
        self.prev_canvas.create_text(self.prev_w // 2, self.prev_h // 2, text=text, fill=P["text_muted"], font=(FONT_UI, 9))
        self.prev_canvas.create_rectangle(0, self.prev_h - 3, self.prev_w, self.prev_h, fill=P["accent"], outline="")

    def _start_search(self) -> None:
        query = self.query_var.get().strip()
        if not query:
            return
        src_key = self._label_to_source.get(self.source_var.get(), "all")
        if src_key == "steamgriddb" and not self.covers.get_steamgriddb_key():
            messagebox.showinfo(APP_NAME, "Укажите SteamGridDB API ключ в Настройках → Обложки игр и кэш.", parent=self)
            return
        self._search_seq += 1
        seq = self._search_seq
        self._candidates = []
        self.listbox.delete(0, "end")
        self.prev_title_lbl.configure(text="")
        self.prev_sub_lbl.configure(text="")
        self._draw_preview_placeholder("Идёт поиск...")
        self.status_lbl.configure(text=f"Поиск «{query}»...", fg=PALETTE["text_secondary"])

        def worker() -> None:
            items = self.covers.search_candidates(query, source=src_key, limit=24)
            if not self._closed:
                try:
                    self.after(0, lambda: self._on_search_done(seq, query, items))
                except (RuntimeError, tk.TclError):
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_search_done(self, seq: int, query: str, items: list[CoverCandidate]) -> None:
        if self._closed or seq != self._search_seq:
            return
        self._candidates = items
        self.listbox.delete(0, "end")
        if not items:
            self.status_lbl.configure(text=f"По запросу «{query}» ничего не найдено. Уточните название или вставьте URL.", fg=PALETTE["warn"])
            self._draw_preview_placeholder("Нет результатов")
            return
        for cand in items:
            badge = COVER_SOURCE_BADGES.get(cand.source, cand.source.upper())
            self.listbox.insert("end", f"[{badge:<6}] {cand.title}")
        self.status_lbl.configure(text=f"Найдено вариантов: {len(items)}. Нажмите для предпросмотра.", fg=PALETTE["text_secondary"])
        self.listbox.selection_set(0)
        self._load_preview_for(0)

    def _on_select(self, _event: Any = None) -> None:
        sel = self.listbox.curselection()
        if not sel:
            return
        self._load_preview_for(int(sel[0]))

    def _load_preview_for(self, index: int) -> None:
        if index < 0 or index >= len(self._candidates):
            return
        cand = self._candidates[index]
        self.prev_title_lbl.configure(text=cand.title)
        self.prev_sub_lbl.configure(text=cand.subtitle)
        self._preview_seq += 1
        seq = self._preview_seq
        self._draw_preview_placeholder("Загрузка превью...")

        def worker() -> None:
            path = self.covers.download_preview_file(cand.urls, preview_size=(self.prev_w, self.prev_h))
            if self._closed:
                if path is not None:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
                return
            try:
                self.after(0, lambda: self._show_preview_file(seq, path))
            except (RuntimeError, tk.TclError):
                if path is not None:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass

        threading.Thread(target=worker, daemon=True).start()

    def _show_preview_file(self, seq: int, path: Path | None) -> None:
        if self._closed or seq != self._preview_seq:
            if path is not None:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
            return
        self._cleanup_preview_tmp()
        self._preview_tmp = path
        if path is None or not path.is_file():
            self._draw_preview_placeholder("Не удалось загрузить превью")
            return
        photo = None
        if Image is not None and ImageOps is not None and ImageTk is not None:
            try:
                with Image.open(path) as img:
                    resample = getattr(Image, "Resampling", Image).LANCZOS
                    fitted = ImageOps.fit(img.convert("RGB"), (self.prev_w, self.prev_h), method=resample)
                    photo = ImageTk.PhotoImage(fitted)
            except Exception:
                photo = None
        elif path.suffix.lower() in (".png", ".gif"):
            try:
                photo = tk.PhotoImage(file=str(path))
            except tk.TclError:
                photo = None
        if photo is None:
            self._draw_preview_placeholder("Формат не поддерживается без Pillow")
            return
        self._preview_photo = photo
        self.prev_canvas.delete("all")
        self.prev_canvas.create_image(self.prev_w // 2, self.prev_h // 2, image=photo, anchor="center")
        self.prev_canvas.create_rectangle(0, self.prev_h - 3, self.prev_w, self.prev_h, fill=PALETTE["accent"], outline="")

    def _apply_selected(self) -> None:
        sel = self.listbox.curselection()
        if not sel:
            if self.url_var.get().strip():
                self._apply_direct_url()
            return
        cand = self._candidates[int(sel[0])]
        self.status_lbl.configure(text="Сохранение обложки в кэш...", fg=PALETTE["text_secondary"])

        def worker() -> None:
            saved = self.covers.save_cover_from_urls(int(self.game["id"]), cand.urls, app_id=cand.app_id)
            if not self._closed:
                try:
                    self.after(0, lambda: self._finish_apply(saved, "Не удалось скачать выбранную обложку."))
                except (RuntimeError, tk.TclError):
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_direct_url(self) -> None:
        raw_url = self.url_var.get().strip()
        if not raw_url.startswith(("https://", "http://")):
            messagebox.showwarning(APP_NAME, "Введите полную ссылку, начинающуюся с http:// или https://.", parent=self)
            return
        self.status_lbl.configure(text="Загрузка по ссылке...", fg=PALETTE["text_secondary"])

        def worker() -> None:
            saved = self.covers.save_cover_from_urls(int(self.game["id"]), [raw_url])
            if not self._closed:
                try:
                    self.after(0, lambda: self._finish_apply(saved, "Не удалось загрузить изображение по этой ссылке (проверьте, что это JPG/PNG/GIF)."))
                except (RuntimeError, tk.TclError):
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _pick_local_file(self) -> None:
        if Image is not None:
            types = [("Изображения", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("Все файлы", "*.*")]
        elif is_windows():
            types = [("Изображения", "*.png *.jpg *.jpeg *.bmp *.gif"), ("Все файлы", "*.*")]
        else:
            types = [("Изображения", "*.png *.gif"), ("Все файлы", "*.*")]
        chosen = filedialog.askopenfilename(parent=self, title="Выберите обложку", filetypes=types)
        if not chosen:
            return
        self.status_lbl.configure(text="Импорт изображения в кэш...", fg=PALETTE["text_secondary"])

        def worker() -> None:
            saved = self.covers.import_local_cover(int(self.game["id"]), chosen)
            if not self._closed:
                try:
                    self.after(0, lambda: self._finish_apply(saved, "Не удалось обработать выбранный файл."))
                except (RuntimeError, tk.TclError):
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _finish_apply(self, saved: Path | None, err_msg: str) -> None:
        if self._closed:
            return
        if saved is None:
            self.status_lbl.configure(text=err_msg, fg=PALETTE["warn"])
            messagebox.showwarning(APP_NAME, err_msg, parent=self)
            return
        self.saved_path = str(saved)
        self._close()


class ZetoGuiApp(tk.Tk):
    def __init__(
        self,
        db: Database,
        vconf: VconfManager,
        monitor: HardwareMonitor,
        launcher: GameLauncher,
    ) -> None:
        enable_dpi_awareness()
        super().__init__()
        self.db = db
        self.vconf = vconf
        self.monitor = monitor
        self.launcher = launcher

        self.title(f"{APP_NAME} — Game Optimizer  [ v{APP_VERSION} ]")
        self.configure(bg=P["bg"])
        self._app_icon_img: Any = None
        try:
            self._app_icon_img = create_app_icon_image(32)
            self.iconphoto(True, self._app_icon_img)
        except Exception:
            self._app_icon_img = None
        saved_geom = self.db.get_setting("window_geometry", "")
        initial_geom, eff_min_w, eff_min_h = clamp_window_geometry(
            self,
            saved_geom,
            default_w=1280,
            default_h=800,
            base_min_w=640,
            base_min_h=460,
        )
        self.minsize(eff_min_w, eff_min_h)
        try:
            self.geometry(initial_geom)
        except tk.TclError:
            self.geometry("1120x680")
        self._last_work_area = get_work_area(self)

        self._active_nav = "library"
        self._nav_buttons: dict[str, tuple[tk.Frame, tk.Frame, tk.Button]] = {}
        self._compact_nav_buttons: dict[str, tk.Button] = {}
        self._views: dict[str, tk.Frame] = {}
        self._image_cache: list[Any] = []
        self._cover_cache: dict[tuple[str, int, int], Any] = {}
        saved_view_mode = self.db.get_setting("library_view_mode", "grid")
        self._view_mode = saved_view_mode if saved_view_mode in ("grid", "list") else "grid"
        saved_card_w = self.db.get_int_setting("library_card_width", 244)
        self._card_width = max(190, min(340, saved_card_w))
        self._card_zoom_var = tk.DoubleVar(value=float(self._card_width))
        self._last_render_mode = ""
        self._last_target_card_w = 0
        self._custom_titlebar_enabled = self.db.get_bool_setting("custom_titlebar", False)
        self._custom_titlebar_active = False
        self._custom_maximized = False
        self._pre_max_geom = ""
        self._drag_origin: tuple[int, int, int, int] | None = None
        self._restore_override_bind: str | None = None
        self._card_cols = 0
        self._relayout_job: str | None = None
        self._zoom_relayout_job: str | None = None
        self._highlight_job: str | None = None
        self._responsive_job: str | None = None
        self._display_watch_job: str | None = None
        self._cover_refresh_job: str | None = None
        self._display_test_job: str | None = None
        self._display_test_snapshot: dict[str, Any] | None = None
        self._display_test_btn: tk.Button | None = None
        self._display_info_lbl: tk.Label | None = None
        self._shell_mode = ""
        self._sidebar_short: bool | None = None
        self._banner_stacked: bool | None = None
        self._lib_hdr_stacked: bool | None = None
        self._lib_search_stacked: bool | None = None
        self._cfg_mode = ""
        self._cfg_top_mode = ""
        self._cfg_meta_stacked: bool | None = None
        self._cfg_split_stacked: bool | None = None
        self._cfg_choice_stacked: bool | None = None
        self._cfg_slider_narrow: bool | None = None
        self._cfg_path_hidden: bool | None = None
        self._cfg_tabs_compact: bool | None = None
        self._scale_chip_cols = 0
        self._app_chip_cols = 0
        self._choice_rows: list[tuple[tk.Frame, tk.Frame, ttk.Combobox]] = []
        self._slider_labels: list[tk.Label] = []
        self._app_chip_list: list[tk.Button] = []
        self._mon_hdr_stacked: bool | None = None
        self._mon_banner_stacked: bool | None = None
        self._mon_kpi_cols = 0
        self._mon_chart_cols = 0
        self._sensor_cols = 4
        self._last_sensor_latest: dict[str, Any] | None = None
        self._last_sensor_rows: list[dict[str, Any]] = []
        self._set_g_stacked: bool | None = None
        self._set_d_stacked: bool | None = None
        self._cfg_compact_var = tk.StringVar()
        self._cfg_compact_map: dict[str, str] = {}
        self._active_log_dialog: LogDialog | None = None
        self._session_logs: list[str] = []

        self._search_var = tk.StringVar()
        self._source_filter = "all"
        self._filter_buttons: dict[str, tk.Button] = {}
        sort_labels = {
            "recent": "Недавние",
            "name": "По названию",
            "plays": "По запускам",
            "time": "По времени",
            "added": "Новые",
        }
        self._sort_labels = sort_labels
        self._sort_reverse = {v: k for k, v in sort_labels.items()}
        saved_sort = self.db.get_setting("sort_by", "recent")
        self._sort_var = tk.StringVar(value=sort_labels.get(saved_sort, "Недавние"))

        self._cfg_search_var = tk.StringVar()
        self._cfg_names_visible: list[str] = []
        self._current_cfg_name: str | None = None
        self._cfg_name_var = tk.StringVar()
        self._editor_mode = "visual"
        self._editor_dirty = False
        self._syncing_editor = False
        self._extra_lines: list[str] = []
        self._field_vars: dict[str, tk.Variable] = {}
        self._choice_maps: dict[str, tuple[dict[str, str], dict[str, str]]] = {}
        self._slider_readouts: dict[str, tk.Label] = {}
        self._fps_chips: dict[int, tk.Button] = {}
        self._app_chips: dict[str, tk.Button] = {}
        self._scaling_chips: dict[str, tk.Button] = {}
        self._scaling_preview: ScalingPreviewCanvas | None = None
        self._gamma_canvas: tk.Canvas | None = None
        self._custom_mask_entry: tk.Entry | None = None
        self._res_preset_var = tk.StringVar(value="Свой размер")
        self._cfg_tab_buttons: dict[str, RoundedButton] = {}
        self._cfg_tab_frames: dict[str, tk.Misc] = {}
        self._active_cfg_tab = "display"
        self._crosshair_tab: CrosshairTabBuilder | None = None
        self._macros_tab: MacrosTabBuilder | None = None
        self._overlay_tab: OverlayTabBuilder | None = None
        self._preview_ctrl: OverlayController | None = None
        self._preview_show_xh = False
        self._preview_show_ov = False
        self._preview_feeder_thread: threading.Thread | None = None
        self._preview_stop_event = threading.Event()
        self._preview_started_mono = 0.0
        self._preview_refresh_ms = 1000
        self._preview_fps_mode = "auto"
        self._preview_sampler: HardwareMonitor | None = None
        self._preview_fps_sampler: FpsSampler | None = None
        self._preview_lock = threading.Lock()

        self._mon_range_sec = 300
        self._mon_range_btns: dict[int, tk.Button] = {}
        self._mon_pause_game_var = tk.BooleanVar(value=self.db.get_bool_setting("monitor_pause_in_game", False))

        self._configure_styles()
        self._build_shell()
        self._build_library_view()
        self._build_configs_view()
        self._build_monitor_view()
        self._build_history_view()
        self._build_settings_view()

        self._closing = False
        self.covers = CoverCacheManager(self.db)
        self.covers.add_listener(self._on_cover_ready)
        self.monitor.add_listener(self._on_monitor_sample)
        if self.monitor.enabled:
            self.after(150, self._start_monitor_deferred)
        if self.covers.enabled:
            self.after(350, self._enqueue_missing_covers_deferred)

        self._switch_view("library")
        self._refresh_sidebar_meta()
        self._sync_sidebar_monitor_visibility()
        self._check_pending_restore_startup()

        self.bind("<Configure>", self._on_root_configure)
        self.bind_all("<Control-s>", self._on_ctrl_s)
        self.bind_all("<Control-S>", self._on_ctrl_s)
        self.bind_all("<Control-KeyPress>", self._on_ctrl_keypress)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        apply_dark_titlebar(self)
        if self._custom_titlebar_enabled:
            self._apply_titlebar_mode(True)
        self._apply_responsive_layout(force=True)
        self.after(60, lambda: self._apply_responsive_layout(force=True))
        self._display_watch_job = self.after(1200, self._watch_display_bounds)

    def _get_window_size(self) -> tuple[int, int]:
        try:
            w = int(self.winfo_width())
            h = int(self.winfo_height())
        except tk.TclError:
            return (1200, 760)
        if w <= 1 or h <= 1:
            parsed = parse_geometry(self.geometry())
            if parsed is not None:
                return (parsed[0], parsed[1])
            return (1200, 760)
        return (w, h)

    def _get_content_width(self) -> int:
        win_w, _ = self._get_window_size()
        if self._shell_mode == "compact" or win_w < 780:
            return max(320, win_w)
        if self._shell_mode == "medium" or win_w < 1040:
            return max(320, win_w - 175)
        return max(320, win_w - 225)

    def _on_root_configure(self, event: tk.Event[Any]) -> None:
        if self._closing or event.widget is not self:
            return
        if int(getattr(event, "width", 0)) <= 1 or int(getattr(event, "height", 0)) <= 1:
            return
        if self._responsive_job is not None:
            try:
                self.after_cancel(self._responsive_job)
            except tk.TclError:
                pass
        self._responsive_job = self.after(70, self._apply_responsive_layout)

    def _sync_display_bounds_now(self) -> None:
        if self._closing:
            return
        try:
            if not self.winfo_exists():
                return
            area = get_work_area(self)
            self._last_work_area = area
            left, top, right, bottom = area
            area_w = max(320, right - left)
            area_h = max(240, bottom - top)
            clamped, eff_min_w, eff_min_h = clamp_window_geometry(
                self,
                self.geometry(),
                default_w=1280,
                default_h=800,
                base_min_w=640,
                base_min_h=460,
            )
            self.minsize(eff_min_w, eff_min_h)
            if self.state() == "normal":
                parsed = parse_geometry(self.geometry())
                if parsed is not None:
                    cw, ch, cx, cy = parsed
                    out_size = cw > (area_w - 16) or ch > (area_h - 16) or cw < eff_min_w or ch < eff_min_h
                    out_pos = cx is not None and cy is not None and (cx < left or cy < top or (cx + cw) > right or (cy + ch) > bottom)
                    if out_size or out_pos:
                        self.geometry(clamped)
            self._apply_responsive_layout(force=True)
        except tk.TclError:
            pass

    def _watch_display_bounds(self) -> None:
        self._display_watch_job = None
        if self._closing:
            return
        try:
            if not self.winfo_exists():
                return
            area = get_work_area(self)
            if area != self._last_work_area:
                self._sync_display_bounds_now()
            self._display_watch_job = self.after(1200, self._watch_display_bounds)
        except tk.TclError:
            pass

    def _apply_responsive_layout(self, force: bool = False) -> None:
        self._responsive_job = None
        if self._closing:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return

        win_w, win_h = self._get_window_size()
        shell_mode = "compact" if win_w < 780 else ("medium" if win_w < 1040 else "wide")
        if force or shell_mode != self._shell_mode:
            self._shell_mode = shell_mode
            self.compact_nav.pack_forget()
            self.compact_nav_div.pack_forget()
            self.sidebar.pack_forget()
            self.sidebar_div.pack_forget()
            if shell_mode == "compact":
                self.compact_nav.pack(fill="x", before=self.root_row)
                self.compact_nav_div.pack(fill="x", before=self.root_row)
                self.compact_nav_wrap.reflow(max(240, win_w - 20))
            else:
                sb_w = 224 if shell_mode == "wide" else 174
                is_wide = shell_mode == "wide"
                self.sidebar.configure(width=sb_w)
                self.brand_frame.configure(padx=18 if is_wide else 12)
                self.sidebar_bottom.configure(padx=14 if is_wide else 10)
                if is_wide:
                    self.brand_tagline_lbl.pack(fill="x", pady=(7, 0))
                else:
                    self.brand_tagline_lbl.pack_forget()
                self._nav_buttons["configs"][2].configure(text=f"Конфиги {CONFIG_EXT}" if is_wide else "Конфиги")
                for _, _, btn in self._nav_buttons.values():
                    btn.configure(padx=12 if is_wide else 8, font=(FONT_UI, 9, "bold" if btn == self._nav_buttons[self._active_nav][2] else "normal"))
                self.sidebar.pack(side="left", fill="y", before=self.main_area)
                self.sidebar_div.pack(side="left", fill="y", before=self.main_area)
            pad_x = 14 if shell_mode == "compact" else (20 if shell_mode == "medium" else 28)
            pad_y = 14 if shell_mode == "compact" else 20
            self.lib_header.configure(padx=pad_x, pady=pad_y)
            self.lib_toolbar.configure(padx=pad_x)
            self.lib_scroll.pack_configure(padx=(max(6, pad_x - 8), 6))
            self.mon_header.configure(padx=pad_x, pady=pad_y)
            self.mon_toolbar.pack_configure(padx=pad_x)
            self.mon_scroll.pack_configure(padx=(max(6, pad_x - 8), 6))
            self.history_frame.configure(padx=pad_x, pady=pad_y)
            self.set_header.configure(padx=pad_x, pady=pad_y)
            self.set_scroll.pack_configure(padx=(max(4, pad_x - 16), 4))
            self.session_banner.configure(padx=pad_x, pady=8 if shell_mode == "compact" else 10)

        short_sb = win_h < 580
        if force or short_sb != self._sidebar_short:
            self._sidebar_short = short_sb
            self.brand_frame.configure(pady=11 if short_sb else 19)
            self.sidebar_bottom.configure(pady=10 if short_sb else 15)
            for _, _, btn in self._nav_buttons.values():
                btn.configure(pady=6 if short_sb else 9)

        content_w = self._get_content_width()

        banner_stacked = content_w < 680
        if force or banner_stacked != self._banner_stacked:
            self._banner_stacked = banner_stacked
            if banner_stacked:
                self.session_banner.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.session_banner, 1, 2)
                self.session_info_row.grid(row=0, column=0, sticky="ew")
                self.session_btn_row.grid(row=1, column=0, sticky="w", pady=(6, 0))
            else:
                self.session_banner.columnconfigure(0, weight=1)
                self.session_banner.columnconfigure(1, weight=0)
                self.session_info_row.grid(row=0, column=0, sticky="ew")
                self.session_btn_row.grid(row=0, column=1, sticky="e", padx=(12, 0), pady=0)

        lib_hdr_stacked = content_w < 580
        if force or lib_hdr_stacked != self._lib_hdr_stacked:
            self._lib_hdr_stacked = lib_hdr_stacked
            if lib_hdr_stacked:
                self.lib_header.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.lib_header, 1, 2)
                self.lib_header_left.grid(row=0, column=0, sticky="ew")
                self.lib_header_actions.grid(row=1, column=0, sticky="w", pady=(10, 0))
            else:
                self.lib_header.columnconfigure(0, weight=1)
                self.lib_header.columnconfigure(1, weight=0)
                self.lib_header_left.grid(row=0, column=0, sticky="ew")
                self.lib_header_actions.grid(row=0, column=1, sticky="e", padx=(12, 0), pady=0)

        lib_search_stacked = content_w < 700
        if force or lib_search_stacked != self._lib_search_stacked:
            self._lib_search_stacked = lib_search_stacked
            if lib_search_stacked:
                self.lib_search_row.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.lib_search_row, 1, 2)
                self.lib_search_box.grid(row=0, column=0, sticky="ew")
                self.lib_sort_wrap.grid(row=1, column=0, sticky="w", pady=(8, 0))
            else:
                self.lib_search_row.columnconfigure(0, weight=1)
                self.lib_search_row.columnconfigure(1, weight=0)
                self.lib_search_box.grid(row=0, column=0, sticky="ew")
                self.lib_sort_wrap.grid(row=0, column=1, sticky="e", padx=(14, 0), pady=0)
        self._sync_zoom_visibility(content_w)

        self._apply_configs_responsive(content_w, force=force)
        self._apply_monitor_responsive(content_w, force=force)
        self._apply_settings_responsive(content_w, force=force)
        if self._active_nav == "library":
            self._render_games_grid(force=False)

    def _apply_configs_responsive(self, content_w: int, force: bool = False) -> None:
        cfg_mode = "stacked" if content_w < 680 else ("medium" if content_w < 860 else "wide")
        if force or cfg_mode != self._cfg_mode:
            self._cfg_mode = cfg_mode
            self.cfg_compact_bar.pack_forget()
            self.cfg_compact_div.pack_forget()
            self.cfg_left.pack_forget()
            self.cfg_left_div.pack_forget()
            if cfg_mode == "stacked":
                self.cfg_compact_bar.pack(fill="x", before=self.cfg_split)
                self.cfg_compact_div.pack(fill="x", before=self.cfg_split)
                self.cfg_compact_btns.reflow(max(240, content_w - 24))
            else:
                self.cfg_left.configure(width=236 if cfg_mode == "wide" else 188)
                self.cfg_left.pack(side="left", fill="y", before=self.cfg_right)
                self.cfg_left_div.pack(side="left", fill="y", before=self.cfg_right)

        editor_w = content_w if cfg_mode == "stacked" else (content_w - (237 if cfg_mode == "wide" else 189))
        top_mode = "narrow" if editor_w < 490 else ("two_row" if editor_w < 740 else "one_row")
        if force or top_mode != self._cfg_top_mode:
            self._cfg_top_mode = top_mode
            pad_h = 12 if top_mode != "one_row" else 20
            self.cfg_topbar.configure(padx=pad_h, pady=10 if top_mode != "one_row" else 14)
            self.cfg_name_entry.configure(width=16 if top_mode == "narrow" else 20)
            if top_mode == "one_row":
                self.cfg_topbar.columnconfigure(0, weight=0)
                self.cfg_topbar.columnconfigure(1, weight=1)
                self.cfg_topbar.columnconfigure(2, weight=0)
                self.cfg_name_group.grid(row=0, column=0, sticky="w", pady=0)
                self.cfg_seg.grid(row=0, column=1, sticky="w", padx=(10, 10), pady=0)
                self.cfg_actions_group.grid(row=0, column=2, sticky="e", pady=0)
            elif top_mode == "two_row":
                self.cfg_topbar.columnconfigure(0, weight=1)
                self.cfg_topbar.columnconfigure(1, weight=0)
                clear_unused_grid_columns(self.cfg_topbar, 2, 3)
                self.cfg_name_group.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
                self.cfg_seg.grid(row=1, column=0, sticky="w", padx=0, pady=0)
                self.cfg_actions_group.grid(row=1, column=1, sticky="e", padx=(8, 0), pady=0)
            else:
                self.cfg_topbar.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.cfg_topbar, 1, 3)
                self.cfg_name_group.grid(row=0, column=0, columnspan=1, sticky="ew", pady=(0, 8))
                self.cfg_seg.grid(row=1, column=0, sticky="w", padx=0, pady=(0, 6))
                self.cfg_actions_group.grid(row=2, column=0, sticky="w", padx=0, pady=0)

        meta_stacked = editor_w < 540
        if force or meta_stacked != self._cfg_meta_stacked:
            self._cfg_meta_stacked = meta_stacked
            outer_x = 12 if meta_stacked else 18
            self.cfg_meta_card.pack_configure(padx=outer_x, pady=(10, 8))
            self.cfg_notebook.pack_configure(padx=outer_x)
            self.text_panel.configure(padx=outer_x, pady=10)
            if meta_stacked:
                self.cfg_meta_bar.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.cfg_meta_bar, 1, 2)
                self.cfg_desc_group.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 8))
                self.cfg_cat_group.grid(row=1, column=0, sticky="ew", padx=0, pady=0)
            else:
                self.cfg_meta_bar.columnconfigure(0, weight=1)
                self.cfg_meta_bar.columnconfigure(1, weight=0)
                self.cfg_desc_group.grid(row=0, column=0, sticky="ew", padx=(0, 14), pady=0)
                self.cfg_cat_group.grid(row=0, column=1, sticky="e", padx=0, pady=0)

        tabs_compact = editor_w < 640
        if force or tabs_compact != self._cfg_tabs_compact:
            self._cfg_tabs_compact = tabs_compact
            for t_key, t_btn in self._cfg_tab_buttons.items():
                active_t = t_key == self._active_cfg_tab
                t_btn.configure(
                    padx=9 if tabs_compact else 13,
                    pady=4 if tabs_compact else 5,
                    font=(FONT_UI, 8, "bold" if active_t else "normal"),
                )
        self.cfg_tab_wrap._schedule_reflow()

        path_hidden = editor_w < 600
        if force or path_hidden != self._cfg_path_hidden:
            self._cfg_path_hidden = path_hidden
            if path_hidden:
                self.cfg_path_lbl.pack_forget()
            else:
                self.cfg_path_lbl.pack(side="right", padx=(10, 0))

        split_stacked = editor_w < 670
        if force or split_stacked != self._cfg_split_stacked:
            self._cfg_split_stacked = split_stacked
            if split_stacked:
                self.scale_split.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.scale_split, 1, 2)
                self.scale_left.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
                self.scale_right.grid(row=1, column=0, sticky="w", padx=0, pady=(12, 0))
                self.col_split.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.col_split, 1, 2)
                self.sliders_col.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
                self.preview_col.grid(row=1, column=0, sticky="w", padx=0, pady=(12, 0))
                if self._scaling_preview is not None:
                    self._scaling_preview.set_size(214, 138)
            else:
                self.scale_split.columnconfigure(0, weight=1)
                self.scale_split.columnconfigure(1, weight=0)
                self.scale_left.grid(row=0, column=0, sticky="nsew", padx=(0, 16), pady=0)
                self.scale_right.grid(row=0, column=1, sticky="ne", padx=0, pady=0)
                self.col_split.columnconfigure(0, weight=1)
                self.col_split.columnconfigure(1, weight=0)
                self.sliders_col.grid(row=0, column=0, sticky="nsew", padx=(0, 16), pady=0)
                self.preview_col.grid(row=0, column=1, sticky="ne", padx=0, pady=0)
                if self._scaling_preview is not None:
                    self._scaling_preview.set_size(236, 150)

        scale_avail = editor_w if split_stacked else (editor_w - 270)
        s_cols = 3 if scale_avail >= 390 else 2
        if force or s_cols != self._scale_chip_cols:
            self._scale_chip_cols = s_cols
            for col in range(s_cols):
                self.scale_chips_grid.columnconfigure(col, weight=1, uniform="scale_chip")
            clear_unused_grid_columns(self.scale_chips_grid, s_cols, 4)
            for idx, (s_key, _) in enumerate(FIELD_MAP["scaling_mode"].choices):
                r, c = divmod(idx, s_cols)
                self._scaling_chips[s_key].grid(row=r, column=c, sticky="ew", padx=3, pady=3)

        choice_stacked = editor_w < 500
        if force or choice_stacked != self._cfg_choice_stacked:
            self._cfg_choice_stacked = choice_stacked
            for row, left, combo in self._choice_rows:
                if choice_stacked:
                    row.columnconfigure(0, weight=1)
                    clear_unused_grid_columns(row, 1, 2)
                    left.grid(row=0, column=0, sticky="ew", padx=0)
                    combo.grid(row=1, column=0, sticky="w", padx=0, pady=(4, 0))
                else:
                    row.columnconfigure(0, weight=1)
                    row.columnconfigure(1, weight=0)
                    left.grid(row=0, column=0, sticky="ew", padx=(0, 12))
                    combo.grid(row=0, column=1, sticky="e", padx=0, pady=0)

        slider_narrow = scale_avail < 410
        if force or slider_narrow != self._cfg_slider_narrow:
            self._cfg_slider_narrow = slider_narrow
            lbl_w = 15 if slider_narrow else 20
            for lbl in self._slider_labels:
                lbl.configure(width=lbl_w)

        a_cols = 4 if editor_w >= 690 else (3 if editor_w >= 500 else 2)
        if force or a_cols != self._app_chip_cols:
            self._app_chip_cols = a_cols
            for col in range(a_cols):
                self.apps_grid.columnconfigure(col, weight=1, uniform="app_chip")
            clear_unused_grid_columns(self.apps_grid, a_cols, 5)
            for idx, btn in enumerate(self._app_chip_list):
                r, c = divmod(idx, a_cols)
                btn.grid(row=r, column=c, sticky="ew", padx=3, pady=3)

    def _apply_monitor_responsive(self, content_w: int, force: bool = False) -> None:
        hdr_stacked = content_w < 560
        if force or hdr_stacked != self._mon_hdr_stacked:
            self._mon_hdr_stacked = hdr_stacked
            if hdr_stacked:
                self.mon_header.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.mon_header, 1, 2)
                self.mon_header_left.grid(row=0, column=0, sticky="ew")
                self.mon_toggle_btn.grid(row=1, column=0, sticky="w", pady=(10, 0))
            else:
                self.mon_header.columnconfigure(0, weight=1)
                self.mon_header.columnconfigure(1, weight=0)
                self.mon_header_left.grid(row=0, column=0, sticky="ew")
                self.mon_toggle_btn.grid(row=0, column=1, sticky="e", padx=(12, 0), pady=0)

        banner_stacked = content_w < 620
        if force or banner_stacked != self._mon_banner_stacked:
            self._mon_banner_stacked = banner_stacked
            if banner_stacked:
                self.mon_disabled_banner.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.mon_disabled_banner, 1, 2)
                self.mon_disabled_lbl.grid(row=0, column=0, sticky="ew")
                self.mon_enable_btn.grid(row=1, column=0, sticky="w", pady=(8, 0))
            else:
                self.mon_disabled_banner.columnconfigure(0, weight=1)
                self.mon_disabled_banner.columnconfigure(1, weight=0)
                self.mon_disabled_lbl.grid(row=0, column=0, sticky="ew")
                self.mon_enable_btn.grid(row=0, column=1, sticky="e", padx=(12, 0), pady=0)

        mon_w = max(300, content_w - 44)
        k_cols = 4 if mon_w >= 820 else (2 if mon_w >= 430 else 1)
        if force or k_cols != self._mon_kpi_cols:
            self._mon_kpi_cols = k_cols
            for col in range(k_cols):
                self.kpi_grid.columnconfigure(col, weight=1, uniform="kpi")
            clear_unused_grid_columns(self.kpi_grid, k_cols, 5)
            for idx, card in enumerate((self.kpi_cpu, self.kpi_ram, self.kpi_vram, self.kpi_disk)):
                r, c = divmod(idx, k_cols)
                card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)

        c_cols = 2 if mon_w >= 700 else 1
        if force or c_cols != self._mon_chart_cols:
            self._mon_chart_cols = c_cols
            for col in range(c_cols):
                self.charts_grid.columnconfigure(col, weight=1, uniform="chart")
            clear_unused_grid_columns(self.charts_grid, c_cols, 3)
            for idx, chart in enumerate((self.chart_cpu, self.chart_ram, self.chart_vram, self.chart_disk)):
                r, c = divmod(idx, c_cols)
                chart.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)

        s_cols = 4 if mon_w >= 820 else (3 if mon_w >= 600 else (2 if mon_w >= 380 else 1))
        if s_cols != self._sensor_cols:
            self._sensor_cols = s_cols
            self._render_sensor_tiles(self._last_sensor_latest, self._last_sensor_rows)

    def _apply_settings_responsive(self, content_w: int, force: bool = False) -> None:
        g_stacked = content_w < 540
        if force or g_stacked != self._set_g_stacked:
            self._set_g_stacked = g_stacked
            if g_stacked:
                self.set_g_row.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.set_g_row, 1, 2)
                self.set_g_lbl.grid(row=0, column=0, sticky="w", pady=(0, 6))
                self.set_global_cfg_box.grid(row=1, column=0, sticky="w")
            else:
                self.set_g_row.columnconfigure(0, weight=1)
                self.set_g_row.columnconfigure(1, weight=0)
                self.set_g_lbl.grid(row=0, column=0, sticky="w", padx=(0, 12), pady=0)
                self.set_global_cfg_box.grid(row=0, column=1, sticky="e")

        d_stacked = content_w < 560
        if force or d_stacked != self._set_d_stacked:
            self._set_d_stacked = d_stacked
            if d_stacked:
                self.set_d_row.columnconfigure(0, weight=1)
                clear_unused_grid_columns(self.set_d_row, 1, 2)
                self.set_dir_entry.grid(row=0, column=0, sticky="ew", ipady=6, ipadx=8)
                self.set_dir_btns.grid(row=1, column=0, sticky="w", pady=(8, 0), padx=0)
            else:
                self.set_d_row.columnconfigure(0, weight=1)
                self.set_d_row.columnconfigure(1, weight=0)
                self.set_dir_entry.grid(row=0, column=0, sticky="ew", ipady=6, ipadx=8)
                self.set_dir_btns.grid(row=0, column=1, sticky="e", pady=0, padx=(6, 0))

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        self._style = style
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self.option_add("*TCombobox*Listbox.background", P["surface_alt"])
        self.option_add("*TCombobox*Listbox.foreground", P["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", P["surface_hover"])
        self.option_add("*TCombobox*Listbox.selectForeground", P["text"])
        self.option_add("*TCombobox*Listbox.font", (FONT_UI, 9))

        try:
            style.layout(
                "Dark.Vertical.TScrollbar",
                [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})],
            )
            style.layout(
                "Dark.Horizontal.TScrollbar",
                [("Horizontal.Scrollbar.trough", {"sticky": "we", "children": [("Horizontal.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})],
            )
        except tk.TclError:
            pass

        style.configure(
            "Dark.Vertical.TScrollbar",
            background=P["border_strong"],
            troughcolor=P["bg"],
            bordercolor=P["bg"],
            lightcolor=P["border_strong"],
            darkcolor=P["border_strong"],
            relief="flat",
            borderwidth=0,
            width=7,
        )
        style.map("Dark.Vertical.TScrollbar", background=[("active", P["border_hover"]), ("pressed", P["border_focus"])])

        style.configure(
            "Dark.Horizontal.TScrollbar",
            background=P["border_strong"],
            troughcolor=P["bg"],
            bordercolor=P["bg"],
            lightcolor=P["border_strong"],
            darkcolor=P["border_strong"],
            relief="flat",
            borderwidth=0,
            width=7,
        )
        style.map("Dark.Horizontal.TScrollbar", background=[("active", P["border_hover"]), ("pressed", P["border_focus"])])

        style.configure(
            "Dark.TCombobox",
            fieldbackground=P["input"],
            background=P["surface_alt"],
            foreground=P["text"],
            arrowcolor=P["text_secondary"],
            bordercolor=P["border_strong"],
            lightcolor=P["border_strong"],
            darkcolor=P["border_strong"],
            padding=5,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", P["input"])],
            foreground=[("readonly", P["text"])],
            bordercolor=[("focus", P["border_focus"])],
        )

        style.configure("Dark.TNotebook", background=P["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure(
            "Dark.TNotebook.Tab",
            background=P["surface"],
            foreground=P["text_secondary"],
            padding=(15, 9),
            borderwidth=0,
            font=(FONT_UI, 9),
        )
        style.map(
            "Dark.TNotebook.Tab",
            background=[("selected", P["surface_alt"]), ("active", P["surface_hover"])],
            foreground=[("selected", P["text"]), ("active", P["text"])],
        )

        style.configure(
            "Dark.Treeview",
            background=P["surface"],
            fieldbackground=P["surface"],
            foreground=P["text"],
            bordercolor=P["border"],
            rowheight=38,
            font=(FONT_UI, 9),
            borderwidth=0,
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=P["surface_alt"],
            foreground=P["text_secondary"],
            bordercolor=P["border"],
            relief="flat",
            font=(FONT_UI, 8, "bold"),
            padding=(10, 9),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", P["surface_alt"])],
            foreground=[("selected", P["text"])],
        )
        style.map("Dark.Treeview.Heading", background=[("active", P["surface_hover"])])

        style.configure(
            "Dark.Horizontal.TProgressbar",
            troughcolor=P["surface_alt"],
            background=P["accent"],
            bordercolor=P["border"],
            lightcolor=P["accent"],
            darkcolor=P["accent"],
            thickness=5,
        )

    def _build_custom_titlebar(self) -> tk.Frame:
        bar = tk.Frame(self, bg=P["titlebar"], height=34)
        bar.pack_propagate(False)
        left = tk.Frame(bar, bg=P["titlebar"])
        left.pack(side="left", fill="y", padx=(12, 8))
        sp = tk.Canvas(left, width=16, height=16, bg=P["titlebar"], bd=0, highlightthickness=0)
        sp.pack(side="left", padx=(0, 8), pady=9)
        draw_icon(sp, "spark", 8, 8, 12, P["text_secondary"])
        t_lbl = tk.Label(left, text=f"{APP_NAME} — Game Optimizer", bg=P["titlebar"], fg=P["text"], font=(FONT_UI, 8))
        t_lbl.pack(side="left")
        v_lbl = tk.Label(left, text=f"  [ v{APP_VERSION} ]", bg=P["titlebar"], fg=P["text_muted"], font=(FONT_MONO, 7))
        v_lbl.pack(side="left")

        drag_zone = tk.Frame(bar, bg=P["titlebar"])
        drag_zone.pack(side="left", fill="both", expand=True)

        ctrls = tk.Frame(bar, bg=P["titlebar"])
        ctrls.pack(side="right", fill="y")
        self._tb_min_btn = RoundedButton(
            ctrls,
            text="",
            command=self._minimize_custom_window,
            bg_color=P["titlebar"],
            hover_color=P["surface_hover"],
            fg_color=P["text_secondary"],
            active_fg=P["text"],
            border_color=P["titlebar"],
            show_border=False,
            radius=0,
            padx=0,
            pady=0,
            min_width=40,
            min_height=34,
            outer_bg=P["titlebar"],
            icon="min",
            icon_size=11,
        )
        self._tb_min_btn.pack(side="left", fill="y")
        self._tb_max_btn = RoundedButton(
            ctrls,
            text="",
            command=self._toggle_custom_maximize,
            bg_color=P["titlebar"],
            hover_color=P["surface_hover"],
            fg_color=P["text_secondary"],
            active_fg=P["text"],
            border_color=P["titlebar"],
            show_border=False,
            radius=0,
            padx=0,
            pady=0,
            min_width=40,
            min_height=34,
            outer_bg=P["titlebar"],
            icon="max",
            icon_size=11,
        )
        self._tb_max_btn.pack(side="left", fill="y")
        self._tb_close_btn = RoundedButton(
            ctrls,
            text="",
            command=self._on_close,
            bg_color=P["titlebar"],
            hover_color=P["accent"],
            fg_color=P["text_secondary"],
            active_fg=P["accent_text"],
            border_color=P["titlebar"],
            show_border=False,
            radius=0,
            padx=0,
            pady=0,
            min_width=42,
            min_height=34,
            outer_bg=P["titlebar"],
            icon="close",
            icon_size=11,
        )
        self._tb_close_btn.pack(side="left", fill="y")

        for w in (bar, left, sp, t_lbl, v_lbl, drag_zone):
            w.bind("<ButtonPress-1>", self._on_tb_press)
            w.bind("<B1-Motion>", self._on_tb_drag)
            w.bind("<ButtonRelease-1>", self._on_tb_release)
            w.bind("<Double-Button-1>", lambda _e: self._toggle_custom_maximize())
        return bar

    def _on_tb_press(self, event: tk.Event[Any]) -> None:
        self._drag_origin = (int(event.x_root), int(event.y_root), int(self.winfo_x()), int(self.winfo_y()))

    def _on_tb_drag(self, event: tk.Event[Any]) -> None:
        if self._drag_origin is None:
            return
        rx = int(event.x_root)
        ry = int(event.y_root)
        if self._custom_maximized:
            old_w = max(1, int(self.winfo_width()))
            ratio = max(0.15, min(0.85, (rx - int(self.winfo_x())) / old_w))
            self._toggle_custom_maximize()
            parsed = parse_geometry(self.geometry())
            nw = parsed[0] if parsed else 1120
            nx = int(rx - nw * ratio)
            ny = max(0, ry - 16)
            self.geometry(f"+{nx}+{ny}")
            self._drag_origin = (rx, ry, nx, ny)
            return
        sx, sy, wx, wy = self._drag_origin
        self.geometry(f"+{wx + (rx - sx)}+{wy + (ry - sy)}")

    def _on_tb_release(self, _event: tk.Event[Any]) -> None:
        self._drag_origin = None

    def _toggle_custom_maximize(self) -> None:
        if not self._custom_titlebar_active:
            return
        if self._custom_maximized:
            self._custom_maximized = False
            if self._pre_max_geom:
                try:
                    self.geometry(self._pre_max_geom)
                except tk.TclError:
                    pass
            self._tb_max_btn.configure(icon="max")
        else:
            self._pre_max_geom = self.geometry()
            left, top, right, bottom = get_work_area(self)
            self.geometry(f"{max(640, right - left)}x{max(460, bottom - top)}+{left}+{top}")
            self._custom_maximized = True
            self._tb_max_btn.configure(icon="restore")
        self._apply_responsive_layout(force=True)

    def _minimize_custom_window(self) -> None:
        if self._custom_titlebar_active and is_windows():
            if self._restore_override_bind is not None:
                try:
                    self.unbind("<Map>", self._restore_override_bind)
                except tk.TclError:
                    pass

            def on_remap(_event: tk.Event[Any]) -> None:
                if self.state() == "normal" and self._custom_titlebar_active:
                    if self._restore_override_bind is not None:
                        try:
                            self.unbind("<Map>", self._restore_override_bind)
                        except tk.TclError:
                            pass
                        self._restore_override_bind = None
                    try:
                        self.overrideredirect(True)
                    except tk.TclError:
                        pass
                    self.after(20, lambda: set_window_appwindow(self))

            self._restore_override_bind = self.bind("<Map>", on_remap, add="+")
            try:
                self.overrideredirect(False)
            except tk.TclError:
                pass
        self.iconify()

    def _apply_titlebar_mode(self, enabled: bool) -> None:
        flag = bool(enabled)
        self._custom_titlebar_enabled = flag
        if flag == self._custom_titlebar_active:
            return
        self._custom_titlebar_active = flag
        if flag:
            self.custom_titlebar.pack(fill="x", before=self.top_hairline)
            self.top_hairline.configure(bg=P["border"])
            try:
                self.overrideredirect(True)
            except tk.TclError:
                pass
            self.after(20, lambda: set_window_appwindow(self))
        else:
            self.custom_titlebar.pack_forget()
            if self._custom_maximized and self._pre_max_geom:
                try:
                    self.geometry(self._pre_max_geom)
                except tk.TclError:
                    pass
            self._custom_maximized = False
            self._tb_max_btn.configure(icon="max")
            try:
                self.overrideredirect(False)
            except tk.TclError:
                pass
            apply_dark_titlebar(self)

    def _build_shell(self) -> None:
        self.custom_titlebar = self._build_custom_titlebar()
        self.top_hairline = tk.Frame(self, bg=P["border"], height=1)
        self.top_hairline.pack(fill="x")

        self.compact_nav = tk.Frame(self, bg=P["sidebar"])
        c_top = tk.Frame(self.compact_nav, bg=P["sidebar"], padx=12, pady=7)
        c_top.pack(fill="x")
        c_logo = tk.Canvas(c_top, width=24, height=24, bg=P["sidebar"], bd=0, highlightthickness=0)
        c_logo.pack(side="left", padx=(0, 8))
        draw_brand_mark(c_logo, size=24, radius=6)
        tk.Label(c_top, text=APP_NAME, bg=P["sidebar"], fg=P["text"], font=(FONT_UI, 12, "bold")).pack(side="left")
        self.compact_restore_btn = make_button(c_top, "Откат", self._manual_restore, variant="warn", padx=9, pady=2, font_size=7, bold=True, radius=7, outer_bg=P["sidebar"])
        self.compact_mon_lbl = RoundedBadge(
            c_top,
            "CPU —  RAM —",
            fill=P["sidebar_card"],
            fg=P["text_secondary"],
            border=P["border"],
            font_tuple=(FONT_MONO, 7),
            padx=8,
            pady=3,
            radius=7,
            outer_bg=P["sidebar"],
        )
        self.compact_mon_lbl.configure(cursor="hand2")
        self.compact_mon_lbl.bind("<Button-1>", lambda _e: self._switch_view("monitor"))
        self.compact_nav_wrap = WrapFrame(self.compact_nav, bg=P["sidebar"], hgap=5, vgap=5)
        self.compact_nav_wrap.pack(fill="x", padx=12, pady=(0, 8))
        for c_key, c_label, c_icon in (
            ("library", "Библиотека", "grid"),
            ("configs", "Конфиги", "sliders"),
            ("monitor", "Мониторинг", "pulse"),
            ("history", "История", "history"),
            ("settings", "Настройки", "settings"),
        ):
            c_btn = make_button(
                self.compact_nav_wrap,
                c_label,
                lambda k=c_key: self._switch_view(k),
                variant="chip",
                padx=10,
                pady=4,
                font_size=8,
                radius=7,
                outer_bg=P["sidebar"],
                icon=c_icon,
                icon_size=12,
                icon_gap=6,
            )
            self.compact_nav_wrap.add_item(c_btn)
            self._compact_nav_buttons[c_key] = c_btn
        self.compact_nav_div = tk.Frame(self, bg=P["border"], height=1)

        root_row = tk.Frame(self, bg=P["bg"])
        root_row.pack(fill="both", expand=True)
        self.root_row = root_row

        sidebar = tk.Frame(root_row, bg=P["sidebar"], width=224)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        self.sidebar = sidebar
        self.sidebar_div = tk.Frame(root_row, bg=P["border"], width=1)
        self.sidebar_div.pack(side="left", fill="y")

        brand = tk.Frame(sidebar, bg=P["sidebar"], padx=18, pady=18)
        brand.pack(fill="x")
        self.brand_frame = brand
        top_b = tk.Frame(brand, bg=P["sidebar"])
        top_b.pack(fill="x")
        logo_box = tk.Canvas(top_b, width=32, height=32, bg=P["sidebar"], bd=0, highlightthickness=0)
        logo_box.pack(side="left", padx=(0, 10))
        draw_brand_mark(logo_box, size=32, radius=8)
        tk.Label(top_b, text=APP_NAME, bg=P["sidebar"], fg=P["text"], font=(FONT_UI, 16, "bold")).pack(side="left")
        self.brand_tagline_lbl = tk.Label(brand, text="GAME OPTIMIZER SUITE", bg=P["sidebar"], fg=P["text_muted"], font=(FONT_MONO, 7), anchor="w")
        self.brand_tagline_lbl.pack(fill="x", pady=(7, 0))

        nav_wrap = tk.Frame(sidebar, bg=P["sidebar"], padx=0, pady=6)
        nav_wrap.pack(fill="x")
        nav_items = (
            ("library", "Библиотека", "grid"),
            ("configs", f"Конфиги {CONFIG_EXT}", "sliders"),
            ("monitor", "Мониторинг", "pulse"),
            ("history", "История", "history"),
            ("settings", "Настройки", "settings"),
        )
        for key, label, icon_name in nav_items:
            row = tk.Frame(nav_wrap, bg=P["sidebar"])
            row.pack(fill="x", pady=2)
            bar = tk.Canvas(row, width=3, height=30, bg=P["sidebar"], bd=0, highlightthickness=0)
            bar.pack(side="left", padx=(0, 7), pady=2)
            btn = make_button(
                row,
                label,
                lambda k=key: self._switch_view(k),
                variant="ghost",
                padx=12,
                pady=8,
                font_size=9,
                radius=8,
                anchor="w",
                outer_bg=P["sidebar"],
                icon=icon_name,
                icon_size=14,
                icon_gap=10,
                icon_color=P["text_muted"],
            )
            btn.configure(bg=P["sidebar"], activebackground=P["surface_alt"], highlightbackground=P["sidebar"])
            btn.pack(side="left", fill="x", expand=True, padx=(0, 10))
            self._nav_buttons[key] = (row, bar, btn)

        tk.Frame(sidebar, bg=P["sidebar"]).pack(fill="both", expand=True)

        self.sidebar_bottom = tk.Frame(sidebar, bg=P["sidebar"], padx=14, pady=14)
        self.sidebar_bottom.pack(fill="x")

        self.mini_mon_card = RoundedCard(
            self.sidebar_bottom,
            fill=P["sidebar_card"],
            border=P["border"],
            radius=10,
            inner_padx=12,
            inner_pady=10,
            outer_bg=P["sidebar"],
            cursor="hand2",
        )
        mb = self.mini_mon_card.body
        mh = tk.Frame(mb, bg=P["sidebar_card"])
        mh.pack(fill="x", pady=(0, 6))
        self.mini_live_dot = tk.Canvas(mh, width=8, height=8, bg=P["sidebar_card"], bd=0, highlightthickness=0)
        self.mini_live_dot.pack(side="left", padx=(0, 6), pady=1)
        self.mini_live_dot.create_oval(1, 1, 7, 7, fill=P["accent"], outline="")
        tk.Label(mh, text="LIVE", bg=P["sidebar_card"], fg=P["text"], font=(FONT_MONO, 7, "bold")).pack(side="left")

        def make_mini_row(left_key: str, right_key: str, top_pad: int = 2) -> tuple[tk.Label, tk.Label]:
            r = tk.Frame(mb, bg=P["sidebar_card"])
            r.pack(fill="x", pady=(top_pad, 0))
            r.columnconfigure(0, weight=1, uniform="mcol")
            r.columnconfigure(1, weight=0)
            r.columnconfigure(2, weight=1, uniform="mcol")
            lf = tk.Frame(r, bg=P["sidebar_card"])
            lf.grid(row=0, column=0, sticky="w")
            tk.Label(lf, text=f"{left_key}: ", bg=P["sidebar_card"], fg=P["text_muted"], font=(FONT_MONO, 7)).pack(side="left")
            lv = tk.Label(lf, text="—", bg=P["sidebar_card"], fg=P["text"], font=(FONT_MONO, 7))
            lv.pack(side="left")
            tk.Label(r, text="·", bg=P["sidebar_card"], fg=P["border_hover"], font=(FONT_MONO, 7)).grid(row=0, column=1, padx=2)
            rf = tk.Frame(r, bg=P["sidebar_card"])
            rf.grid(row=0, column=2, sticky="w")
            tk.Label(rf, text=f"{right_key}: ", bg=P["sidebar_card"], fg=P["text_muted"], font=(FONT_MONO, 7)).pack(side="left")
            rv = tk.Label(rf, text="—", bg=P["sidebar_card"], fg=P["text"], font=(FONT_MONO, 7))
            rv.pack(side="left")
            return (lv, rv)

        self.mini_val_cpu, self.mini_val_ram = make_mini_row("CPU", "RAM", top_pad=0)
        self.mini_val_gpu_t, self.mini_val_cpu_t = make_mini_row("GPU", "CPU", top_pad=3)
        self.mini_val_vram, self.mini_val_disk = make_mini_row("VRM", "DSK", top_pad=3)
        bind_recursive(self.mini_mon_card, "<Button-1>", lambda _e: self._switch_view("monitor"))

        self.restore_sidebar_btn = make_button(self.sidebar_bottom, "Восстановить систему", self._manual_restore, variant="warn", padx=10, pady=6, font_size=8, bold=True, radius=8, outer_bg=P["sidebar"])
        self.sidebar_stats_card = RoundedCard(
            self.sidebar_bottom,
            fill=P["sidebar_card"],
            border=P["border"],
            radius=10,
            inner_padx=12,
            inner_pady=10,
            outer_bg=P["sidebar"],
        )
        self.sidebar_stats_card.pack(fill="x", pady=(8, 8))
        self.sidebar_stats_lbl = tk.Label(
            self.sidebar_stats_card.body,
            text="",
            bg=P["sidebar_card"],
            fg=P["text_secondary"],
            font=(FONT_UI, 8),
            justify="left",
            anchor="w",
        )
        self.sidebar_stats_lbl.pack(fill="x")
        self.sidebar_db_lbl = tk.Label(
            self.sidebar_stats_card.body,
            text=self.db.db_path.name,
            bg=P["sidebar_card"],
            fg=P["text_muted"],
            font=(FONT_MONO, 7),
            anchor="w",
        )
        self.sidebar_db_lbl.pack(fill="x", pady=(3, 0))
        bind_dynamic_wrap(self.sidebar_stats_lbl, self.sidebar_bottom, margin=48, min_width=100)
        make_button(
            self.sidebar_bottom,
            "Папка конфигов",
            lambda: open_path_in_explorer(self.vconf.configs_dir),
            variant="secondary",
            padx=10,
            pady=6,
            font_size=8,
            radius=8,
            outer_bg=P["sidebar"],
            icon="folder",
            icon_size=12,
            icon_gap=7,
            icon_color=P["text_secondary"],
        ).pack(fill="x")

        self.main_area = tk.Frame(root_row, bg=P["bg"])
        self.main_area.pack(side="left", fill="both", expand=True)

        self.session_banner = tk.Frame(self.main_area, bg=P["accent_soft"], padx=22, pady=10, highlightthickness=1, highlightbackground=P["accent"])
        self.session_info_row = tk.Frame(self.session_banner, bg=P["accent_soft"])
        self.session_title_lbl = tk.Label(self.session_info_row, text="", bg=P["accent_soft"], fg=P["text"], font=(FONT_UI, 9, "bold"), anchor="w", justify="left")
        self.session_title_lbl.pack(side="left", fill="x", expand=True)
        self.session_timer_lbl = RoundedBadge(self.session_info_row, "00:00", fill=P["accent"], fg=P["accent_text"], border=P["accent"], font_tuple=(FONT_MONO, 8, "bold"), padx=9, pady=2, radius=7, outer_bg=P["accent_soft"])
        self.session_timer_lbl.pack(side="left", padx=(10, 0))
        bind_dynamic_wrap(self.session_title_lbl, self.session_info_row, margin=82, min_width=140)
        self.session_btn_row = tk.Frame(self.session_banner, bg=P["accent_soft"])
        make_button(self.session_btn_row, "Журнал", self._open_session_log, variant="secondary", padx=11, pady=4, font_size=8, outer_bg=P["accent_soft"]).pack(side="left", padx=(0, 8))
        make_button(self.session_btn_row, "Завершить и откатить", self.launcher.request_stop, variant="primary", padx=11, pady=4, font_size=8, outer_bg=P["accent_soft"]).pack(side="left")

        self.view_host = tk.Frame(self.main_area, bg=P["bg"])
        self.view_host.pack(fill="both", expand=True)

    def _switch_view(self, key: str) -> None:
        if self._active_nav == "configs" and key != "configs":
            if not self._confirm_discard_config():
                return
        self._active_nav = key
        for nav_key, (row, bar, btn) in self._nav_buttons.items():
            active = nav_key == key
            bg = P["surface_alt"] if active else P["sidebar"]
            bar.delete("all")
            if active:
                draw_rounded_rect(bar, 0, 1, 3, 29, 2, fill=P["accent"], outline="")
            btn.configure(
                bg=bg,
                activebackground=P["surface_alt"] if active else P["surface_hover"],
                fg=P["text"] if active else P["text_secondary"],
                icon_color=P["text"] if active else P["text_muted"],
                icon_color_active=P["text"],
                highlightbackground=P["border"] if active else P["sidebar"],
                show_border=active,
                font=(FONT_UI, 9, "bold" if active else "normal"),
            )
        for nav_key, c_btn in self._compact_nav_buttons.items():
            active = nav_key == key
            c_btn.configure(
                bg=P["text"] if active else P["surface"],
                activebackground=P["light_hover"] if active else P["surface_hover"],
                fg=P["bg"] if active else P["text_secondary"],
                activeforeground=P["bg"] if active else P["text"],
                icon_color=P["bg"] if active else P["text_muted"],
                icon_color_active=P["bg"] if active else P["text"],
                highlightbackground=P["text"] if active else P["border"],
                font=(FONT_UI, 8, "bold" if active else "normal"),
            )
        self.compact_nav_wrap._schedule_reflow()
        for view_key, frame in self._views.items():
            frame.pack_forget()
            if view_key == key:
                frame.pack(fill="both", expand=True)
        if key == "library":
            self._render_games_grid(force=True)
        elif key == "configs":
            self._refresh_config_list(keep_selection=True)
        elif key == "monitor":
            self._refresh_monitor_view()
        elif key == "history":
            self._refresh_history()
        elif key == "settings":
            self._refresh_settings_view()
        self._refresh_sidebar_meta()

    def _refresh_sidebar_meta(self) -> None:
        counts = self.db.get_counts()
        self.sidebar_stats_lbl.configure(
            text=f"Игр в библиотеке: {counts['games']}\nКонфигов: {counts['configs']}"
        )
        self.sidebar_db_lbl.configure(text=self.db.db_path.name)
        if self.launcher.has_pending_restore() and not self.launcher.is_running():
            self.restore_sidebar_btn.pack(fill="x", pady=(8, 0), before=self.sidebar_stats_card)
            self.compact_restore_btn.pack(side="right", padx=(6, 0))
        else:
            self.restore_sidebar_btn.pack_forget()
            self.compact_restore_btn.pack_forget()

    def _sync_sidebar_monitor_visibility(self) -> None:
        show = self.monitor.enabled and self.db.get_bool_setting("monitor_sidebar_widget", True)
        self.mini_mon_card.pack_forget()
        self.compact_mon_lbl.pack_forget()
        if show:
            anchor = self.restore_sidebar_btn if self.restore_sidebar_btn.winfo_manager() else self.sidebar_stats_card
            self.mini_mon_card.pack(fill="x", before=anchor)
            self.compact_mon_lbl.pack(side="right")

    def _check_pending_restore_startup(self) -> None:
        if self.launcher.has_pending_restore():
            if messagebox.askyesno(
                APP_NAME,
                "Обнаружен невосстановленный снимок системы от предыдущей сессии.\nВернуть исходные настройки Windows сейчас?",
                parent=self,
            ):
                self._manual_restore()

    def _manual_restore(self) -> None:
        logs: list[str] = []

        def collect(level: str, message: str) -> None:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [{level}] {message}")

        restored = self.launcher.restore_now(on_log=collect)
        self._refresh_sidebar_meta()
        if restored:
            LogDialog(self, "Восстановление системы", logs)
        else:
            messagebox.showinfo(APP_NAME, "Нет сохранённых изменений для восстановления.", parent=self)

    def _build_library_view(self) -> None:
        frame = tk.Frame(self.view_host, bg=P["bg"])
        self._views["library"] = frame

        header = tk.Frame(frame, bg=P["bg"], padx=28, pady=20)
        header.pack(fill="x")
        self.lib_header = header
        left_h = tk.Frame(header, bg=P["bg"])
        self.lib_header_left = left_h
        tk.Label(left_h, text="Библиотека игр", bg=P["bg"], fg=P["text"], font=(FONT_UI, 17, "bold")).pack(side="left")
        self.lib_count_lbl = RoundedBadge(
            left_h,
            "0",
            fill=P["surface_alt"],
            fg=P["text_secondary"],
            border=P["border"],
            font_tuple=(FONT_MONO, 8, "bold"),
            padx=9,
            pady=3,
            radius=6,
            outer_bg=P["bg"],
        )
        self.lib_count_lbl.pack(side="left", padx=(10, 0), pady=4)

        actions_h = tk.Frame(header, bg=P["bg"])
        self.lib_header_actions = actions_h
        make_button(
            actions_h,
            "Автопоиск",
            self._open_scan_dialog,
            variant="secondary",
            padx=13,
            pady=7,
            font_size=9,
            radius=8,
            outer_bg=P["bg"],
            icon="refresh",
            icon_size=13,
            icon_gap=7,
            icon_color=P["text_secondary"],
        ).pack(side="left", padx=(0, 8))
        make_button(
            actions_h,
            "Добавить игру",
            self._open_add_game,
            variant="primary",
            padx=14,
            pady=7,
            font_size=9,
            radius=8,
            outer_bg=P["bg"],
            icon="plus",
            icon_size=12,
            icon_gap=7,
        ).pack(side="left")

        toolbar = tk.Frame(frame, bg=P["bg"], padx=28)
        toolbar.pack(fill="x", pady=(0, 12))
        self.lib_toolbar = toolbar

        search_row = tk.Frame(toolbar, bg=P["bg"])
        search_row.pack(fill="x", pady=(0, 10))
        self.lib_search_row = search_row

        search_box = RoundedEntry(
            search_row,
            textvariable=self._search_var,
            font_tuple=(FONT_UI, 9),
            radius=8,
            fill=P["input"],
            border=P["border_strong"],
            focus_border=P["border_focus"],
            outer_bg=P["bg"],
            leading_icon="search",
            placeholder="Поиск игр в библиотеке...",
            clearable=True,
            height=34,
        )
        self.lib_search_box = search_box
        self._search_var.trace_add("write", lambda *_: self._render_games_grid(force=True))

        sort_wrap = tk.Frame(search_row, bg=P["bg"])
        self.lib_sort_wrap = sort_wrap
        self.lib_view_toggle = SegmentedToggle(
            sort_wrap,
            options=(("grid", "grid"), ("list", "list")),
            initial=self._view_mode,
            command=self._set_library_view_mode,
            seg_width=32,
            height=34,
            radius=8,
            icon_size=13,
            outer_bg=P["bg"],
        )
        self.lib_view_toggle.pack(side="left")

        self.lib_zoom_wrap = tk.Frame(sort_wrap, bg=P["bg"])
        self.lib_zoom_slider = SmoothSlider(
            self.lib_zoom_wrap,
            from_=190,
            to=340,
            resolution=4,
            variable=self._card_zoom_var,
            command=self._on_card_zoom_change,
            on_release=self._on_card_zoom_commit,
            width=84,
            height=26,
            outer_bg=P["bg"],
        )
        self.lib_zoom_slider.pack(side="left", padx=(14, 2), pady=4)

        self.lib_sort_lbl = tk.Label(sort_wrap, text="Сортировка:", bg=P["bg"], fg=P["text_muted"], font=(FONT_UI, 8))
        self.lib_sort_lbl.pack(side="left", padx=(14, 8))
        self.lib_sort_dropdown = DarkDropdown(
            sort_wrap,
            variable=self._sort_var,
            values=list(self._sort_labels.values()),
            command=self._on_sort_change,
            width=126,
            height=34,
            radius=8,
            font_tuple=(FONT_UI, 9),
            outer_bg=P["bg"],
        )
        self.lib_sort_dropdown.pack(side="left")
        self._sync_zoom_visibility()

        filters_wrap = WrapFrame(toolbar, bg=P["bg"], hgap=6, vgap=6)
        filters_wrap.pack(fill="x")
        self.lib_filters_wrap = filters_wrap
        for f_key, f_label in (
            ("all", "Все"),
            ("favorites", "Избранное"),
            ("steam", "Steam"),
            ("epic", "Epic"),
            ("other", "Другие"),
        ):
            btn = make_button(
                filters_wrap,
                f_label,
                lambda k=f_key: self._set_source_filter(k),
                variant="chip",
                padx=13,
                pady=5,
                font_size=8,
                radius=7,
                outer_bg=P["bg"],
            )
            filters_wrap.add_item(btn)
            self._filter_buttons[f_key] = btn
        self._update_filter_pills()

        self.lib_scroll = ScrollableFrame(frame, bg=P["bg"])
        self.lib_scroll.pack(fill="both", expand=True, padx=(20, 8), pady=(0, 12))
        self.lib_scroll.canvas.bind("<Configure>", self._schedule_grid_relayout, add="+")

    def _sync_zoom_visibility(self, content_w: int | None = None) -> None:
        cw = self._get_content_width() if content_w is None else content_w
        show = self._view_mode == "grid" and cw >= 420
        self.lib_zoom_wrap.pack_forget()
        if show:
            self.lib_zoom_wrap.pack(side="left", before=self.lib_sort_lbl)

    def _set_library_view_mode(self, mode: str) -> None:
        clean = mode if mode in ("grid", "list") else "grid"
        if clean == self._view_mode:
            return
        self._view_mode = clean
        self.db.set_setting("library_view_mode", clean)
        self.lib_view_toggle.set(clean, notify=False)
        self._sync_zoom_visibility()
        self._sync_settings_view_mode_btns()
        self._render_games_grid(force=True)

    def _on_card_zoom_change(self, raw_val: Any) -> None:
        try:
            target = max(190, min(340, int(round(float(raw_val)))))
        except (ValueError, TypeError):
            return
        if target == self._card_width:
            return
        self._card_width = target
        if self._zoom_relayout_job is not None:
            try:
                self.after_cancel(self._zoom_relayout_job)
            except tk.TclError:
                pass
        self._zoom_relayout_job = self.after(95, self._apply_zoom_relayout)

    def _apply_zoom_relayout(self) -> None:
        self._zoom_relayout_job = None
        if self._active_nav == "library" and self._view_mode == "grid":
            self._render_games_grid(force=True)

    def _on_card_zoom_commit(self, raw_val: float) -> None:
        target = max(190, min(340, int(round(float(raw_val)))))
        self._card_width = target
        self.db.set_setting("library_card_width", str(target))
        if self._zoom_relayout_job is not None:
            try:
                self.after_cancel(self._zoom_relayout_job)
            except tk.TclError:
                pass
            self._zoom_relayout_job = None
        if self._active_nav == "library" and self._view_mode == "grid":
            self._render_games_grid(force=True)

    def _reset_card_zoom(self) -> None:
        self._card_width = 244
        self._card_zoom_var.set(244.0)
        self.lib_zoom_slider.set(244.0)
        self.db.set_setting("library_card_width", "244")
        self._render_games_grid(force=True)

    def _reset_library_filters(self) -> None:
        self._source_filter = "all"
        self._search_var.set("")
        self._update_filter_pills()
        self._render_games_grid(force=True)

    def _set_source_filter(self, key: str) -> None:
        self._source_filter = key
        self._update_filter_pills()
        self._render_games_grid(force=True)

    def _update_filter_pills(self) -> None:
        for key, btn in self._filter_buttons.items():
            active = key == self._source_filter
            btn.configure(
                bg=P["text"] if active else P["surface"],
                fg=P["bg"] if active else P["text_secondary"],
                activebackground=P["light_hover"] if active else P["surface_hover"],
                activeforeground=P["bg"] if active else P["text"],
                font=(FONT_UI, 8, "bold" if active else "normal"),
                highlightbackground=P["text"] if active else P["border"],
            )
        self.lib_filters_wrap._schedule_reflow()

    def _on_sort_change(self, _value: Any = None) -> None:
        key = self._sort_reverse.get(self._sort_var.get(), "recent")
        self.db.set_setting("sort_by", key)
        self._render_games_grid(force=True)

    def _schedule_grid_relayout(self, _event: tk.Event[Any]) -> None:
        if self._relayout_job:
            self.after_cancel(self._relayout_job)
        self._relayout_job = self.after(90, lambda: self._render_games_grid(force=False))

    def _load_cover_image(self, path_str: str, width: int, height: int) -> Any:
        if not path_str:
            return None
        path = Path(path_str)
        if not path.is_file():
            return None
        cache_key = (str(path), width, height)
        if cache_key in self._cover_cache:
            return self._cover_cache[cache_key]
        photo = None
        if Image is not None and ImageOps is not None and ImageTk is not None:
            try:
                with Image.open(path) as img:
                    resample = getattr(Image, "Resampling", Image).LANCZOS
                    fitted = ImageOps.fit(img.convert("RGB"), (width, height), method=resample)
                    photo = ImageTk.PhotoImage(fitted)
            except Exception:
                photo = None
        elif path.suffix.lower() in (".png", ".gif"):
            try:
                raw = tk.PhotoImage(file=str(path))
                factor = max(1, raw.width() // width, raw.height() // height)
                photo = raw.subsample(factor, factor) if factor > 1 else raw
            except tk.TclError:
                photo = None
        if photo is not None:
            self._cover_cache[cache_key] = photo
        return photo

    def _make_config_status_pill(self, parent: tk.Misc, game_id: int, cfg_name: str, max_chars: int = 24) -> StatusPill:
        has_cfg = bool(cfg_name)
        text = _truncate(f"{cfg_name}{CONFIG_EXT}" if has_cfg else "Без конфига", max_chars)
        pill = StatusPill(
            parent,
            text=text,
            fill=P["status_ok_bg"] if has_cfg else P["status_neutral_bg"],
            fg=P["status_ok_fg"] if has_cfg else P["status_neutral_fg"],
            border=P["status_ok_border"] if has_cfg else P["status_neutral_border"],
            dot_color=P["status_ok_dot"] if has_cfg else P["status_neutral_dot"],
            font_tuple=(FONT_UI, 8),
            padx=8,
            pady=2,
            radius=6,
            outer_bg=P["surface"],
            cursor="hand2",
        )
        pill.bind("<Button-1>", lambda _e, g=game_id: self._open_launch_picker(g))
        return pill

    def _render_games_grid(self, force: bool = False) -> None:
        raw_w = int(self.lib_scroll.canvas.winfo_width())
        viewport_w = raw_w if raw_w > 1 else max(320, self._get_content_width() - 36)
        mode = self._view_mode
        target_w = self._card_width
        cols = 1 if mode == "list" else max(1, min(6, (viewport_w - 8) // (target_w + 14)))
        if not force and cols == self._card_cols and mode == self._last_render_mode and (mode == "list" or abs(target_w - self._last_target_card_w) < 4):
            return
        self._card_cols = cols
        self._last_render_mode = mode
        self._last_target_card_w = target_w

        container = self.lib_scroll.inner
        for child in container.winfo_children():
            child.destroy()
        self._image_cache.clear()

        sort_key = self._sort_reverse.get(self._sort_var.get(), "recent")
        games = self.db.list_games(search=self._search_var.get(), source_filter=self._source_filter, sort_by=sort_key)
        self.lib_count_lbl.set_badge(str(len(games)))

        if not games:
            container.columnconfigure(0, weight=1, uniform="")
            clear_unused_grid_columns(container, 1, 7)
            empty_shell = RoundedCard(
                container,
                fill=P["surface"],
                border=P["border"],
                radius=12,
                inner_padx=24,
                inner_pady=42,
                outer_bg=P["bg"],
            )
            empty_shell.grid(row=0, column=0, sticky="ew", padx=8, pady=20)
            empty = empty_shell.body
            has_any = self.db.get_counts()["games"] > 0
            msg_title = "Ничего не найдено" if has_any else "Библиотека пока пуста"
            msg_sub = (
                "Измените поисковый запрос или сбросьте выбранный фильтр."
                if has_any
                else "Запустите автопоиск Steam, Epic, GOG, Ubisoft, EA и Riot или добавьте игру вручную."
            )
            tk.Label(empty, text=msg_title, bg=P["surface"], fg=P["text"], font=(FONT_UI, 13, "bold")).pack()
            sub_lbl = tk.Label(empty, text=msg_sub, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 9), justify="center")
            sub_lbl.pack(fill="x", pady=(6, 18))
            bind_dynamic_wrap(sub_lbl, empty, margin=56, min_width=150)
            btn_row = WrapFrame(empty, bg=P["surface"], hgap=8, vgap=8, align="center")
            btn_row.pack(fill="x")
            if has_any:
                btn_row.add_item(make_button(btn_row, "Сбросить фильтры", self._reset_library_filters, variant="secondary", padx=16, pady=7, outer_bg=P["surface"]))
            else:
                btn_row.add_item(make_button(btn_row, "Найти игры автоматически", self._open_scan_dialog, variant="primary", padx=16, pady=7, icon="refresh", outer_bg=P["surface"]))
                btn_row.add_item(make_button(btn_row, "Добавить вручную", self._open_add_game, variant="light", padx=16, pady=7, icon="plus", outer_bg=P["surface"]))
            return

        if mode == "list":
            container.columnconfigure(0, weight=1, uniform="")
            clear_unused_grid_columns(container, 1, 7)
            for index, game in enumerate(games):
                row_card = self._build_game_list_row(container, game, viewport_w)
                row_card.grid(row=index, column=0, sticky="ew", padx=7, pady=4)
            return

        for col in range(cols):
            container.columnconfigure(col, weight=1, uniform="game_card")
        clear_unused_grid_columns(container, cols, 7)

        card_w = max(180, (viewport_w - 14 * (cols + 1)) // cols)
        for index, game in enumerate(games):
            r, c = divmod(index, cols)
            card = self._build_game_card(container, game, card_w)
            card.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)

    def _build_game_list_row(self, parent: tk.Misc, game: dict[str, Any], viewport_w: int) -> RoundedCard:
        gid = int(game["id"])
        is_fav = bool(game.get("favorite"))
        card = RoundedCard(
            parent,
            fill=P["surface"],
            border=P["border"],
            radius=10,
            pad_x=1,
            pad_y=1,
            inner_padx=10,
            inner_pady=8,
            outer_bg=P["bg"],
        )
        body = card.body

        thumb_w, thumb_h = 84, 42
        thumb = tk.Canvas(body, width=thumb_w, height=thumb_h, bg=P["canvas_well"], bd=0, highlightthickness=1, highlightbackground=P["border"], cursor="hand2")
        thumb.pack(side="left", padx=(0, 12))
        photo = self._load_cover_image(game.get("cover_path", ""), thumb_w, thumb_h)
        if photo is not None:
            self._image_cache.append(photo)
            thumb.create_image(thumb_w // 2, thumb_h // 2, image=photo, anchor="center")
        else:
            thumb.create_polygon(thumb_w * 0.42, thumb_h, thumb_w * 0.72, 0, thumb_w, 0, thumb_w, thumb_h, fill=P["surface_alt"], outline="")
            thumb.create_text(thumb_w // 2, thumb_h // 2, text=_make_initials(game["name"]), fill=P["text_secondary"], font=(FONT_UI, 10, "bold"))
        thumb.bind("<Double-Button-1>", lambda _e, g=gid: self._trigger_game_launch(g))

        mid = tk.Frame(body, bg=P["surface"])
        mid.pack(side="left", fill="both", expand=True)
        top_line = tk.Frame(mid, bg=P["surface"])
        top_line.pack(fill="x")
        title_limit = max(18, int((viewport_w - 420) / 7.5)) if viewport_w > 540 else 22
        t_lbl = tk.Label(top_line, text=_truncate(game["name"], title_limit), bg=P["surface"], fg=P["text"], font=(FONT_UI, 10, "bold"), anchor="w", cursor="hand2")
        t_lbl.pack(side="left")
        t_lbl.bind("<Double-Button-1>", lambda _e, g=gid: self._trigger_game_launch(g))
        src_text = SOURCE_LABELS.get(game.get("source", "manual"), "GAME")
        RoundedBadge(
            top_line,
            src_text,
            fill=P["input"],
            fg=P["text_muted"],
            border=P["border"],
            font_tuple=(FONT_MONO, 7, "bold"),
            padx=6,
            pady=1,
            radius=5,
            outer_bg=P["surface"],
        ).pack(side="left", padx=(8, 0))

        plays = int(game.get("play_count", 0))
        play_sec = int(game.get("play_seconds", 0))
        meta_text = f"Запусков: {plays}  ·  {_format_playtime(play_sec)}" if plays > 0 else "Ещё не запускалась"
        tk.Label(mid, text=meta_text, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w").pack(fill="x", pady=(2, 0))

        right = tk.Frame(body, bg=P["surface"])
        right.pack(side="right", padx=(10, 0))
        if viewport_w >= 640:
            self._make_config_status_pill(right, gid, game.get("default_config", ""), max_chars=20).pack(side="left", padx=(0, 10))

        fav_btn = RoundedButton(
            right,
            text="",
            command=lambda g=gid: self._toggle_favorite(g),
            bg_color=P["surface_alt"],
            hover_color=P["surface_hover"],
            fg_color=P["star"] if is_fav else P["star_inactive"],
            border_color=P["border_strong"],
            radius=7,
            padx=0,
            pady=0,
            min_width=32,
            min_height=30,
            outer_bg=P["surface"],
            icon="star" if is_fav else "star_outline",
            icon_size=13,
        )
        fav_btn.pack(side="left", padx=(0, 6))
        make_button(
            right,
            "Запустить",
            lambda g=gid: self._trigger_game_launch(g),
            variant="primary",
            padx=12,
            pady=5,
            font_size=8,
            bold=True,
            radius=8,
            outer_bg=P["surface"],
            icon="play",
            icon_size=9,
            icon_gap=6,
        ).pack(side="left", padx=(0, 6))
        more_btn = make_button(
            right,
            "",
            lambda: None,
            variant="secondary",
            padx=0,
            pady=0,
            radius=8,
            min_width=32,
            min_height=30,
            outer_bg=P["surface"],
            icon="more",
            icon_size=13,
        )
        more_btn.configure(command=lambda g=gid, b=more_btn: self._show_card_menu_at_widget(g, b))
        more_btn.pack(side="left")

        def on_enter(_event: tk.Event[Any]) -> None:
            card.set_border_color(P["border_hover"])

        def on_leave(_event: tk.Event[Any]) -> None:
            px, py = card.winfo_pointerxy()
            target = card.winfo_containing(px, py)
            if not is_descendant(target, card):
                card.set_border_color(P["border"])

        bind_recursive(card, "<Enter>", on_enter)
        bind_recursive(card, "<Leave>", on_leave)
        bind_recursive(card, "<Button-3>", lambda e, g=gid: self._show_card_context_menu(g, e.x_root, e.y_root))
        if sys.platform == "darwin":
            bind_recursive(card, "<Button-2>", lambda e, g=gid: self._show_card_context_menu(g, e.x_root, e.y_root))
        return card

    def _build_game_card(self, parent: tk.Misc, game: dict[str, Any], card_w: int) -> RoundedCard:
        gid = int(game["id"])
        is_fav = bool(game.get("favorite"))
        cover_h = max(106, min(162, int(card_w * 0.49)))
        card_border = [P["border"]]
        star_hovered = [False]
        last_w = [card_w]

        card = RoundedCard(
            parent,
            fill=P["surface"],
            border=P["border"],
            radius=12,
            pad_x=1,
            pad_y=1,
            stretch_body=True,
            outer_bg=P["bg"],
        )
        card_body = card.body

        canvas = tk.Canvas(card_body, height=cover_h, bg=P["canvas_well"], bd=0, highlightthickness=0, cursor="hand2")
        canvas.pack(fill="x")
        photo = self._load_cover_image(game.get("cover_path", ""), max(card_w, 180), cover_h)
        span = max(card_w, 420)
        cover_img_id: int | None = None
        poly1_id: int | None = None
        poly2_id: int | None = None
        if photo is not None:
            self._image_cache.append(photo)
            cover_img_id = canvas.create_image(card_w // 2, cover_h // 2, image=photo, anchor="center")
        else:
            poly1_id = canvas.create_polygon(span * 0.38, cover_h, span * 0.68, 0, span, 0, span, cover_h, fill=P["surface"], outline="")
            poly2_id = canvas.create_polygon(span * 0.72, cover_h, span * 0.94, 0, span, 0, span, cover_h, fill=P["surface_alt"], outline="")
            canvas.create_text(
                18,
                cover_h - 16,
                text=_make_initials(game["name"]),
                fill=P["text_muted"],
                font=(FONT_UI, 22, "bold"),
                anchor="sw",
            )
        sep_id = canvas.create_line(0, cover_h - 1, span, cover_h - 1, fill=P["border"], width=1)

        src_text = SOURCE_LABELS.get(game.get("source", "manual"), "GAME")
        pill_w = max(44, len(src_text) * 6 + 16)
        draw_rounded_rect(canvas, 10, 10, 10 + pill_w, 29, 6, fill=P["overlay_chip"], outline=P["overlay_chip_border"], width=1, tags=("src_pill",))
        canvas.create_text(10 + pill_w / 2.0, 19.5, text=src_text, fill=P["text"], font=(FONT_MONO, 7, "bold"), tags=("src_pill",))

        def draw_star_pill(w_px: int) -> None:
            canvas.delete("fav_star")
            bg_s = P["surface_hover"] if star_hovered[0] else P["overlay_chip"]
            bd_s = P["border_hover"] if star_hovered[0] else P["overlay_chip_border"]
            draw_rounded_rect(canvas, w_px - 36, 10, w_px - 10, 36, 7, fill=bg_s, outline=bd_s, width=1, tags=("fav_star",))
            draw_icon(
                canvas,
                "star" if is_fav else "star_outline",
                w_px - 23.0,
                23.0,
                13,
                P["star"] if (is_fav or star_hovered[0]) else P["star_inactive"],
                stroke=1.35,
                tags=("fav_star",),
            )

        draw_star_pill(card_w)
        draw_top_corner_masks(canvas, card_w, 11, P["bg"], tag="corner_mask", border_color=card_border[0], arc_tag="corner_arc")

        def on_canvas_resize(event: tk.Event[Any]) -> None:
            w = max(80, int(event.width))
            last_w[0] = w
            if cover_img_id is not None:
                canvas.coords(cover_img_id, w // 2, cover_h // 2)
            else:
                canvas.coords(poly1_id, w * 0.38, cover_h, w * 0.68, 0, w, 0, w, cover_h)
                canvas.coords(poly2_id, w * 0.72, cover_h, w * 0.94, 0, w, 0, w, cover_h)
            canvas.coords(sep_id, 0, cover_h - 1, w, cover_h - 1)
            draw_star_pill(w)
            draw_top_corner_masks(canvas, w, 11, P["bg"], tag="corner_mask", border_color=card_border[0], arc_tag="corner_arc")
            canvas.tag_raise("src_pill")
            canvas.tag_raise("fav_star")
            canvas.tag_raise("corner_mask")
            canvas.tag_raise("corner_arc")

        def on_star_enter(_event: tk.Event[Any]) -> None:
            star_hovered[0] = True
            draw_star_pill(last_w[0])
            canvas.tag_raise("fav_star")

        def on_star_leave(_event: tk.Event[Any]) -> None:
            star_hovered[0] = False
            draw_star_pill(last_w[0])
            canvas.tag_raise("fav_star")

        def on_cover_dblclick(event: tk.Event[Any]) -> None:
            ex = int(getattr(event, "x", 0))
            ey = int(getattr(event, "y", 0))
            if ex >= last_w[0] - 40 and ey <= 40:
                return
            self._trigger_game_launch(gid)

        canvas.bind("<Configure>", on_canvas_resize)
        canvas.bind("<Double-Button-1>", on_cover_dblclick)
        canvas.tag_bind("fav_star", "<Button-1>", lambda _e, g=gid: (self._toggle_favorite(g), "break")[1])
        canvas.tag_bind("fav_star", "<Enter>", on_star_enter)
        canvas.tag_bind("fav_star", "<Leave>", on_star_leave)

        info = tk.Frame(card_body, bg=P["surface"], padx=14, pady=12)
        info.pack(fill="both", expand=True)

        title_limit = max(16, int((card_w - 28) / 7.4))
        tk.Label(info, text=_truncate(game["name"], title_limit), bg=P["surface"], fg=P["text"], font=(FONT_UI, 10, "bold"), anchor="w").pack(fill="x")

        cfg_row = tk.Frame(info, bg=P["surface"])
        cfg_row.pack(fill="x", pady=(6, 5))
        pill_limit = max(14, title_limit - 3)
        self._make_config_status_pill(cfg_row, gid, game.get("default_config", ""), max_chars=pill_limit).pack(side="left")

        plays = int(game.get("play_count", 0))
        play_sec = int(game.get("play_seconds", 0))
        meta_text = f"Запусков: {plays}  ·  {_format_playtime(play_sec)}" if plays > 0 else "Ещё не запускалась"
        tk.Label(info, text=meta_text, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w").pack(fill="x", pady=(0, 12))

        actions = tk.Frame(info, bg=P["surface"])
        actions.pack(fill="x", side="bottom")
        make_button(
            actions,
            "Запустить",
            lambda g=gid: self._trigger_game_launch(g),
            variant="primary",
            padx=10,
            pady=6,
            font_size=9,
            bold=True,
            radius=8,
            outer_bg=P["surface"],
            icon="play",
            icon_size=9,
            icon_gap=6,
        ).pack(side="left", fill="x", expand=True)
        more_btn = make_button(
            actions,
            "",
            lambda: None,
            variant="secondary",
            padx=0,
            pady=0,
            radius=8,
            min_width=34,
            min_height=32,
            outer_bg=P["surface"],
            icon="more",
            icon_size=13,
        )
        more_btn.configure(command=lambda g=gid, b=more_btn: self._show_card_menu_at_widget(g, b))
        more_btn.pack(side="left", padx=(6, 0))

        def on_enter(_event: tk.Event[Any]) -> None:
            card_border[0] = P["border_hover"]
            card.set_border_color(P["border_hover"])
            canvas.itemconfigure("corner_arc", fill=P["border_hover"])

        def on_leave(_event: tk.Event[Any]) -> None:
            px, py = card.winfo_pointerxy()
            target = card.winfo_containing(px, py)
            if not is_descendant(target, card):
                card_border[0] = P["border"]
                card.set_border_color(P["border"])
                canvas.itemconfigure("corner_arc", fill=P["border"])

        bind_recursive(card, "<Enter>", on_enter)
        bind_recursive(card, "<Leave>", on_leave)
        bind_recursive(card, "<Button-3>", lambda e, g=gid: self._show_card_context_menu(g, e.x_root, e.y_root))
        if sys.platform == "darwin":
            bind_recursive(card, "<Button-2>", lambda e, g=gid: self._show_card_context_menu(g, e.x_root, e.y_root))
        return card

    def _toggle_favorite(self, game_id: int) -> None:
        self.db.toggle_favorite(game_id)
        self._render_games_grid(force=True)

    def _show_card_menu_at_widget(self, game_id: int, widget: tk.Widget) -> None:
        self._show_card_context_menu(game_id, widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height() + 2)

    def _show_card_context_menu(self, game_id: int, x: int, y: int) -> None:
        game = self.db.get_game(game_id)
        if not game:
            return
        config_names = self.vconf.list_names()
        menu_opts = {
            "tearoff": 0,
            "bg": P["surface_alt"],
            "fg": P["text"],
            "activebackground": P["surface_hover"],
            "activeforeground": P["text"],
            "bd": 1,
            "relief": "solid",
            "font": (FONT_UI, 9),
        }
        menu = tk.Menu(self, **menu_opts)
        menu.add_command(label="Запустить с выбором конфига...", command=lambda: self._open_launch_picker(game_id))
        if game.get("default_config"):
            def_cfg = game["default_config"]
            menu.add_command(label=f"Запустить ({def_cfg}{CONFIG_EXT})", command=lambda: self._start_game_with_config(game_id, def_cfg))
        menu.add_command(label="Запустить без конфига", command=lambda: self._start_game_with_config(game_id, ""))

        run_sub = tk.Menu(menu, **menu_opts)
        if config_names:
            for cname in config_names:
                run_sub.add_command(label=f"{cname}{CONFIG_EXT}", command=lambda n=cname: self._start_game_with_config(game_id, n))
        else:
            run_sub.add_command(label="Нет конфигов", state="disabled")
        menu.add_cascade(label="Запустить с конфигом", menu=run_sub)

        menu.add_separator()
        default_sub = tk.Menu(menu, **menu_opts)
        current_var = tk.StringVar(value=game.get("default_config", ""))
        default_sub.add_radiobutton(label="Не назначен", variable=current_var, value="", command=lambda: self._assign_default_config(game_id, ""))
        for cname in config_names:
            default_sub.add_radiobutton(label=f"{cname}{CONFIG_EXT}", variable=current_var, value=cname, command=lambda n=cname: self._assign_default_config(game_id, n))
        menu.add_cascade(label="Основной конфиг", menu=default_sub)

        has_cover = is_cover_displayable(str(game.get("cover_path", "")))
        cover_cmd_label = "Быстро обновить обложку" if has_cover else "Найти обложку автоматически"
        menu.add_command(label="Подобрать обложку...", command=lambda: self._open_cover_picker(game_id))
        menu.add_command(label=cover_cmd_label, command=lambda: self._fetch_single_cover(game_id))
        menu.add_command(label="Редактировать карточку", command=lambda: self._open_edit_game(game_id))
        menu.add_command(label="Убрать из избранного" if game.get("favorite") else "Добавить в избранное", command=lambda: self._toggle_favorite(game_id))
        menu.add_command(label="Открыть папку игры", command=lambda: open_path_in_explorer(Path(game["exe_path"])))
        menu.add_separator()
        menu.add_command(label="Удалить из библиотеки", command=lambda: self._delete_game(game_id))

        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _assign_default_config(self, game_id: int, config_name: str) -> None:
        self.db.set_game_default_config(game_id, config_name)
        self._render_games_grid(force=True)

    def _trigger_game_launch(self, game_id: int) -> None:
        game = self.db.get_game(game_id)
        if not game:
            return
        if self.launcher.is_running():
            messagebox.showwarning(APP_NAME, "Сначала завершите текущую активную сессию.", parent=self)
            return
        mode = game.get("ask_on_launch", "inherit")
        global_ask = self.db.get_bool_setting("ask_config_on_launch", True)
        should_ask = True if mode == "always" else (False if mode == "never" else global_ask)
        if should_ask:
            self._open_launch_picker(game_id)
        else:
            chosen = game.get("default_config") or self.db.get_setting("default_global_config", "")
            self._start_game_with_config(game_id, chosen)

    def _open_launch_picker(self, game_id: int) -> None:
        game = self.db.get_game(game_id)
        if not game:
            return
        if self.launcher.is_running():
            messagebox.showwarning(APP_NAME, "Сначала завершите текущую активную сессию.", parent=self)
            return
        dlg = LaunchConfigDialog(self, game, self.vconf, self.db.get_setting("default_global_config", ""))
        self.wait_window(dlg)
        if dlg.result is None:
            return
        chosen_cfg, save_default, dont_ask = dlg.result
        updates: dict[str, Any] = {}
        if save_default:
            updates["default_config"] = chosen_cfg
        if dont_ask:
            updates["ask_on_launch"] = "never"
        if updates:
            self.db.update_game(game_id, updates)
            self._render_games_grid(force=True)
        self._start_game_with_config(game_id, chosen_cfg)

    def _start_game_with_config(self, game_id: int, config_name: str) -> None:
        if self._editor_dirty and self._current_cfg_name and config_name and self._current_cfg_name.lower() == config_name.lower():
            ans = messagebox.askyesnocancel(
                APP_NAME,
                f"В открытом конфиге «{self._current_cfg_name}{CONFIG_EXT}» есть несохранённые правки. Сохранить перед запуском игры?",
                parent=self,
            )
            if ans is None:
                return
            if ans and not self._save_current_config():
                return
        game = self.db.get_game(game_id)
        if not game:
            return
        exe = Path(game["exe_path"])
        if not exe.is_file():
            messagebox.showerror(APP_NAME, f"Файл игры не найден:\n{exe}", parent=self)
            return
        self._session_logs = []
        try:
            self.launcher.launch_game(
                game=game,
                config_name=config_name,
                on_log=self._on_launcher_log,
                on_state=self._on_launcher_state,
                blocking=False,
            )
            if self.db.get_bool_setting("minimize_on_launch", True):
                self.after(900, self.iconify)
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _start_standalone_config(self, config_name: str) -> None:
        if self.launcher.is_running():
            messagebox.showwarning(APP_NAME, "Сначала завершите текущую активную сессию.", parent=self)
            return
        self._session_logs = []
        try:
            self.launcher.apply_standalone_config(
                config_name=config_name,
                on_log=self._on_launcher_log,
                on_state=self._on_launcher_state,
                blocking=False,
            )
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _on_launcher_log(self, level: str, message: str) -> None:
        line = f"[{datetime.now().strftime('%H:%M:%S')}] [{level}] {message}"
        self.after(0, lambda: self._append_session_log(line))

    def _append_session_log(self, line: str) -> None:
        self._session_logs.append(line)
        if self._active_log_dialog and self._active_log_dialog.winfo_exists():
            self._active_log_dialog.append_line(line)

    def _on_launcher_state(self, session: ActiveSession | None) -> None:
        self.after(0, lambda: self._update_session_banner(session))

    def _update_session_banner(self, session: ActiveSession | None) -> None:
        self.covers.set_paused(session is not None and self.db.get_bool_setting("covers_pause_in_game", True))
        if session is not None:
            cfg = f"{session.config_name}{CONFIG_EXT}" if session.config_name else "без конфига"
            self.session_title_lbl.configure(text=f"●  Активно: {session.title}  —  {cfg}")
            self.session_banner.pack(fill="x", before=self.view_host)
            self._tick_session_timer()
        else:
            self.session_banner.pack_forget()
            if self.state() == "iconic":
                self.deiconify()
            self.after(200, self._sync_display_bounds_now)
            self._render_games_grid(force=True)
            if self._active_nav == "history":
                self._refresh_history()
            elif self._active_nav == "monitor":
                self._refresh_monitor_view()
            self._refresh_sidebar_meta()

    def _tick_session_timer(self) -> None:
        session = self.launcher.active_session
        if session is None:
            return
        elapsed = int(time.monotonic() - session.started_monotonic)
        self.session_timer_lbl.set_badge(_format_timer(elapsed))
        self.after(1000, self._tick_session_timer)

    def _open_session_log(self) -> None:
        if self._active_log_dialog and self._active_log_dialog.winfo_exists():
            self._active_log_dialog.lift()
            return
        self._active_log_dialog = LogDialog(self, "Журнал текущей сессии", list(self._session_logs))

    def _open_add_game(self) -> None:
        dlg = GameEditorDialog(self, self.vconf.list_names())
        self.wait_window(dlg)
        if not dlg.result:
            return
        try:
            new_id = self.db.add_game(dlg.result)
            self._render_games_grid(force=True)
            self._refresh_sidebar_meta()
            chosen_cov = str(dlg.result.get("cover_path", "")).strip()
            if chosen_cov and not is_cover_displayable(chosen_cov) and Path(chosen_cov).is_file():
                threading.Thread(target=self.covers.import_local_cover, args=(new_id, chosen_cov), daemon=True).start()
            elif not chosen_cov and self.covers.enabled:
                self.covers.enqueue_game(new_id)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _open_edit_game(self, game_id: int) -> None:
        game = self.db.get_game(game_id)
        if not game:
            return
        dlg = GameEditorDialog(self, self.vconf.list_names(), game=game)
        self.wait_window(dlg)
        if dlg.deleted:
            self.db.delete_game(game_id)
        elif dlg.result:
            meta_changed = (
                dlg.result.get("name", "").strip() != str(game.get("name", "")).strip()
                or dlg.result.get("app_id", "").strip() != str(game.get("app_id", "")).strip()
            )
            old_cov = str(game.get("cover_path", "")).strip()
            chosen_cov = str(dlg.result.get("cover_path", "")).strip()
            self.db.update_game(game_id, dlg.result)
            if chosen_cov != old_cov:
                self._invalidate_cover_cache_path(old_cov)
                self._invalidate_cover_cache_path(chosen_cov)
            if chosen_cov and not is_cover_displayable(chosen_cov) and Path(chosen_cov).is_file():
                threading.Thread(target=self.covers.import_local_cover, args=(game_id, chosen_cov), daemon=True).start()
            elif not chosen_cov and meta_changed and self.covers.enabled:
                self.covers.enqueue_game(game_id, force=True)
        else:
            return
        self._render_games_grid(force=True)
        self._refresh_sidebar_meta()

    def _delete_game(self, game_id: int) -> None:
        game = self.db.get_game(game_id)
        if not game:
            return
        if messagebox.askyesno(APP_NAME, f"Удалить «{game['name']}» из библиотеки?", parent=self):
            self.db.delete_game(game_id)
            self._render_games_grid(force=True)
            self._refresh_sidebar_meta()

    def _open_scan_dialog(self) -> None:
        raw_dirs = self.db.get_setting("custom_scan_dirs", "")
        custom_dirs = [p.strip() for p in raw_dirs.splitlines() if p.strip()]
        existing = {g["exe_path"] for g in self.db.list_games()}
        dlg = ScanDialog(self, custom_dirs, existing)
        self.wait_window(dlg)
        if not dlg.selected_games:
            return
        added_ids: list[int] = []
        for item in dlg.selected_games:
            try:
                added_ids.append(self.db.add_game(item.to_dict()))
            except ValueError:
                continue
        self._render_games_grid(force=True)
        self._refresh_sidebar_meta()
        if added_ids and self.covers.enabled:
            for gid in added_ids:
                self.covers.enqueue_game(gid)

    def _enqueue_missing_covers_deferred(self) -> None:
        if not self._closing and self.covers.enabled:
            self.covers.enqueue_missing()

    def _invalidate_cover_cache_path(self, path_str: str) -> None:
        if not path_str:
            self._cover_cache.clear()
            return
        target = str(Path(path_str))
        stale = [k for k in self._cover_cache if k[0] == target]
        for key in stale:
            self._cover_cache.pop(key, None)

    def _on_cover_ready(self, _game_id: int, saved_path: str) -> None:
        if self._closing:
            return
        try:
            self.after(0, lambda p=saved_path: self._handle_cover_ready_ui(p))
        except (RuntimeError, tk.TclError):
            return

    def _handle_cover_ready_ui(self, saved_path: str) -> None:
        if self._closing:
            return
        self._invalidate_cover_cache_path(saved_path)
        if self._active_nav == "library":
            if self._cover_refresh_job is not None:
                try:
                    self.after_cancel(self._cover_refresh_job)
                except tk.TclError:
                    pass
            self._cover_refresh_job = self.after(180, lambda: self._render_games_grid(force=True))
        elif self._active_nav == "settings":
            self._refresh_cover_stats_label()

    def _open_cover_picker(self, game_id: int) -> None:
        game = self.db.get_game(game_id)
        if not game:
            return
        dlg = CoverPickerDialog(self, game, self.covers)
        self.wait_window(dlg)
        if dlg.saved_path:
            self._invalidate_cover_cache_path(dlg.saved_path)
            self._render_games_grid(force=True)
            if self._active_nav == "settings":
                self._refresh_cover_stats_label()

    def _fetch_single_cover(self, game_id: int) -> None:
        game = self.db.get_game(game_id)
        if not game:
            return
        allow_offline_override = False
        if not self.covers.enabled:
            if not messagebox.askyesno(
                APP_NAME,
                "Автоматическая загрузка обложек отключена в настройках.\nЗагрузить обложку только для этой игры?",
                parent=self,
            ):
                return
            allow_offline_override = True
        title = str(game.get("name", "Игра"))

        def on_done(_gid: int, _path: str, found: bool) -> None:
            if self._closing or found:
                return
            try:
                self.after(
                    0,
                    lambda: messagebox.showinfo(
                        APP_NAME,
                        f"Обложку для «{title}» не удалось найти в сети.\nВы можете указать изображение вручную в карточке игры или задать Steam App ID.",
                        parent=self,
                    ),
                )
            except (RuntimeError, tk.TclError):
                pass

        self.covers.enqueue_game(game_id, force=True, allow_when_disabled=allow_offline_override, on_done=on_done)

    def _build_configs_view(self) -> None:
        frame = tk.Frame(self.view_host, bg=P["bg"])
        self._views["configs"] = frame

        self.cfg_compact_bar = tk.Frame(frame, bg=P["sidebar"], padx=12, pady=8)
        cc_row = tk.Frame(self.cfg_compact_bar, bg=P["sidebar"])
        cc_row.pack(fill="x", pady=(0, 6))
        tk.Label(cc_row, text=f"Профиль {CONFIG_EXT}:", bg=P["sidebar"], fg=P["text_secondary"], font=(FONT_UI, 8, "bold")).pack(side="left", padx=(0, 8))
        self.cfg_compact_combo = ttk.Combobox(cc_row, textvariable=self._cfg_compact_var, state="readonly", style="Dark.TCombobox")
        self.cfg_compact_combo.pack(side="left", fill="x", expand=True)
        self.cfg_compact_combo.bind("<<ComboboxSelected>>", self._on_compact_config_pick)
        self.cfg_compact_btns = WrapFrame(self.cfg_compact_bar, bg=P["sidebar"], hgap=5, vgap=4)
        self.cfg_compact_btns.pack(fill="x")
        self.cfg_compact_btns.add_item(make_button(self.cfg_compact_btns, "+ Новый", self._new_config, variant="primary", padx=9, pady=4, font_size=8))
        self.preset_btn_compact = make_button(self.cfg_compact_btns, "Шаблон ▾", self._show_preset_menu, variant="secondary", padx=8, pady=4, font_size=8)
        self.cfg_compact_btns.add_item(self.preset_btn_compact)
        self.cfg_compact_btns.add_item(make_button(self.cfg_compact_btns, "Импорт", self._import_config, variant="secondary", padx=8, pady=4, font_size=8))
        self.cfg_compact_btns.add_item(make_button(self.cfg_compact_btns, "Обновить", lambda: self._refresh_config_list(keep_selection=True, reload_disk=True), variant="secondary", padx=8, pady=4, font_size=8))
        self.cfg_compact_div = tk.Frame(frame, bg=P["border"], height=1)

        split = tk.Frame(frame, bg=P["bg"])
        split.pack(fill="both", expand=True)
        self.cfg_split = split

        left = tk.Frame(split, bg=P["sidebar"], width=236)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.cfg_left = left
        self.cfg_left_div = tk.Frame(split, bg=P["border"], width=1)
        self.cfg_left_div.pack(side="left", fill="y")

        left_top = tk.Frame(left, bg=P["sidebar"], padx=14, pady=18)
        left_top.pack(fill="x")
        tk.Label(left_top, text=f"Профили {CONFIG_EXT}", bg=P["sidebar"], fg=P["text"], font=(FONT_UI, 12, "bold"), anchor="w").pack(fill="x", pady=(0, 10))

        btn_row = tk.Frame(left_top, bg=P["sidebar"])
        btn_row.pack(fill="x", pady=(0, 6))
        make_button(btn_row, "+ Новый", self._new_config, variant="primary", padx=10, pady=6, font_size=8).pack(side="left", fill="x", expand=True)
        self.preset_btn = make_button(btn_row, "Шаблон ▾", self._show_preset_menu, variant="secondary", padx=9, pady=6, font_size=8)
        self.preset_btn.pack(side="left", padx=(6, 0))

        btn_row2 = tk.Frame(left_top, bg=P["sidebar"])
        btn_row2.pack(fill="x", pady=(0, 10))
        make_button(btn_row2, "Импорт", self._import_config, variant="secondary", padx=8, pady=5, font_size=8).pack(side="left", fill="x", expand=True)
        make_button(btn_row2, "Обновить", lambda: self._refresh_config_list(keep_selection=True, reload_disk=True), variant="secondary", padx=8, pady=5, font_size=8).pack(side="left", fill="x", expand=True, padx=(6, 0))

        RoundedEntry(
            left_top,
            textvariable=self._cfg_search_var,
            font_tuple=(FONT_UI, 9),
            radius=8,
            outer_bg=P["sidebar"],
            leading_icon="search",
            placeholder="Поиск профилей...",
            clearable=True,
            height=32,
        ).pack(fill="x")
        self._cfg_search_var.trace_add("write", lambda *_: self._refresh_config_list(keep_selection=True))

        list_wrap = tk.Frame(left, bg=P["sidebar"], padx=10)
        list_wrap.pack(fill="both", expand=True, pady=(0, 12))
        self.cfg_listbox = tk.Listbox(
            list_wrap,
            exportselection=False,
            bg=P["sidebar"],
            fg=P["text_secondary"],
            selectbackground=P["surface_alt"],
            selectforeground=P["text"],
            activestyle="none",
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=(FONT_UI, 9),
        )
        self.cfg_listbox.pack(fill="both", expand=True)
        self.cfg_listbox.bind("<<ListboxSelect>>", self._on_config_select)

        right = tk.Frame(split, bg=P["bg"])
        right.pack(side="left", fill="both", expand=True)
        self.cfg_right = right

        topbar = tk.Frame(right, bg=P["bg"], padx=20, pady=14)
        topbar.pack(fill="x")
        self.cfg_topbar = topbar

        name_group = tk.Frame(topbar, bg=P["bg"])
        self.cfg_name_group = name_group
        name_wrap = RoundedEntry(
            name_group,
            textvariable=self._cfg_name_var,
            width=20,
            font_tuple=(FONT_UI, 10, "bold"),
            radius=8,
            suffix_text=CONFIG_EXT,
            suffix_fg=P["text_muted"],
            outer_bg=P["bg"],
        )
        name_wrap.pack(side="left", fill="x", expand=True)
        self.cfg_name_entry = name_wrap.entry
        self._cfg_name_var.trace_add("write", lambda *_: self._on_cfg_name_changed())

        self.dirty_lbl = tk.Label(name_group, text="", bg=P["bg"], fg=P["accent_bright"], font=(FONT_UI, 11, "bold"))
        self.dirty_lbl.pack(side="left", padx=(6, 0))

        seg = RoundedCard(topbar, fill=P["surface"], border=P["border_strong"], radius=11, inner_padx=3, inner_pady=3, outer_bg=P["bg"])
        self.cfg_seg = seg
        self.mode_visual_btn = make_button(seg.body, "Визуальный", lambda: self._set_editor_mode("visual"), variant="ghost", padx=11, pady=4, font_size=8, radius=8, outer_bg=P["surface"])
        self.mode_visual_btn.pack(side="left", padx=(0, 2))
        self.mode_text_btn = make_button(seg.body, "Строчками", lambda: self._set_editor_mode("text"), variant="ghost", padx=11, pady=4, font_size=8, radius=8, outer_bg=P["surface"])
        self.mode_text_btn.pack(side="left")

        actions_g = tk.Frame(topbar, bg=P["bg"])
        self.cfg_actions_group = actions_g
        make_button(actions_g, "Сохранить", self._save_current_config, variant="primary", padx=12, pady=5, font_size=8).pack(side="left", padx=(0, 5))
        make_button(actions_g, "Блокнот", self._open_config_notepad, variant="secondary", padx=10, pady=5, font_size=8).pack(side="left", padx=(0, 5))
        self.cfg_more_btn = make_button(actions_g, "Ещё ▾", self._show_config_more_menu, variant="secondary", padx=9, pady=5, font_size=8)
        self.cfg_more_btn.pack(side="left")

        tk.Frame(right, bg=P["border"], height=1).pack(fill="x")

        self.editor_host = tk.Frame(right, bg=P["bg"])
        self.editor_host.pack(fill="both", expand=True)

        self._init_field_vars()
        self.visual_panel = self._build_visual_editor(self.editor_host)
        self.text_panel = self._build_text_editor(self.editor_host)

        statusbar = tk.Frame(right, bg=P["surface"], padx=20, pady=8, highlightthickness=1, highlightbackground=P["border"])
        statusbar.pack(fill="x", side="bottom")
        self.cfg_status_lbl = tk.Label(statusbar, text="", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8), anchor="w")
        self.cfg_status_lbl.pack(side="left", fill="x", expand=True)
        self.cfg_path_lbl = tk.Label(statusbar, text="", bg=P["surface"], fg=P["text_muted"], font=(FONT_MONO, 8), anchor="e")
        self.cfg_path_lbl.pack(side="right")

        self._set_editor_mode("visual", convert=False)

    def _init_field_vars(self) -> None:
        for spec in FIELD_SPECS:
            if spec.kind == "bool":
                var: tk.Variable = tk.BooleanVar(value=bool(spec.default))
            elif spec.kind == "choice":
                to_label = {k: v for k, v in spec.choices}
                to_key = {v: k for k, v in spec.choices}
                self._choice_maps[spec.key] = (to_label, to_key)
                var = tk.StringVar(value=to_label[spec.default])
            elif spec.kind == "float":
                var = tk.DoubleVar(value=float(spec.default))
            else:
                var = tk.StringVar(value=str(spec.default))
            var.trace_add("write", lambda *_args, k=spec.key: self._on_field_var_change(k))
            self._field_vars[spec.key] = var

    def _on_field_var_change(self, key: str) -> None:
        if self._syncing_editor:
            return
        self._mark_config_dirty()
        if key in ("gamma", "brightness", "contrast", "red_gain", "green_gain", "blue_gain", "digital_vibrance"):
            self._update_slider_readout(key)
            self._draw_gamma_preview()
        elif key == "fps_limit":
            self._sync_fps_chips()
        elif key == "kill_processes":
            self._sync_app_chips()
        elif key == "cpu_affinity":
            self._sync_affinity_entry()
        elif key == "scaling_mode":
            self._sync_scaling_ui()
        elif key in ("resolution_width", "resolution_height"):
            self._sync_res_preset_label()
        elif key.startswith("crosshair_"):
            if self._crosshair_tab is not None:
                self._crosshair_tab.redraw_preview()
            self._sync_live_preview()
        elif key.startswith("overlay_"):
            if self._overlay_tab is not None:
                self._overlay_tab.redraw_preview()
            self._sync_live_preview()
        self._update_visual_status()

    def _collect_visual_values(self) -> dict[str, Any]:
        raw: dict[str, Any] = {}
        for spec in FIELD_SPECS:
            var = self._field_vars[spec.key]
            if spec.kind == "choice":
                _, to_key = self._choice_maps[spec.key]
                raw[spec.key] = to_key.get(str(var.get()), spec.default)
            elif spec.kind == "bool":
                raw[spec.key] = bool(var.get())
            elif spec.kind == "float":
                try:
                    raw[spec.key] = round(float(var.get()), 2)
                except (ValueError, tk.TclError):
                    raw[spec.key] = spec.default
            elif spec.kind == "int":
                raw[spec.key] = str(var.get()).strip()
            else:
                raw[spec.key] = str(var.get())
        return coerce_values(raw)

    def _apply_visual_values(self, values: dict[str, Any]) -> None:
        normalized = coerce_values(values)
        self._syncing_editor = True
        try:
            for spec in FIELD_SPECS:
                var = self._field_vars[spec.key]
                val = normalized[spec.key]
                if spec.kind == "choice":
                    to_label, _ = self._choice_maps[spec.key]
                    var.set(to_label.get(val, to_label[spec.default]))
                elif spec.kind == "bool":
                    var.set(bool(val))
                elif spec.kind == "float":
                    var.set(float(val))
                else:
                    var.set(str(val))
            for key in self._slider_readouts:
                self._update_slider_readout(key)
            self._sync_fps_chips()
            self._sync_app_chips()
            self._sync_affinity_entry()
            self._sync_scaling_ui()
            self._sync_res_preset_label()
            self._draw_gamma_preview()
        finally:
            self._syncing_editor = False
        if self._crosshair_tab is not None:
            self._crosshair_tab.refresh()
        if self._macros_tab is not None:
            self._macros_tab.refresh()
        if self._overlay_tab is not None:
            self._overlay_tab.refresh()
        self._sync_live_preview()
        self._update_visual_status()

    def _build_section_card(self, parent: tk.Misc, title: str, subtitle: str = "") -> tk.Frame:
        shell = RoundedCard(parent, fill=P["surface"], border=P["border"], radius=12, inner_padx=16, inner_pady=13, outer_bg=P["bg"])
        shell.pack(fill="x", padx=10, pady=(10, 0))
        card = shell.body
        title_lbl = tk.Label(card, text=title, bg=P["surface"], fg=P["text"], font=(FONT_UI, 10, "bold"), anchor="w", justify="left")
        title_lbl.pack(fill="x")
        bind_dynamic_wrap(title_lbl, card, margin=24, min_width=130)
        if subtitle:
            sub_lbl = tk.Label(card, text=subtitle, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
            sub_lbl.pack(fill="x", pady=(2, 10))
            bind_dynamic_wrap(sub_lbl, card, margin=24, min_width=130)
        else:
            tk.Frame(card, bg=P["surface"], height=8).pack()
        return card

    def _add_toggle_row(self, parent: tk.Misc, key: str) -> None:
        spec = FIELD_MAP[key]
        row = tk.Frame(parent, bg=P["surface"], pady=5)
        row.pack(fill="x")
        left = tk.Frame(row, bg=P["surface"])
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        title_lbl = tk.Label(left, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w", justify="left", cursor="hand2")
        title_lbl.pack(fill="x")
        bind_dynamic_wrap(title_lbl, left, margin=10, min_width=120)
        if spec.description:
            desc_lbl = tk.Label(left, text=spec.description, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
            desc_lbl.pack(fill="x", pady=(1, 0))
            bind_dynamic_wrap(desc_lbl, left, margin=10, min_width=120)
        sw = ToggleSwitch(row, self._field_vars[key], outer_bg=P["surface"])
        sw.pack(side="right", anchor="center")
        title_lbl.bind("<Button-1>", lambda _e, s=sw: s.toggle())

    def _add_choice_row(self, parent: tk.Misc, key: str, width: int = 22) -> None:
        spec = FIELD_MAP[key]
        row = tk.Frame(parent, bg=P["surface"], pady=5)
        row.pack(fill="x")
        left = tk.Frame(row, bg=P["surface"])
        title_lbl = tk.Label(left, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w", justify="left")
        title_lbl.pack(fill="x")
        bind_dynamic_wrap(title_lbl, left, margin=8, min_width=110)
        if spec.description:
            desc_lbl = tk.Label(left, text=spec.description, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
            desc_lbl.pack(fill="x")
            bind_dynamic_wrap(desc_lbl, left, margin=8, min_width=110)
        labels = [c[1] for c in spec.choices]
        combo = ttk.Combobox(row, textvariable=self._field_vars[key], values=labels, state="readonly", width=min(width, 22), style="Dark.TCombobox")
        self._choice_rows.append((row, left, combo))

    def _add_entry_field(self, parent: tk.Misc, key: str, mono: bool = False) -> tk.Entry:
        spec = FIELD_MAP[key]
        block = tk.Frame(parent, bg=P["surface"], pady=5)
        block.pack(fill="x")
        title_lbl = tk.Label(block, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w", justify="left")
        title_lbl.pack(fill="x")
        bind_dynamic_wrap(title_lbl, block, margin=8, min_width=120)
        if spec.description:
            desc_lbl = tk.Label(block, text=spec.description, bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
            desc_lbl.pack(fill="x", pady=(1, 4))
            bind_dynamic_wrap(desc_lbl, block, margin=8, min_width=120)
        else:
            tk.Frame(block, bg=P["surface"], height=4).pack()
        box = RoundedEntry(
            block,
            textvariable=self._field_vars[key],
            font_tuple=(FONT_MONO if mono else FONT_UI, 9),
            radius=9,
            outer_bg=P["surface"],
        )
        box.pack(fill="x")
        return box.entry

    def _add_slider_row(self, parent: tk.Misc, key: str, from_: float, to: float, resolution: float) -> None:
        spec = FIELD_MAP[key]
        row = tk.Frame(parent, bg=P["surface"], pady=4)
        row.pack(fill="x")
        lbl = tk.Label(row, text=spec.label, bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), width=20, anchor="w")
        lbl.pack(side="left")
        self._slider_labels.append(lbl)
        SmoothSlider(
            row,
            variable=self._field_vars[key],
            from_=from_,
            to=to,
            resolution=resolution,
            width=100,
            height=24,
            outer_bg=P["surface"],
        ).pack(side="left", fill="x", expand=True, padx=(4, 10))
        readout = tk.Label(row, text="", bg=P["surface_alt"], fg=P["text"], font=(FONT_MONO, 9), width=6, pady=2)
        readout.pack(side="right")
        self._slider_readouts[key] = readout
        self._update_slider_readout(key)

    def _update_slider_readout(self, key: str) -> None:
        lbl = self._slider_readouts.get(key)
        if not lbl:
            return
        spec = FIELD_MAP[key]
        raw = self._field_vars[key].get()
        if spec.kind == "float":
            try:
                lbl.configure(text=f"{float(raw):.2f}")
            except (ValueError, TypeError):
                lbl.configure(text=f"{spec.default:.2f}")
        elif key == "digital_vibrance":
            lbl.configure(text=f"{raw}%")
        else:
            try:
                num = int(round(float(raw)))
                lbl.configure(text=f"+{num}" if num > 0 else str(num))
            except (ValueError, TypeError):
                lbl.configure(text="0")

    def _build_visual_editor(self, parent: tk.Misc) -> tk.Frame:
        panel = tk.Frame(parent, bg=P["bg"])

        meta_card = RoundedCard(panel, fill=P["surface"], border=P["border"], radius=13, inner_padx=14, inner_pady=9, outer_bg=P["bg"])
        meta_card.pack(fill="x", padx=18, pady=(12, 8))
        self.cfg_meta_card = meta_card
        meta_bar = meta_card.body
        self.cfg_meta_bar = meta_bar
        desc_g = tk.Frame(meta_bar, bg=P["surface"])
        self.cfg_desc_group = desc_g
        tk.Label(desc_g, text="Описание:", bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 9)).pack(side="left", padx=(0, 8))
        RoundedEntry(
            desc_g,
            textvariable=self._field_vars["description"],
            width=12,
            font_tuple=(FONT_UI, 9),
            radius=9,
            outer_bg=P["surface"],
        ).pack(side="left", fill="x", expand=True)
        cat_g = tk.Frame(meta_bar, bg=P["surface"])
        self.cfg_cat_group = cat_g
        tk.Label(cat_g, text="Категория:", bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 9)).pack(side="left", padx=(0, 8))
        cat_labels = [c[1] for c in FIELD_MAP["category"].choices]
        ttk.Combobox(cat_g, textvariable=self._field_vars["category"], values=cat_labels, state="readonly", width=16, style="Dark.TCombobox").pack(side="left")

        nb_shell = tk.Frame(panel, bg=P["bg"])
        nb_shell.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        self.cfg_notebook = nb_shell

        tab_bar = WrapFrame(nb_shell, bg=P["bg"], hgap=5, vgap=5)
        tab_bar.pack(fill="x", pady=(0, 8))
        self.cfg_tab_wrap = tab_bar

        tab_host = tk.Frame(nb_shell, bg=P["bg"])
        tab_host.pack(fill="both", expand=True)

        def register_tab(tab_key: str, tab_title: str) -> ScrollableFrame:
            sf = ScrollableFrame(tab_host, bg=P["bg"])
            t_btn = make_button(
                tab_bar,
                tab_title,
                lambda k=tab_key: self._select_cfg_tab(k),
                variant="chip",
                padx=13,
                pady=5,
                font_size=8,
                radius=99,
                outer_bg=P["bg"],
            )
            tab_bar.add_item(t_btn)
            self._cfg_tab_buttons[tab_key] = t_btn
            self._cfg_tab_frames[tab_key] = sf
            return sf

        t_display = register_tab("display", "Дисплей")

        c_res = self._build_section_card(t_display.inner, "Разрешение и частота", "Временное переключение режима монитора через WinAPI")
        self._add_toggle_row(c_res, "resolution_change")
        res_row = WrapFrame(c_res, bg=P["surface"], hgap=10, vgap=6)
        res_row.pack(fill="x", pady=6)
        g_pre = tk.Frame(res_row, bg=P["surface"])
        tk.Label(g_pre, text="Пресет:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9)).pack(side="left", padx=(0, 6))
        preset_names = ["Свой размер", *[p[0] for p in RESOLUTION_PRESETS]]
        preset_box = ttk.Combobox(g_pre, textvariable=self._res_preset_var, values=preset_names, state="readonly", width=19, style="Dark.TCombobox")
        preset_box.pack(side="left")
        preset_box.bind("<<ComboboxSelected>>", self._on_res_preset_picked)
        res_row.add_item(g_pre)

        g_w = tk.Frame(res_row, bg=P["surface"])
        tk.Label(g_w, text="Ш:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9)).pack(side="left")
        tk.Entry(g_w, textvariable=self._field_vars["resolution_width"], bg=P["input"], fg=P["text"], insertbackground=P["accent"], relief="flat", width=6, highlightthickness=1, highlightbackground=P["border_strong"], font=(FONT_MONO, 9)).pack(side="left", padx=(4, 0), ipady=4)
        res_row.add_item(g_w)

        g_h = tk.Frame(res_row, bg=P["surface"])
        tk.Label(g_h, text="В:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9)).pack(side="left")
        tk.Entry(g_h, textvariable=self._field_vars["resolution_height"], bg=P["input"], fg=P["text"], insertbackground=P["accent"], relief="flat", width=6, highlightthickness=1, highlightbackground=P["border_strong"], font=(FONT_MONO, 9)).pack(side="left", padx=(4, 0), ipady=4)
        res_row.add_item(g_h)

        g_hz = tk.Frame(res_row, bg=P["surface"])
        tk.Label(g_hz, text="Гц:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9)).pack(side="left")
        ttk.Combobox(g_hz, textvariable=self._field_vars["refresh_rate"], values=[str(h) for h in REFRESH_PRESETS], width=5, style="Dark.TCombobox").pack(side="left", padx=(4, 0))
        res_row.add_item(g_hz)
        self._add_toggle_row(c_res, "restore_display_on_exit")

        c_scale = self._build_section_card(
            t_display.inner,
            "Масштабирование экрана (NVIDIA / ноутбук iGPU)",
            "Выберите режим заполнения, пропорций или усиленный растяг для встройки Intel/AMD",
        )
        scale_split = tk.Frame(c_scale, bg=P["surface"])
        scale_split.pack(fill="x")
        self.scale_split = scale_split

        scale_left = tk.Frame(scale_split, bg=P["surface"])
        self.scale_left = scale_left

        chips_grid = tk.Frame(scale_left, bg=P["surface"])
        chips_grid.pack(fill="x", pady=(0, 10))
        self.scale_chips_grid = chips_grid
        for s_key, s_label in FIELD_MAP["scaling_mode"].choices:
            btn = make_button(
                chips_grid,
                s_label,
                lambda k=s_key: self._select_scaling_mode(k),
                variant="chip",
                padx=7,
                pady=6,
                font_size=8,
                radius=9,
                outer_bg=P["surface"],
            )
            self._scaling_chips[s_key] = btn

        self._add_choice_row(scale_left, "scaling_performer", width=20)
        override_cb = tk.Checkbutton(
            scale_left,
            text=" Замещать режим масштабирования, заданный для игр",
            variable=self._field_vars["override_scaling_mode"],
            bg=P["surface"],
            fg=P["text"],
            activebackground=P["surface"],
            activeforeground=P["text"],
            selectcolor=P["input"],
            font=(FONT_UI, 9),
            anchor="w",
            justify="left",
            cursor="hand2",
            pady=4,
        )
        override_cb.pack(fill="x", pady=(4, 0))
        bind_dynamic_wrap(override_cb, scale_left, margin=26, min_width=140)
        self._add_choice_row(scale_left, "igpu_stretch_mode", width=26)
        nearest_cb = tk.Checkbutton(
            scale_left,
            text=" Подбирать ближайшее доступное разрешение, если выбранное не поддерживается iGPU",
            variable=self._field_vars["igpu_nearest_res"],
            bg=P["surface"],
            fg=P["text"],
            activebackground=P["surface"],
            activeforeground=P["text"],
            selectcolor=P["input"],
            font=(FONT_UI, 9),
            anchor="w",
            justify="left",
            cursor="hand2",
            pady=4,
        )
        nearest_cb.pack(fill="x", pady=(2, 0))
        bind_dynamic_wrap(nearest_cb, scale_left, margin=26, min_width=140)

        igpu_btns = WrapFrame(scale_left, bg=P["surface"], hgap=6, vgap=6)
        igpu_btns.pack(fill="x", pady=(6, 2))
        igpu_btns.add_item(make_button(igpu_btns, "Для встройки 4:3", self._apply_igpu_stretch_quick, variant="secondary", padx=10, pady=4, font_size=8))
        igpu_btns.add_item(make_button(igpu_btns, "Режимы экрана", self._open_supported_modes_dialog, variant="secondary", padx=10, pady=4, font_size=8))
        self._display_test_btn = make_button(igpu_btns, "Тест 5 сек", self._toggle_display_stretch_test, variant="secondary", padx=10, pady=4, font_size=8)
        igpu_btns.add_item(self._display_test_btn)

        self._display_info_lbl = tk.Label(
            scale_left,
            text=self._format_detected_display_text(),
            bg=P["surface"],
            fg=P["text_secondary"],
            font=(FONT_MONO, 8),
            anchor="w",
            justify="left",
            wraplength=260,
        )
        self._display_info_lbl.pack(fill="x", pady=(6, 0))
        bind_dynamic_wrap(self._display_info_lbl, scale_left, margin=12, min_width=140)

        scale_hint = tk.Label(
            scale_left,
            text="На ноутбуках со встройкой Intel/AMD используйте «Ноутбук iGPU + без рамок»: ZETO переключает экран через Windows CCD без прав администратора и удерживает растяг во время игры. Запуск от администратора дополнительно обновляет реестр GraphicsDrivers.",
            bg=P["surface"],
            fg=P["text_muted"],
            font=(FONT_UI, 8),
            anchor="w",
            justify="left",
            wraplength=260,
        )
        scale_hint.pack(fill="x", pady=(4, 0))
        bind_dynamic_wrap(scale_hint, scale_left, margin=12, min_width=140)

        scale_right = RoundedCard(scale_split, fill=P["surface_alt"], border=P["border"], radius=12, inner_padx=8, inner_pady=8, outer_bg=P["surface"])
        self.scale_right = scale_right
        tk.Label(scale_right.body, text="Предпросмотр 4:3 → 16:9", bg=P["surface_alt"], fg=P["text_secondary"], font=(FONT_UI, 8, "bold")).pack(anchor="w", padx=6, pady=(0, 2))
        self._scaling_preview = ScalingPreviewCanvas(scale_right.body, width=236, height=150)
        self._scaling_preview.pack()

        c_win = self._build_section_card(t_display.inner, "Окно и совместимость Windows")
        self._add_choice_row(c_win, "display_mode")
        self._add_toggle_row(c_win, "force_borderless_window")
        self._add_toggle_row(c_win, "disable_fullscreen_optimizations")
        self._add_choice_row(c_win, "dpi_override")
        tk.Frame(t_display.inner, bg=P["bg"], height=16).pack()

        t_color = register_tab("color", "Цвета")
        c_col_top = self._build_section_card(t_color.inner, "Цветовой профиль и гамма", "Аппаратная таблица gamma ramp с полным возвратом после игры")
        self._add_toggle_row(c_col_top, "gamma_enabled")

        preset_strip = WrapFrame(c_col_top, bg=P["surface"], hgap=6, vgap=6)
        preset_strip.pack(fill="x", pady=6)
        for pname, pvals in COLOR_PRESETS.items():
            preset_strip.add_item(make_button(preset_strip, pname, lambda pv=pvals: self._apply_color_preset(pv), variant="secondary", padx=10, pady=4, font_size=8))

        col_split = tk.Frame(c_col_top, bg=P["surface"])
        col_split.pack(fill="x", pady=(6, 2))
        self.col_split = col_split
        sliders_col = tk.Frame(col_split, bg=P["surface"])
        self.sliders_col = sliders_col
        self._add_slider_row(sliders_col, "gamma", 0.5, 2.5, 0.05)
        self._add_slider_row(sliders_col, "brightness", -50, 50, 1)
        self._add_slider_row(sliders_col, "contrast", 0.5, 2.0, 0.05)
        self._add_slider_row(sliders_col, "red_gain", 0.5, 1.5, 0.02)
        self._add_slider_row(sliders_col, "green_gain", 0.5, 1.5, 0.02)
        self._add_slider_row(sliders_col, "blue_gain", 0.5, 1.5, 0.02)
        self._add_slider_row(sliders_col, "digital_vibrance", 0, 100, 1)

        preview_col = tk.Frame(col_split, bg=P["surface_alt"], padx=10, pady=10, highlightthickness=1, highlightbackground=P["border"])
        self.preview_col = preview_col
        tk.Label(preview_col, text="Кривая отклика RGB", bg=P["surface_alt"], fg=P["text_secondary"], font=(FONT_UI, 8, "bold")).pack(anchor="w", pady=(0, 6))
        self._gamma_canvas = tk.Canvas(preview_col, width=216, height=196, bg=P["input"], bd=0, highlightthickness=1, highlightbackground=P["border"])
        self._gamma_canvas.pack()
        tk.Frame(t_color.inner, bg=P["bg"], height=16).pack()

        t_xhair = register_tab("crosshair", "Прицел")
        self._crosshair_tab = CrosshairTabBuilder(self)
        self._crosshair_tab.build(t_xhair.inner)

        t_macros = register_tab("macros", "Макросы")
        self._macros_tab = MacrosTabBuilder(self)
        self._macros_tab.build(t_macros.inner)

        t_overlay = register_tab("overlay", "Оверлей")
        self._overlay_tab = OverlayTabBuilder(self)
        self._overlay_tab.build(t_overlay.inner)

        t_gfx = register_tab("graphics", "FPS и графика")
        c_fps = self._build_section_card(t_gfx.inner, "Ограничение частоты кадров", "0 отключает лимит FPS")
        fps_row = WrapFrame(c_fps, bg=P["surface"], hgap=5, vgap=6)
        fps_row.pack(fill="x", pady=6)
        for val in FPS_QUICK_VALUES:
            label = "Без лимита" if val == 0 else str(val)
            btn = make_button(
                fps_row,
                label,
                lambda v=val: self._field_vars["fps_limit"].set(str(v)),
                variant="chip",
                padx=11,
                pady=4,
                font_size=8,
                radius=99,
                outer_bg=P["surface"],
            )
            fps_row.add_item(btn)
            self._fps_chips[val] = btn
        custom_fps = tk.Frame(fps_row, bg=P["surface"])
        tk.Label(custom_fps, text="Свой:", bg=P["surface"], fg=P["text_muted"], font=(FONT_UI, 8)).pack(side="left", padx=(4, 6))
        tk.Entry(custom_fps, textvariable=self._field_vars["fps_limit"], bg=P["input"], fg=P["text"], insertbackground=P["accent"], relief="flat", width=7, highlightthickness=1, highlightbackground=P["border_strong"], font=(FONT_MONO, 9)).pack(side="left", ipady=4)
        fps_row.add_item(custom_fps)
        self._add_toggle_row(c_fps, "rtss_sync")

        c_eng = self._build_section_card(t_gfx.inner, "Параметры движка и рендера")
        self._add_choice_row(c_eng, "engine_preset")
        self._add_choice_row(c_eng, "render_api")
        self._add_choice_row(c_eng, "vsync")
        self._add_choice_row(c_eng, "texture_quality")
        self._add_choice_row(c_eng, "low_latency")
        self._add_toggle_row(c_eng, "skip_intro")
        tk.Frame(t_gfx.inner, bg=P["bg"], height=16).pack()

        t_cpu = register_tab("cpu", "CPU и RAM")
        c_cpu = self._build_section_card(t_cpu.inner, "Процессор и планировщик")
        self._add_choice_row(c_cpu, "process_priority")
        self._add_choice_row(c_cpu, "cpu_affinity")
        self._custom_mask_entry = self._add_entry_field(c_cpu, "cpu_affinity_mask", mono=True)
        self._add_toggle_row(c_cpu, "disable_cpu_throttling")
        self._add_toggle_row(c_cpu, "timer_resolution_1ms")

        c_ram = self._build_section_card(t_cpu.inner, "Оперативная память")
        self._add_toggle_row(c_ram, "trim_ram_before_launch")
        tk.Frame(t_cpu.inner, bg=P["bg"], height=16).pack()

        t_sys = register_tab("system", "Система")
        c_win_opt = self._build_section_card(t_sys.inner, "Питание и функции Windows")
        self._add_choice_row(c_win_opt, "power_plan")
        self._add_choice_row(c_win_opt, "game_mode")
        self._add_toggle_row(c_win_opt, "disable_game_dvr")
        self._add_toggle_row(c_win_opt, "suspend_explorer")
        self._add_toggle_row(c_win_opt, "flush_dns")
        self._add_toggle_row(c_win_opt, "clear_temp")

        c_bg = self._build_section_card(t_sys.inner, "Остановка фоновых процессов", "Нажмите на нужные программы или впишите .exe вручную")
        grid_apps = tk.Frame(c_bg, bg=P["surface"], pady=4)
        grid_apps.pack(fill="x")
        self.apps_grid = grid_apps
        for proc_name in COMMON_BACKGROUND_APPS:
            btn = make_button(
                grid_apps,
                proc_name,
                lambda n=proc_name: self._toggle_kill_app(n),
                variant="chip",
                padx=7,
                pady=4,
                font_size=8,
                radius=8,
                outer_bg=P["surface"],
            )
            self._app_chips[proc_name.lower()] = btn
            self._app_chip_list.append(btn)
        self._add_entry_field(c_bg, "kill_processes", mono=True)
        self._add_toggle_row(c_bg, "restart_killed_on_exit")
        tk.Frame(t_sys.inner, bg=P["bg"], height=16).pack()

        t_launch = register_tab("launch", "Запуск")
        c_ln = self._build_section_card(t_launch.inner, "Аргументы и переменные окружения")
        self._add_entry_field(c_ln, "launch_args", mono=True)
        self._add_entry_field(c_ln, "env_vars", mono=True)
        self._add_entry_field(c_ln, "monitor_process", mono=True)
        self._add_entry_field(c_ln, "launch_delay_sec", mono=True)
        self._add_toggle_row(c_ln, "wait_for_exit")

        c_hooks = self._build_section_card(t_launch.inner, "Команды сессии")
        self._add_entry_field(c_hooks, "pre_launch_cmd", mono=True)
        self._add_entry_field(c_hooks, "post_exit_cmd", mono=True)
        tk.Frame(t_launch.inner, bg=P["bg"], height=16).pack()

        self._select_cfg_tab("display")
        return panel

    def _select_cfg_tab(self, tab_key: str) -> None:
        if tab_key not in self._cfg_tab_frames:
            return
        self._active_cfg_tab = tab_key
        for k, frame in self._cfg_tab_frames.items():
            frame.pack_forget()
            if k == tab_key:
                frame.pack(fill="both", expand=True)
        for k, btn in self._cfg_tab_buttons.items():
            active = k == tab_key
            btn.configure(
                bg=P["text"] if active else P["surface"],
                activebackground=P["light_hover"] if active else P["surface_hover"],
                fg=P["bg"] if active else P["text_secondary"],
                activeforeground=P["bg"] if active else P["text"],
                highlightbackground=P["text"] if active else P["border"],
                font=(FONT_UI, 8, "bold" if active else "normal"),
            )
        if tab_key == "crosshair" and self._crosshair_tab is not None:
            self._crosshair_tab.refresh()
        elif tab_key == "macros" and self._macros_tab is not None:
            self._macros_tab.refresh()
        elif tab_key == "overlay" and self._overlay_tab is not None:
            self._overlay_tab.refresh()
        self.cfg_tab_wrap._schedule_reflow()

    def _on_cfg_name_changed(self) -> None:
        self._mark_config_dirty()
        if not self._syncing_editor:
            if self._overlay_tab is not None and self._active_cfg_tab == "overlay":
                self._overlay_tab.redraw_preview()
            self._sync_live_preview()

    def _on_extra_lines_changed(self) -> None:
        self._mark_config_dirty()
        if self._editor_mode == "visual":
            was_dirty = self._editor_dirty
            self._set_raw_text(serialize_vconf(self._collect_visual_values(), extra_lines=self._extra_lines))
            self._editor_dirty = was_dirty
        self._update_visual_status()

    def _commit_embedded_change(self, reason: str = "") -> tuple[bool, str]:
        self._on_extra_lines_changed()
        raw_target = self._cfg_name_var.get().strip()
        try:
            target_name = normalize_config_name(raw_target)
        except ValueError:
            return (False, "Изменено в черновике — укажите имя файла и нажмите «Сохранить» сверху.")
        if self._current_cfg_name is not None:
            if self._current_cfg_name != target_name and self.vconf.exists(target_name):
                return (False, f"Изменено в черновике — имя {target_name}{CONFIG_EXT} уже занято.")
            ok = self._save_current_config()
            if ok and self._current_cfg_name:
                msg = f"{reason} и сохранено в {self._current_cfg_name}{CONFIG_EXT}." if reason else f"Сохранено в {self._current_cfg_name}{CONFIG_EXT}."
                self.cfg_status_lbl.configure(text=msg, fg=P["text"])
                return (True, msg)
            return (False, "Не удалось записать файл конфига.")
        if not self.vconf.exists(target_name):
            ok = self._save_current_config()
            if ok and self._current_cfg_name:
                msg = f"{reason} и сохранено в {self._current_cfg_name}{CONFIG_EXT}." if reason else f"Сохранено в {self._current_cfg_name}{CONFIG_EXT}."
                self.cfg_status_lbl.configure(text=msg, fg=P["text"])
                return (True, msg)
        return (False, "Добавлено в черновик — нажмите «Сохранить» сверху, чтобы записать файл.")

    def _save_crosshair_now(self) -> tuple[bool, str]:
        ok = self._save_current_config()
        if ok and self._current_cfg_name:
            msg = f"Прицел сохранён в {self._current_cfg_name}{CONFIG_EXT}."
            self.cfg_status_lbl.configure(text=msg, fg=P["text"])
            return (True, msg)
        return (False, "Сохранение отменено или имя файла некорректно.")

    def _embed_crosshair_targets(
        self,
        targets: list[str],
        slot_name: str,
        crosshair_values: dict[str, Any],
        set_as_active: bool,
        enable_crosshair: bool,
    ) -> list[str]:
        updated: list[str] = []
        cur_low = (self._current_cfg_name or "").lower()
        for name in targets:
            if cur_low and name.lower() == cur_low:
                profiles = parse_crosshair_profiles(self._extra_lines)
                xh = extract_crosshair_dict(crosshair_values)
                clean = sanitize_profile_name(slot_name) or f"Прицел {len(profiles) + 1}"
                existing = next((item for item in profiles if item["name"].lower() == clean.lower()), None)
                if existing is not None:
                    existing["name"] = clean
                    existing["values"] = xh
                else:
                    profiles.append({"name": clean, "values": xh})
                self._extra_lines = replace_crosshair_profiles_in_extra(self._extra_lines, profiles)
                if set_as_active or enable_crosshair:
                    vals = self._collect_visual_values()
                    if set_as_active:
                        vals = apply_crosshair_profile_data(vals, xh)
                    if enable_crosshair:
                        vals["crosshair_enabled"] = True
                    self._apply_visual_values(vals)
                if self._save_current_config() and self._current_cfg_name:
                    updated.append(self._current_cfg_name)
                continue
            try:
                saved_name, _, _ = self.vconf.embed_crosshair_into_config(
                    target_name=name,
                    slot_name=slot_name,
                    crosshair_values=crosshair_values,
                    set_as_active=set_as_active,
                    enable_crosshair=enable_crosshair,
                )
                updated.append(saved_name)
            except OSError:
                continue
        if updated:
            self._refresh_config_list(keep_selection=True)
            self._refresh_sidebar_meta()
            self.cfg_status_lbl.configure(text=f"Прицел «{slot_name}» вшит в конфигов: {len(updated)}.", fg=P["text"])
        return updated

    def _import_crosshair_into_current(
        self,
        slots: list[dict[str, Any]],
        active_crosshair: dict[str, Any] | None,
        enable_crosshair: bool,
        source_name: str,
    ) -> tuple[bool, str]:
        profiles = parse_crosshair_profiles(self._extra_lines)
        imported = 0
        for item in slots:
            raw_vals = item.get("values")
            if not isinstance(raw_vals, dict):
                continue
            xh = extract_crosshair_dict(apply_crosshair_profile_data({}, raw_vals))
            clean = sanitize_profile_name(str(item.get("name", ""))) or f"Прицел {len(profiles) + 1}"
            existing = next((p for p in profiles if p["name"].lower() == clean.lower()), None)
            if existing is not None:
                existing["name"] = clean
                existing["values"] = xh
            else:
                profiles.append({"name": clean, "values": xh})
            imported += 1
        self._extra_lines = replace_crosshair_profiles_in_extra(self._extra_lines, profiles)
        if active_crosshair is not None or enable_crosshair:
            vals = self._collect_visual_values()
            if active_crosshair is not None:
                vals = apply_crosshair_profile_data(vals, active_crosshair)
            if enable_crosshair:
                vals["crosshair_enabled"] = True
            self._apply_visual_values(vals)
        summary = f"Импортировано из {source_name}{CONFIG_EXT} (слотов: {imported})"
        return self._commit_embedded_change(summary)

    def _start_preview_feeder(self) -> None:
        with self._preview_lock:
            if self._preview_feeder_thread is not None and self._preview_feeder_thread.is_alive():
                return
            self._preview_stop_event.clear()
            self._preview_started_mono = time.monotonic()
            th = threading.Thread(target=self._preview_metrics_loop, daemon=True)
            self._preview_feeder_thread = th
            th.start()

    def _stop_preview_feeder(self) -> None:
        self._preview_stop_event.set()
        with self._preview_lock:
            th = self._preview_feeder_thread
            self._preview_feeder_thread = None
        if th is not None and th.is_alive():
            th.join(timeout=1.5)
        with self._preview_lock:
            fps_s = self._preview_fps_sampler
            self._preview_fps_sampler = None
            sampler = self._preview_sampler
            self._preview_sampler = None
        if fps_s is not None:
            try:
                fps_s.stop()
            except Exception:
                pass
        if sampler is not None:
            try:
                sampler.close_counters()
            except Exception:
                pass

    def _preview_metrics_loop(self) -> None:
        sampler = HardwareMonitor(self.db)
        with self._preview_lock:
            self._preview_sampler = sampler
            fps_mode = self._preview_fps_mode
        fps_sampler: FpsSampler | None = None
        if fps_mode != "off":
            try:
                fps_sampler = FpsSampler(mode=fps_mode)
                with self._preview_lock:
                    self._preview_fps_sampler = fps_sampler
            except Exception:
                fps_sampler = None
        try:
            sampler.prepare_counters()
        except Exception:
            pass
        if self._preview_stop_event.wait(0.25):
            return
        active_fps_mode = fps_mode
        while not self._preview_stop_event.is_set() and not self._closing:
            ctrl = self._preview_ctrl
            if ctrl is None or not ctrl.is_running():
                if not self._closing:
                    try:
                        self.after(0, self._stop_live_preview)
                    except (RuntimeError, tk.TclError):
                        pass
                break
            with self._preview_lock:
                show_ov = self._preview_show_ov
                refresh_ms = self._preview_refresh_ms
                want_fps_mode = self._preview_fps_mode
                started_at = self._preview_started_mono
            if not show_ov:
                self._preview_stop_event.wait(0.25)
                continue
            if want_fps_mode != active_fps_mode:
                if fps_sampler is not None:
                    try:
                        fps_sampler.stop()
                    except Exception:
                        pass
                    fps_sampler = None
                if want_fps_mode != "off":
                    try:
                        fps_sampler = FpsSampler(mode=want_fps_mode)
                    except Exception:
                        fps_sampler = None
                with self._preview_lock:
                    self._preview_fps_sampler = fps_sampler
                active_fps_mode = want_fps_mode
            try:
                sample = compact_overlay_metrics(sampler.collect_once())
            except Exception:
                sample = {}
            if fps_sampler is not None:
                try:
                    sample.update(fps_sampler.sample())
                except Exception:
                    pass
            elapsed = max(0, int(time.monotonic() - started_at))
            if not ctrl.is_running():
                break
            ctrl.update_metrics(sample, elapsed_sec=elapsed)
            refresh_sec = max(0.25, min(5.0, float(refresh_ms) / 1000.0))
            if self._preview_stop_event.wait(refresh_sec):
                break

    def _toggle_live_preview(self, kind: str) -> None:
        if not is_windows():
            messagebox.showinfo(APP_NAME, "Живой предпросмотр поверх рабочего стола доступен только в Windows.", parent=self)
            return
        if kind == "crosshair":
            self._preview_show_xh = not self._preview_show_xh
        else:
            self._preview_show_ov = not self._preview_show_ov
        if not self._preview_show_xh and not self._preview_show_ov:
            self._stop_live_preview()
            return
        vals = self._collect_visual_values()
        xh_cfg = extract_crosshair_dict(vals)
        xh_cfg["crosshair_only_when_focused"] = False
        ov_cfg = {k: vals.get(k, OVERLAY_DEFAULTS[k]) for k in OVERLAY_DEFAULTS}
        ov_cfg["overlay_only_when_focused"] = False
        with self._preview_lock:
            self._preview_refresh_ms = max(250, min(5000, int(ov_cfg.get("overlay_refresh_ms", 1000))))
            self._preview_fps_mode = str(ov_cfg.get("overlay_fps_source", "auto"))
        cfg_name = str(self._cfg_name_var.get() or "ZETO").strip() or "ZETO"
        metrics = compact_overlay_metrics(self.monitor.latest) if isinstance(self.monitor.latest, dict) else {}
        if self._preview_ctrl is None or not self._preview_ctrl.is_running():
            ctrl = OverlayController()
            ok = ctrl.start(
                xh_cfg,
                ov_cfg,
                show_crosshair=self._preview_show_xh,
                show_overlay=self._preview_show_ov,
                config_name=cfg_name,
                initial_metrics=metrics,
            )
            if not ok:
                self._preview_show_xh = False
                self._preview_show_ov = False
                messagebox.showwarning(APP_NAME, "Не удалось запустить окно предпросмотра оверлея.", parent=self)
                return
            self._preview_ctrl = ctrl
        else:
            self._preview_ctrl.update_crosshair(xh_cfg)
            self._preview_ctrl.update_overlay(ov_cfg, config_name=cfg_name)
            self._preview_ctrl.set_crosshair_visible(self._preview_show_xh)
            self._preview_ctrl.set_overlay_visible(self._preview_show_ov)
            if self._preview_show_ov:
                with self._preview_lock:
                    self._preview_started_mono = time.monotonic()
                if metrics:
                    self._preview_ctrl.update_metrics(metrics, elapsed_sec=0)
        if self._preview_show_ov:
            self._start_preview_feeder()
        else:
            self._stop_preview_feeder()
        if self._crosshair_tab is not None:
            self._crosshair_tab.set_preview_running(self._preview_show_xh)
        if self._overlay_tab is not None:
            self._overlay_tab.set_preview_running(self._preview_show_ov)

    def _sync_live_preview(self) -> None:
        ctrl = self._preview_ctrl
        if ctrl is None or not ctrl.is_running():
            return
        vals = self._collect_visual_values()
        xh_cfg = extract_crosshair_dict(vals)
        xh_cfg["crosshair_only_when_focused"] = False
        ov_cfg = {k: vals.get(k, OVERLAY_DEFAULTS[k]) for k in OVERLAY_DEFAULTS}
        ov_cfg["overlay_only_when_focused"] = False
        cfg_name = str(self._cfg_name_var.get() or "ZETO").strip() or "ZETO"
        with self._preview_lock:
            self._preview_refresh_ms = max(250, min(5000, int(ov_cfg.get("overlay_refresh_ms", 1000))))
            self._preview_fps_mode = str(ov_cfg.get("overlay_fps_source", "auto"))
        ctrl.update_crosshair(xh_cfg)
        ctrl.update_overlay(ov_cfg, config_name=cfg_name)

    def _stop_live_preview(self) -> None:
        self._preview_show_xh = False
        self._preview_show_ov = False
        self._stop_preview_feeder()
        if self._preview_ctrl is not None:
            try:
                self._preview_ctrl.stop()
            except Exception:
                pass
            self._preview_ctrl = None
        if self._crosshair_tab is not None:
            self._crosshair_tab.set_preview_running(False)
        if self._overlay_tab is not None:
            self._overlay_tab.set_preview_running(False)

    def _select_scaling_mode(self, mode_key: str) -> None:
        to_label, _ = self._choice_maps["scaling_mode"]
        self._field_vars["scaling_mode"].set(to_label[mode_key])
        if mode_key == "stretch":
            perf_to_label, perf_to_key = self._choice_maps["scaling_performer"]
            if perf_to_key.get(str(self._field_vars["scaling_performer"].get()), "keep") == "keep":
                self._field_vars["scaling_performer"].set(perf_to_label["gpu"])
        self._sync_scaling_ui()

    def _sync_scaling_ui(self) -> None:
        _, to_key = self._choice_maps["scaling_mode"]
        current = to_key.get(str(self._field_vars["scaling_mode"].get()), "keep")
        for key, btn in self._scaling_chips.items():
            active = key == current
            btn.configure(
                bg=P["text"] if active else P["surface_alt"],
                activebackground=P["light_hover"] if active else P["surface_hover"],
                fg=P["bg"] if active else P["text_secondary"],
                activeforeground=P["bg"] if active else P["text"],
                font=(FONT_UI, 8, "bold" if active else "normal"),
                highlightbackground=P["text"] if active else P["border"],
            )
        if self._scaling_preview is not None:
            self._scaling_preview.render(current)

    def _on_res_preset_picked(self, _event: tk.Event[Any]) -> None:
        chosen = self._res_preset_var.get()
        for label, w, h in RESOLUTION_PRESETS:
            if label == chosen:
                self._field_vars["resolution_change"].set(True)
                self._field_vars["resolution_width"].set(str(w))
                self._field_vars["resolution_height"].set(str(h))
                return

    def _sync_res_preset_label(self) -> None:
        try:
            w = int(str(self._field_vars["resolution_width"].get()).strip())
            h = int(str(self._field_vars["resolution_height"].get()).strip())
        except ValueError:
            self._res_preset_var.set("Свой размер")
            return
        for label, pw, ph in RESOLUTION_PRESETS:
            if pw == w and ph == h:
                self._res_preset_var.set(label)
                return
        self._res_preset_var.set("Свой размер")

    def _format_detected_display_text(self) -> str:
        if not is_windows():
            return "Экран: определение адаптера и режимов доступно только на Windows."
        info = detect_primary_display_info()
        nw = int(info.get("native_width") or info.get("width") or 0)
        nh = int(info.get("native_height") or info.get("height") or 0)
        hz = int(info.get("refresh") or 0)
        adapter = str(info.get("adapter_name") or "Не определён")
        res_part = f"{nw}x{nh}" + (f" @{hz}Hz" if hz else "") if nw and nh else "неизвестно"
        flags: list[str] = []
        if info.get("is_internal_panel"):
            flags.append("встроенная панель")
        if info.get("is_igpu"):
            flags.append("встройка — рекомендуется режим iGPU")
        tail = f" · {', '.join(flags)}" if flags else ""
        return f"Экран: {res_part} · {adapter}{tail}"

    def _apply_igpu_stretch_quick(self) -> None:
        info = detect_primary_display_info() if is_windows() else {}
        modes = list_supported_resolutions(info.get("device_name"), include_raw=True) if is_windows() else []
        nw = int(info.get("native_width") or info.get("width") or 0)
        nh = int(info.get("native_height") or info.get("height") or 0)
        pick_w, pick_h = suggest_laptop_stretch_resolution(nw, nh, modes)
        self._field_vars["resolution_change"].set(True)
        self._field_vars["resolution_width"].set(str(pick_w))
        self._field_vars["resolution_height"].set(str(pick_h))
        self._field_vars["override_scaling_mode"].set(True)
        self._field_vars["igpu_nearest_res"].set(True)
        self._field_vars["force_borderless_window"].set(True)
        self._field_vars["disable_fullscreen_optimizations"].set(False)
        for key, target_val in (
            ("scaling_mode", "stretch"),
            ("scaling_performer", "gpu"),
            ("igpu_stretch_mode", "ccd_borderless"),
            ("display_mode", "borderless"),
        ):
            to_label, _ = self._choice_maps[key]
            if target_val in to_label:
                self._field_vars[key].set(to_label[target_val])
        self._sync_scaling_ui()
        self._sync_res_preset_label()
        if self._display_info_lbl is not None:
            self._display_info_lbl.configure(text=self._format_detected_display_text())
        self.cfg_status_lbl.configure(text=f"Выставлен режим растяга для встройки: {pick_w}x{pick_h} ({format_aspect_label(pick_w, pick_h)}). Сохраните конфиг.", fg=P["text"])

    def _open_supported_modes_dialog(self) -> None:
        if not is_windows():
            messagebox.showinfo(APP_NAME, "Чтение доступных режимов дисплея работает только на Windows.", parent=self)
            return
        info = detect_primary_display_info()
        modes = list_supported_resolutions(info.get("device_name"), include_raw=True)
        if not modes:
            messagebox.showinfo(APP_NAME, "Не удалось получить список режимов дисплея.", parent=self)
            return
        nw = int(info.get("native_width") or info.get("width") or 0)
        nh = int(info.get("native_height") or info.get("height") or 0)
        native_ratio = (nw / float(nh)) if nw > 0 and nh > 0 else 0.0

        dlg = tk.Toplevel(self)
        dlg.title("Доступные режимы экрана")
        dlg.configure(bg=P["bg"])
        dlg.transient(self)
        dlg.grab_set()
        apply_dark_titlebar(dlg)

        head = tk.Frame(dlg, bg=P["bg"], padx=14, pady=12)
        head.pack(fill="x")
        tk.Label(head, text="Поддерживаемые разрешения экрана", bg=P["bg"], fg=P["text"], font=(FONT_UI, 11, "bold")).pack(anchor="w")
        sub_lbl = tk.Label(head, text="Выберите режим для подстановки в конфиг. Режимы с отметкой «растяг» отличаются от пропорций матрицы.", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 8), anchor="w", justify="left")
        sub_lbl.pack(fill="x", pady=(3, 0))
        bind_dynamic_wrap(sub_lbl, head, margin=8, min_width=180)

        only_stretch_var = tk.BooleanVar(value=True)
        body = tk.Frame(dlg, bg=P["bg"], padx=14)
        body.pack(fill="both", expand=True)

        box_wrap = tk.Frame(body, bg=P["border"], padx=1, pady=1)
        box_wrap.pack(fill="both", expand=True, pady=(6, 8))
        lb = tk.Listbox(box_wrap, bg=P["input"], fg=P["text"], selectbackground=P["accent"], selectforeground=P["accent_text"], relief="flat", bd=0, font=(FONT_MONO, 9), activestyle="none")
        sb = ttk.Scrollbar(box_wrap, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        shown: list[tuple[int, int, int]] = []

        def populate() -> None:
            shown.clear()
            lb.delete(0, "end")
            filter_on = only_stretch_var.get()
            for mw, mh, mhz in modes:
                if nw > 0 and nh > 0 and (mw > nw or mh > nh):
                    continue
                is_diff = native_ratio > 0.0 and abs((mw / float(mh)) - native_ratio) > 0.05
                if filter_on and not is_diff:
                    continue
                shown.append((mw, mh, mhz))
                ratio_txt = format_aspect_label(mw, mh)
                mark = "  [растяг]" if is_diff else ("  [родное]" if mw == nw and mh == nh else "")
                lb.insert("end", f"{mw:>4} x {mh:<4}   {ratio_txt:<6}   до {mhz:>3} Гц{mark}")
            if not shown and filter_on:
                only_stretch_var.set(False)
                populate()

        filt_cb = tk.Checkbutton(
            body,
            text=" Показать только подходящие для растяга (не родные пропорции)",
            variable=only_stretch_var,
            command=populate,
            bg=P["bg"],
            fg=P["text"],
            activebackground=P["bg"],
            activeforeground=P["text"],
            selectcolor=P["input"],
            font=(FONT_UI, 8),
            anchor="w",
            cursor="hand2",
        )
        filt_cb.pack(fill="x", before=box_wrap)
        bind_dynamic_wrap(filt_cb, body, margin=24, min_width=160)
        populate()

        def apply_selected(_event: Any = None) -> None:
            sel = lb.curselection()
            if not sel:
                return
            mw, mh, _ = shown[int(sel[0])]
            self._field_vars["resolution_change"].set(True)
            self._field_vars["resolution_width"].set(str(mw))
            self._field_vars["resolution_height"].set(str(mh))
            self._sync_res_preset_label()
            dlg.destroy()

        lb.bind("<Double-Button-1>", apply_selected)
        foot = WrapFrame(dlg, bg=P["bg"], hgap=8, vgap=6, align="right")
        foot.pack(fill="x", padx=14, pady=(0, 12))
        foot.add_item(make_button(foot, "Отмена", dlg.destroy, variant="secondary", padx=14, pady=6, font_size=9))
        foot.add_item(make_button(foot, "Выбрать", apply_selected, variant="primary", padx=16, pady=6, font_size=9))
        center_modal(dlg, self, 440, 420, min_w=320, min_h=280)

    def _finish_display_stretch_test(self, silent: bool = False) -> None:
        if self._display_test_job is not None:
            try:
                self.after_cancel(self._display_test_job)
            except tk.TclError:
                pass
            self._display_test_job = None
        snap = self._display_test_snapshot
        self._display_test_snapshot = None
        if self._display_test_btn is not None and not self._closing:
            try:
                self._display_test_btn.configure(text="Тест 5 сек")
            except tk.TclError:
                pass
        if snap:
            logs: list[str] = []
            self.launcher.optimizer.restore(snap, log=lambda lvl, msg: logs.append(f"[{lvl}] {msg}"))
            if not silent and not self._closing:
                self.cfg_status_lbl.configure(text="Тест растяга завершён — исходный режим экрана восстановлен.", fg=P["text_secondary"])

    def _toggle_display_stretch_test(self) -> None:
        if self._display_test_snapshot is not None:
            self._finish_display_stretch_test()
            return
        if not is_windows():
            messagebox.showinfo(APP_NAME, "Тест растяга доступен только на Windows.", parent=self)
            return
        if self.launcher.is_running():
            messagebox.showinfo(APP_NAME, "Остановите активную игровую сессию перед тестом экрана.", parent=self)
            return
        values = self._collect_visual_values()
        if not values.get("resolution_change") and values.get("scaling_mode") == "keep":
            messagebox.showinfo(APP_NAME, "Включите смену разрешения или выберите режим масштабирования.", parent=self)
            return
        logs: list[str] = []
        snap = self.launcher.optimizer.preview_display_config(values, log=lambda lvl, msg: logs.append(f"[{lvl}] {msg}"))
        if snap.get("display") or snap.get("display_ccd") or snap.get("hklm_registry"):
            self._display_test_snapshot = snap
            if self._display_test_btn is not None:
                self._display_test_btn.configure(text="Вернуть экран")
            self._display_test_job = self.after(5000, self._finish_display_stretch_test)
            last_line = logs[-1] if logs else "Режим временно применён на 5 секунд."
            self.cfg_status_lbl.configure(text=f"Тест 5 сек: {last_line}", fg=P["warn"])
        else:
            detail = "\n".join(logs) if logs else "Драйвер не применил выбранный режим."
            messagebox.showwarning(APP_NAME, detail, parent=self)

    def _apply_color_preset(self, preset_vals: dict[str, Any]) -> None:
        self._field_vars["gamma_enabled"].set(True)
        for key, val in preset_vals.items():
            if key in self._field_vars:
                self._field_vars[key].set(val if FIELD_MAP[key].kind == "float" else str(val))
                self._update_slider_readout(key)
        self._draw_gamma_preview()

    def _draw_gamma_preview(self) -> None:
        canvas = self._gamma_canvas
        if canvas is None:
            return
        canvas.delete("all")
        w, plot_h = 216, 152
        pad = 14
        inner_w = w - pad * 2
        inner_h = plot_h - pad * 2

        for step in (0.25, 0.5, 0.75):
            gx = pad + inner_w * step
            gy = pad + inner_h * step
            canvas.create_line(gx, pad, gx, pad + inner_h, fill=P["border"])
            canvas.create_line(pad, gy, pad + inner_w, gy, fill=P["border"])
        canvas.create_line(pad, pad + inner_h, pad + inner_w, pad, fill=P["text_muted"], dash=(3, 3))

        vals = self._collect_visual_values()
        ramp = compute_gamma_ramp(
            vals["gamma"],
            vals["brightness"],
            vals["contrast"],
            vals["red_gain"],
            vals["green_gain"],
            vals["blue_gain"],
        )
        colors = ("#EF4444", "#4ADE80", "#60A5FA")
        for ch_idx, color in enumerate(colors):
            pts: list[float] = []
            table = ramp[ch_idx]
            for i in range(0, 256, 4):
                x = pad + (i / 255.0) * inner_w
                y = pad + inner_h - (table[i] / 65535.0) * inner_h
                pts.extend([x, y])
            pts.extend([pad + inner_w, pad + inner_h - (table[255] / 65535.0) * inner_h])
            canvas.create_line(*pts, fill=color, width=2, smooth=True)

        bar_y0, bar_y1 = 160, 184
        steps = 24
        seg_w = inner_w / steps
        for s in range(steps):
            idx = int(s * 255 / (steps - 1))
            r = int(ramp[0][idx] / 257)
            g = int(ramp[1][idx] / 257)
            b = int(ramp[2][idx] / 257)
            canvas.create_rectangle(pad + s * seg_w, bar_y0, pad + (s + 1) * seg_w + 1, bar_y1, fill=f"#{r:02x}{g:02x}{b:02x}", outline="")

    def _sync_fps_chips(self) -> None:
        raw = str(self._field_vars["fps_limit"].get()).strip()
        current = int(raw) if raw.isdigit() else -1
        for val, btn in self._fps_chips.items():
            active = val == current
            btn.configure(
                bg=P["text"] if active else P["surface_alt"],
                activebackground=P["light_hover"] if active else P["surface_hover"],
                fg=P["bg"] if active else P["text_secondary"],
                activeforeground=P["bg"] if active else P["text"],
                highlightbackground=P["text"] if active else P["border"],
            )

    def _toggle_kill_app(self, proc_name: str) -> None:
        raw = str(self._field_vars["kill_processes"].get())
        items = [x.strip() for x in raw.split(",") if x.strip()]
        if proc_name.lower() in [x.lower() for x in items]:
            items = [x for x in items if x.lower() != proc_name.lower()]
        else:
            items.append(proc_name)
        self._field_vars["kill_processes"].set(", ".join(items))

    def _sync_app_chips(self) -> None:
        raw = str(self._field_vars["kill_processes"].get())
        active_set = {x.strip().lower() for x in raw.split(",") if x.strip()}
        for key, btn in self._app_chips.items():
            active = key in active_set
            btn.configure(
                bg=P["accent_soft"] if active else P["surface_alt"],
                fg=P["text"] if active else P["text_secondary"],
                highlightbackground=P["accent"] if active else P["border"],
            )

    def _sync_affinity_entry(self) -> None:
        if self._custom_mask_entry is None:
            return
        _, to_key = self._choice_maps["cpu_affinity"]
        mode = to_key.get(str(self._field_vars["cpu_affinity"].get()), "all")
        self._custom_mask_entry.configure(state="normal" if mode == "custom" else "disabled")

    def _build_text_editor(self, parent: tk.Misc) -> tk.Frame:
        panel = tk.Frame(parent, bg=P["bg"], padx=18, pady=10)

        snippet_bar = WrapFrame(panel, bg=P["bg"], hgap=4, vgap=4)
        snippet_bar.pack(fill="x", pady=(0, 8))
        snippet_bar.add_item(tk.Label(snippet_bar, text="Вставка:", bg=P["bg"], fg=P["text_muted"], font=(FONT_UI, 8), pady=3))
        for label, snippet in SNIPPET_INSERTS:
            snippet_bar.add_item(make_button(snippet_bar, label, lambda s=snippet: self._insert_snippet(s), variant="secondary", padx=8, pady=3, font_size=8))

        box = tk.Frame(panel, bg=P["border_strong"], padx=1, pady=1)
        box.pack(fill="both", expand=True)
        box.rowconfigure(0, weight=1)
        box.columnconfigure(2, weight=1)

        self.line_gutter = tk.Text(
            box,
            width=5,
            bg=P["sidebar"],
            fg=P["text_muted"],
            font=(FONT_MONO, 10),
            relief="flat",
            bd=0,
            padx=6,
            pady=10,
            state="disabled",
            takefocus=0,
        )
        self.line_gutter.grid(row=0, column=0, sticky="ns")
        tk.Frame(box, bg=P["border"], width=1).grid(row=0, column=1, sticky="ns")

        self.raw_text = tk.Text(
            box,
            bg=P["input"],
            fg=P["text"],
            insertbackground=P["accent"],
            selectbackground=P["accent_soft"],
            selectforeground=P["text"],
            font=(FONT_MONO, 10),
            relief="flat",
            bd=0,
            padx=12,
            pady=10,
            wrap="none",
            undo=True,
        )
        sb_y = ttk.Scrollbar(box, orient="vertical", command=self._on_text_scrollbar, style="Dark.Vertical.TScrollbar")
        sb_x = ttk.Scrollbar(box, orient="horizontal", command=self.raw_text.xview, style="Dark.Horizontal.TScrollbar")
        self.raw_text.configure(
            yscrollcommand=lambda first, last: self._on_text_yview(sb_y, first, last),
            xscrollcommand=sb_x.set,
        )
        self.raw_text.grid(row=0, column=2, sticky="nsew")
        sb_y.grid(row=0, column=3, sticky="ns")
        tk.Frame(box, bg=P["sidebar"], height=9).grid(row=1, column=0, columnspan=2, sticky="nsew")
        sb_x.grid(row=1, column=2, sticky="ew")
        tk.Frame(box, bg=P["bg"], width=9, height=9).grid(row=1, column=3, sticky="nsew")

        self.raw_text.tag_configure("syn_key", foreground=P["syn_key"])
        self.raw_text.tag_configure("syn_eq", foreground=P["syn_eq"])
        self.raw_text.tag_configure("syn_true", foreground=P["syn_bool_true"], font=(FONT_MONO, 10, "bold"))
        self.raw_text.tag_configure("syn_false", foreground=P["syn_bool_false"])
        self.raw_text.tag_configure("syn_num", foreground=P["syn_num"])
        self.raw_text.tag_configure("syn_str", foreground=P["syn_str"])
        self.raw_text.tag_configure("syn_warn", foreground=P["syn_warn"])
        self.raw_text.tag_configure("syn_err", background=P["syn_err_bg"])

        self.raw_text.bind("<KeyRelease>", self._on_raw_text_change)
        self.raw_text.bind("<<Paste>>", lambda _e: self.after(10, self._on_raw_text_change))
        return panel

    def _on_text_scrollbar(self, *args: Any) -> None:
        self.raw_text.yview(*args)
        self.line_gutter.yview(*args)

    def _on_text_yview(self, scrollbar: ttk.Scrollbar, first: str, last: str) -> None:
        scrollbar.set(first, last)
        self.line_gutter.yview_moveto(first)

    def _insert_snippet(self, snippet: str) -> None:
        lines = self.raw_text.get("1.0", "end-1c").splitlines()
        updates: dict[str, str] = {}
        for row in snippet.splitlines():
            if "=" in row:
                k, v = row.split("=", 1)
                updates[k.strip()] = v.strip()
        replaced: set[str] = set()
        new_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if "=" in stripped:
                k = stripped.split("=", 1)[0].strip()
                if k in updates:
                    new_lines.append(f"{k}={updates[k]}")
                    replaced.add(k)
                    continue
            new_lines.append(line)
        for k, v in updates.items():
            if k not in replaced:
                new_lines.append(f"{k}={v}")
        self._set_raw_text("\n".join(new_lines) + "\n")
        self._mark_config_dirty()

    def _set_raw_text(self, content: str) -> None:
        self._syncing_editor = True
        try:
            self.raw_text.delete("1.0", "end")
            self.raw_text.insert("1.0", content)
        finally:
            self._syncing_editor = False
        self._refresh_text_decorations()

    def _on_raw_text_change(self, _event: tk.Event[Any] | None = None) -> None:
        if self._syncing_editor:
            return
        self._mark_config_dirty()
        if self._highlight_job:
            self.after_cancel(self._highlight_job)
        self._highlight_job = self.after(80, self._refresh_text_decorations)

    def _refresh_text_decorations(self) -> None:
        text = self.raw_text.get("1.0", "end-1c")
        lines = text.splitlines() or [""]
        nums = "\n".join(f"{i:>3}" for i in range(1, len(lines) + 1))
        top_frac = self.raw_text.yview()[0]
        self.line_gutter.configure(state="normal")
        self.line_gutter.delete("1.0", "end")
        self.line_gutter.insert("1.0", nums)
        self.line_gutter.yview_moveto(top_frac)
        self.line_gutter.configure(state="disabled")

        for tag in ("syn_key", "syn_eq", "syn_true", "syn_false", "syn_num", "syn_str", "syn_warn", "syn_err"):
            self.raw_text.tag_remove(tag, "1.0", "end")

        _, _, diagnostics = parse_vconf_text(text)
        err_lines = {d.line_no for d in diagnostics if d.level == "error"}

        for idx, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            if idx in err_lines:
                self.raw_text.tag_add("syn_err", f"{idx}.0", f"{idx}.end")
            if "=" not in line:
                continue
            eq_pos = line.index("=")
            key = line[:eq_pos].strip()
            val = line[eq_pos + 1 :].strip()
            self.raw_text.tag_add("syn_key" if (key in FIELD_MAP or is_dynamic_known_key(key)) else "syn_warn", f"{idx}.0", f"{idx}.{eq_pos}")
            self.raw_text.tag_add("syn_eq", f"{idx}.{eq_pos}", f"{idx}.{eq_pos + 1}")
            low = val.lower()
            if low in ("true", "yes", "on"):
                vtag = "syn_true"
            elif low in ("false", "no", "off"):
                vtag = "syn_false"
            else:
                try:
                    float(val.replace(",", "."))
                    vtag = "syn_num" if val else "syn_str"
                except ValueError:
                    vtag = "syn_str"
            self.raw_text.tag_add(vtag, f"{idx}.{eq_pos + 1}", f"{idx}.end")

        errors = [d for d in diagnostics if d.level == "error"]
        warns = [d for d in diagnostics if d.level == "warning"]
        if errors:
            first = errors[0]
            self.cfg_status_lbl.configure(text=f"Ошибок: {len(errors)}, предупреждений: {len(warns)}  —  стр. {first.line_no}: {first.message}", fg=P["accent_bright"])
        elif warns:
            first = warns[0]
            self.cfg_status_lbl.configure(text=f"Предупреждений: {len(warns)}  —  стр. {first.line_no}: {first.message}", fg=P["warn"])
        else:
            self.cfg_status_lbl.configure(text=f"Формат {CONFIG_EXT} корректен  ·  строк: {len(lines)}", fg=P["text"])

    def _update_visual_status(self) -> None:
        if self._editor_mode != "visual":
            return
        vals = self._collect_visual_values()
        self.cfg_status_lbl.configure(text=f"Активных параметров: {count_active_overrides(vals, self._extra_lines)}  ·  {summarize_config(vals, self._extra_lines)}", fg=P["text_secondary"])

    def _set_editor_mode(self, mode: str, convert: bool = True) -> None:
        if convert and mode != self._editor_mode:
            if mode == "text":
                vals = self._collect_visual_values()
                self._set_raw_text(serialize_vconf(vals, extra_lines=self._extra_lines))
            else:
                raw = self.raw_text.get("1.0", "end-1c")
                vals, extra, diagnostics = parse_vconf_text(raw)
                errors = [d for d in diagnostics if d.level == "error"]
                if errors:
                    first = errors[0]
                    if not messagebox.askyesno(
                        APP_NAME,
                        f"В строке {first.line_no} найдена ошибка ({first.message}).\nПереключить в визуальный режим со сбросом некорректных полей?",
                        parent=self,
                    ):
                        return
                self._extra_lines = extra
                self._apply_visual_values(vals)

        self._editor_mode = mode
        self.visual_panel.pack_forget()
        self.text_panel.pack_forget()
        if mode == "visual":
            self.visual_panel.pack(fill="both", expand=True)
            self.mode_visual_btn.configure(bg=P["text"], activebackground=P["light_hover"], fg=P["bg"], activeforeground=P["bg"], font=(FONT_UI, 8, "bold"))
            self.mode_text_btn.configure(bg=P["surface"], activebackground=P["surface_hover"], fg=P["text_secondary"], activeforeground=P["text"], font=(FONT_UI, 8, "normal"))
            self._update_visual_status()
        else:
            self.text_panel.pack(fill="both", expand=True)
            self.mode_text_btn.configure(bg=P["text"], activebackground=P["light_hover"], fg=P["bg"], activeforeground=P["bg"], font=(FONT_UI, 8, "bold"))
            self.mode_visual_btn.configure(bg=P["surface"], activebackground=P["surface_hover"], fg=P["text_secondary"], activeforeground=P["text"], font=(FONT_UI, 8, "normal"))
            self._refresh_text_decorations()

    def _mark_config_dirty(self) -> None:
        if self._syncing_editor:
            return
        self._editor_dirty = True
        self.dirty_lbl.configure(text="●")

    def _clear_config_dirty(self) -> None:
        self._editor_dirty = False
        self.dirty_lbl.configure(text="")

    def _confirm_discard_config(self) -> bool:
        if not self._editor_dirty:
            return True
        ans = messagebox.askyesnocancel(APP_NAME, "Есть несохранённые изменения в конфиге. Сохранить перед переходом?", parent=self)
        if ans is None:
            return False
        if ans:
            return self._save_current_config()
        self._clear_config_dirty()
        return True

    def _refresh_config_list(self, keep_selection: bool = True, reload_disk: bool = False) -> None:
        configs = self.vconf.list_configs()
        term = self._cfg_search_var.get().strip().lower()
        filtered = [c["name"] for c in configs if not term or term in c["name"].lower() or term in c.get("description", "").lower()]
        self._cfg_names_visible = filtered

        self.cfg_listbox.delete(0, "end")
        all_names = [c["name"] for c in configs]
        self._cfg_compact_map = {f"{n}{CONFIG_EXT}": n for n in all_names}
        self.cfg_compact_combo.configure(values=list(self._cfg_compact_map.keys()))
        for name in filtered:
            self.cfg_listbox.insert("end", f"  {name}{CONFIG_EXT}")

        if keep_selection and self._current_cfg_name and self._current_cfg_name in filtered:
            self.cfg_listbox.selection_set(filtered.index(self._current_cfg_name))
            self._cfg_compact_var.set(f"{self._current_cfg_name}{CONFIG_EXT}")
            if reload_disk:
                self._load_config_into_editor(self._current_cfg_name)
        elif filtered and not self._editor_dirty and (self._current_cfg_name is None or self._current_cfg_name not in filtered):
            self.cfg_listbox.selection_set(0)
            self._load_config_into_editor(filtered[0])
        elif self._current_cfg_name:
            self._cfg_compact_var.set(f"{self._current_cfg_name}{CONFIG_EXT}")
        else:
            self._cfg_compact_var.set("")

    def _on_compact_config_pick(self, _event: tk.Event[Any]) -> None:
        chosen = self._cfg_compact_map.get(self._cfg_compact_var.get())
        if not chosen or chosen == self._current_cfg_name:
            return
        if not self._confirm_discard_config():
            self._cfg_compact_var.set(f"{self._current_cfg_name}{CONFIG_EXT}" if self._current_cfg_name else "")
            return
        self._load_config_into_editor(chosen)
        if chosen in self._cfg_names_visible:
            self.cfg_listbox.selection_clear(0, "end")
            self.cfg_listbox.selection_set(self._cfg_names_visible.index(chosen))

    def _on_config_select(self, _event: tk.Event[Any]) -> None:
        sel = self.cfg_listbox.curselection()
        if not sel:
            return
        chosen = self._cfg_names_visible[int(sel[0])]
        if chosen == self._current_cfg_name:
            return
        if not self._confirm_discard_config():
            if self._current_cfg_name in self._cfg_names_visible:
                self.cfg_listbox.selection_clear(0, "end")
                self.cfg_listbox.selection_set(self._cfg_names_visible.index(self._current_cfg_name))
            return
        self._load_config_into_editor(chosen)

    def _load_config_into_editor(self, name: str) -> None:
        try:
            values, extra, _, raw = self.vconf.load(name)
        except OSError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return
        self._syncing_editor = True
        try:
            self._current_cfg_name = name
            self._cfg_name_var.set(name)
            self._cfg_compact_var.set(f"{name}{CONFIG_EXT}")
            self._extra_lines = extra
        finally:
            self._syncing_editor = False
        self._apply_visual_values(values)
        self._set_raw_text(raw)
        self.cfg_path_lbl.configure(text=_truncate(str(self.vconf.get_path(name)), 54))
        self._clear_config_dirty()

    def _new_config(self, preset_key: str = "") -> None:
        if not self._confirm_discard_config():
            return
        base = preset_key if preset_key else "Custom"
        candidate = base
        idx = 1
        while self.vconf.exists(candidate):
            candidate = f"{base}_{idx}"
            idx += 1
        values = dict(DEFAULT_CONFIG_VALUES)
        if preset_key in BUILTIN_PRESETS:
            values.update(BUILTIN_PRESETS[preset_key])
        preset_extras = list(BUILTIN_PRESET_EXTRAS.get(preset_key, ()))
        self._syncing_editor = True
        try:
            self._current_cfg_name = None
            self._cfg_name_var.set(candidate)
            self._extra_lines = preset_extras
        finally:
            self._syncing_editor = False
        self.cfg_listbox.selection_clear(0, "end")
        self._cfg_compact_var.set("")
        self._apply_visual_values(values)
        self._set_raw_text(serialize_vconf(values, extra_lines=self._extra_lines))
        self.cfg_path_lbl.configure(text="Новый профиль (не сохранён)")
        self._mark_config_dirty()
        self.cfg_name_entry.focus_set()
        self.cfg_name_entry.select_range(0, "end")

    def _show_preset_menu(self) -> None:
        menu = tk.Menu(
            self,
            tearoff=0,
            bg=P["surface_alt"],
            fg=P["text"],
            activebackground=P["accent"],
            activeforeground=P["accent_text"],
            font=(FONT_UI, 9),
        )
        for key, data in BUILTIN_PRESETS.items():
            menu.add_command(label=f"{key} — {_truncate(str(data.get('description', '')), 40)}", command=lambda k=key: self._new_config(k))
        anchor_btn = self.preset_btn_compact if self.cfg_compact_bar.winfo_manager() else self.preset_btn
        try:
            menu.tk_popup(anchor_btn.winfo_rootx(), anchor_btn.winfo_rooty() + anchor_btn.winfo_height() + 2)
        finally:
            menu.grab_release()

    def _save_current_config(self) -> bool:
        try:
            target_name = normalize_config_name(self._cfg_name_var.get())
        except ValueError as exc:
            messagebox.showwarning(APP_NAME, str(exc), parent=self)
            return False

        if self._current_cfg_name is not None and self._current_cfg_name != target_name:
            if self.vconf.exists(target_name):
                messagebox.showerror(APP_NAME, f"Конфиг «{target_name}{CONFIG_EXT}» уже существует.", parent=self)
                return False
            self.vconf.rename(self._current_cfg_name, target_name)
            self._current_cfg_name = target_name
        elif self._current_cfg_name is None and self.vconf.exists(target_name):
            if not messagebox.askyesno(APP_NAME, f"Файл «{target_name}{CONFIG_EXT}» уже существует. Перезаписать?", parent=self):
                return False

        if self._editor_mode == "text":
            raw = self.raw_text.get("1.0", "end-1c")
            saved_name, path, diagnostics = self.vconf.save_text(target_name, raw)
            vals, extra, _ = parse_vconf_text(raw)
            self._extra_lines = extra
            self._apply_visual_values(vals)
            errors = [d for d in diagnostics if d.level == "error"]
            self.cfg_status_lbl.configure(
                text=f"Сохранено с ошибками формата ({len(errors)})" if errors else f"Сохранено: {path.name}",
                fg=P["warn"] if errors else P["text"],
            )
        else:
            vals = self._collect_visual_values()
            saved_name, path = self.vconf.save_values(target_name, vals, extra_lines=self._extra_lines)
            self._set_raw_text(serialize_vconf(vals, extra_lines=self._extra_lines))
            self.cfg_status_lbl.configure(text=f"Сохранено: {path.name}", fg=P["text"])

        self._syncing_editor = True
        self._current_cfg_name = saved_name
        self._cfg_name_var.set(saved_name)
        self._syncing_editor = False
        self.cfg_path_lbl.configure(text=_truncate(str(path), 54))
        self._clear_config_dirty()
        self._refresh_config_list(keep_selection=True)
        self._refresh_sidebar_meta()
        return True

    def _on_ctrl_s(self, _event: tk.Event[Any]) -> str | None:
        if self._active_nav == "configs":
            self._save_current_config()
            return "break"
        return None

    def _on_ctrl_keypress(self, event: tk.Event[Any]) -> str | None:
        if self._active_nav != "configs":
            return None
        state = int(getattr(event, "state", 0) or 0)
        keycode = int(getattr(event, "keycode", 0) or 0)
        keysym = str(getattr(event, "keysym", "") or "").lower()
        if (state & 0x4) and keysym != "s" and (keycode == 83 or keysym == "cyrillic_yeru"):
            self._save_current_config()
            return "break"
        return None

    def _open_config_notepad(self) -> None:
        if self._current_cfg_name is None or self._editor_dirty:
            if not self._save_current_config():
                return
        if not self._current_cfg_name:
            return
        path = self.vconf.get_path(self._current_cfg_name)
        try:
            if is_windows():
                subprocess.Popen(["notepad.exe", str(path)])
            else:
                open_path_in_explorer(path)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Не удалось открыть Блокнот:\n{exc}", parent=self)

    def _import_config(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title=f"Импорт {CONFIG_EXT}",
            filetypes=[(f"Конфиги {APP_NAME} (*{CONFIG_EXT})", f"*{CONFIG_EXT} *.vconf *.txt"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        try:
            saved_name, _ = self.vconf.import_file(Path(path))
            self._refresh_config_list(keep_selection=False)
            self._load_config_into_editor(saved_name)
            self._refresh_config_list(keep_selection=True)
            self._refresh_sidebar_meta()
        except OSError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _export_config(self) -> None:
        if self._current_cfg_name is None or self._editor_dirty:
            if not self._save_current_config():
                return
        if not self._current_cfg_name:
            return
        dest = filedialog.asksaveasfilename(
            parent=self,
            title=f"Экспорт {CONFIG_EXT}",
            initialfile=f"{self._current_cfg_name}{CONFIG_EXT}",
            defaultextension=CONFIG_EXT,
            filetypes=[(f"Конфиги {APP_NAME} (*{CONFIG_EXT})", f"*{CONFIG_EXT}")],
        )
        if not dest:
            return
        self.vconf.export_file(self._current_cfg_name, Path(dest))
        self.cfg_status_lbl.configure(text=f"Экспортировано в {Path(dest).name}", fg=P["text"])

    def _duplicate_config(self) -> None:
        if not self._current_cfg_name or not self._confirm_discard_config():
            return
        new_name = simpledialog.askstring(APP_NAME, "Имя копии конфига:", initialvalue=f"{self._current_cfg_name}_copy", parent=self)
        if not new_name:
            return
        try:
            saved, _ = self.vconf.duplicate(self._current_cfg_name, new_name)
            self._load_config_into_editor(saved)
            self._refresh_config_list(keep_selection=True)
            self._refresh_sidebar_meta()
        except (ValueError, FileExistsError) as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _delete_config(self) -> None:
        if not self._current_cfg_name:
            return
        name = self._current_cfg_name
        if not messagebox.askyesno(APP_NAME, f"Удалить конфиг «{name}{CONFIG_EXT}»?", parent=self):
            return
        self.vconf.delete(name)
        self._current_cfg_name = None
        self._clear_config_dirty()
        self._refresh_config_list(keep_selection=False)
        if not self._cfg_names_visible:
            self._new_config()
        self._refresh_sidebar_meta()

    def _reset_editor_defaults(self) -> None:
        self._extra_lines = []
        self._apply_visual_values(DEFAULT_CONFIG_VALUES)
        self._set_raw_text(serialize_vconf(DEFAULT_CONFIG_VALUES))
        self._mark_config_dirty()

    def _apply_current_config_now(self) -> None:
        if self._current_cfg_name is None or self._editor_dirty:
            if not self._save_current_config():
                return
        if self._current_cfg_name:
            self._start_standalone_config(self._current_cfg_name)

    def _show_config_more_menu(self) -> None:
        menu = tk.Menu(
            self,
            tearoff=0,
            bg=P["surface_alt"],
            fg=P["text"],
            activebackground=P["accent"],
            activeforeground=P["accent_text"],
            font=(FONT_UI, 9),
        )
        menu.add_command(label="Применить сейчас (без игры)", command=self._apply_current_config_now)
        menu.add_separator()
        menu.add_command(label="Дублировать", command=self._duplicate_config)
        menu.add_command(label=f"Экспорт {CONFIG_EXT}...", command=self._export_config)
        menu.add_command(label="Сбросить поля по умолчанию", command=self._reset_editor_defaults)
        menu.add_separator()
        menu.add_command(label="Удалить конфиг", command=self._delete_config)
        try:
            menu.tk_popup(self.cfg_more_btn.winfo_rootx() - 100, self.cfg_more_btn.winfo_rooty() + self.cfg_more_btn.winfo_height() + 2)
        finally:
            menu.grab_release()

    def _build_monitor_view(self) -> None:
        frame = tk.Frame(self.view_host, bg=P["bg"])
        self._views["monitor"] = frame

        header = tk.Frame(frame, bg=P["bg"], padx=28, pady=20)
        header.pack(fill="x")
        self.mon_header = header
        h_left = tk.Frame(header, bg=P["bg"])
        self.mon_header_left = h_left
        top_t = WrapFrame(h_left, bg=P["bg"], hgap=10, vgap=4)
        top_t.pack(fill="x")
        self.mon_title_wrap = top_t
        top_t.add_item(tk.Label(top_t, text="Мониторинг системы", bg=P["bg"], fg=P["text"], font=(FONT_UI, 17, "bold")))
        self.mon_status_pill = StatusPill(top_t, text="Ожидание", font_tuple=(FONT_UI, 8, "bold"), padx=9, pady=3, radius=6, outer_bg=P["bg"])
        top_t.add_item(self.mon_status_pill)
        self.mon_gpu_sub = tk.Label(h_left, text="История нагрузки CPU, RAM, VRAM, дисков и датчиков температуры", bg=P["bg"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
        self.mon_gpu_sub.pack(fill="x", pady=(3, 0))
        bind_dynamic_wrap(self.mon_gpu_sub, h_left, margin=12, min_width=140)

        self.mon_toggle_btn = make_button(header, "Отключить", self._toggle_monitoring, variant="secondary", padx=14, pady=7, bold=True)

        toolbar = WrapFrame(frame, bg=P["bg"], hgap=12, vgap=6)
        toolbar.pack(fill="x", padx=28, pady=(0, 12))
        self.mon_toolbar = toolbar
        period_grp = tk.Frame(toolbar, bg=P["bg"])
        tk.Label(period_grp, text="Период:", bg=P["bg"], fg=P["text_muted"], font=(FONT_UI, 8)).pack(side="left", padx=(0, 6))
        for label, secs in MONITOR_RANGES:
            btn = make_button(
                period_grp,
                label,
                lambda s=secs: self._set_monitor_range(s),
                variant="chip",
                padx=10,
                pady=4,
                font_size=8,
                radius=7,
                outer_bg=P["bg"],
            )
            btn.pack(side="left", padx=(0, 4))
            self._mon_range_btns[secs] = btn
        toolbar.add_item(period_grp)

        pause_grp = tk.Frame(toolbar, bg=P["bg"])
        pause_sw = ToggleSwitch(pause_grp, variable=self._mon_pause_game_var, command=self._on_toggle_pause_in_game, width=34, height=19, outer_bg=P["bg"])
        pause_sw.pack(side="left", padx=(0, 7))
        pause_lbl = tk.Label(pause_grp, text="Пауза во время игры", bg=P["bg"], fg=P["text_secondary"], font=(FONT_UI, 8), cursor="hand2")
        pause_lbl.pack(side="left")
        pause_lbl.bind("<Button-1>", lambda _e, s=pause_sw: s.toggle())
        toolbar.add_item(pause_grp)

        mon_acts = tk.Frame(toolbar, bg=P["bg"])
        make_button(mon_acts, "Экспорт CSV", self._export_telemetry_csv, variant="secondary", padx=10, pady=4, font_size=8).pack(side="left", padx=(0, 6))
        make_button(mon_acts, "Очистить", self._clear_telemetry_history, variant="secondary", padx=10, pady=4, font_size=8).pack(side="left")
        toolbar.add_item(mon_acts)

        self.mon_disabled_shell = RoundedCard(
            frame,
            fill=P["surface"],
            border=P["border_strong"],
            radius=11,
            inner_padx=16,
            inner_pady=10,
            outer_bg=P["bg"],
        )
        self.mon_disabled_banner = self.mon_disabled_shell.body
        self.mon_disabled_lbl = tk.Label(
            self.mon_disabled_banner,
            text="Мониторинг отключён — фоновый сбор данных остановлен и не нагружает ПК.",
            bg=P["surface"],
            fg=P["text_secondary"],
            font=(FONT_UI, 9),
            anchor="w",
            justify="left",
        )
        bind_dynamic_wrap(self.mon_disabled_lbl, self.mon_disabled_banner, margin=40, min_width=140)
        self.mon_enable_btn = make_button(self.mon_disabled_banner, "Включить мониторинг", self._toggle_monitoring, variant="primary", padx=12, pady=5, font_size=8, outer_bg=P["surface"])

        self.mon_scroll = ScrollableFrame(frame, bg=P["bg"])
        self.mon_scroll.pack(fill="both", expand=True, padx=(20, 8), pady=(0, 12))
        inner = self.mon_scroll.inner

        kpi_grid = tk.Frame(inner, bg=P["bg"], padx=4)
        kpi_grid.pack(fill="x", pady=(2, 6))
        self.kpi_grid = kpi_grid

        self.kpi_cpu = KpiMetricCard(kpi_grid, "Процессор (CPU)", bar_color=P["accent"])
        self.kpi_ram = KpiMetricCard(kpi_grid, "Оперативная память", bar_color=P["text"])
        self.kpi_vram = KpiMetricCard(kpi_grid, "Видеопамять (VRAM)", bar_color=P["accent"])
        self.kpi_disk = KpiMetricCard(kpi_grid, "Диски и ввод-вывод", bar_color=P["chart_disk"])

        charts_grid = tk.Frame(inner, bg=P["bg"], padx=3)
        charts_grid.pack(fill="x", pady=(0, 6))
        self.charts_grid = charts_grid

        self.chart_cpu = MetricChartCanvas(
            charts_grid,
            "Нагрузка процессора (CPU)",
            [("cpu_pct", "CPU %", P["chart_cpu"], P["accent_fill"], False)],
            unit="%",
            fixed_range=(0.0, 100.0),
        )
        self.chart_ram = MetricChartCanvas(
            charts_grid,
            "Оперативная память (RAM)",
            [("ram_pct", "RAM %", P["chart_ram"], P["white_fill"], False)],
            unit="%",
            fixed_range=(0.0, 100.0),
        )
        self.chart_vram = MetricChartCanvas(
            charts_grid,
            "Видеопамять VRAM и нагрузка GPU",
            [
                ("vram_pct", "VRAM %", P["chart_vram"], P["accent_fill"], False),
                ("gpu_pct", "GPU %", P["chart_gpu"], None, True),
            ],
            unit="%",
            fixed_range=(0.0, 100.0),
        )
        self.chart_disk = MetricChartCanvas(
            charts_grid,
            "Нагрузка дисков",
            [("disk_pct", "Диск %", P["chart_disk"], P["accent_fill"], False)],
            unit="%",
            fixed_range=(0.0, 100.0),
        )

        temp_wrap = tk.Frame(inner, bg=P["bg"], padx=8)
        temp_wrap.pack(fill="x", pady=(2, 10))
        self.chart_temps = MetricChartCanvas(
            temp_wrap,
            "История температур (°C)",
            [
                ("cpu_temp", "CPU", P["chart_temp_cpu"], None, False),
                ("gpu_temp", "GPU", P["chart_temp_gpu"], None, False),
                ("vram_temp", "VRAM", P["chart_temp_vram"], None, True),
                ("disk_temp", "Диск", P["chart_temp_disk"], None, True),
                ("board_temp", "Плата", P["chart_temp_board"], None, True),
            ],
            unit="°",
            fixed_range=None,
            height=190,
        )
        self.chart_temps.pack(fill="x")

        sensors_shell = RoundedCard(inner, fill=P["surface"], border=P["border"], radius=12, inner_padx=16, inner_pady=14, outer_bg=P["bg"])
        sensors_shell.pack(fill="x", padx=8, pady=(0, 18))
        sensors_card = sensors_shell.body
        sh = tk.Frame(sensors_card, bg=P["surface"])
        sh.pack(fill="x", pady=(0, 8))
        tk.Label(sh, text="Все датчики температуры", bg=P["surface"], fg=P["text"], font=(FONT_UI, 9, "bold")).pack(side="left")
        self.sensors_count_lbl = tk.Label(sh, text="0 датчиков", bg=P["surface"], fg=P["text_muted"], font=(FONT_MONO, 8))
        self.sensors_count_lbl.pack(side="right")
        self.sensors_grid = tk.Frame(sensors_card, bg=P["surface"])
        self.sensors_grid.pack(fill="x")
        sensor_hint = tk.Label(
            sensors_card,
            text="Если часть температур (CPU, SSD, материнская плата) не отображается, запустите ZETO от имени администратора или держите открытым LibreHardwareMonitor.",
            bg=P["surface"],
            fg=P["text_muted"],
            font=(FONT_UI, 8),
            anchor="w",
            justify="left",
        )
        sensor_hint.pack(fill="x", pady=(10, 0))
        bind_dynamic_wrap(sensor_hint, sensors_card, margin=36, min_width=140)

        self._update_range_pills()

    def _update_range_pills(self) -> None:
        for secs, btn in self._mon_range_btns.items():
            active = secs == self._mon_range_sec
            btn.configure(
                bg=P["text"] if active else P["surface"],
                activebackground=P["light_hover"] if active else P["surface_hover"],
                fg=P["bg"] if active else P["text_secondary"],
                activeforeground=P["bg"] if active else P["text"],
                font=(FONT_UI, 8, "bold" if active else "normal"),
                highlightbackground=P["text"] if active else P["border"],
            )
        self.mon_toolbar._schedule_reflow()

    def _set_monitor_range(self, secs: int) -> None:
        self._mon_range_sec = secs
        self._update_range_pills()
        self._refresh_monitor_view()

    def _toggle_monitoring(self) -> None:
        new_state = not self.monitor.enabled
        self.monitor.set_enabled(new_state)
        self._sync_sidebar_monitor_visibility()
        self._refresh_monitor_view()
        if self._active_nav == "settings":
            self._refresh_settings_view()

    def _on_toggle_pause_in_game(self) -> None:
        flag = self._mon_pause_game_var.get()
        self.db.set_setting("monitor_pause_in_game", flag)
        if self.launcher.is_running():
            self.monitor.set_game_paused(flag)
        if self._active_nav == "settings":
            self._refresh_settings_view()

    def _start_monitor_deferred(self) -> None:
        if not self._closing and self.monitor.enabled:
            self.monitor.start()

    def _on_monitor_sample(self, sample: dict[str, Any]) -> None:
        if self._closing:
            return
        try:
            self.after(0, lambda s=sample: self._handle_monitor_sample_ui(s))
        except (RuntimeError, tk.TclError):
            return

    def _handle_monitor_sample_ui(self, sample: dict[str, Any]) -> None:
        if self._closing or not self.winfo_exists():
            return
        cpu = sample.get("cpu_pct")
        ram = sample.get("ram_pct")
        vram = sample.get("vram_pct")
        disk = sample.get("disk_pct")
        gpu_t = sample.get("gpu_temp")
        cpu_t = sample.get("cpu_temp")
        cpu_txt = f"{float(cpu):.0f}%" if cpu is not None else "—"
        ram_txt = f"{float(ram):.0f}%" if ram is not None else "—"
        vram_txt = f"{float(vram):.0f}%" if vram is not None else "—"
        disk_txt = f"{float(disk):.0f}%" if disk is not None else "—"
        gpu_t_txt = f"{float(gpu_t):.0f}°C" if gpu_t is not None else "—"
        cpu_t_txt = f"{float(cpu_t):.0f}°C" if cpu_t is not None else "—"
        self.mini_val_cpu.configure(text=cpu_txt)
        self.mini_val_ram.configure(text=ram_txt)
        self.mini_val_gpu_t.configure(text=gpu_t_txt, fg=_temp_color(float(gpu_t)) if gpu_t is not None else P["text_muted"])
        self.mini_val_cpu_t.configure(text=cpu_t_txt, fg=_temp_color(float(cpu_t)) if cpu_t is not None else P["text_muted"])
        self.mini_val_vram.configure(text=vram_txt, fg=P["text"] if vram is not None else P["text_muted"])
        self.mini_val_disk.configure(text=disk_txt)
        self.compact_mon_lbl.set_badge(f"CPU {cpu_txt}  RAM {ram_txt}")

        if self._active_nav == "monitor":
            self._refresh_monitor_view()

    def _refresh_monitor_view(self) -> None:
        enabled = self.monitor.enabled
        paused = self.monitor.game_paused
        self.mon_disabled_shell.pack_forget()
        if not enabled:
            self.mon_status_pill.set_status("Отключён", fill=P["surface_alt"], fg=P["text_muted"], border=P["border"], dot_color=P["text_muted"])
            self.mon_toggle_btn.configure(text="Включить")
            pad_b = 14 if self._shell_mode == "compact" else (20 if self._shell_mode == "medium" else 28)
            self.mon_disabled_shell.pack(fill="x", padx=pad_b, pady=(0, 12), before=self.mon_scroll)
        elif paused:
            self.mon_status_pill.set_status("Пауза в игре", fill=P["warn_soft"], fg=P["warn"], border=mix_hex(P["warn"], P["border"], 0.45), dot_color=P["warn"])
            self.mon_toggle_btn.configure(text="Отключить")
        else:
            self.mon_status_pill.set_status("Активен", fill=P["status_ok_bg"], fg=P["status_ok_fg"], border=P["status_ok_border"], dot_color=P["status_ok_dot"])
            self.mon_toggle_btn.configure(text="Отключить")

        self.mon_title_wrap._schedule_reflow()
        gpu_title = self.monitor.gpu_name
        if gpu_title:
            self.mon_gpu_sub.configure(text=f"GPU: {gpu_title}  ·  Интервал опроса: {self.db.get_int_setting('monitor_interval_sec', 2)} сек")

        rows = self.monitor.get_history(self._mon_range_sec, max_points=180)
        latest = self.monitor.latest or (rows[-1] if rows else None)

        if latest:
            cpu = float(latest.get("cpu_pct", 0.0))
            ct = latest.get("cpu_temp")
            self.kpi_cpu.update_metric(
                f"{cpu:.1f}%",
                "Общая загрузка ядер",
                cpu,
                _series_stats(rows, "cpu_pct"),
                f"{ct:.1f} °C" if ct is not None else "",
                _temp_color(ct) if ct is not None else P["text_secondary"],
            )

            ram = float(latest.get("ram_pct", 0.0))
            ru = float(latest.get("ram_used_mb", 0.0)) / 1024.0
            rt = float(latest.get("ram_total_mb", 0.0)) / 1024.0
            self.kpi_ram.update_metric(
                f"{ram:.1f}%",
                f"{ru:.1f} / {rt:.1f} ГБ",
                ram,
                _series_stats(rows, "ram_pct"),
            )

            vram = latest.get("vram_pct")
            vu = latest.get("vram_used_mb")
            vt = latest.get("vram_total_mb")
            gp = latest.get("gpu_pct")
            gt = latest.get("gpu_temp")
            if vram is not None and vu is not None and vt:
                sub_v = f"{int(vu)} / {int(vt)} МБ" + (f"  ·  GPU {gp:.0f}%" if gp is not None else "")
                val_v = f"{vram:.1f}%"
            elif vu is not None:
                sub_v = f"Занято: {int(vu)} МБ" + (f"  ·  GPU {gp:.0f}%" if gp is not None else "")
                val_v = f"{int(vu)} МБ"
            else:
                sub_v = "Нет данных от драйвера GPU"
                val_v = "Н/Д"
            self.kpi_vram.update_metric(
                val_v,
                sub_v,
                vram,
                _series_stats(rows, "vram_pct"),
                f"{gt:.1f} °C" if gt is not None else "",
                _temp_color(gt) if gt is not None else P["text_secondary"],
            )

            disk = float(latest.get("disk_pct", 0.0))
            dr = float(latest.get("disk_read_mbs", 0.0))
            dw = float(latest.get("disk_write_mbs", 0.0))
            dt = latest.get("disk_temp")
            self.kpi_disk.update_metric(
                f"{disk:.1f}%",
                f"Чтение {dr:.1f}  ·  Запись {dw:.1f} МБ/с",
                disk,
                _series_stats(rows, "disk_pct"),
                f"{dt:.1f} °C" if dt is not None else "",
                _temp_color(dt) if dt is not None else P["text_secondary"],
            )
        else:
            self.kpi_cpu.update_metric("—", "Ожидание данных", None, "Мин —  ·  Сред —  ·  Макс —")
            self.kpi_ram.update_metric("—", "Ожидание данных", None, "Мин —  ·  Сред —  ·  Макс —")
            self.kpi_vram.update_metric("—", "Ожидание данных", None, "Мин —  ·  Сред —  ·  Макс —")
            self.kpi_disk.update_metric("—", "Ожидание данных", None, "Мин —  ·  Сред —  ·  Макс —")

        self.chart_cpu.set_data(rows)
        self.chart_ram.set_data(rows)
        self.chart_vram.set_data(rows)
        self.chart_disk.set_data(rows)
        self.chart_temps.set_data(rows)
        self._render_sensor_tiles(latest, rows)

    def _render_sensor_tiles(self, latest: dict[str, Any] | None, rows: list[dict[str, Any]]) -> None:
        self._last_sensor_latest = latest
        self._last_sensor_rows = rows
        for child in self.sensors_grid.winfo_children():
            child.destroy()

        peaks: dict[str, float] = {}
        for r in rows:
            for sname, sval in (r.get("sensors") or {}).items():
                if sname not in peaks or float(sval) > peaks[sname]:
                    peaks[sname] = float(sval)

        current_sensors = dict((latest or {}).get("sensors") or {})
        all_names = sorted(set(current_sensors.keys()) | set(peaks.keys()))
        self.sensors_count_lbl.configure(text=f"Датчиков: {len(all_names)}")

        if not all_names:
            self.sensors_grid.columnconfigure(0, weight=1, uniform="")
            clear_unused_grid_columns(self.sensors_grid, 1, 5)
            tk.Label(
                self.sensors_grid,
                text="Температурные датчики пока не обнаружены.",
                bg=P["input"],
                fg=P["text_muted"],
                font=(FONT_UI, 9),
                pady=18,
            ).grid(row=0, column=0, sticky="ew")
            return

        cols = max(1, self._sensor_cols)
        for col in range(cols):
            self.sensors_grid.columnconfigure(col, weight=1, uniform="sensor")
        clear_unused_grid_columns(self.sensors_grid, cols, 5)
        for idx, name in enumerate(all_names):
            r_idx, c_idx = divmod(idx, cols)
            cur = current_sensors.get(name)
            peak = peaks.get(name)
            tile = tk.Frame(self.sensors_grid, bg=P["input"], padx=11, pady=9, highlightthickness=1, highlightbackground=P["border"])
            tile.grid(row=r_idx, column=c_idx, sticky="nsew", padx=4, pady=4)
            tk.Label(tile, text=_truncate(name, 26), bg=P["input"], fg=P["text_secondary"], font=(FONT_UI, 8), anchor="w").pack(fill="x")
            row_v = tk.Frame(tile, bg=P["input"])
            row_v.pack(fill="x", pady=(4, 0))
            val_txt = f"{cur:.1f} °C" if cur is not None else "Н/Д"
            val_col = _temp_color(cur) if cur is not None else P["text_muted"]
            tk.Label(row_v, text=val_txt, bg=P["input"], fg=val_col, font=(FONT_MONO, 11, "bold")).pack(side="left")
            if peak is not None:
                tk.Label(row_v, text=f"пик {peak:.0f}°", bg=P["input"], fg=P["text_muted"], font=(FONT_MONO, 7)).pack(side="right", pady=2)

    def _clear_telemetry_history(self) -> None:
        if messagebox.askyesno(APP_NAME, "Очистить всю сохранённую историю нагрузки и температур?", parent=self):
            self.monitor.clear_history()
            self._refresh_monitor_view()
            if self._active_nav == "settings":
                self._refresh_settings_view()

    def _export_telemetry_csv(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Экспорт истории мониторинга",
            initialfile=f"zeto_telemetry_{stamp}.csv",
            defaultextension=".csv",
            filetypes=[("CSV таблица", "*.csv")],
        )
        if not dest:
            return
        since = int(time.time()) - self._mon_range_sec
        count = self.db.export_telemetry_csv(Path(dest), since_ts=since)
        messagebox.showinfo(APP_NAME, f"Экспортировано записей: {count}\n{dest}", parent=self)

    def _build_history_view(self) -> None:
        frame = tk.Frame(self.view_host, bg=P["bg"], padx=28, pady=20)
        self._views["history"] = frame
        self.history_frame = frame

        header = tk.Frame(frame, bg=P["bg"])
        header.pack(fill="x", pady=(0, 14))
        tk.Label(header, text="История запусков", bg=P["bg"], fg=P["text"], font=(FONT_UI, 17, "bold")).pack(side="left")
        make_button(header, "Очистить", self._clear_history, variant="secondary", padx=14, pady=7).pack(side="right")

        wrap_shell = RoundedCard(frame, fill=P["surface"], border=P["border"], radius=12, pad_x=1, pad_y=1, inner_padx=2, inner_pady=2, stretch_body=True, outer_bg=P["bg"])
        wrap_shell.pack(fill="both", expand=True)
        wrap = wrap_shell.body
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        cols = ("date", "game", "config", "duration", "status")
        self.history_tree = ttk.Treeview(wrap, columns=cols, show="headings", style="Dark.Treeview")
        self.history_tree.heading("date", text="Время запуска")
        self.history_tree.heading("game", text="Игра / профиль")
        self.history_tree.heading("config", text="Конфиг")
        self.history_tree.heading("duration", text="Длительность")
        self.history_tree.heading("status", text="Статус")
        col_specs = (
            ("date", 145, 0.19, "w"),
            ("game", 240, 0.34, "w"),
            ("config", 155, 0.21, "w"),
            ("duration", 100, 0.13, "center"),
            ("status", 105, 0.13, "center"),
        )
        for cid, min_w, _, anchor in col_specs:
            self.history_tree.column(cid, width=min_w, minwidth=min_w, anchor=anchor, stretch=False)

        def sync_tree_cols(event: tk.Event[Any]) -> None:
            avail = max(1, int(event.width) - 4)
            base_total = sum(spec[1] for spec in col_specs)
            if avail <= base_total:
                for cid, min_w, _, _ in col_specs:
                    self.history_tree.column(cid, width=min_w)
            else:
                used = 0
                for idx, (cid, min_w, weight, _) in enumerate(col_specs):
                    if idx == len(col_specs) - 1:
                        cw = max(min_w, avail - used)
                    else:
                        cw = max(min_w, int(avail * weight))
                        used += cw
                    self.history_tree.column(cid, width=cw)

        self.history_tree.bind("<Configure>", sync_tree_cols, add="+")

        sb_y = ttk.Scrollbar(wrap, orient="vertical", command=self.history_tree.yview, style="Dark.Vertical.TScrollbar")
        sb_x = ttk.Scrollbar(wrap, orient="horizontal", command=self.history_tree.xview, style="Dark.Horizontal.TScrollbar")
        self.history_tree.configure(yscrollcommand=sb_y.set, xscrollcommand=sb_x.set)
        self.history_tree.grid(row=0, column=0, sticky="nsew")
        sb_y.grid(row=0, column=1, sticky="ns")
        sb_x.grid(row=1, column=0, sticky="ew")
        tk.Frame(wrap, bg=P["bg"], width=9, height=9).grid(row=1, column=1, sticky="nsew")
        self.history_tree.bind("<Double-Button-1>", self._open_history_details)
        self._history_map: dict[str, dict[str, Any]] = {}

        tip_lbl = tk.Label(frame, text="Двойной клик по строке открывает подробный журнал оптимизаций.", bg=P["bg"], fg=P["text_muted"], font=(FONT_UI, 8), anchor="w", justify="left")
        tip_lbl.pack(fill="x", pady=(8, 0))
        bind_dynamic_wrap(tip_lbl, frame, margin=36, min_width=150)

    def _refresh_history(self) -> None:
        self.history_tree.delete(*self.history_tree.get_children())
        self._history_map.clear()
        status_map = {"completed": "Завершено", "stopped": "Остановлено", "error": "Ошибка"}
        for row in self.db.list_history(limit=150):
            iid = str(row["id"])
            self._history_map[iid] = row
            cfg = f"{row['config_name']}{CONFIG_EXT}" if row["config_name"] else "Без конфига"
            self.history_tree.insert(
                "",
                "end",
                iid=iid,
                values=(row["started_at"], row["game_name"], cfg, _format_playtime(int(row["duration_sec"])), status_map.get(row["status"], row["status"])),
            )

    def _open_history_details(self, _event: tk.Event[Any]) -> None:
        sel = self.history_tree.selection()
        if not sel:
            return
        row = self._history_map.get(sel[0])
        if not row:
            return
        lines = str(row.get("details", "")).splitlines() or ["Подробные записи отсутствуют."]
        LogDialog(self, f"Журнал — {row['game_name']}", lines)

    def _clear_history(self) -> None:
        if messagebox.askyesno(APP_NAME, "Очистить всю историю запусков?", parent=self):
            self.db.clear_history()
            self._refresh_history()

    def _build_settings_view(self) -> None:
        frame = tk.Frame(self.view_host, bg=P["bg"])
        self._views["settings"] = frame

        header = tk.Frame(frame, bg=P["bg"], padx=28, pady=20)
        header.pack(fill="x")
        self.set_header = header
        tk.Label(header, text="Настройки", bg=P["bg"], fg=P["text"], font=(FONT_UI, 17, "bold")).pack(side="left")

        scroll = ScrollableFrame(frame, bg=P["bg"])
        scroll.pack(fill="both", expand=True, padx=8, pady=(0, 14))
        self.set_scroll = scroll

        self.set_ask_var = tk.BooleanVar()
        self.set_restore_var = tk.BooleanVar()
        self.set_min_var = tk.BooleanVar()
        self.set_global_cfg_var = tk.StringVar()
        self.set_cfg_dir_var = tk.StringVar()

        self.set_mon_enabled_var = tk.BooleanVar()
        self.set_mon_sidebar_var = tk.BooleanVar()
        self.set_mon_pause_game_var = tk.BooleanVar()
        self.set_mon_save_var = tk.BooleanVar()
        self.set_mon_interval_var = tk.StringVar()
        self.set_mon_retention_var = tk.StringVar()
        self.set_cov_enabled_var = tk.BooleanVar()
        self.set_cov_pause_var = tk.BooleanVar()
        self.set_sgdb_key_var = tk.StringVar()
        self.set_custom_tb_var = tk.BooleanVar(value=self._custom_titlebar_enabled)
        self._sgdb_visible = False

        def add_set_cb(card: tk.Frame, text: str, var: tk.BooleanVar, cmd: Callable[[], Any]) -> None:
            row = tk.Frame(card, bg=P["surface"], pady=5)
            row.pack(fill="x")
            row.columnconfigure(0, weight=1)
            row.columnconfigure(1, weight=0)
            sw = ToggleSwitch(row, variable=var, command=cmd, width=36, height=20, outer_bg=P["surface"])
            lbl = tk.Label(
                row,
                text=text.strip(),
                bg=P["surface"],
                fg=P["text"],
                font=(FONT_UI, 9),
                anchor="w",
                justify="left",
                cursor="hand2",
            )
            lbl.grid(row=0, column=0, sticky="ew", padx=(0, 14))
            sw.grid(row=0, column=1, sticky="e")
            lbl.bind("<Button-1>", lambda _e, s=sw: s.toggle())
            bind_dynamic_wrap(lbl, card, margin=86, min_width=140)

        c_ui = self._build_section_card(scroll.inner, "Внешний вид", "Режим заголовка окна и отображение библиотеки игр")
        add_set_cb(
            c_ui,
            "Встроенный тёмный заголовок окна (без системной рамки Windows)",
            self.set_custom_tb_var,
            self._apply_custom_titlebar_setting,
        )
        ui_row = WrapFrame(c_ui, bg=P["surface"], hgap=8, vgap=8)
        ui_row.pack(fill="x", pady=(8, 2))
        ui_lbl = tk.Label(ui_row, text="Вид библиотеки:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9))
        ui_row.add_item(ui_lbl)
        self.set_view_grid_btn = make_button(ui_row, "Сетка", lambda: self._set_library_view_mode("grid"), variant="chip", padx=12, pady=4, font_size=8, radius=7, outer_bg=P["surface"], icon="grid", icon_size=12, icon_gap=6)
        self.set_view_list_btn = make_button(ui_row, "Список", lambda: self._set_library_view_mode("list"), variant="chip", padx=12, pady=4, font_size=8, radius=7, outer_bg=P["surface"], icon="list", icon_size=12, icon_gap=6)
        ui_row.add_item(self.set_view_grid_btn)
        ui_row.add_item(self.set_view_list_btn)
        ui_row.add_item(make_button(ui_row, "Сбросить размер карточек", self._reset_card_zoom, variant="secondary", padx=12, pady=4, font_size=8, outer_bg=P["surface"]))
        self._sync_settings_view_mode_btns()

        c_gen = self._build_section_card(scroll.inner, "Поведение запуска", f"Все параметры сохраняются в базе данных {self.db.db_path.name}")
        add_set_cb(c_gen, " Спрашивать выбор конфига при нажатии «Запустить»", self.set_ask_var, lambda: self.db.set_setting("ask_config_on_launch", self.set_ask_var.get()))
        add_set_cb(c_gen, " Автоматически восстанавливать настройки Windows после закрытия игры", self.set_restore_var, lambda: self.db.set_setting("restore_on_exit", self.set_restore_var.get()))
        add_set_cb(c_gen, f" Сворачивать окно {APP_NAME} после запуска игры", self.set_min_var, lambda: self.db.set_setting("minimize_on_launch", self.set_min_var.get()))

        g_row = tk.Frame(c_gen, bg=P["surface"], pady=8)
        g_row.pack(fill="x")
        self.set_g_row = g_row
        self.set_g_lbl = tk.Label(g_row, text="Глобальный конфиг по умолчанию", bg=P["surface"], fg=P["text"], font=(FONT_UI, 9), anchor="w")
        self.set_global_cfg_box = ttk.Combobox(g_row, textvariable=self.set_global_cfg_var, state="readonly", width=22, style="Dark.TCombobox")
        self.set_global_cfg_box.bind("<<ComboboxSelected>>", self._save_global_cfg_setting)

        c_mon = self._build_section_card(scroll.inner, "Мониторинг и телеметрия", "Отключение полностью останавливает фоновый поток опроса датчиков")
        add_set_cb(c_mon, " Включить мониторинг нагрузки и температур", self.set_mon_enabled_var, self._apply_mon_enabled_setting)
        add_set_cb(c_mon, " Показывать мини-блок LIVE в боковой панели", self.set_mon_sidebar_var, self._apply_mon_sidebar_setting)
        add_set_cb(c_mon, " Приостанавливать мониторинг на время запущенной игры", self.set_mon_pause_game_var, self._apply_mon_pause_setting)
        add_set_cb(c_mon, f" Сохранять историю графиков в {self.db.db_path.name}", self.set_mon_save_var, lambda: self.db.set_setting("monitor_save_history", self.set_mon_save_var.get()))

        m_row = WrapFrame(c_mon, bg=P["surface"], hgap=14, vgap=8)
        m_row.pack(fill="x", pady=8)
        iv_grp = tk.Frame(m_row, bg=P["surface"])
        tk.Label(iv_grp, text="Интервал (сек):", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9)).pack(side="left", padx=(0, 6))
        iv_box = ttk.Combobox(iv_grp, textvariable=self.set_mon_interval_var, values=[str(x) for x in MONITOR_INTERVAL_CHOICES], state="readonly", width=5, style="Dark.TCombobox")
        iv_box.pack(side="left")
        iv_box.bind("<<ComboboxSelected>>", lambda _e: self.db.set_setting("monitor_interval_sec", self.set_mon_interval_var.get()))
        m_row.add_item(iv_grp)

        ret_grp = tk.Frame(m_row, bg=P["surface"])
        tk.Label(ret_grp, text="Хранить (часов):", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 9)).pack(side="left", padx=(0, 6))
        ret_box = ttk.Combobox(ret_grp, textvariable=self.set_mon_retention_var, values=[str(x) for x in MONITOR_RETENTION_CHOICES], state="readonly", width=5, style="Dark.TCombobox")
        ret_box.pack(side="left")
        ret_box.bind("<<ComboboxSelected>>", lambda _e: self.db.set_setting("monitor_retention_hours", self.set_mon_retention_var.get()))
        m_row.add_item(ret_grp)

        m_row.add_item(make_button(m_row, "Очистить телеметрию", self._clear_telemetry_history, variant="secondary", padx=12, pady=5, font_size=8))

        c_cov = self._build_section_card(scroll.inner, "Обложки игр и кэш", "Локальный кэш Steam, Steam Store/Suggest, CheapShark, Wikipedia и опционально SteamGridDB")
        add_set_cb(c_cov, " Загружать обложки игр из сети автоматически (в папку cache)", self.set_cov_enabled_var, self._apply_cov_enabled_setting)
        add_set_cb(c_cov, " Приостанавливать загрузку обложек во время запущенной игры", self.set_cov_pause_var, self._apply_cov_pause_setting)
        sgdb_row = WrapFrame(c_cov, bg=P["surface"], hgap=6, vgap=6)
        sgdb_row.pack(fill="x", pady=(8, 2))
        sgdb_lbl = tk.Label(sgdb_row, text="SteamGridDB ключ:", bg=P["surface"], fg=P["text_secondary"], font=(FONT_UI, 8))
        sgdb_row.add_item(sgdb_lbl)
        self.set_sgdb_entry = tk.Entry(
            sgdb_row,
            textvariable=self.set_sgdb_key_var,
            show="*",
            bg=P["input"],
            fg=P["text"],
            insertbackground=P["accent"],
            relief="flat",
            width=26,
            highlightthickness=1,
            highlightbackground=P["border_strong"],
            font=(FONT_MONO, 8),
        )
        sgdb_row.add_item(self.set_sgdb_entry)
        self.set_sgdb_toggle_btn = make_button(sgdb_row, "Показать", self._toggle_sgdb_visibility, variant="secondary", padx=8, pady=3, font_size=8)
        sgdb_row.add_item(self.set_sgdb_toggle_btn)
        sgdb_row.add_item(make_button(sgdb_row, "Сохранить ключ", self._save_sgdb_key_setting, variant="secondary", padx=10, pady=3, font_size=8))
        sgdb_hint = tk.Label(
            c_cov,
            text="Ключ не обязателен — без него работают кэш Steam, Steam Store, CheapShark и Wikipedia. Со SteamGridDB точнее подбираются широкие шапки для Valorant, модов и редких игр.",
            bg=P["surface"],
            fg=P["text_muted"],
            font=(FONT_UI, 8),
            anchor="w",
            justify="left",
        )
        sgdb_hint.pack(fill="x", pady=(2, 4))
        bind_dynamic_wrap(sgdb_hint, c_cov, margin=36, min_width=140)
        self.cov_info_lbl = tk.Label(c_cov, text="", bg=P["surface"], fg=P["text_secondary"], font=(FONT_MONO, 8), anchor="w", justify="left")
        self.cov_info_lbl.pack(fill="x", pady=(4, 10))
        bind_dynamic_wrap(self.cov_info_lbl, c_cov, margin=36, min_width=140)
        cov_btns = WrapFrame(c_cov, bg=P["surface"], hgap=6, vgap=6)
        cov_btns.pack(fill="x")
        cov_btns.add_item(make_button(cov_btns, "Загрузить недостающие", self._fetch_missing_covers_now, variant="secondary", padx=12, pady=5, font_size=8))
        cov_btns.add_item(make_button(cov_btns, "Открыть папку cache", self._open_cache_folder, variant="secondary", padx=12, pady=5, font_size=8))
        cov_btns.add_item(make_button(cov_btns, "Очистить кэш", self._clear_covers_cache, variant="secondary", padx=12, pady=5, font_size=8))

        c_dir = self._build_section_card(scroll.inner, f"Папка конфигов {CONFIG_EXT}", "Файлы можно редактировать напрямую в Блокноте")
        d_row = tk.Frame(c_dir, bg=P["surface"], pady=4)
        d_row.pack(fill="x")
        self.set_d_row = d_row
        self.set_dir_entry = tk.Entry(
            d_row,
            textvariable=self.set_cfg_dir_var,
            state="readonly",
            readonlybackground=P["input"],
            fg=P["text_secondary"],
            relief="flat",
            width=16,
            highlightthickness=1,
            highlightbackground=P["border_strong"],
            font=(FONT_MONO, 9),
        )
        self.set_dir_btns = tk.Frame(d_row, bg=P["surface"])
        make_button(self.set_dir_btns, "Открыть", lambda: open_path_in_explorer(self.vconf.configs_dir), variant="secondary", padx=12, pady=5).pack(side="left")
        make_button(self.set_dir_btns, "Изменить", self._pick_configs_dir, variant="secondary", padx=12, pady=5).pack(side="left", padx=(6, 0))

        c_scan = self._build_section_card(scroll.inner, "Дополнительные папки для автопоиска", "Помимо Steam, Epic Games, GOG, Ubisoft, EA и Riot")
        list_wrap = tk.Frame(c_scan, bg=P["border_strong"], padx=1, pady=1)
        list_wrap.pack(fill="x", pady=(2, 8))
        self.scan_dirs_list = tk.Listbox(
            list_wrap,
            bg=P["input"],
            fg=P["text"],
            selectbackground=P["surface_alt"],
            selectforeground=P["text"],
            height=4,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=(FONT_MONO, 9),
        )
        self.scan_dirs_list.pack(fill="x")
        s_btns = WrapFrame(c_scan, bg=P["surface"], hgap=6, vgap=6)
        s_btns.pack(fill="x")
        s_btns.add_item(make_button(s_btns, "Добавить папку", self._add_scan_dir, variant="secondary", padx=12, pady=5, font_size=8))
        s_btns.add_item(make_button(s_btns, "Удалить выбранную", self._remove_scan_dir, variant="secondary", padx=12, pady=5, font_size=8))

        c_db = self._build_section_card(scroll.inner, "База данных и откат")
        self.db_info_lbl = tk.Label(c_db, text="", bg=P["surface"], fg=P["text_secondary"], font=(FONT_MONO, 8), anchor="w", justify="left")
        self.db_info_lbl.pack(fill="x", pady=(0, 10))
        bind_dynamic_wrap(self.db_info_lbl, c_db, margin=36, min_width=140)
        db_btns = WrapFrame(c_db, bg=P["surface"], hgap=6, vgap=6)
        db_btns.pack(fill="x")
        db_btns.add_item(make_button(db_btns, "Резервная копия .db", self._backup_db, variant="secondary", padx=12, pady=6, font_size=8))
        db_btns.add_item(make_button(db_btns, "Показать файл БД", lambda: open_path_in_explorer(self.db.db_path), variant="secondary", padx=12, pady=6, font_size=8))
        db_btns.add_item(make_button(db_btns, "Восстановить систему", self._manual_restore, variant="warn", padx=12, pady=6, font_size=8))

        tk.Frame(scroll.inner, bg=P["bg"], height=20).pack()

    def _apply_custom_titlebar_setting(self) -> None:
        flag = bool(self.set_custom_tb_var.get())
        self.db.set_setting("custom_titlebar", flag)
        self._apply_titlebar_mode(flag)

    def _sync_settings_view_mode_btns(self) -> None:
        g_btn = getattr(self, "set_view_grid_btn", None)
        l_btn = getattr(self, "set_view_list_btn", None)
        if g_btn is None or l_btn is None:
            return
        for key, btn in (("grid", g_btn), ("list", l_btn)):
            active = self._view_mode == key
            btn.configure(
                bg=P["text"] if active else P["surface_alt"],
                activebackground=P["light_hover"] if active else P["surface_hover"],
                fg=P["bg"] if active else P["text_secondary"],
                activeforeground=P["bg"] if active else P["text"],
                icon_color=P["bg"] if active else P["text_muted"],
                icon_color_active=P["bg"] if active else P["text"],
                highlightbackground=P["text"] if active else P["border"],
                font=(FONT_UI, 8, "bold" if active else "normal"),
            )

    def _apply_mon_enabled_setting(self) -> None:
        self.monitor.set_enabled(self.set_mon_enabled_var.get())
        self._sync_sidebar_monitor_visibility()

    def _apply_mon_sidebar_setting(self) -> None:
        self.db.set_setting("monitor_sidebar_widget", self.set_mon_sidebar_var.get())
        self._sync_sidebar_monitor_visibility()

    def _apply_mon_pause_setting(self) -> None:
        flag = self.set_mon_pause_game_var.get()
        self._mon_pause_game_var.set(flag)
        self.db.set_setting("monitor_pause_in_game", flag)
        if self.launcher.is_running():
            self.monitor.set_game_paused(flag)

    def _apply_cov_enabled_setting(self) -> None:
        enabled = self.set_cov_enabled_var.get()
        self.covers.set_enabled(enabled)
        if enabled:
            self.covers.enqueue_missing()
        self._refresh_cover_stats_label()

    def _apply_cov_pause_setting(self) -> None:
        flag = self.set_cov_pause_var.get()
        self.db.set_setting("covers_pause_in_game", flag)
        self.covers.set_paused(self.launcher.is_running() and flag)

    def _refresh_cover_stats_label(self) -> None:
        count, total_bytes = self.covers.get_cache_stats()
        size_mb = total_bytes / (1024.0 * 1024.0)
        pending = self.covers.pending_count()
        cw, ch = target_cover_size()
        mode_note = f"JPEG {cw}x{ch} (Pillow)" if has_pillow() else f"PNG {cw}x{ch} (Windows)"
        status_txt = f"В очереди: {pending}" if pending else ("Включено" if self.covers.enabled else "Отключено")
        self.cov_info_lbl.configure(
            text=f"Папка: {self.covers.cache_dir}\nФайлов: {count}  |  Размер: {size_mb:.2f} МБ  |  Формат: {mode_note}  |  {status_txt}"
        )

    def _toggle_sgdb_visibility(self) -> None:
        self._sgdb_visible = not self._sgdb_visible
        self.set_sgdb_entry.configure(show="" if self._sgdb_visible else "*")
        self.set_sgdb_toggle_btn.configure(text="Скрыть" if self._sgdb_visible else "Показать")

    def _save_sgdb_key_setting(self) -> None:
        key = self.set_sgdb_key_var.get().strip()
        self.covers.set_steamgriddb_key(key)
        self.covers.reset_misses()
        msg = "Ключ SteamGridDB сохранён." if key else "Ключ SteamGridDB очищен."
        messagebox.showinfo(APP_NAME, msg, parent=self)

    def _fetch_missing_covers_now(self) -> None:
        if not self.covers.enabled:
            messagebox.showinfo(APP_NAME, "Сначала включите опцию загрузки обложек из сети.", parent=self)
            return
        queued = self.covers.enqueue_missing(reset_misses=True)
        self._refresh_cover_stats_label()
        if queued == 0:
            messagebox.showinfo(APP_NAME, "У всех игр уже есть обложки или загрузка уже выполняется.", parent=self)
        else:
            messagebox.showinfo(APP_NAME, f"Поставлено в очередь загрузки: {queued}. Обложки появятся на карточках автоматически.", parent=self)

    def _open_cache_folder(self) -> None:
        try:
            self.covers.cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        open_path_in_explorer(self.covers.cache_dir)

    def _clear_covers_cache(self) -> None:
        count, _ = self.covers.get_cache_stats()
        if count == 0 and not self.covers.cache_dir.is_dir():
            messagebox.showinfo(APP_NAME, "Кэш обложек уже пуст.", parent=self)
            return
        if not messagebox.askyesno(
            APP_NAME,
            "Удалить все скачанные обложки из папки cache?\nПользовательские обложки из других папок останутся нетронутыми.",
            parent=self,
        ):
            return
        removed, freed = self.covers.clear_cache()
        self._cover_cache.clear()
        self._render_games_grid(force=True)
        self._refresh_cover_stats_label()
        messagebox.showinfo(APP_NAME, f"Удалено файлов: {removed} ({freed / (1024.0 * 1024.0):.2f} МБ).", parent=self)

    def _refresh_settings_view(self) -> None:
        self.set_custom_tb_var.set(self.db.get_bool_setting("custom_titlebar", False))
        self._sync_settings_view_mode_btns()
        self.set_ask_var.set(self.db.get_bool_setting("ask_config_on_launch", True))
        self.set_restore_var.set(self.db.get_bool_setting("restore_on_exit", True))
        self.set_min_var.set(self.db.get_bool_setting("minimize_on_launch", True))
        names = self.vconf.list_names()
        self.set_global_cfg_box.configure(values=["(не назначен)", *names])
        current_g = self.db.get_setting("default_global_config", "")
        self.set_global_cfg_var.set(current_g if current_g in names else "(не назначен)")
        self.set_cfg_dir_var.set(str(self.vconf.configs_dir))

        self.set_mon_enabled_var.set(self.monitor.enabled)
        self.set_mon_sidebar_var.set(self.db.get_bool_setting("monitor_sidebar_widget", True))
        pause_g = self.db.get_bool_setting("monitor_pause_in_game", False)
        self.set_mon_pause_game_var.set(pause_g)
        self._mon_pause_game_var.set(pause_g)
        self.set_mon_save_var.set(self.db.get_bool_setting("monitor_save_history", True))
        self.set_mon_interval_var.set(str(self.db.get_int_setting("monitor_interval_sec", 2)))
        self.set_mon_retention_var.set(str(self.db.get_int_setting("monitor_retention_hours", 24)))
        self.set_cov_enabled_var.set(self.covers.enabled)
        self.set_cov_pause_var.set(self.db.get_bool_setting("covers_pause_in_game", True))
        self.set_sgdb_key_var.set(self.covers.get_steamgriddb_key())
        self._refresh_cover_stats_label()

        self.scan_dirs_list.delete(0, "end")
        for line in self.db.get_setting("custom_scan_dirs", "").splitlines():
            if line.strip():
                self.scan_dirs_list.insert("end", line.strip())

        size_kb = self.db.db_path.stat().st_size / 1024.0 if self.db.db_path.exists() else 0.0
        counts = self.db.get_counts()
        self.db_info_lbl.configure(
            text=(
                f"Файл: {self.db.db_path}\n"
                f"Размер: {size_kb:.1f} КБ  |  Игр: {counts['games']}  |  "
                f"Конфигов: {counts['configs']}  |  Запусков: {counts['history']}  |  Точек мониторинга: {counts['telemetry']}"
            )
        )

    def _save_global_cfg_setting(self, _event: tk.Event[Any]) -> None:
        val = self.set_global_cfg_var.get()
        self.db.set_setting("default_global_config", "" if val == "(не назначен)" else val)

    def _pick_configs_dir(self) -> None:
        chosen = filedialog.askdirectory(parent=self, title=f"Выберите папку для {CONFIG_EXT}")
        if not chosen:
            return
        self.vconf.set_configs_dir(Path(chosen))
        self._current_cfg_name = None
        self._refresh_settings_view()
        self._refresh_sidebar_meta()

    def _add_scan_dir(self) -> None:
        chosen = filedialog.askdirectory(parent=self, title="Выберите папку с играми")
        if not chosen:
            return
        existing = list(self.scan_dirs_list.get(0, "end"))
        if chosen not in existing:
            existing.append(chosen)
            self.db.set_setting("custom_scan_dirs", "\n".join(existing))
            self._refresh_settings_view()

    def _remove_scan_dir(self) -> None:
        sel = self.scan_dirs_list.curselection()
        if not sel:
            return
        existing = list(self.scan_dirs_list.get(0, "end"))
        existing.pop(int(sel[0]))
        self.db.set_setting("custom_scan_dirs", "\n".join(existing))
        self._refresh_settings_view()

    def _backup_db(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Сохранить резервную копию БД",
            initialfile=f"zeto_backup_{stamp}.db",
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db")],
        )
        if not dest:
            return
        self.db.backup_to(Path(dest))
        messagebox.showinfo(APP_NAME, f"Резервная копия сохранена:\n{dest}", parent=self)

    def _on_close(self) -> None:
        if self._editor_dirty and not self._confirm_discard_config():
            return
        if self.launcher.is_running():
            if not messagebox.askyesno(
                APP_NAME,
                "Сейчас активна игровая сессия оптимизации.\nОстановить отслеживание, вернуть настройки Windows и выйти?",
                parent=self,
            ):
                return
            self.launcher.request_stop()
            deadline = time.monotonic() + 5.0
            while self.launcher.is_running() and time.monotonic() < deadline:
                self.update()
                time.sleep(0.1)
        self._closing = True
        self._finish_display_stretch_test(silent=True)
        self._stop_live_preview()
        for job_attr in ("_relayout_job", "_zoom_relayout_job", "_highlight_job", "_responsive_job", "_display_watch_job", "_cover_refresh_job", "_display_test_job"):
            job_id = getattr(self, job_attr, None)
            if job_id is not None:
                try:
                    self.after_cancel(job_id)
                except tk.TclError:
                    pass
                setattr(self, job_attr, None)
        self.covers.remove_listener(self._on_cover_ready)
        self.covers.stop()
        self.monitor.remove_listener(self._on_monitor_sample)
        self.monitor.stop()
        try:
            if self.state() == "normal":
                self.db.set_setting("window_geometry", self.geometry())
        except tk.TclError:
            pass
        self.destroy()
