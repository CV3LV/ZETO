from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
from typing import Any, Callable
import webbrowser

from zeto_core.constants import get_base_dir, is_windows
from zeto_core.database import Database
from zeto_core.launcher import GameLauncher
from zeto_core.monitor import HardwareMonitor
from zeto_core.vconf import VconfManager
from zeto_core.webui_app import (
    ZetoWebBridge,
    _apply_win_chrome,
    _enable_win_dpi,
    _parse_window_geometry,
    _post_win_move,
    _post_win_resize,
    _resolve_brand_ico,
    _set_win_app_id,
)


def is_qt_webengine_available() -> bool:
    try:
        return (
            importlib.util.find_spec("PySide6") is not None
            and importlib.util.find_spec("PySide6.QtWebEngineWidgets") is not None
            and importlib.util.find_spec("PySide6.QtWebEngineCore") is not None
        )
    except Exception:
        return False


def _to_qt_filter(file_types: tuple[str, ...]) -> str:
    if not file_types:
        return "Все файлы (*.*)"
    converted: list[str] = []
    for raw in file_types:
        text = str(raw or "").strip()
        if not text:
            continue
        fixed = re.sub(
            r"\(([^)]+)\)",
            lambda m: "(" + " ".join(p.strip() for p in m.group(1).split(";") if p.strip()) + ")",
            text,
        )
        converted.append(fixed)
    return ";;".join(converted) if converted else "Все файлы (*.*)"


def _merge_chromium_flags(existing: str, extra_flags: tuple[str, ...], disable_features: tuple[str, ...]) -> str:
    tokens = [tok for tok in str(existing or "").split() if tok.strip()]
    out: list[str] = []
    merged_disabled: list[str] = []
    seen_disabled: set[str] = set()
    for tok in tokens:
        if tok.startswith("--disable-features="):
            raw_vals = tok.split("=", 1)[1].split(",")
            for feat in raw_vals:
                name = feat.strip()
                if name and name not in seen_disabled:
                    seen_disabled.add(name)
                    merged_disabled.append(name)
        else:
            out.append(tok)
    existing_set = set(out)
    for flag in extra_flags:
        if flag not in existing_set:
            out.append(flag)
            existing_set.add(flag)
    for feat in disable_features:
        if feat not in seen_disabled:
            seen_disabled.add(feat)
            merged_disabled.append(feat)
    if merged_disabled:
        out.append("--disable-features=" + ",".join(merged_disabled))
    return " ".join(out)


