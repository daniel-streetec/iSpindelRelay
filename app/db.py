"""SQLite storage for readings, brews (batches) and runtime settings."""

import sqlite3
import threading
import time
from pathlib import Path
from statistics import median
from typing import Any, Callable

from .gravity import abv, rolling_median, temp_correct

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
    gravity       REAL,               -- as sent by the iSpindel
    gravity_corr  REAL,               -- SG from the relay's own formula (or the iSpindel value)
    interval      INTEGER,
    rssi          INTEGER,
    fwd_status    TEXT NOT NULL,      -- pending | ok | error | skipped | disabled
    fwd_http      INTEGER,
    fwd_ms        INTEGER,
    fwd_response  TEXT,
    fwd_at        REAL,
    fwd_payload   TEXT,               -- body sent (or to be sent) to Grainfather
    batch_id      INTEGER,            -- brew (Sud) this reading belongs to, NULL = none
    flag          TEXT,               -- NULL | ignored (left out of all calculations) | corrected
    gravity_corrected REAL            -- SG entered by the user for flag = corrected (the original stays stored)
);
CREATE INDEX IF NOT EXISTS idx_readings_received_at ON readings (received_at);
CREATE INDEX IF NOT EXISTS idx_readings_device ON readings (device_name, received_at);
CREATE TABLE IF NOT EXISTS batches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    created_at  REAL NOT NULL,
    archived    INTEGER NOT NULL DEFAULT 0,  -- archived brews are hidden from the default view
    og_mode     TEXT,                        -- original gravity: 'manual' = og_manual, else automatic
    og_manual   REAL                         -- original gravity entered by the user (SG)
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

READING_FIELDS = (
    "device_name", "device_id", "angle", "temperature", "temp_units",
    "battery", "gravity", "gravity_corr", "interval", "rssi",
)

# Fields whose newest known value /api/devices reports per device (dashboard tiles).
LATEST_FIELDS = ("rssi", "interval", "angle", "gravity", "gravity_corr", "temperature", "battery")

# Columns added after the first release: name -> type, added to existing databases on start.
MIGRATIONS = {"gravity_corr": "REAL", "fwd_payload": "TEXT", "batch_id": "INTEGER", "flag": "TEXT",
              "gravity_corrected": "REAL"}
BATCH_MIGRATIONS = {"og_mode": "TEXT", "og_manual": "REAL"}

# Gravity a reading counts with: the manual correction, else the relay's value, else the iSpindel's.
# Readings flagged "ignored" are left out of every calculation.
GRAVITY_SQL = "CASE WHEN flag = 'corrected' THEN gravity_corrected ELSE COALESCE(gravity_corr, gravity) END"
NOT_IGNORED = "flag IS NOT 'ignored'"

# Automatic original gravity: median of the first OG_WINDOW seconds of a brew. Later values are left out, because
# CO2 bubbles and krausen at the start of the fermentation lift the iSpindel and fake a higher gravity.
OG_WINDOW = 7200

# Reading views: everything not archived, everything, or a single brew (batch id).
VIEW_ACTIVE = "active"
VIEW_ALL = "all"
View = str | int

# Device filter value for readings without a name (non-JSON posts, misconfigured devices).
# An empty/None device filter means "all devices".
DEVICE_NONE = "__none__"


