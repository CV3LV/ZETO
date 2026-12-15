from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
import os
import subprocess
import threading
import time

from .constants import CONFIG_EXT, DEFAULT_CONFIG_VALUES, is_windows
from .crosshair import extract_crosshair_dict, parse_crosshair_profiles
from .database import Database
from .macros import MacroRunner, has_overlay_or_crosshair_macros, parse_macros_from_extra
from .monitor import HardwareMonitor
from .optimizer import (
    SystemOptimizer,
    build_launch_args,
    find_pids_by_name,
    get_foreground_pid,
    is_pid_alive,
    parse_env_vars,
    split_cli_args,
)
from .overlay import FpsSampler, OVERLAY_DEFAULTS, OVERLAY_PRESET_PATCHES, OverlayController, compact_overlay_metrics
from .vconf import VconfManager, coerce_values

LogListener = Callable[[str, str], None]
StateListener = Callable[["ActiveSession | None"], None]


@dataclass
class ActiveSession:
    title: str
    config_name: str
    started_monotonic: float
    started_at: str
    game_id: int | None = None
    standalone: bool = False
    logs: list[str] = field(default_factory=list)
    stop_event: threading.Event = field(default_factory=threading.Event)


def _needs_session_extras(config: dict[str, Any], extra_lines: list[str]) -> bool:
    if bool(config.get("crosshair_enabled")) or bool(config.get("overlay_enabled")):
        return True
    if str(config.get("crosshair_toggle_hotkey", "")).strip():
        return True
    if str(config.get("overlay_toggle_hotkey", "")).strip():
        return True
    if bool(config.get("macros_enabled")):
        macros = parse_macros_from_extra(extra_lines)
        if any(m.get("enabled", True) and m.get("trigger") for m in macros):
            return True
    return False


