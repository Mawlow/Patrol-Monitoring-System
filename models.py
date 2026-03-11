"""Database models for Patrol Monitoring System."""
import sqlite3
from contextlib import contextmanager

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


def insert_alert(device_id: str, latitude: float, longitude: float, alert_type: str):
    """Insert a new emergency alert."""
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO alerts (device_id, latitude, longitude, alert_type) VALUES (?, ?, ?, ?)",
            (device_id, latitude, longitude, alert_type),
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


def seed_mock_alerts():
    """Insert mock patrol alerts for demo when the alerts table is empty."""
    if get_alert_count() > 0:
        return
    base_lat, base_lng = 10.3157, 123.8854
    mock_alerts = [
        ("patrol_01", base_lat + 0.002, base_lng + 0.001, "patrol_emergency", "0 seconds"),
        ("patrol_01", base_lat + 0.001, base_lng + 0.002, "patrol_emergency", "-2 minutes"),
        ("patrol_02", base_lat - 0.001, base_lng + 0.003, "patrol_emergency", "-1 minutes"),
        ("patrol_02", base_lat - 0.002, base_lng - 0.001, "patrol_emergency", "-15 minutes"),
        ("patrol_03", base_lat + 0.003, base_lng - 0.002, "patrol_emergency", "-3 minutes"),
        ("patrol_03", base_lat + 0.001, base_lng + 0.001, "patrol_emergency", "-1 hour"),
        ("patrol_04", base_lat - 0.003, base_lng + 0.002, "patrol_emergency", "-5 minutes"),
        ("patrol_05", base_lat + 0.002, base_lng - 0.003, "patrol_emergency", "-30 minutes"),
        ("patrol_01", base_lat, base_lng, "patrol_emergency", "-4 minutes"),
    ]
    with get_db() as conn:
        for device_id, lat, lng, alert_type, time_mod in mock_alerts:
            conn.execute(
                """INSERT INTO alerts (device_id, latitude, longitude, alert_type, created_at)
                   VALUES (?, ?, ?, ?, datetime('now', ?))""",
                (device_id, lat, lng, alert_type, time_mod),
            )
