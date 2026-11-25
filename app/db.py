import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    received_at   REAL NOT NULL,
    remote_addr   TEXT,
    path          TEXT,
    raw           TEXT NOT NULL,
    device_name   TEXT,
    device_id     TEXT,
    angle         REAL,
    temperature   REAL,
    temp_units    TEXT,
    battery       REAL,
    gravity       REAL,
    interval      INTEGER,
    rssi          INTEGER,
    fwd_status    TEXT NOT NULL,      -- pending | ok | error | skipped | disabled
    fwd_http      INTEGER,
    fwd_ms        INTEGER,
    fwd_response  TEXT,
    fwd_at        REAL
);
CREATE INDEX IF NOT EXISTS idx_readings_received_at ON readings (received_at);
CREATE INDEX IF NOT EXISTS idx_readings_device ON readings (device_name, received_at);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

READING_FIELDS = (
    "device_name", "device_id", "angle", "temperature", "temp_units",
    "battery", "gravity", "interval", "rssi",
)


class Database:
    """Thin thread-safe wrapper around a single SQLite connection."""

    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def insert_reading(self, *, received_at: float, remote_addr: str | None, path: str,
                       raw: str, fields: dict[str, Any], fwd_status: str,
                       fwd_response: str | None = None) -> dict:
        columns = ["received_at", "remote_addr", "path", "raw", "fwd_status", "fwd_response", *READING_FIELDS]
        values = [received_at, remote_addr, path, raw, fwd_status, fwd_response,
                  *(fields.get(f) for f in READING_FIELDS)]
        sql = f"INSERT INTO readings ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})"
        with self._lock, self._conn:
            cur = self._conn.execute(sql, values)
            row = self._conn.execute("SELECT * FROM readings WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def get_settings(self) -> dict[str, str]:
        with self._lock:
            return {r["key"]: r["value"] for r in self._conn.execute("SELECT key, value FROM settings")}

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                               "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))

    def fail_pending_forwards(self, reason: str) -> int:
        with self._lock, self._conn:
            return self._conn.execute(
                "UPDATE readings SET fwd_status = 'error', fwd_response = ? WHERE fwd_status = 'pending'",
                (reason,)).rowcount

    def last_forward_attempt(self) -> float | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(received_at) FROM readings WHERE fwd_status IN ('pending', 'ok', 'error')").fetchone()
        return row[0]

    def update_forward(self, reading_id: int, *, status: str, http: int | None,
                       ms: int | None, response: str | None) -> dict | None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE readings SET fwd_status = ?, fwd_http = ?, fwd_ms = ?, fwd_response = ?, fwd_at = ? "
                "WHERE id = ?",
                (status, http, ms, response, time.time(), reading_id),
            )
            row = self._conn.execute("SELECT * FROM readings WHERE id = ?", (reading_id,)).fetchone()
        return dict(row) if row else None

    def readings(self, *, since: float | None = None, device: str | None = None,
                 limit: int = 20000) -> list[dict]:
        clauses, params = [], []
        if since is not None:
            clauses.append("received_at >= ?")
            params.append(since)
        if device:
            clauses.append("device_name = ?")
            params.append(device)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        # Newest `limit` rows, returned oldest first.
        sql = (f"SELECT * FROM (SELECT * FROM readings {where} ORDER BY received_at DESC LIMIT ?) "
               "ORDER BY received_at ASC")
        with self._lock:
            rows = self._conn.execute(sql, (*params, limit)).fetchall()
        return [dict(r) for r in rows]

    def devices(self) -> list[dict]:
        sql = ("SELECT device_name AS name, COUNT(*) AS count, MAX(received_at) AS last_seen "
               "FROM readings GROUP BY device_name ORDER BY last_seen DESC")
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql).fetchall()]

    def purge_older_than(self, cutoff: float) -> int:
        with self._lock, self._conn:
            return self._conn.execute("DELETE FROM readings WHERE received_at < ?", (cutoff,)).rowcount