class _SessionExtras:
    def __init__(
        self,
        db: Database,
        optimizer: SystemOptimizer,
        monitor: HardwareMonitor | None,
        config: dict[str, Any],
        extra_lines: list[str],
        snapshot: dict[str, Any],
        config_name: str,
        monitor_name: str,
        started_monotonic: float,
        log: LogListener,
    ) -> None:
        self._db = db
        self._optimizer = optimizer
        self._monitor = monitor
        self._sampler: HardwareMonitor | None = None
        self._config = dict(config)
        self._extra_lines = list(extra_lines)
        self._snapshot = snapshot
        self._config_name = config_name
        self._monitor_name = monitor_name
        self._started_monotonic = started_monotonic
        self._log = log
        self._lock = threading.Lock()
        self._color_lock = threading.Lock()
        self._tracked_pids: list[int] = []
        self._overlay_cfg = {k: self._config.get(k, OVERLAY_DEFAULTS[k]) for k in OVERLAY_DEFAULTS}
        self._controller: OverlayController | None = None
        self._fps_sampler: FpsSampler | None = None
        self._macro_runner: MacroRunner | None = None
        self._stop = threading.Event()
        self._feeder_thread: threading.Thread | None = None
        self._last_focused: bool | None = None

    def set_tracked_pids(self, pids: list[int]) -> None:
        with self._lock:
            self._tracked_pids = [int(p) for p in pids if int(p) > 0]

    def _get_tracked_pids(self) -> list[int]:
        with self._lock:
            return list(self._tracked_pids)

    def _is_target_focused(self) -> bool:
        pids = self._get_tracked_pids()
        if not pids:
            return True
        fg = get_foreground_pid()
        if fg is None:
            return True
        return fg in pids

    def start(self, initial_pids: list[int] | None = None) -> None:
        if initial_pids:
            self.set_tracked_pids(initial_pids)
        profiles = parse_crosshair_profiles(self._extra_lines)
        macros = parse_macros_from_extra(self._extra_lines)
        macros_enabled = bool(self._config.get("macros_enabled", False))
        active_macros = [m for m in macros if m.get("enabled", True) and m.get("trigger")] if macros_enabled else []
        uses_xh_macro, uses_ov_macro = has_overlay_or_crosshair_macros(active_macros)
        xh_on = bool(self._config.get("crosshair_enabled", False))
        ov_on = bool(self._config.get("overlay_enabled", False))
        xh_hk = str(self._config.get("crosshair_toggle_hotkey", "")).strip()
        ov_hk = str(self._config.get("overlay_toggle_hotkey", "")).strip()
        need_overlay_proc = xh_on or ov_on or bool(xh_hk) or bool(ov_hk) or uses_xh_macro or uses_ov_macro

        if not need_overlay_proc and not active_macros:
            return
        if not is_windows():
            self._log("SKIP", "Оверлей, экранный прицел и макросы активны только в Windows.")
            return

        if need_overlay_proc:
            ctrl = OverlayController()
            xh_cfg = extract_crosshair_dict(self._config)
            xh_cfg["crosshair_only_when_focused"] = bool(self._config.get("crosshair_only_when_focused", False))
            xh_cfg["crosshair_topmost_interval_ms"] = int(self._config.get("crosshair_topmost_interval_ms", 500))
            init_metrics: dict[str, Any] = {}
            mon = self._monitor
            if mon is not None and isinstance(mon.latest, dict):
                if (time.time() - float(mon.latest.get("ts", 0))) <= 6.0:
                    init_metrics = compact_overlay_metrics(mon.latest)
            started = ctrl.start(
                xh_cfg,
                dict(self._overlay_cfg),
                show_crosshair=xh_on,
                show_overlay=ov_on,
                config_name=self._config_name,
                initial_metrics=init_metrics,
            )
            if started:
                self._controller = ctrl
                parts: list[str] = []
                if xh_on:
                    parts.append("прицел")
                if ov_on:
                    parts.append(f"HUD-оверлей ({self._overlay_cfg.get('overlay_fps_source', 'auto')})")
                if parts:
                    self._log("OK", f"Запущен оверлей: {', '.join(parts)}.")
                elif xh_hk or ov_hk:
                    self._log("INFO", "Оверлей готов в фоне (включение по горячей клавише).")
                if ov_on or bool(ov_hk) or uses_ov_macro or bool(self._config.get("crosshair_only_when_focused")) or bool(self._config.get("overlay_only_when_focused")):
                    fps_mode = str(self._overlay_cfg.get("overlay_fps_source", "auto"))
                    pids = self._get_tracked_pids()
                    if fps_mode != "off" and (ov_on or bool(ov_hk) or uses_ov_macro):
                        self._fps_sampler = FpsSampler(
                            mode=fps_mode,
                            process_name=self._monitor_name,
                            target_pid=pids[0] if pids else None,
                        )
                    self._feeder_thread = threading.Thread(
                        target=self._feeder_loop,
                        args=(ov_on or bool(ov_hk) or uses_ov_macro,),
                        daemon=True,
                    )
                    self._feeder_thread.start()
            else:
                self._log("WARN", "Не удалось запустить дочерний процесс оверлея.")

        def on_xh_update(new_xh: dict[str, Any]) -> None:
            if self._controller is not None:
                merged = dict(new_xh)
                merged["crosshair_only_when_focused"] = bool(self._config.get("crosshair_only_when_focused", False))
                merged["crosshair_topmost_interval_ms"] = int(self._config.get("crosshair_topmost_interval_ms", 500))
                self._controller.update_crosshair(merged)

        def on_xh_toggle(state: bool | None) -> None:
            if self._controller is not None:
                self._controller.set_crosshair_visible(state)

        def on_color_apply(color_vals: dict[str, Any]) -> None:
            with self._color_lock:
                self._optimizer.apply_live_color(color_vals, self._snapshot, log=None)

        def on_color_reset() -> None:
            with self._color_lock:
                self._optimizer.restore_live_color(self._snapshot, baseline_config=self._config, log=None)

        def on_ov_toggle(state: bool | None) -> None:
            if self._controller is not None:
                self._controller.set_overlay_visible(state)

        def on_ov_mode(mode: str) -> None:
            patch = OVERLAY_PRESET_PATCHES.get(mode)
            if not patch or self._controller is None:
                return
            with self._lock:
                self._overlay_cfg.update(patch)
                snap = dict(self._overlay_cfg)
            self._controller.update_overlay(snap)
            self._controller.set_overlay_visible(True)

        runner = MacroRunner(
            base_config=self._config,
            crosshair_profiles=profiles,
            macros=macros,
            on_crosshair_update=on_xh_update,
            on_crosshair_toggle=on_xh_toggle,
            on_color_apply=on_color_apply,
            on_color_reset=on_color_reset,
            on_overlay_toggle=on_ov_toggle,
            on_overlay_mode=on_ov_mode,
            is_target_focused=self._is_target_focused,
            log=self._log,
            macros_enabled=macros_enabled,
            only_when_focused=bool(self._config.get("macros_only_when_focused", True)),
            crosshair_hotkey=xh_hk,
            overlay_hotkey=ov_hk,
        )
        if runner.start():
            self._macro_runner = runner
            if active_macros:
                self._log("OK", f"Активировано макросов из конфига: {len(active_macros)}.")

    def _ensure_sampler(self) -> HardwareMonitor:
        with self._lock:
            if self._sampler is None:
                self._sampler = HardwareMonitor(self._db)
            return self._sampler

    def _read_hw_metrics(self) -> dict[str, Any]:
        try:
            sampler = self._ensure_sampler()
            return compact_overlay_metrics(sampler.collect_once())
        except Exception:
            mon = self._monitor
            if mon is not None and isinstance(mon.latest, dict):
                return compact_overlay_metrics(mon.latest)
            return {}

    def _feeder_loop(self, send_metrics: bool) -> None:
        refresh_ms = max(250, min(5000, int(self._overlay_cfg.get("overlay_refresh_ms", 1000))))
        refresh_sec = refresh_ms / 1000.0
        next_metric_at = 0.0
        track_focus = bool(self._config.get("crosshair_only_when_focused", False)) or bool(self._config.get("overlay_only_when_focused", False))
        if send_metrics:
            try:
                self._ensure_sampler().prepare_counters()
            except Exception:
                pass
            if self._stop.wait(0.25):
                return
        while not self._stop.is_set():
            ctrl = self._controller
            if ctrl is None or not ctrl.is_running():
                break
            now = time.monotonic()
            if track_focus:
                focused = self._is_target_focused()
                if focused != self._last_focused:
                    self._last_focused = focused
                    ctrl.set_focus_state(focused)
            if send_metrics and now >= next_metric_at:
                sample = self._read_hw_metrics()
                if self._fps_sampler is not None:
                    try:
                        sample.update(self._fps_sampler.sample(self._get_tracked_pids()))
                    except Exception:
                        pass
                done_now = time.monotonic()
                elapsed = max(0, int(done_now - self._started_monotonic))
                ctrl.update_metrics(sample, elapsed_sec=elapsed)
                next_metric_at = done_now + refresh_sec
            wait_step = 0.2 if track_focus else max(0.08, min(0.35, refresh_sec * 0.5))
            if send_metrics:
                rem = max(0.05, next_metric_at - time.monotonic())
                wait_step = min(wait_step, rem)
            self._stop.wait(wait_step)

    def stop(self) -> None:
        self._stop.set()
        if self._macro_runner is not None:
            try:
                self._macro_runner.stop()
            except Exception:
                pass
            self._macro_runner = None
        if self._feeder_thread is not None and self._feeder_thread.is_alive():
            self._feeder_thread.join(timeout=1.5)
        self._feeder_thread = None
        if self._fps_sampler is not None:
            try:
                self._fps_sampler.stop()
            except Exception:
                pass
            self._fps_sampler = None
        with self._lock:
            sampler = self._sampler
            self._sampler = None
        if sampler is not None:
            try:
                sampler.close_counters()
            except Exception:
                pass
        if self._controller is not None:
            try:
                self._controller.stop()
            except Exception:
                pass
            self._controller = None