def device_clause(device: str | None) -> tuple[str | None, list]:
    if not device:
        return None, []
    if device == DEVICE_NONE:
        return "device_name IS NULL", []
    return "device_name = ?", [device]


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
            for table, migrations in (("readings", MIGRATIONS), ("batches", BATCH_MIGRATIONS)):
                existing = {r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})")}
                for column, kind in migrations.items():
                    if column not in existing:
                        self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_readings_batch ON readings (batch_id, received_at)")
            self._migrate_temp_compensation()

    def _migrate_temp_compensation(self) -> None:
        """Once: gravity_corr used to be uncorrected, it is SG @20 °C now (see GravityPolicy.compensate)."""
        if self._conn.execute("SELECT 1 FROM settings WHERE key = 'temp_comp_migrated'").fetchone():
            return
        with self._conn:
            rows = self._conn.execute("SELECT id, gravity_corr, temperature, temp_units FROM readings "
                                      "WHERE gravity_corr IS NOT NULL AND temperature IS NOT NULL").fetchall()
            self._conn.executemany("UPDATE readings SET gravity_corr = ? WHERE id = ?",
                                   [(temp_correct(r["gravity_corr"], r["temperature"], r["temp_units"]), r["id"])
                                    for r in rows])
            self._conn.execute("INSERT INTO settings (key, value) VALUES ('temp_comp_migrated', '1')")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def insert_reading(self, *, received_at: float, remote_addr: str | None, path: str,
                       raw: str, fields: dict[str, Any], fwd_status: str,
                       fwd_response: str | None = None, fwd_payload: str | None = None,
                       batch_id: int | None = None) -> dict:
        columns = ["received_at", "remote_addr", "path", "raw", "fwd_status", "fwd_response", "fwd_payload",
                   "batch_id", *READING_FIELDS]
        values = [received_at, remote_addr, path, raw, fwd_status, fwd_response, fwd_payload, batch_id,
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
            # fwd_at: a manual resend of an older reading counts from when it was sent.
            row = self._conn.execute(
                "SELECT MAX(COALESCE(fwd_at, received_at)) FROM readings "
                "WHERE fwd_status IN ('pending', 'ok', 'error')").fetchone()
        return row[0]

    def last_forward(self) -> dict | None:
        """Status of the newest send attempt (also a manual resend of an older reading)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT id, received_at, fwd_status, fwd_http, fwd_ms, fwd_at FROM readings "
                "WHERE fwd_status IN ('pending', 'ok', 'error') "
                "ORDER BY COALESCE(fwd_at, received_at) DESC LIMIT 1").fetchone()
        return dict(row) if row else None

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

    def latest_reading(self, device: str | None = None) -> dict | None:
        sql = "SELECT * FROM readings"
        clause, params = device_clause(device)
        if clause:
            sql += " WHERE " + clause
        with self._lock:
            row = self._conn.execute(sql + " ORDER BY received_at DESC LIMIT 1", params).fetchone()
        return dict(row) if row else None

    def prepare_resend(self, reading_id: int, *, gravity_corr: float | None, fwd_payload: str) -> dict:
        """Mark a reading as pending again with a freshly converted payload (manual "send now")."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE readings SET fwd_status = 'pending', fwd_http = NULL, fwd_ms = NULL, fwd_response = NULL, "
                "gravity_corr = ?, fwd_payload = ? WHERE id = ?", (gravity_corr, fwd_payload, reading_id))
            return dict(self._conn.execute("SELECT * FROM readings WHERE id = ?", (reading_id,)).fetchone())

    @staticmethod
    def _where(since: float | None, until: float | None, device: str | None, view: View) -> tuple[str, list]:
        clauses, params = [], []
        if since is not None:
            clauses.append("received_at >= ?")
            params.append(since)
        if until is not None:
            clauses.append("received_at <= ?")
            params.append(until)
        clause, device_params = device_clause(device)
        if clause:
            clauses.append(clause)
            params.extend(device_params)
        if view == VIEW_ACTIVE:
            clauses.append("(batch_id IS NULL OR batch_id NOT IN (SELECT id FROM batches WHERE archived = 1))")
        elif view != VIEW_ALL:
            clauses.append("batch_id = ?")
            params.append(int(view))
        return (f"WHERE {' AND '.join(clauses)}" if clauses else ""), params

    def readings(self, *, since: float | None = None, until: float | None = None, device: str | None = None,
                 view: View = VIEW_ACTIVE, limit: int = 20000) -> list[dict]:
        where, params = self._where(since, until, device, view)
        # Newest `limit` rows, returned oldest first.
        sql = (f"SELECT * FROM (SELECT * FROM readings {where} ORDER BY received_at DESC LIMIT ?) "
               "ORDER BY received_at ASC")
        with self._lock:
            rows = self._conn.execute(sql, (*params, limit)).fetchall()
        return [dict(r) for r in rows]

    def count_readings(self, *, since: float | None = None, until: float | None = None,
                       device: str | None = None, view: View = VIEW_ACTIVE) -> dict:
        where, params = self._where(since, until, device, view)
        sql = f"SELECT COUNT(*) AS count, MIN(received_at) AS first, MAX(received_at) AS last FROM readings {where}"
        with self._lock:
            return dict(self._conn.execute(sql, params).fetchone())

    def assign_readings(self, batch_id: int | None, *, since: float | None = None, until: float | None = None,
                        device: str | None = None, view: View = VIEW_ACTIVE) -> int:
        where, params = self._where(since, until, device, view)
        with self._lock, self._conn:
            return self._conn.execute(f"UPDATE readings SET batch_id = ? {where}", (batch_id, *params)).rowcount

    def delete_reading(self, reading_id: int) -> int:
        with self._lock, self._conn:
            return self._conn.execute("DELETE FROM readings WHERE id = ?", (reading_id,)).rowcount

    def delete_reading_ids(self, ids: list[int]) -> int:
        with self._lock, self._conn:
            return sum(self._conn.execute("DELETE FROM readings WHERE id = ?", (i,)).rowcount for i in ids)

    def set_flags(self, items: list[tuple[int, str | None, float | None]]) -> int:
        """(id, flag, corrected SG) per reading; flag None removes the mark (and the correction)."""
        with self._lock, self._conn:
            return sum(self._conn.execute("UPDATE readings SET flag = ?, gravity_corrected = ? WHERE id = ?",
                                          (flag, sg if flag == "corrected" else None, i)).rowcount
                       for i, flag, sg in items)

    def recalculate_gravity(self, compute: Callable[[dict], tuple[float | None, str | None]], *,
                            since: float | None = None, until: float | None = None, device: str | None = None,
                            view: View = VIEW_ACTIVE) -> tuple[int, int]:
        """Set gravity_corr of the selection from angle/temperature with `compute` (GravityPolicy.compute).

        Readings the formula cannot be applied to (no angle, formula error) keep their value. Flags, corrections and
        what was forwarded stay as they are. Returns (recalculated, skipped)."""
        where, params = self._where(since, until, device, view)
        with self._lock, self._conn:
            rows = self._conn.execute(f"SELECT id, angle, temperature, temp_units, gravity FROM readings {where}",
                                      params).fetchall()
            updates, skipped = [], 0
            for r in rows:
                value, note = compute(dict(r))
                if note is None:
                    updates.append((value, r["id"]))
                else:
                    skipped += 1
            self._conn.executemany("UPDATE readings SET gravity_corr = ? WHERE id = ?", updates)
        return len(updates), skipped

    def gravity_series(self, *, since: float | None = None, until: float | None = None, device: str | None = None,
                       view: View = VIEW_ACTIVE) -> list[dict]:
        """Counted gravity (see GRAVITY_SQL) of the selection, oldest first, without ignored readings."""
        where, params = self._where(since, until, device, view)
        where = f"{where} AND {NOT_IGNORED}" if where else f"WHERE {NOT_IGNORED}"
        sql = (f"SELECT * FROM (SELECT id, received_at, {GRAVITY_SQL} AS gravity, temperature, temp_units "
               f"FROM readings {where}) WHERE gravity IS NOT NULL ORDER BY received_at")
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def delete_readings(self, *, since: float | None = None, until: float | None = None,
                        device: str | None = None, view: View = VIEW_ACTIVE) -> int:
        where, params = self._where(since, until, device, view)
        with self._lock, self._conn:
            return self._conn.execute(f"DELETE FROM readings {where}", params).rowcount

    def batches(self) -> list[dict]:
        sql = ("SELECT b.id, b.name, b.created_at, b.archived, b.og_mode, b.og_manual, COUNT(r.id) AS count, "
               "MIN(r.received_at) AS first, MAX(r.received_at) AS last "
               "FROM batches b LEFT JOIN readings r ON r.batch_id = b.id "
               "GROUP BY b.id ORDER BY b.created_at DESC")
        with self._lock:
            rows = [{**dict(r), "archived": bool(r["archived"]), "og_mode": r["og_mode"] or "auto"}
                    for r in self._conn.execute(sql).fetchall()]
            for b in rows:
                b.update(self._brew_gravity(b["id"], b["og_mode"], b["og_manual"]))
            return rows

    def _brew_gravity(self, batch_id: int, og_mode: str, og_manual: float | None) -> dict:
        """Gravity of a brew (stored gravity is SG @20 °C already).

        og_auto = median of the first OG_WINDOW seconds (og_preliminary while no later reading exists),
        og = og_manual in mode 'manual', else og_auto; sg = newest value smoothed by a rolling median against
        noise spikes (None with fewer values than its window); abv = estimated alcohol (% vol) from og and sg."""
        rows = [tuple(r) for r in self._conn.execute(
            f"SELECT * FROM (SELECT received_at, {GRAVITY_SQL} AS g FROM readings "
            f"WHERE batch_id = ? AND {NOT_IGNORED}) WHERE g IS NOT NULL ORDER BY received_at",
            (batch_id,)).fetchall()]
        og_auto = preliminary = None
        if rows:
            end = rows[0][0] + OG_WINDOW
            og_auto = median([v for ts, v in rows if ts <= end])
            preliminary = rows[-1][0] <= end
        og = og_manual if og_mode == "manual" and og_manual is not None else og_auto
        smoothed = rolling_median([v for _, v in rows])
        sg = smoothed[-1] if smoothed else None
        return {"og": og, "og_auto": og_auto, "og_preliminary": preliminary, "sg": sg,
                "abv": abv(og, sg) if og is not None and sg is not None else None}

    def batch(self, batch_id: int) -> dict | None:
        return next((b for b in self.batches() if b["id"] == batch_id), None)

    def create_batch(self, name: str) -> int:
        with self._lock, self._conn:
            return self._conn.execute("INSERT INTO batches (name, created_at) VALUES (?, ?)",
                                      (name, time.time())).lastrowid

    def update_batch(self, batch_id: int, *, name: str | None = None, archived: bool | None = None,
                     og_mode: str | None = None, og_manual: float | None = None) -> None:
        with self._lock, self._conn:
            if og_mode is not None:
                self._conn.execute("UPDATE batches SET og_mode = ? WHERE id = ?", (og_mode, batch_id))
            if og_manual is not None:
                self._conn.execute("UPDATE batches SET og_manual = ? WHERE id = ?", (og_manual, batch_id))
            if name is not None:
                self._conn.execute("UPDATE batches SET name = ? WHERE id = ?", (name, batch_id))
            if archived is not None:
                self._conn.execute("UPDATE batches SET archived = ? WHERE id = ?", (int(archived), batch_id))

    def delete_batch(self, batch_id: int, *, with_readings: bool) -> int:
        """Delete a brew; its readings are deleted too or become unassigned. Returns affected readings."""
        with self._lock, self._conn:
            if with_readings:
                affected = self._conn.execute("DELETE FROM readings WHERE batch_id = ?", (batch_id,)).rowcount
            else:
                affected = self._conn.execute("UPDATE readings SET batch_id = NULL WHERE batch_id = ?",
                                              (batch_id,)).rowcount
            self._conn.execute("DELETE FROM batches WHERE id = ?", (batch_id,))
        return affected

    def devices(self) -> list[dict]:
        """Known devices with their newest non-empty value per field, independent of any time window.

        `latest` maps each field to {"value", "at"} (missing if the device never sent it), so a partial
        payload does not blank out the RSSI or the expected interval."""
        sql = ("SELECT device_name AS name, COUNT(*) AS count, MAX(received_at) AS last_seen "
               "FROM readings GROUP BY device_name ORDER BY last_seen DESC")
        with self._lock:
            devices = [dict(r) for r in self._conn.execute(sql).fetchall()]
            for device in devices:
                latest = {}
                for field in LATEST_FIELDS:
                    row = self._conn.execute(
                        f"SELECT {field}, temp_units, received_at FROM readings "
                        f"WHERE device_name IS ? AND {field} IS NOT NULL ORDER BY received_at DESC LIMIT 1",
                        (device["name"],)).fetchone()
                    if row:
                        latest[field] = {"value": row[0], "at": row["received_at"]}
                        if field == "temperature":
                            latest[field]["unit"] = row["temp_units"]
                device["latest"] = latest
        return devices

    def purge_older_than(self, cutoff: float) -> int:
        """Retention: delete old readings that are not assigned to a brew."""
        with self._lock, self._conn:
            return self._conn.execute("DELETE FROM readings WHERE received_at < ? AND batch_id IS NULL",
                                      (cutoff,)).rowcount
