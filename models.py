"""Database models for Patrol Monitoring System."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

DATABASE = "database.db"


@contextmanager
def get_db():
    """Context manager for database connections."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create the alerts and users tables if they don't exist."""
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                alert_type TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                acknowledged_at TIMESTAMP NULL
            )
        """)
        try:
            conn.execute("ALTER TABLE alerts ADD COLUMN acknowledged_at TIMESTAMP NULL")
        except sqlite3.OperationalError:
            pass
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS device_tracks (
                device_id TEXT PRIMARY KEY,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                last_seen TIMESTAMP NOT NULL
            )
        """)


def _parse_utc_ts(s: str) -> Optional[datetime]:
    """Parse timestamps stored as UTC 'YYYY-MM-DD HH:MM:SS' (or ISO with T/Z)."""
    if not s:
        return None
    s = str(s).strip()
    try:
        if "T" in s:
            s = s.replace("Z", "+00:00")
            return datetime.fromisoformat(s)
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def has_recent_alert_at(device_id: str, latitude: float, longitude: float, within_seconds: int = 1800) -> bool:
    """True if an unacknowledged alert exists for this device at the same location (4 decimals) within within_seconds (UTC, compared in Python).

    SQLite datetime('now') vs stored UTC broke this check on many PCs, so every Flask poll inserted duplicate rows.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=within_seconds)
    rlat, rlon = round(latitude, 4), round(longitude, 4)
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT latitude, longitude, created_at FROM alerts
            WHERE device_id = ? AND acknowledged_at IS NULL
            """,
            (device_id,),
        ).fetchall()
    for row in rows:
        ts = _parse_utc_ts(row["created_at"])
        if ts is None or ts < cutoff:
            continue
        if round(row["latitude"], 4) == rlat and round(row["longitude"], 4) == rlon:
            return True
    return False


def _utc_now_iso() -> str:
    """Current UTC time as SQLite timestamp string (YYYY-MM-DD HH:MM:SS) for consistent storage."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def insert_alert(device_id: str, latitude: float, longitude: float, alert_type: str):
    """Insert a new emergency alert (skips if a recent duplicate at same location exists). Uses UTC for created_at."""
    if has_recent_alert_at(device_id, latitude, longitude):
        return None
    created_at = _utc_now_iso()
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO alerts (device_id, latitude, longitude, alert_type, created_at) VALUES (?, ?, ?, ?, ?)",
            (device_id, latitude, longitude, alert_type, created_at),
        )
        return cursor.lastrowid


ALERTS_UNACKED = "acknowledged_at IS NULL"


def get_all_alerts(limit: int = 100):
    """Fetch unacknowledged alerts only, most recent first."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, device_id, latitude, longitude, alert_type, created_at FROM alerts WHERE "
            + ALERTS_UNACKED
            + " ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_recent_device_ids(seconds: int = 300):
    """Get device_ids that reported in the last N seconds (unacknowledged only). Uses UTC in Python (same fix as has_recent_alert_at)."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT device_id, created_at FROM alerts WHERE acknowledged_at IS NULL ORDER BY created_at DESC",
        ).fetchall()
    seen = set()
    out = []
    for row in rows:
        ts = _parse_utc_ts(row["created_at"])
        if ts is None or ts < cutoff:
            continue
        did = row["device_id"]
        if did not in seen:
            seen.add(did)
            out.append(did)
    return out


def get_alert_count():
    """Total number of unacknowledged emergency alerts."""
    with get_db() as conn:
        row = conn.execute("SELECT COUNT(*) as count FROM alerts WHERE " + ALERTS_UNACKED).fetchone()
        return row["count"] if row else 0


def get_acknowledged_count():
    """Total number of acknowledged alerts (for pie chart)."""
    with get_db() as conn:
        row = conn.execute("SELECT COUNT(*) as count FROM alerts WHERE acknowledged_at IS NOT NULL").fetchone()
        return row["count"] if row else 0


def set_alert_acknowledged(alert_id: int) -> bool:
    """Mark an alert as acknowledged. Returns True if updated."""
    with get_db() as conn:
        cursor = conn.execute(
            "UPDATE alerts SET acknowledged_at = CURRENT_TIMESTAMP WHERE id = ? AND acknowledged_at IS NULL",
            (alert_id,),
        )
        return cursor.rowcount > 0


def get_alert_history(limit: int = 200):
    """Fetch ALL alerts (active + acknowledged), most recent first."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, device_id, latitude, longitude, alert_type, created_at, acknowledged_at "
            "FROM alerts ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def clear_all_alerts() -> int:
    """Delete all alerts from the database. Returns number of rows deleted."""
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM alerts")
        return cursor.rowcount


def get_user_count():
    """Number of registered users. Used to allow only one admin (first registration)."""
    with get_db() as conn:
        row = conn.execute("SELECT COUNT(*) as count FROM users").fetchone()
        return row["count"] if row else 0


def create_user(username: str, password_hash: str):
    """Register the first (and only) admin user."""
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, password_hash),
        )
        return cursor.lastrowid


def get_user_by_username(username: str):
    """Get user row by username, or None."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return dict(row) if row else None


def upsert_device_track(device_id: str, latitude: float, longitude: float):
    """Insert or update the live position of a patrol device."""
    now = _utc_now_iso()
    with get_db() as conn:
        conn.execute(
            "REPLACE INTO device_tracks (device_id, latitude, longitude, last_seen) VALUES (?, ?, ?, ?)",
            (device_id, latitude, longitude, now),
        )


def get_device_tracks(stale_seconds: int = 900):
    """Get all device positions seen within the last stale_seconds (UTC, compared in Python)."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_seconds)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT device_id, latitude, longitude, last_seen FROM device_tracks ORDER BY last_seen DESC"
        ).fetchall()
    out = []
    for row in rows:
        ts = _parse_utc_ts(row["last_seen"])
        if ts is not None and ts >= cutoff:
            out.append(dict(row))
    return out


def get_setting(key: str, default: str = "") -> str:
    """Get a setting value by key. Returns default if not set."""
    with get_db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return (row["value"] or "").strip() if row else default


def set_setting(key: str, value: str) -> None:
    """Set a setting value. Creates or updates."""
    with get_db() as conn:
        conn.execute(
            "REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, (value or "").strip()),
        )