class GameLauncher:
    def __init__(self, db: Database, vconf: VconfManager, monitor: HardwareMonitor | None = None) -> None:
        self.db = db
        self.vconf = vconf
        self.monitor = monitor
        self.optimizer = SystemOptimizer(db)
        self._lock = threading.Lock()
        self.active_session: ActiveSession | None = None

    def is_running(self) -> bool:
        with self._lock:
            return self.active_session is not None

    def request_stop(self) -> None:
        with self._lock:
            if self.active_session is not None:
                self.active_session.stop_event.set()

    def has_pending_restore(self) -> bool:
        active, data, _ = self.db.load_restore_state()
        return active and bool(data)

    def restore_now(self, on_log: LogListener | None = None) -> bool:
        return self.optimizer.restore(None, log=on_log)

    def _resolve_config_full(self, config_name: str, config_path: Path | None) -> tuple[str, dict[str, Any], list[str]]:
        if config_path is not None:
            stem, values, extra, _ = self.vconf.load_from_path(config_path)
            return stem, coerce_values(values), list(extra)
        clean = config_name.strip()
        if not clean:
            return "", dict(DEFAULT_CONFIG_VALUES), []
        values, extra, _, _ = self.vconf.load(clean)
        return self.vconf.get_path(clean).stem, coerce_values(values), list(extra)

    def _resolve_config(self, config_name: str, config_path: Path | None) -> tuple[str, dict[str, Any]]:
        stem, values, _ = self._resolve_config_full(config_name, config_path)
        return stem, values

    def _sleep_interruptible(self, stop_event: threading.Event, seconds: float) -> bool:
        return stop_event.wait(max(0.0, seconds))

    def launch_game(
        self,
        game: dict[str, Any],
        config_name: str = "",
        config_path: Path | None = None,
        on_log: LogListener | None = None,
        on_state: StateListener | None = None,
        blocking: bool = True,
    ) -> threading.Thread | None:
        with self._lock:
            if self.active_session is not None:
                raise RuntimeError(f"Уже активна сессия: {self.active_session.title}")
            resolved_label, config, extra_lines = self._resolve_config_full(config_name, config_path)
            session = ActiveSession(
                title=str(game["name"]),
                config_name=resolved_label,
                started_monotonic=time.monotonic(),
                started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                game_id=int(game["id"]),
                standalone=False,
            )
            self.active_session = session

        def runner() -> None:
            self._run_game_session(session, game, config, extra_lines, on_log, on_state)

        if blocking:
            runner()
            return None
        thread = threading.Thread(target=runner, daemon=False)
        thread.start()
        return thread

    def apply_standalone_config(
        self,
        config_name: str = "",
        config_path: Path | None = None,
        on_log: LogListener | None = None,
        on_state: StateListener | None = None,
        blocking: bool = True,
    ) -> threading.Thread | None:
        with self._lock:
            if self.active_session is not None:
                raise RuntimeError(f"Уже активна сессия: {self.active_session.title}")
            resolved_label, config, extra_lines = self._resolve_config_full(config_name, config_path)
            if not resolved_label:
                raise ValueError("Выберите конфиг .Vconf для применения.")
            session = ActiveSession(
                title=f"Профиль {resolved_label}{CONFIG_EXT}",
                config_name=resolved_label,
                started_monotonic=time.monotonic(),
                started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                game_id=None,
                standalone=True,
            )
            self.active_session = session

        def runner() -> None:
            self._run_standalone_session(session, config, extra_lines, on_log, on_state)

        if blocking:
            runner()
            return None
        thread = threading.Thread(target=runner, daemon=False)
        thread.start()
        return thread

    def _emit(self, session: ActiveSession, on_log: LogListener | None, level: str, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] [{level}] {message}"
        session.logs.append(line)
        if on_log:
            on_log(level, message)

    def _pause_monitor_if_configured(self, log: LogListener) -> bool:
        if self.monitor is not None and self.db.get_bool_setting("monitor_pause_in_game", False):
            self.monitor.set_game_paused(True)
            log("INFO", "Мониторинг временно приостановлен на время игровой сессии.")
            return True
        return False

    def _run_game_session(
        self,
        session: ActiveSession,
        game: dict[str, Any],
        config: dict[str, Any],
        extra_lines: list[str],
        on_log: LogListener | None,
        on_state: StateListener | None,
    ) -> None:
        if on_state:
            on_state(session)

        def log(level: str, message: str) -> None:
            self._emit(session, on_log, level, message)

        exe_path = Path(str(game["exe_path"]))
        work_dir = Path(str(game.get("working_dir") or exe_path.parent))
        monitor_name = str(config.get("monitor_process") or "").strip() or str(game.get("monitor_process") or "").strip() or exe_path.name
        restore_enabled = self.db.get_bool_setting("restore_on_exit", True)
        use_config = bool(session.config_name)
        snapshot: dict[str, Any] = {}
        extras: _SessionExtras | None = None
        status = "completed"
        paused_mon = False

        try:
            if not exe_path.is_file():
                status = "error"
                log("ERR", f"Исполняемый файл не найден: {exe_path}")
                return

            paused_mon = self._pause_monitor_if_configured(log)
            cfg_display = f"{session.config_name}{CONFIG_EXT}" if use_config else "без конфига"
            log("INFO", f"Запуск «{game['name']}» ({cfg_display})...")

            if use_config:
                snapshot = self.optimizer.apply_pre_launch(config, exe_path, restore_enabled, log=log)

            if use_config:
                args = build_launch_args(config, str(game.get("launch_args", "")), exe_path)
            else:
                args = split_cli_args(str(game.get("launch_args", "")))

            env = os.environ.copy()
            if use_config:
                extra_env = parse_env_vars(str(config.get("env_vars", "")))
                if extra_env:
                    env.update(extra_env)
                    log("OK", f"Переменные окружения: {', '.join(extra_env.keys())}.")

            cmd = [str(exe_path), *args]
            if args:
                log("INFO", f"Аргументы: {' '.join(args)}")

            proc = subprocess.Popen(
                cmd,
                cwd=str(work_dir if work_dir.is_dir() else exe_path.parent),
                env=env,
            )
            log("OK", f"Процесс запущен (PID {proc.pid}).")

            delay = int(config.get("launch_delay_sec", 4)) if use_config else 0
            if delay > 0:
                log("INFO", f"Ожидание инициализации {delay} сек...")
                self._sleep_interruptible(session.stop_event, delay)

            tracked_pids: list[int] = []
            if is_windows():
                named_pids = find_pids_by_name(monitor_name)
                if named_pids:
                    tracked_pids = named_pids
                elif proc.poll() is None:
                    tracked_pids = [proc.pid]
            elif proc.poll() is None:
                tracked_pids = [proc.pid]

            display_guard_state: dict[str, Any] = {}
            force_bl_cfg = bool(use_config and (config.get("force_borderless_window") or config.get("igpu_stretch_mode") == "ccd_borderless"))
            if use_config and tracked_pids and not session.stop_event.is_set():
                if self.optimizer.apply_process_tuning(tracked_pids, config, log=log):
                    display_guard_state["borderless_done"] = True

            should_wait = bool(config.get("wait_for_exit", True)) if use_config else True
            if should_wait:
                if use_config and _needs_session_extras(config, extra_lines) and not session.stop_event.is_set():
                    extras = _SessionExtras(
                        db=self.db,
                        optimizer=self.optimizer,
                        monitor=self.monitor,
                        config=config,
                        extra_lines=extra_lines,
                        snapshot=snapshot,
                        config_name=session.config_name,
                        monitor_name=monitor_name,
                        started_monotonic=session.started_monotonic,
                        log=log,
                    )
                    extras.start(tracked_pids)
                log("INFO", f"Отслеживание процесса {monitor_name}. После выхода настройки откатятся.")
                grace_deadline = time.monotonic() + 18.0
                while not session.stop_event.is_set():
                    alive = proc.poll() is None
                    if is_windows():
                        named_now = find_pids_by_name(monitor_name)
                        if named_now:
                            alive = True
                            if set(named_now) - set(tracked_pids):
                                tracked_pids = named_now
                                if extras is not None:
                                    extras.set_tracked_pids(tracked_pids)
                                if use_config:
                                    display_guard_state["borderless_done"] = False
                                    display_guard_state["borderless_attempts"] = 0
                                    if self.optimizer.apply_process_tuning(tracked_pids, config, log=log):
                                        display_guard_state["borderless_done"] = True
                        elif not alive and time.monotonic() < grace_deadline and not tracked_pids:
                            alive = True
                    if not alive:
                        break
                    if use_config and is_windows():
                        self.optimizer.ensure_display_scaling(
                            snapshot,
                            tracked_pids,
                            display_guard_state,
                            log=log,
                            force_borderless=force_bl_cfg,
                        )
                    self._sleep_interruptible(session.stop_event, 1.5)
                if session.stop_event.is_set():
                    status = "stopped"
                    log("INFO", "Отслеживание остановлено вручную, выполняется откат.")
                else:
                    log("INFO", f"Игра «{game['name']}» завершена.")
            else:
                if use_config and _needs_session_extras(config, extra_lines):
                    log("WARN", "Прицел, оверлей и макросы отключены: включите «Ждать закрытия и откатить» в конфиге.")
                log("INFO", "Режим без ожидания: игра оставлена работать в фоне.")
        except Exception as exc:
            status = "error"
            log("ERR", f"Сбой запуска: {exc}")
        finally:
            if extras is not None:
                extras.stop()
            should_restore_now = (not use_config) or bool(config.get("wait_for_exit", True)) or status == "error" or session.stop_event.is_set()
            if use_config and restore_enabled and snapshot and should_restore_now:
                self.optimizer.restore(snapshot, log=log)
            if use_config and should_restore_now:
                self.optimizer.run_post_exit(config, log=log)
            if paused_mon and self.monitor is not None:
                self.monitor.set_game_paused(False)
            duration = int(time.monotonic() - session.started_monotonic)
            ended_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if status != "error" and session.game_id is not None:
                self.db.record_game_session(session.game_id, duration)
            self.db.add_history(
                game_id=session.game_id,
                game_name=session.title,
                config_name=session.config_name,
                started_at=session.started_at,
                ended_at=ended_at,
                duration_sec=duration,
                status=status,
                details="\n".join(session.logs),
            )
            with self._lock:
                self.active_session = None
            if on_state:
                on_state(None)

    def _run_standalone_session(
        self,
        session: ActiveSession,
        config: dict[str, Any],
        extra_lines: list[str],
        on_log: LogListener | None,
        on_state: StateListener | None,
    ) -> None:
        if on_state:
            on_state(session)

        def log(level: str, message: str) -> None:
            self._emit(session, on_log, level, message)

        restore_enabled = self.db.get_bool_setting("restore_on_exit", True)
        snapshot: dict[str, Any] = {}
        extras: _SessionExtras | None = None
        status = "completed"
        paused_mon = False

        try:
            paused_mon = self._pause_monitor_if_configured(log)
            log("INFO", f"Активация профиля {session.config_name}{CONFIG_EXT}...")
            snapshot = self.optimizer.apply_pre_launch(config, None, restore_enabled, log=log)
            target_proc = str(config.get("monitor_process", "")).strip()
            tuned_pids: set[int] = set()
            if target_proc and is_windows():
                pids = find_pids_by_name(target_proc)
                if pids:
                    self.optimizer.apply_process_tuning(pids, config, log=log)
                    tuned_pids.update(pids)
                else:
                    log("INFO", f"Ожидание запуска процесса {target_proc} для применения тюнинга...")
            if _needs_session_extras(config, extra_lines) and not session.stop_event.is_set():
                extras = _SessionExtras(
                    db=self.db,
                    optimizer=self.optimizer,
                    monitor=self.monitor,
                    config=config,
                    extra_lines=extra_lines,
                    snapshot=snapshot,
                    config_name=session.config_name,
                    monitor_name=target_proc,
                    started_monotonic=session.started_monotonic,
                    log=log,
                )
                extras.start(sorted(tuned_pids))
            log("OK", "Профиль активен. Остановите сессию, чтобы восстановить исходные параметры.")
            display_guard_state: dict[str, Any] = {}
            force_bl_cfg = bool(config.get("force_borderless_window") or config.get("igpu_stretch_mode") == "ccd_borderless")
            while not session.stop_event.is_set():
                if is_windows():
                    if target_proc:
                        found = set(find_pids_by_name(target_proc))
                        new_pids = sorted(found - tuned_pids)
                        if new_pids:
                            display_guard_state["borderless_done"] = False
                            display_guard_state["borderless_attempts"] = 0
                            if self.optimizer.apply_process_tuning(new_pids, config, log=log):
                                display_guard_state["borderless_done"] = True
                            tuned_pids.update(new_pids)
                        tuned_pids = {pid for pid in tuned_pids if is_pid_alive(pid)}
                        if extras is not None:
                            extras.set_tracked_pids(sorted(tuned_pids))
                    self.optimizer.ensure_display_scaling(
                        snapshot,
                        sorted(tuned_pids),
                        display_guard_state,
                        log=log,
                        force_borderless=force_bl_cfg,
                    )
                self._sleep_interruptible(session.stop_event, 1.5)
        except Exception as exc:
            status = "error"
            log("ERR", f"Ошибка применения профиля: {exc}")
        finally:
            if extras is not None:
                extras.stop()
            if restore_enabled and snapshot:
                self.optimizer.restore(snapshot, log=log)
            self.optimizer.run_post_exit(config, log=log)
            if paused_mon and self.monitor is not None:
                self.monitor.set_game_paused(False)
            duration = int(time.monotonic() - session.started_monotonic)
            ended_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.db.add_history(
                game_id=None,
                game_name=session.title,
                config_name=session.config_name,
                started_at=session.started_at,
                ended_at=ended_at,
                duration_sec=duration,
                status=status,
                details="\n".join(session.logs),
            )
            with self._lock:
                self.active_session = None
            if on_state:
                on_state(None)
