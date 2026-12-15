from __future__ import annotations

from pathlib import Path
from typing import Any
import ctypes
import os
import subprocess
import time

from .constants import (
    APP_NAME,
    APP_VERSION,
    BUILTIN_PRESETS,
    CONFIG_EXT,
    DEFAULT_CONFIG_VALUES,
    is_windows,
)
from .database import Database
from .launcher import GameLauncher
from .monitor import HardwareMonitor
from .scanner import scan_all_games
from .vconf import VconfManager, summarize_config


class _Ansi:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    RED = "\033[91m"
    DARK_RED = "\033[31m"
    WHITE = "\033[97m"
    LIGHT = "\033[37m"
    GRAY = "\033[90m"
    YELLOW = "\033[93m"


def _enable_ansi() -> bool:
    if not is_windows():
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        if not kernel32.SetConsoleMode(handle, mode.value | 0x0004):
            return False
        return True
    except Exception:
        return False


def _set_title(text: str) -> None:
    if is_windows():
        try:
            ctypes.windll.kernel32.SetConsoleTitleW(text)
        except Exception:
            pass


def _clear() -> None:
    os.system("cls" if is_windows() else "clear")


def _format_duration(seconds: int) -> str:
    sec = max(0, int(seconds))
    hours, rem = divmod(sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}ч {minutes:02d}м"
    if minutes:
        return f"{minutes}м {secs:02d}с"
    return f"{secs}с"


def _fmt_temp(val: float | None) -> str:
    return f"{val:.1f} °C" if val is not None else "Н/Д"


