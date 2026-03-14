"""Database models for Patrol Monitoring System."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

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


def has_recent_alert_at(device_id: str, latitude: float, longitude: float, within_seconds: int = 600) -> bool:
    """True if an unacknowledged alert exists for this device at the same location (rounded to 4 decimals) within the last within_seconds."""
    with get_db() as conn:
        rlat, rlon = round(latitude, 4), round(longitude, 4)
        row = conn.execute(
            """
            SELECT 1 FROM alerts
            WHERE device_id = ? AND acknowledged_at IS NULL
              AND datetime(created_at) >= datetime('now', ?)
              AND round(latitude, 4) = ? AND round(longitude, 4) = ?
            LIMIT 1
            """,
            (device_id, f"-{within_seconds} seconds", rlat, rlon),
        ).fetchone()
        return row is not None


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
    """Get device_ids that reported in the last N seconds (unacknowledged only)."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT device_id FROM alerts
            WHERE acknowledged_at IS NULL AND datetime(created_at) >= datetime('now', ?)
            ORDER BY created_at DESC
            """,
            (f"-{seconds} seconds",),
        ).fetchall()
        return [row["device_id"] for row in rows]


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

