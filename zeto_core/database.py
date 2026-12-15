from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
import csv
import hashlib
import json
import shutil
import sqlite3
import threading

from .constants import CARD_ACCENTS, DEFAULT_SETTINGS


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def pick_accent_color(seed: str) -> str:
    digest = hashlib.md5(seed.encode("utf-8", errors="ignore")).digest()
    return CARD_ACCENTS[digest[0] % len(CARD_ACCENTS)]


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS games (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    exe_path TEXT NOT NULL UNIQUE,
                    working_dir TEXT NOT NULL DEFAULT '',
                    launch_args TEXT NOT NULL DEFAULT '',
                    cover_path TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'manual',
                    app_id TEXT NOT NULL DEFAULT '',
                    monitor_process TEXT NOT NULL DEFAULT '',
                    default_config TEXT NOT NULL DEFAULT '',
                    ask_on_launch TEXT NOT NULL DEFAULT 'inherit',
                    favorite INTEGER NOT NULL DEFAULT 0,
                    play_count INTEGER NOT NULL DEFAULT 0,
                    play_seconds INTEGER NOT NULL DEFAULT 0,
                    last_played TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    accent_color TEXT NOT NULL DEFAULT '#E01E37',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS configs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    file_path TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'custom',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS launch_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER,
                    game_name TEXT NOT NULL,
                    config_name TEXT NOT NULL DEFAULT '',
                    started_at TEXT NOT NULL,
                    ended_at TEXT NOT NULL DEFAULT '',
                    duration_sec INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'completed',
                    details TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS restore_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    active INTEGER NOT NULL DEFAULT 0,
                    snapshot_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS telemetry_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    cpu_pct REAL NOT NULL DEFAULT 0,
                    ram_pct REAL NOT NULL DEFAULT 0,
                    ram_used_mb REAL NOT NULL DEFAULT 0,
                    ram_total_mb REAL NOT NULL DEFAULT 0,
                    gpu_pct REAL,
                    vram_pct REAL,
                    vram_used_mb REAL,
                    vram_total_mb REAL,
                    disk_pct REAL NOT NULL DEFAULT 0,
                    disk_read_mbs REAL NOT NULL DEFAULT 0,
                    disk_write_mbs REAL NOT NULL DEFAULT 0,
                    cpu_temp REAL,
                    gpu_temp REAL,
                    vram_temp REAL,
                    disk_temp REAL,
                    board_temp REAL,
                    sensors_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_telemetry_ts ON telemetry_history(ts);
                """
            )
            for key, value in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (key, value),
                )
            conn.execute(
                "INSERT OR IGNORE INTO restore_state (id, active, snapshot_json, updated_at) VALUES (1, 0, '{}', ?)",
                (_now_iso(),),
            )

    def get_setting(self, key: str, default: str | None = None) -> str:
        fallback = DEFAULT_SETTINGS.get(key, "") if default is None else default
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else fallback

    def get_bool_setting(self, key: str, default: bool = False) -> bool:
        raw = self.get_setting(key, "true" if default else "false").strip().lower()
        return raw in ("1", "true", "yes", "on")

    def get_int_setting(self, key: str, default: int) -> int:
        raw = self.get_setting(key, str(default)).strip()
        try:
            return int(raw)
        except ValueError:
            return default

    def set_setting(self, key: str, value: Any) -> None:
        if isinstance(value, bool):
            encoded = "true" if value else "false"
        else:
            encoded = str(value)
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, encoded),
            )

    def get_all_settings(self) -> dict[str, str]:
        result = dict(DEFAULT_SETTINGS)
        with self._lock, self._connect() as conn:
            for row in conn.execute("SELECT key, value FROM settings").fetchall():
                result[row["key"]] = row["value"]
        return result

    def list_games(
        self,
        search: str = "",
        source_filter: str = "all",
        sort_by: str = "recent",
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if search.strip():
            term = f"%{search.strip().lower()}%"
            clauses.append("(LOWER(name) LIKE ? OR LOWER(default_config) LIKE ? OR LOWER(source) LIKE ?)")
            params.extend([term, term, term])
        if source_filter == "favorites":
            clauses.append("favorite = 1")
        elif source_filter == "other":
            clauses.append("source NOT IN ('steam', 'epic')")
        elif source_filter and source_filter != "all":
            clauses.append("source = ?")
            params.append(source_filter)

        order_map = {
            "recent": "favorite DESC, CASE WHEN last_played = '' THEN 1 ELSE 0 END, last_played DESC, LOWER(name) ASC",
            "name": "favorite DESC, LOWER(name) ASC",
            "plays": "favorite DESC, play_count DESC, LOWER(name) ASC",
            "time": "favorite DESC, play_seconds DESC, LOWER(name) ASC",
            "added": "favorite DESC, id DESC",
        }
        order_sql = order_map.get(sort_by, order_map["recent"])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM games {where_sql} ORDER BY {order_sql}"
        with self._lock, self._connect() as conn:
            return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def get_game(self, game_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
            return dict(row) if row else None

    def get_game_by_exe(self, exe_path: str) -> dict[str, Any] | None:
        normalized = str(Path(exe_path))
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM games WHERE LOWER(exe_path) = LOWER(?)",
                (normalized,),
            ).fetchone()
            return dict(row) if row else None

    def find_game(self, identifier: str) -> dict[str, Any] | None:
        token = identifier.strip()
        if not token:
            return None
        if token.isdigit():
            found = self.get_game(int(token))
            if found:
                return found
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM games WHERE LOWER(name) = LOWER(?) LIMIT 1",
                (token,),
            ).fetchone()
            if row:
                return dict(row)
            row = conn.execute(
                "SELECT * FROM games WHERE LOWER(name) LIKE ? ORDER BY LOWER(name) ASC LIMIT 1",
                (f"%{token.lower()}%",),
            ).fetchone()
            return dict(row) if row else None

    def add_game(self, data: dict[str, Any]) -> int:
        exe_path = str(data.get("exe_path", "")).strip()
        name = str(data.get("name", "")).strip()
        if not name or not exe_path:
            raise ValueError("Необходимо указать название игры и путь к исполняемому файлу.")
        existing = self.get_game_by_exe(exe_path)
        if existing:
            raise ValueError("Игра с таким исполняемым файлом уже добавлена.")
        working_dir = str(data.get("working_dir", "")).strip() or str(Path(exe_path).parent)
        accent = str(data.get("accent_color", "")).strip() or pick_accent_color(name + exe_path)
        now = _now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO games (
                    name, exe_path, working_dir, launch_args, cover_path,
                    source, app_id, monitor_process, default_config,
                    ask_on_launch, favorite, notes, accent_color,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    exe_path,
                    working_dir,
                    str(data.get("launch_args", "")).strip(),
                    str(data.get("cover_path", "")).strip(),
                    str(data.get("source", "manual")).strip().lower() or "manual",
                    str(data.get("app_id", "")).strip(),
                    str(data.get("monitor_process", "")).strip(),
                    str(data.get("default_config", "")).strip(),
                    str(data.get("ask_on_launch", "inherit")).strip() or "inherit",
                    1 if data.get("favorite") else 0,
                    str(data.get("notes", "")).strip(),
                    accent,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def update_game(self, game_id: int, data: dict[str, Any]) -> None:
        allowed = (
            "name",
            "exe_path",
            "working_dir",
            "launch_args",
            "cover_path",
            "source",
            "app_id",
            "monitor_process",
            "default_config",
            "ask_on_launch",
            "favorite",
            "notes",
            "accent_color",
        )
        updates: list[str] = []
        params: list[Any] = []
        for field in allowed:
            if field in data:
                value = data[field]
                if field == "favorite":
                    value = 1 if value else 0
                elif isinstance(value, str):
                    value = value.strip()
                updates.append(f"{field} = ?")
                params.append(value)
        if not updates:
            return
        updates.append("updated_at = ?")
        params.append(_now_iso())
        params.append(game_id)
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE games SET {', '.join(updates)} WHERE id = ?", params)

    def set_game_default_config(self, game_id: int, config_name: str) -> None:
        self.update_game(game_id, {"default_config": config_name.strip()})

    def toggle_favorite(self, game_id: int) -> bool:
        game = self.get_game(game_id)
        if not game:
            return False
        new_state = not bool(game["favorite"])
        self.update_game(game_id, {"favorite": new_state})
        return new_state

    def delete_game(self, game_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM games WHERE id = ?", (game_id,))

    def record_game_session(self, game_id: int, duration_sec: int) -> None:
        safe_duration = max(0, int(duration_sec))
        now = _now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE games
                SET play_count = play_count + 1,
                    play_seconds = play_seconds + ?,
                    last_played = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (safe_duration, now, now, game_id),
            )

    def upsert_config(self, name: str, file_path: str, description: str, category: str) -> None:
        now = _now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO configs (name, file_path, description, category, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    file_path = excluded.file_path,
                    description = excluded.description,
                    category = excluded.category,
                    updated_at = excluded.updated_at
                """,
                (name, file_path, description, category, now, now),
            )

    def list_configs(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM configs ORDER BY LOWER(name) ASC").fetchall()
            return [dict(row) for row in rows]

    def delete_config_record(self, name: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM configs WHERE name = ?", (name,))
            conn.execute("UPDATE games SET default_config = '' WHERE default_config = ?", (name,))
            conn.execute(
                "UPDATE settings SET value = '' WHERE key = 'default_global_config' AND value = ?",
                (name,),
            )

    def rename_config_references(self, old_name: str, new_name: str, new_path: str) -> None:
        now = _now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE configs SET name = ?, file_path = ?, updated_at = ? WHERE name = ?",
                (new_name, new_path, now, old_name),
            )
            conn.execute(
                "UPDATE games SET default_config = ?, updated_at = ? WHERE default_config = ?",
                (new_name, now, old_name),
            )
            conn.execute(
                "UPDATE settings SET value = ? WHERE key = 'default_global_config' AND value = ?",
                (new_name, old_name),
            )

    def prune_missing_configs(self, active_names: set[str]) -> None:
        with self._lock, self._connect() as conn:
            existing = {row["name"] for row in conn.execute("SELECT name FROM configs").fetchall()}
            for stale in existing - active_names:
                conn.execute("DELETE FROM configs WHERE name = ?", (stale,))

    def add_history(
        self,
        game_id: int | None,
        game_name: str,
        config_name: str,
        started_at: str,
        ended_at: str,
        duration_sec: int,
        status: str,
        details: str,
    ) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO launch_history (
                    game_id, game_name, config_name, started_at,
                    ended_at, duration_sec, status, details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    game_id,
                    game_name,
                    config_name,
                    started_at,
                    ended_at,
                    max(0, int(duration_sec)),
                    status,
                    details,
                ),
            )
            return int(cur.lastrowid)

    def list_history(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM launch_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def clear_history(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM launch_history")

    def add_telemetry(self, row: dict[str, Any]) -> None:
        sensors_payload = json.dumps(row.get("sensors") or {}, ensure_ascii=False)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO telemetry_history (
                    ts, cpu_pct, ram_pct, ram_used_mb, ram_total_mb,
                    gpu_pct, vram_pct, vram_used_mb, vram_total_mb,
                    disk_pct, disk_read_mbs, disk_write_mbs,
                    cpu_temp, gpu_temp, vram_temp, disk_temp, board_temp,
                    sensors_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(row["ts"]),
                    float(row.get("cpu_pct", 0.0)),
                    float(row.get("ram_pct", 0.0)),
                    float(row.get("ram_used_mb", 0.0)),
                    float(row.get("ram_total_mb", 0.0)),
                    row.get("gpu_pct"),
                    row.get("vram_pct"),
                    row.get("vram_used_mb"),
                    row.get("vram_total_mb"),
                    float(row.get("disk_pct", 0.0)),
                    float(row.get("disk_read_mbs", 0.0)),
                    float(row.get("disk_write_mbs", 0.0)),
                    row.get("cpu_temp"),
                    row.get("gpu_temp"),
                    row.get("vram_temp"),
                    row.get("disk_temp"),
                    row.get("board_temp"),
                    sensors_payload,
                ),
            )

    def list_telemetry(self, since_ts: int, max_points: int = 240) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM telemetry_history WHERE ts >= ? ORDER BY ts ASC",
                (int(since_ts),),
            ).fetchall()
        total = len(rows)
        if total == 0:
            return []
        if max_points > 0 and total > max_points:
            step = (total - 1) / float(max_points - 1)
            picked = [rows[int(round(i * step))] for i in range(max_points)]
        else:
            picked = rows
        items: list[dict[str, Any]] = []
        for r in picked:
            d = dict(r)
            try:
                parsed = json.loads(d.pop("sensors_json", "{}") or "{}")
            except json.JSONDecodeError:
                parsed = {}
            d["sensors"] = parsed if isinstance(parsed, dict) else {}
            items.append(d)
        return items

    def prune_telemetry(self, older_than_ts: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM telemetry_history WHERE ts < ?", (int(older_than_ts),))

    def clear_telemetry(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM telemetry_history")

    def export_telemetry_csv(self, destination: Path, since_ts: int = 0) -> int:
        rows = self.list_telemetry(since_ts=since_ts, max_points=0)
        dest = Path(destination)
        dest.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "time",
            "cpu_pct",
            "ram_pct",
            "ram_used_mb",
            "ram_total_mb",
            "gpu_pct",
            "vram_pct",
            "vram_used_mb",
            "vram_total_mb",
            "disk_pct",
            "disk_read_mbs",
            "disk_write_mbs",
            "cpu_temp",
            "gpu_temp",
            "vram_temp",
            "disk_temp",
            "board_temp",
            "sensors",
        ]
        with dest.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(headers)
            for r in rows:
                stamp = datetime.fromtimestamp(int(r["ts"])).strftime("%Y-%m-%d %H:%M:%S")
                sensors_text = ", ".join(f"{k}: {v:.1f}C" for k, v in sorted(r["sensors"].items()))
                writer.writerow(
                    [
                        stamp,
                        r["cpu_pct"],
                        r["ram_pct"],
                        r["ram_used_mb"],
                        r["ram_total_mb"],
                        "" if r["gpu_pct"] is None else r["gpu_pct"],
                        "" if r["vram_pct"] is None else r["vram_pct"],
                        "" if r["vram_used_mb"] is None else r["vram_used_mb"],
                        "" if r["vram_total_mb"] is None else r["vram_total_mb"],
                        r["disk_pct"],
                        r["disk_read_mbs"],
                        r["disk_write_mbs"],
                        "" if r["cpu_temp"] is None else r["cpu_temp"],
                        "" if r["gpu_temp"] is None else r["gpu_temp"],
                        "" if r["vram_temp"] is None else r["vram_temp"],
                        "" if r["disk_temp"] is None else r["disk_temp"],
                        "" if r["board_temp"] is None else r["board_temp"],
                        sensors_text,
                    ]
                )
        return len(rows)

    def save_restore_state(self, snapshot: dict[str, Any], active: bool = True) -> None:
        payload = json.dumps(snapshot, ensure_ascii=False)
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE restore_state SET active = ?, snapshot_json = ?, updated_at = ? WHERE id = 1",
                (1 if active else 0, payload, _now_iso()),
            )

    def load_restore_state(self) -> tuple[bool, dict[str, Any], str]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT active, snapshot_json, updated_at FROM restore_state WHERE id = 1"
            ).fetchone()
            if not row:
                return False, {}, ""
            try:
                data = json.loads(row["snapshot_json"] or "{}")
            except json.JSONDecodeError:
                data = {}
            return bool(row["active"]), data if isinstance(data, dict) else {}, str(row["updated_at"])

    def clear_restore_state(self) -> None:
        self.save_restore_state({}, active=False)

    def get_counts(self) -> dict[str, int]:
        with self._lock, self._connect() as conn:
            games = conn.execute("SELECT COUNT(*) FROM games").fetchone()[0]
            configs = conn.execute("SELECT COUNT(*) FROM configs").fetchone()[0]
            history = conn.execute("SELECT COUNT(*) FROM launch_history").fetchone()[0]
            telemetry = conn.execute("SELECT COUNT(*) FROM telemetry_history").fetchone()[0]
            return {
                "games": int(games),
                "configs": int(configs),
                "history": int(history),
                "telemetry": int(telemetry),
            }

    def backup_to(self, target_path: Path) -> Path:
        destination = Path(target_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            shutil.copy2(self.db_path, destination)
        return destination