class TerminalApp:
    def __init__(
        self,
        db: Database,
        vconf: VconfManager,
        launcher: GameLauncher,
        monitor: HardwareMonitor,
    ) -> None:
        self.db = db
        self.vconf = vconf
        self.launcher = launcher
        self.monitor = monitor
        self.ansi = _enable_ansi()

    def _c(self, code: str, text: str) -> str:
        if not self.ansi:
            return text
        return f"{code}{text}{_Ansi.RESET}"

    def _line(self, width: int = 76) -> str:
        return self._c(_Ansi.GRAY, "─" * width)

    def _bar(self, pct: float | None, width: int = 24) -> str:
        if pct is None:
            return self._c(_Ansi.GRAY, "░" * width)
        clamped = max(0.0, min(100.0, float(pct)))
        filled = int(round((clamped / 100.0) * width))
        col = _Ansi.RED if clamped >= 75.0 else _Ansi.WHITE
        return self._c(col, "█" * filled) + self._c(_Ansi.GRAY, "░" * (width - filled))

    def _pause(self, prompt: str = "Нажмите Enter для продолжения...") -> None:
        try:
            input("\n" + self._c(_Ansi.GRAY, prompt))
        except (EOFError, KeyboardInterrupt):
            print()

    def _ask(self, prompt: str) -> str:
        try:
            return input(self._c(_Ansi.RED, " > ") + prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return "0"

    def log_event(self, level: str, message: str) -> None:
        color_map = {
            "OK": _Ansi.WHITE + _Ansi.BOLD,
            "INFO": _Ansi.LIGHT,
            "SKIP": _Ansi.GRAY,
            "WARN": _Ansi.YELLOW,
            "ERR": _Ansi.RED + _Ansi.BOLD,
        }
        badge = self._c(color_map.get(level, _Ansi.WHITE), f"[{level:<4}]")
        stamp = self._c(_Ansi.GRAY, time.strftime("%H:%M:%S"))
        print(f"  {stamp} {badge} {message}")

    def _header(self, subtitle: str = "") -> None:
        _clear()
        _set_title(f"{APP_NAME} {APP_VERSION} — Terminal Launcher")
        banner = [
            "  ███████╗███████╗████████╗ ██████╗ ",
            "  ╚══███╔╝██╔════╝╚══██╔══╝██╔═══██╗",
            "    ███╔╝ █████╗     ██║   ██║   ██║",
            "   ███╔╝  ██╔══╝     ██║   ██║   ██║",
            "  ███████╗███████╗   ██║   ╚██████╔╝",
            "  ╚══════╝╚══════╝   ╚═╝    ╚═════╝ ",
        ]
        print()
        for row in banner:
            print(self._c(_Ansi.RED + _Ansi.BOLD, row))
        counts = self.db.get_counts()
        mon_state = self._c(_Ansi.RED, "ВКЛ") if self.monitor.enabled else self._c(_Ansi.GRAY, "ВЫКЛ")
        meta = (
            f"  v{APP_VERSION}  |  "
            f"Игр: {counts['games']}  |  "
            f"Конфигов {CONFIG_EXT}: {counts['configs']}  |  "
            f"Мониторинг: "
        )
        print(self._c(_Ansi.GRAY, meta) + mon_state + self._c(_Ansi.GRAY, f"  |  БД: {self.db.db_path.name}"))
        if self.launcher.has_pending_restore():
            print(self._c(_Ansi.YELLOW, "  [!] Обнаружен неоткаченный снимок системы — выберите [8] для восстановления."))
        print("  " + self._line())
        if subtitle:
            print("  " + self._c(_Ansi.BOLD + _Ansi.WHITE, subtitle))
            print("  " + self._line())

    def _pick_config(self, default_name: str = "", allow_none: bool = True) -> tuple[bool, str]:
        configs = self.vconf.list_configs()
        print()
        if allow_none:
            print(f"  {self._c(_Ansi.GRAY, '[0]')} Без конфига (чистый запуск)")
        for idx, item in enumerate(configs, start=1):
            name = item["name"]
            try:
                vals, extra, _, _ = self.vconf.load(name)
                brief = summarize_config(vals, extra)
            except OSError:
                brief = ""
            mark = self._c(_Ansi.RED, " *") if default_name and name.lower() == default_name.lower() else ""
            num = self._c(_Ansi.RED, f"[{idx}]")
            print(f"  {num} {self._c(_Ansi.WHITE, name + CONFIG_EXT)}{mark}")
            if brief:
                print(f"      {self._c(_Ansi.GRAY, brief)}")
        print("  " + self._line())
        hint = f"Выберите номер (Enter = {default_name}{CONFIG_EXT}, q = назад): " if default_name else "Выберите номер (q = назад): "
        choice = self._ask(hint)
        if choice.lower() in ("q", "quit", "back"):
            return False, ""
        if choice == "" and default_name:
            return True, default_name
        if choice == "0" and allow_none:
            return True, ""
        if choice.isdigit():
            pos = int(choice)
            if 1 <= pos <= len(configs):
                return True, configs[pos - 1]["name"]
        print(self._c(_Ansi.RED, "  Неверный выбор."))
        time.sleep(0.8)
        return False, ""

    def _menu_launch_game(self) -> None:
        while True:
            self._header("ЗАПУСК ИГРЫ")
            games = self.db.list_games(sort_by=self.db.get_setting("sort_by", "recent"))
            if not games:
                print(self._c(_Ansi.LIGHT, "  Библиотека пуста. Выполните автопоиск [3] или добавьте игру [4]."))
                self._pause()
                return
            for idx, game in enumerate(games, start=1):
                cfg = game["default_config"]
                cfg_str = self._c(_Ansi.RED, f"{cfg}{CONFIG_EXT}") if cfg else self._c(_Ansi.GRAY, "без конфига")
                src = self._c(_Ansi.GRAY, f"[{game['source'].upper()}]")
                star = self._c(_Ansi.RED, "★ ") if game["favorite"] else ""
                num = self._c(_Ansi.RED, f"[{idx:>2}]")
                print(f"  {num} {star}{self._c(_Ansi.WHITE, game['name'])} {src}  —  {cfg_str}")
            print()
            print(f"  {self._c(_Ansi.GRAY, '[ 0]')} Назад")
            print("  " + self._line())
            raw = self._ask("Выберите игру: ")
            if raw in ("0", "q", ""):
                return
            if not raw.isdigit() or not (1 <= int(raw) <= len(games)):
                print(self._c(_Ansi.RED, "  Неверный номер игры."))
                time.sleep(0.8)
                continue
            game = games[int(raw) - 1]
            self._header(f"ВЫБОР КОНФИГА: {game['name']}")
            fallback = game["default_config"] or self.db.get_setting("default_global_config", "")
            ok, selected_cfg = self._pick_config(default_name=fallback, allow_none=True)
            if not ok:
                continue
            self.run_game_session(game, config_name=selected_cfg)
            self._pause()
            return

    def run_game_session(self, game: dict[str, Any], config_name: str = "", config_path: Path | None = None) -> None:
        label = config_path.name if config_path else (f"{config_name}{CONFIG_EXT}" if config_name else "без конфига")
        self._header(f"АКТИВНАЯ СЕССИЯ: {game['name']} ({label})")
        print(self._c(_Ansi.GRAY, "  Нажмите Ctrl+C, чтобы остановить отслеживание и откатить систему.\n"))
        thread = self.launcher.launch_game(
            game=game,
            config_name=config_name,
            config_path=config_path,
            on_log=self.log_event,
            blocking=False,
        )
        if thread is None:
            return
        try:
            while thread.is_alive():
                thread.join(timeout=0.4)
        except KeyboardInterrupt:
            print()
            self.log_event("WARN", "Получен сигнал прерывания, откатываем изменения...")
            self.launcher.request_stop()
            thread.join()

    def run_standalone_session(self, config_name: str = "", config_path: Path | None = None) -> None:
        label = config_path.name if config_path else f"{config_name}{CONFIG_EXT}"
        self._header(f"РЕЖИМ ПРОФИЛЯ: {label}")
        print(self._c(_Ansi.GRAY, "  После завершения игры нажмите Enter или Ctrl+C для автоматического отката.\n"))
        thread = self.launcher.apply_standalone_config(
            config_name=config_name,
            config_path=config_path,
            on_log=self.log_event,
            blocking=False,
        )
        if thread is None:
            return
        try:
            time.sleep(0.6)
            input(self._c(_Ansi.RED, "\n  [Enter] Остановить профиль и вернуть настройки Windows... "))
        except (KeyboardInterrupt, EOFError):
            print()
        self.launcher.request_stop()
        thread.join()

    def run_live_monitor(self) -> None:
        was_enabled = self.monitor.enabled
        if not was_enabled:
            self._header("МОНИТОРИНГ СИСТЕМЫ (ОТКЛЮЧЁН)")
            print(self._c(_Ansi.GRAY, "  Фоновый мониторинг сейчас выключен в настройках zeto.db."))
            ans = self._ask("Включить мониторинг и открыть экран показателей? (y/n): ").lower()
            if ans not in ("y", "yes", "д", "да"):
                return
            self.monitor.set_enabled(True)
        else:
            self.monitor.start()

        try:
            while True:
                sample = self.monitor.latest or self.monitor.collect_once()
                self._header("МОНИТОРИНГ НАГРУЗКИ И ТЕМПЕРАТУР")
                cpu = float(sample.get("cpu_pct", 0.0))
                ram = float(sample.get("ram_pct", 0.0))
                ram_u = float(sample.get("ram_used_mb", 0.0)) / 1024.0
                ram_t = float(sample.get("ram_total_mb", 0.0)) / 1024.0
                vram = sample.get("vram_pct")
                vram_u = sample.get("vram_used_mb")
                vram_t = sample.get("vram_total_mb")
                gpu = sample.get("gpu_pct")
                disk = float(sample.get("disk_pct", 0.0))
                dr = float(sample.get("disk_read_mbs", 0.0))
                dw = float(sample.get("disk_write_mbs", 0.0))

                print(f"  {self._c(_Ansi.WHITE, 'CPU '):<12} {self._bar(cpu)}  {cpu:5.1f}%   ({_fmt_temp(sample.get('cpu_temp'))})")
                print(f"  {self._c(_Ansi.WHITE, 'RAM '):<12} {self._bar(ram)}  {ram:5.1f}%   ({ram_u:.1f} / {ram_t:.1f} ГБ)")
                if vram is not None and vram_u is not None and vram_t:
                    gpu_extra = f" · GPU {gpu:.0f}%" if gpu is not None else ""
                    print(f"  {self._c(_Ansi.WHITE, 'VRAM'):<12} {self._bar(vram)}  {vram:5.1f}%   ({int(vram_u)} / {int(vram_t)} МБ{gpu_extra})")
                else:
                    print(f"  {self._c(_Ansi.WHITE, 'VRAM'):<12} {self._bar(None)}    Н/Д")
                print(f"  {self._c(_Ansi.WHITE, 'DISK'):<12} {self._bar(disk)}  {disk:5.1f}%   (R {dr:.1f} / W {dw:.1f} МБ/с)")

                print("\n  " + self._c(_Ansi.WHITE + _Ansi.BOLD, "Температуры датчиков:"))
                sensors = sample.get("sensors") or {}
                if sensors:
                    for sname, sval in sorted(sensors.items()):
                        col = _Ansi.RED if sval >= 85 else (_Ansi.YELLOW if sval >= 70 else _Ansi.WHITE)
                        print(f"    {self._c(_Ansi.GRAY, '▪')} {sname:<34} {self._c(col, f'{sval:.1f} °C')}")
                else:
                    print(f"    {self._c(_Ansi.GRAY, 'Датчики недоступны (запустите от администратора или с LibreHardwareMonitor).')}")

                interval = max(1, self.db.get_int_setting("monitor_interval_sec", 2))
                print("\n  " + self._line())
                print(self._c(_Ansi.GRAY, f"  Обновление каждые {interval} сек. Нажмите Ctrl+C для выхода в меню."))
                time.sleep(interval)
        except KeyboardInterrupt:
            print()
            self.monitor.stop()

    def _menu_apply_standalone(self) -> None:
        self._header(f"БЫСТРОЕ ПРИМЕНЕНИЕ {CONFIG_EXT.upper()}")
        configs = self.vconf.list_configs()
        if not configs:
            print(self._c(_Ansi.LIGHT, f"  Нет доступных файлов {CONFIG_EXT}."))
            self._pause()
            return
        ok, selected = self._pick_config(allow_none=False)
        if not ok or not selected:
            return
        self.run_standalone_session(config_name=selected)
        self._pause()

    def _menu_scan_games(self) -> None:
        self._header("АВТОПОИСК ИГР")
        print(self._c(_Ansi.LIGHT, "  Сканирование Steam, Epic Games, GOG, Ubisoft, EA, Riot и папок..."))
        raw_dirs = self.db.get_setting("custom_scan_dirs", "")
        custom_dirs = [p.strip() for p in raw_dirs.splitlines() if p.strip()]
        existing = {g["exe_path"] for g in self.db.list_games()}
        found = scan_all_games(custom_folders=custom_dirs or None, existing_exe_paths=existing)
        if not found:
            print(self._c(_Ansi.GRAY, "\n  Новых игр не обнаружено."))
            self._pause()
            return
        print(self._c(_Ansi.WHITE, f"\n  Найдено новых игр: {len(found)}\n"))
        for idx, item in enumerate(found, start=1):
            print(f"  {self._c(_Ansi.RED, f'[{idx:>2}]')} {item.name} {self._c(_Ansi.GRAY, f'[{item.source.upper()}]')}")
            print(f"       {self._c(_Ansi.GRAY, item.exe_path)}")
        print("  " + self._line())
        answer = self._ask("Добавить все [a], номера через запятую или [0] отмена: ").lower()
        if answer in ("0", "", "q"):
            return
        indices: list[int] = []
        if answer in ("a", "all", "y", "yes", "д", "да"):
            indices = list(range(len(found)))
        else:
            for part in answer.split(","):
                tok = part.strip()
                if tok.isdigit() and 1 <= int(tok) <= len(found):
                    indices.append(int(tok) - 1)
        added = 0
        for idx in dict.fromkeys(indices):
            try:
                self.db.add_game(found[idx].to_dict())
                added += 1
            except ValueError:
                continue
        print(self._c(_Ansi.WHITE, f"\n  Добавлено в библиотеку: {added}"))
        self._pause()

    def _menu_add_game(self) -> None:
        self._header("ДОБАВИТЬ ИГРУ ВРУЧНУЮ")
        raw_exe = self._ask("Путь к файлу .exe: ").strip('"')
        if not raw_exe or raw_exe == "0":
            return
        exe = Path(raw_exe)
        default_title = exe.stem
        name = self._ask(f"Название [{default_title}]: ") or default_title
        args = self._ask("Аргументы запуска (необязательно): ")
        ok, default_cfg = self._pick_config(allow_none=True)
        cfg_value = default_cfg if ok else ""
        try:
            self.db.add_game(
                {
                    "name": name,
                    "exe_path": str(exe),
                    "working_dir": str(exe.parent),
                    "launch_args": args,
                    "default_config": cfg_value,
                    "source": "manual",
                    "monitor_process": exe.name,
                }
            )
            print(self._c(_Ansi.WHITE, f"\n  Игра «{name}» сохранена в {self.db.db_path.name}."))
        except ValueError as exc:
            print(self._c(_Ansi.RED, f"\n  Ошибка: {exc}"))
        self._pause()

    def _menu_create_config_wizard(self) -> None:
        self._header(f"СОЗДАНИЕ КОНФИГА {CONFIG_EXT}")
        name = self._ask("Имя нового конфига: ")
        if not name or name == "0":
            return
        print(f"\n  {self._c(_Ansi.GRAY, 'Шаблоны:')} {', '.join(BUILTIN_PRESETS.keys())} (Enter = пустой)")
        preset = self._ask("Базовый шаблон: ")
        values = dict(DEFAULT_CONFIG_VALUES)
        if preset in BUILTIN_PRESETS:
            values.update(BUILTIN_PRESETS[preset])
        desc = self._ask(f"Описание [{values['description']}]: ")
        if desc:
            values["description"] = desc
        res_raw = self._ask("Разрешение ШxВ (например 1440x1080, Enter = оставить): ").lower()
        if "x" in res_raw:
            parts = res_raw.split("x", 1)
            if parts[0].strip().isdigit() and parts[1].strip().isdigit():
                values["resolution_change"] = True
                values["resolution_width"] = int(parts[0].strip())
                values["resolution_height"] = int(parts[1].strip())
        scale_raw = self._ask("Масштаб [keep / aspect_ratio / stretch / center / integer]: ").lower()
        if scale_raw in ("keep", "aspect_ratio", "stretch", "center", "integer"):
            values["scaling_mode"] = scale_raw
            if scale_raw != "keep":
                perf = self._ask("Выполнять масштабирование на [gpu / display / keep]: ").lower()
                if perf in ("gpu", "display", "keep"):
                    values["scaling_performer"] = perf
                igpu_raw = self._ask("Режим ноутбука/встройки [auto / ccd_force / ccd_borderless / off]: ").lower()
                if igpu_raw in ("auto", "ccd_force", "ccd_borderless", "off"):
                    values["igpu_stretch_mode"] = igpu_raw
                    if igpu_raw in ("ccd_force", "ccd_borderless"):
                        values["igpu_nearest_res"] = True
                    if igpu_raw == "ccd_borderless":
                        values["display_mode"] = "borderless"
                        values["force_borderless_window"] = True
        hz_raw = self._ask("Частота экрана Гц (0 = не менять): ")
        if hz_raw.isdigit():
            values["refresh_rate"] = int(hz_raw)
        fps_raw = self._ask("Лимит FPS (0 = без лимита): ")
        if fps_raw.isdigit():
            values["fps_limit"] = int(fps_raw)
        gamma_raw = self._ask("Гамма 0.5-2.5 (Enter = не менять): ").replace(",", ".")
        if gamma_raw:
            try:
                values["gamma_enabled"] = True
                values["gamma"] = float(gamma_raw)
            except ValueError:
                pass
        prio = self._ask("Приоритет [normal / above_normal / high]: ").lower()
        if prio in ("normal", "above_normal", "high", "realtime"):
            values["process_priority"] = prio
        plan = self._ask("Питание [keep / high_performance / ultimate_performance / balanced]: ").lower()
        if plan in ("keep", "high_performance", "ultimate_performance", "balanced"):
            values["power_plan"] = plan
        try:
            saved, path = self.vconf.save_values(name, values)
            print(self._c(_Ansi.WHITE, f"\n  Сохранён файл: {path.name} ({saved})"))
        except ValueError as exc:
            print(self._c(_Ansi.RED, f"\n  Ошибка: {exc}"))
        self._pause()

    def _menu_configs(self) -> None:
        while True:
            self._header(f"УПРАВЛЕНИЕ КОНФИГАМИ {CONFIG_EXT}")
            print(f"  {self._c(_Ansi.GRAY, 'Папка:')} {self.vconf.configs_dir}\n")
            configs = self.vconf.list_configs()
            for idx, item in enumerate(configs, start=1):
                print(f"  {self._c(_Ansi.RED, f'[{idx}]')} {self._c(_Ansi.WHITE, item['name'] + CONFIG_EXT)}")
                if item["description"]:
                    print(f"      {self._c(_Ansi.GRAY, item['description'])}")
            print()
            print(f"  {self._c(_Ansi.RED, '[n]')} Создать новый конфиг")
            print(f"  {self._c(_Ansi.RED, '[v]')} Просмотреть строки конфига")
            print(f"  {self._c(_Ansi.RED, '[e]')} Открыть конфиг в Блокноте")
            print(f"  {self._c(_Ansi.RED, '[d]')} Удалить конфиг")
            print(f"  {self._c(_Ansi.GRAY, '[0]')} Назад")
            print("  " + self._line())
            action = self._ask("Действие: ").lower()
            if action in ("0", "q", ""):
                return
            if action == "n":
                self._menu_create_config_wizard()
            elif action in ("v", "e", "d") and configs:
                ok, picked = self._pick_config(allow_none=False)
                if not ok or not picked:
                    continue
                if action == "v":
                    self._header(f"СОДЕРЖИМОЕ: {picked}{CONFIG_EXT}")
                    for line_no, text_line in enumerate(self.vconf.read_text(picked).splitlines(), start=1):
                        print(f"  {self._c(_Ansi.GRAY, f'{line_no:>3} |')} {text_line}")
                    self._pause()
                elif action == "e":
                    target = self.vconf.get_path(picked)
                    if is_windows():
                        subprocess.Popen(["notepad.exe", str(target)])
                        print(self._c(_Ansi.WHITE, f"  Открыт в Блокноте: {target.name}"))
                    else:
                        print(self._c(_Ansi.LIGHT, f"  Путь к файлу: {target}"))
                    self._pause()
                    self.vconf.sync()
                elif action == "d":
                    confirm = self._ask(f"Удалить {picked}{CONFIG_EXT}? (y/n): ").lower()
                    if confirm in ("y", "yes", "д", "да"):
                        self.vconf.delete(picked)
                        print(self._c(_Ansi.WHITE, "  Удалено."))
                        time.sleep(0.7)

    def _menu_history(self) -> None:
        self._header("ИСТОРИЯ ЗАПУСКОВ")
        rows = self.db.list_history(limit=20)
        if not rows:
            print(self._c(_Ansi.GRAY, "  История пока пуста."))
            self._pause()
            return
        for row in rows:
            cfg = f"{row['config_name']}{CONFIG_EXT}" if row["config_name"] else "без конфига"
            dur = _format_duration(int(row["duration_sec"]))
            status = row["status"]
            st_color = _Ansi.WHITE if status == "completed" else (_Ansi.YELLOW if status == "stopped" else _Ansi.RED)
            print(
                f"  {self._c(_Ansi.GRAY, row['started_at'])}  "
                f"{self._c(st_color, f'[{status:<9}]')}  "
                f"{self._c(_Ansi.WHITE, row['game_name'])}  "
                f"{self._c(_Ansi.GRAY, f'({cfg}, {dur})')}"
            )
        self._pause()

    def _menu_restore(self) -> None:
        self._header("ВОССТАНОВЛЕНИЕ СИСТЕМЫ")
        self.launcher.restore_now(on_log=self.log_event)
        self._pause()

    def run(self, launch_gui_cb: Any = None) -> None:
        while True:
            self._header("ГЛАВНОЕ МЕНЮ")
            mon_toggle = "Выключить мониторинг в БД" if self.monitor.enabled else "Включить мониторинг в БД"
            items = [
                ("1", "Запустить игру с выбором конфига"),
                ("2", f"Применить {CONFIG_EXT} напрямую (режим профиля)"),
                ("3", "Автопоиск игр на ПК"),
                ("4", "Добавить игру вручную"),
                ("5", f"Конфиги {CONFIG_EXT} (создать / Блокнот / просмотр)"),
                ("6", "История запусков"),
                ("7", "Мониторинг нагрузки и температур"),
                ("8", "Восстановить настройки системы"),
                ("9", "Открыть графический интерфейс (GUI)"),
                ("m", mon_toggle),
                ("0", "Выход"),
            ]
            for key, label in items:
                color = _Ansi.GRAY if key in ("0", "m") else _Ansi.RED
                t_col = _Ansi.GRAY if key == "0" else _Ansi.WHITE
                print(f"  {self._c(color, f'[{key}]')} {self._c(t_col, label)}")
            print("  " + self._line())
            choice = self._ask("Выберите пункт: ").lower()
            if choice == "1":
                self._menu_launch_game()
            elif choice == "2":
                self._menu_apply_standalone()
            elif choice == "3":
                self._menu_scan_games()
            elif choice == "4":
                self._menu_add_game()
            elif choice == "5":
                self._menu_configs()
            elif choice == "6":
                self._menu_history()
            elif choice == "7":
                self.run_live_monitor()
            elif choice == "8":
                self._menu_restore()
            elif choice == "9":
                if callable(launch_gui_cb):
                    launch_gui_cb()
                return
            elif choice == "m":
                self.monitor.set_enabled(not self.monitor.enabled)
                self.monitor.stop()
            elif choice in ("0", "q", "exit"):
                return