def launch_qt_gui(
    db: Database,
    vconf: VconfManager,
    monitor: HardwareMonitor,
    launcher: GameLauncher,
) -> None:
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    if is_windows():
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = _merge_chromium_flags(
            os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""),
            ("--disable-partial-raster", "--disable-direct-composition-video-overlays"),
            ("CalculateNativeWinOcclusion", "UseSkiaGraphite", "DirectCompositionVideoOverlays"),
        )
    from PySide6.QtCore import QEvent, QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
    from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPalette
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow

    _enable_win_dpi()
    _set_win_app_id()

    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    try:
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    except Exception:
        pass

    app = QApplication.instance()
    if app is None:
        app = QApplication([sys.argv[0] if sys.argv else "ZETO"])

    ico_path = _resolve_brand_ico()
    app_icon = QIcon(str(ico_path)) if (ico_path and ico_path.is_file()) else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    frameless = db.get_bool_setting("webview_frameless", True)
    width, height = _parse_window_geometry(db.get_setting("window_geometry", "1300x820"))
    bridge = ZetoWebBridge(
        db,
        vconf,
        monitor,
        launcher,
        frameless=frameless,
        engine_label="Qt6 WebEngine",
        engine_id="qt",
    )
    url = bridge.start_server()
    bridge.start_background()

    edge_map: dict[str, Any] = {
        "w": Qt.Edge.LeftEdge,
        "e": Qt.Edge.RightEdge,
        "n": Qt.Edge.TopEdge,
        "s": Qt.Edge.BottomEdge,
        "nw": Qt.Edge.TopEdge | Qt.Edge.LeftEdge,
        "ne": Qt.Edge.TopEdge | Qt.Edge.RightEdge,
        "sw": Qt.Edge.BottomEdge | Qt.Edge.LeftEdge,
        "se": Qt.Edge.BottomEdge | Qt.Edge.RightEdge,
    }

    class _UiInvoker(QObject):
        dispatch_sig = Signal(object)

        def __init__(self, parent: QObject | None = None) -> None:
            super().__init__(parent)
            self.dispatch_sig.connect(self._execute, Qt.ConnectionType.QueuedConnection)

        @Slot(object)
        def _execute(self, fn: Callable[[], None]) -> None:
            fn()

        def run(self, fn: Callable[[], Any], wait: bool = True, timeout: float | None = 8.0) -> Any:
            if QThread.currentThread() == self.thread():
                return fn()
            if not wait:
                self.dispatch_sig.emit(fn)
                return None
            box: dict[str, Any] = {"val": None, "err": None}
            done = threading.Event()

            def wrapped() -> None:
                try:
                    box["val"] = fn()
                except BaseException as exc:
                    box["err"] = exc
                finally:
                    done.set()

            self.dispatch_sig.emit(wrapped)
            if not done.wait(timeout):
                return None
            if box["err"] is not None:
                raise box["err"]
            return box["val"]

    class _ZetoPage(QWebEnginePage):
        def __init__(self, profile: QWebEngineProfile, allowed_origin: str, parent: QObject | None = None) -> None:
            super().__init__(profile, parent)
            self._allowed_origin = allowed_origin.rstrip("/")
            self._popups: set[QWebEnginePage] = set()
            self.setBackgroundColor(QColor("#0a0c10"))

        def acceptNavigationRequest(self, target_url: QUrl, nav_type: Any, is_main_frame: bool) -> bool:
            raw = target_url.toString()
            if not is_main_frame or raw == "about:blank" or raw.startswith(self._allowed_origin):
                return True
            if target_url.scheme() in ("http", "https"):
                try:
                    webbrowser.open(raw)
                except Exception:
                    pass
            return False

        def createWindow(self, win_type: Any) -> QWebEnginePage:
            popup = QWebEnginePage(self.profile(), self)
            self._popups.add(popup)

            def handle_url(new_url: QUrl) -> None:
                raw = new_url.toString()
                if new_url.scheme() in ("http", "https") and not raw.startswith(self._allowed_origin):
                    try:
                        webbrowser.open(raw)
                    except Exception:
                        pass
                self._popups.discard(popup)
                popup.deleteLater()

            popup.urlChanged.connect(handle_url)
            return popup

    class _ZetoMainWindow(QMainWindow):
        def __init__(self, profile: QWebEngineProfile) -> None:
            super().__init__()
            self._size_lock = threading.Lock()
            self._last_size: tuple[int, int] = (width, height)
            self._closing = False
            self._chrome_applied = False
            self._revealed = False

            self.setWindowTitle(bridge.window_title)
            if not app_icon.isNull():
                self.setWindowIcon(app_icon)
            self.setMinimumSize(760, 520)
            self.resize(width, height)

            flags = Qt.WindowType.Window
            if frameless:
                flags |= (
                    Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowSystemMenuHint
                    | Qt.WindowType.WindowMinimizeButtonHint
                    | Qt.WindowType.WindowMaximizeButtonHint
                )
            self.setWindowFlags(flags)

            bg = QColor("#0a0c10")
            pal = self.palette()
            pal.setColor(QPalette.ColorRole.Window, bg)
            pal.setColor(QPalette.ColorRole.Base, bg)
            self.setPalette(pal)
            self.setAutoFillBackground(True)

            self._tracked_screen: Any = None
            self._screen_hooked = False
            self._view = QWebEngineView(self)
            self._view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self._view.setPalette(pal)
            self._view.setAutoFillBackground(True)
            self._page = _ZetoPage(profile, url, self._view)
            self._view.setPage(self._page)

            settings = self._page.settings()
            web_attr = QWebEngineSettings.WebAttribute
            for attr_name, attr_val in (
                ("JavascriptEnabled", True),
                ("LocalStorageEnabled", True),
                ("ScrollAnimatorEnabled", True),
                ("Accelerated2dCanvasEnabled", True),
                ("WebGLEnabled", False),
                ("ErrorPageEnabled", False),
                ("PluginsEnabled", False),
                ("FullScreenSupportEnabled", False),
            ):
                attr = getattr(web_attr, attr_name, None)
                if attr is not None:
                    try:
                        settings.setAttribute(attr, attr_val)
                    except Exception:
                        pass

            self.setCentralWidget(self._view)

        def _repaint_now(self) -> None:
            if self._closing:
                return
            try:
                self._view.update()
                fp = self._view.focusProxy()
                if fp is not None:
                    fp.update()
            except Exception:
                pass

        def schedule_repaint(self) -> None:
            if self._closing:
                return
            self._repaint_now()
            QTimer.singleShot(60, self._repaint_now)

        def _bind_screen(self, screen: Any) -> None:
            prev = self._tracked_screen
            if prev is not None and prev is not screen:
                for sig_name in ("geometryChanged", "physicalDotsPerInchChanged"):
                    sig = getattr(prev, sig_name, None)
                    if sig is not None:
                        try:
                            sig.disconnect(self.schedule_repaint)
                        except Exception:
                            pass
            self._tracked_screen = screen
            if screen is not None:
                for sig_name in ("geometryChanged", "physicalDotsPerInchChanged"):
                    sig = getattr(screen, sig_name, None)
                    if sig is not None:
                        try:
                            sig.connect(self.schedule_repaint)
                        except Exception:
                            pass
            self.schedule_repaint()

        def _ensure_screen_hook(self) -> None:
            if self._screen_hooked:
                return
            wh = self.windowHandle()
            if wh is None:
                return
            self._screen_hooked = True
            try:
                wh.screenChanged.connect(self._bind_screen)
                self._bind_screen(wh.screen())
            except Exception:
                pass

        def showEvent(self, event: Any) -> None:
            super().showEvent(event)
            self._ensure_screen_hook()
            self.schedule_repaint()

        def reveal_once(self) -> None:
            if self._revealed or self._closing:
                return
            self._revealed = True
            self.show()
            self.apply_native_chrome()
            self._ensure_screen_hook()
            self.schedule_repaint()

        def apply_native_chrome(self) -> None:
            if self._chrome_applied or not is_windows():
                return
            try:
                hwnd = int(self.winId())
                if hwnd:
                    _apply_win_chrome(hwnd, ico_path)
                    self._chrome_applied = True
            except Exception:
                pass

        def get_cached_size(self) -> tuple[int, int]:
            with self._size_lock:
                return self._last_size

        def resizeEvent(self, event: Any) -> None:
            super().resizeEvent(event)
            if not self.isMaximized() and not self.isMinimized():
                w = int(self.width())
                h = int(self.height())
                if w >= 760 and h >= 500:
                    with self._size_lock:
                        self._last_size = (w, h)

        def changeEvent(self, event: Any) -> None:
            super().changeEvent(event)
            etype = event.type()
            if etype == QEvent.Type.WindowStateChange:
                if self.isMaximized():
                    bridge.on_window_maximized()
                else:
                    bridge.on_window_restored()
                if not self.isMinimized():
                    self.schedule_repaint()
            elif etype in (QEvent.Type.ActivationChange, QEvent.Type.PaletteChange):
                if not self.isMinimized():
                    self.schedule_repaint()

        def closeEvent(self, event: Any) -> None:
            if not self._closing:
                self._closing = True
                self._bind_screen(None)
                try:
                    self._view.setUrl(QUrl("about:blank"))
                except Exception:
                    pass
                bridge.shutdown()
                try:
                    self._page.deleteLater()
                    self._view.deleteLater()
                except Exception:
                    pass
            super().closeEvent(event)

    class _QtHostAdapter:
        def __init__(self, win: _ZetoMainWindow, invoker: _UiInvoker) -> None:
            self._win = win
            self._inv = invoker

        def minimize(self) -> None:
            self._inv.run(self._win.showMinimized, wait=False)

        def toggle_maximize(self) -> bool:
            def _do() -> bool:
                if self._win.isMaximized():
                    self._win.showNormal()
                    bridge.on_window_restored()
                    return False
                self._win.showMaximized()
                bridge.on_window_maximized()
                return True

            return bool(self._inv.run(_do, wait=True, timeout=4.0))

        def close(self) -> None:
            self._inv.run(self._win.close, wait=False)

        def start_drag(self) -> bool:
            def _do() -> bool:
                if self._win.isMaximized():
                    return False
                wh = self._win.windowHandle()
                if wh is not None and hasattr(wh, "startSystemMove"):
                    try:
                        if wh.startSystemMove():
                            return True
                    except Exception:
                        pass
                if is_windows():
                    try:
                        return _post_win_move(int(self._win.winId()))
                    except Exception:
                        return False
                return False

            self._inv.run(_do, wait=False)
            return True

        def start_resize(self, edge: str) -> bool:
            mask = edge_map.get(edge)
            if mask is None:
                return False

            def _do() -> bool:
                if self._win.isMaximized():
                    return False
                wh = self._win.windowHandle()
                if wh is not None and hasattr(wh, "startSystemResize"):
                    try:
                        if wh.startSystemResize(mask):
                            return True
                    except Exception:
                        pass
                if is_windows():
                    try:
                        return _post_win_resize(int(self._win.winId()), edge)
                    except Exception:
                        return False
                return False

            self._inv.run(_do, wait=False)
            return True

        def get_size(self) -> tuple[int, int]:
            return self._win.get_cached_size()

        def refresh(self) -> None:
            self._inv.run(self._win.schedule_repaint, wait=False)

        def open_file_dialog(
            self,
            kind: str,
            file_types: tuple[str, ...] = (),
            save_filename: str = "",
            directory: str = "",
        ) -> str:
            def _do() -> str:
                base = directory if (directory and Path(directory).is_dir()) else str(Path.home())
                filt = _to_qt_filter(file_types)
                if kind == "open":
                    chosen, _ = QFileDialog.getOpenFileName(self._win, "Выбор файла", base, filt)
                    return str(chosen or "").strip()
                if kind == "save":
                    initial = str(Path(base) / save_filename) if save_filename else base
                    chosen, _ = QFileDialog.getSaveFileName(self._win, "Сохранить файл", initial, filt)
                    return str(chosen or "").strip()
                chosen = QFileDialog.getExistingDirectory(self._win, "Выбор папки", base)
                return str(chosen or "").strip()

            res = self._inv.run(_do, wait=True, timeout=None)
            return str(res or "").strip()

    profile_root = get_base_dir() / "cache" / "webengine"
    storage_dir = profile_root / "storage"
    cache_dir = profile_root / "http_cache"
    try:
        storage_dir.mkdir(parents=True, exist_ok=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    profile = QWebEngineProfile("zeto_v3", app)
    try:
        profile.setPersistentStoragePath(str(storage_dir))
        profile.setCachePath(str(cache_dir))
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        profile.setHttpCacheMaximumSize(128 * 1024 * 1024)
        profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
    except Exception:
        pass

    window = _ZetoMainWindow(profile)
    invoker = _UiInvoker(app)
    host = _QtHostAdapter(window, invoker)
    bridge.attach_host(host, ico_path=ico_path)

    window._view.loadFinished.connect(lambda _ok: window.reveal_once())
    QTimer.singleShot(320, window.reveal_once)
    window._view.setUrl(QUrl(url))

    try:
        app.exec()
    finally:
        bridge.shutdown()
        try:
            del window
            app.processEvents()
        except Exception:
            pass

    if bridge._restart_requested:
        entry = Path(__file__).resolve().parent.parent / "zeto.py"
        if entry.is_file():
            subprocess.Popen([sys.executable, str(entry), "--gui"])
