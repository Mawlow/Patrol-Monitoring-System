"""Patrol Monitoring System - Flask application."""
import os
import re
import time
import threading
from functools import wraps
from flask import Flask, request, jsonify, render_template, redirect, url_for, session

from werkzeug.security import generate_password_hash, check_password_hash

from models import (
    init_db,
    insert_alert,
    get_all_alerts,
    get_alert_count,
    get_acknowledged_count,
    get_recent_device_ids,
    get_alert_history,
    upsert_device_track,
    get_device_tracks,
    get_user_count,
    create_user,
    get_user_by_username,
    set_alert_acknowledged,
    clear_all_alerts,
    get_setting,
    set_setting,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production-patrol-monitoring")

# Receiver: use settings from dashboard (DB) first, then env vars
def _receiver_ip():
    return get_setting("receiver_ip") or os.environ.get("RECEIVER_IP", "").strip()


def _receiver_port():
    p = get_setting("receiver_port") or os.environ.get("RECEIVER_PORT", "8080")
    try:
        return int(p)
    except (TypeError, ValueError):
        return 8080


def _receiver_poll_interval():
    i = get_setting("receiver_poll_interval") or os.environ.get("RECEIVER_POLL_INTERVAL", "5")
    try:
        return max(2, min(int(i), 120))
    except (TypeError, ValueError):
        return 5


# Degrees/minutes/seconds + hemisphere, e.g. 9°52'55.2"N 123°35'55.4"E (comma optional between lat/lon)
_RE_RESPONDENT_DMS = re.compile(
    r"^\s*"
    r"(?P<la_d>\d+(?:\.\d+)?)\s*°\s*"
    r"(?P<la_m>\d+(?:\.\d+)?)\s*['\u2032′]\s*"
    r'(?P<la_s>\d+(?:\.\d+)?)\s*["\u2033″]\s*'
    r"(?P<la_h>[NnSs])\s*"
    r"(?:,|\s)+"
    r"(?P<lo_d>\d+(?:\.\d+)?)\s*°\s*"
    r"(?P<lo_m>\d+(?:\.\d+)?)\s*['\u2032′]\s*"
    r'(?P<lo_s>\d+(?:\.\d+)?)\s*["\u2033″]\s*'
    r"(?P<lo_h>[EeWw])\s*$",
    re.UNICODE,
)
# Fallback: decimal latitude, longitude (first = lat, second = lon)
_RE_RESPONDENT_DECIMAL = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)\s*$",
)

# Dedup: avoid inserting the same alert from receiver within a short window
_receiver_seen = set()
_receiver_seen_max = 200
# Last successful poll time (for "ESP32 connected" indicator)
_receiver_last_ok = None


def _dms_triple_to_decimal(deg: str, minutes: str, seconds: str, hemisphere: str) -> float:
    d = float(deg) + float(minutes) / 60.0 + float(seconds) / 3600.0
    if hemisphere.upper() in ("S", "W"):
        d = -d
    return d


def parse_respondent_location(text: str):
    """Parse respondent field: DMS pair (lat N/S then lon E/W) or 'lat, lon' decimals.

    Returns (latitude, longitude) as floats, or None if text is empty/whitespace (clear field).
    Raises ValueError if non-empty but invalid.
    """
    s = (text or "").strip()
    if not s:
        return None
    m = _RE_RESPONDENT_DMS.match(s)
    if m:
        rla = _dms_triple_to_decimal(m.group("la_d"), m.group("la_m"), m.group("la_s"), m.group("la_h"))
        rlo = _dms_triple_to_decimal(m.group("lo_d"), m.group("lo_m"), m.group("lo_s"), m.group("lo_h"))
        return (rla, rlo)
    m2 = _RE_RESPONDENT_DECIMAL.match(s)
    if m2:
        return (float(m2.group(1)), float(m2.group(2)))
    raise ValueError("Invalid respondent location format")


def format_respondent_dms(latitude: float, longitude: float) -> str:
    """One-line DMS string for Settings display (matches common map/GPS notation)."""

    def part(value: float, kind: str) -> str:
        sign = -1.0 if value < 0 else 1.0
        v = abs(float(value))
        deg = int(v)
        rem = (v - deg) * 60.0
        mins = int(rem)
        sec = (rem - mins) * 60.0
        if sec >= 59.95:
            sec = 0.0
            mins += 1
        if mins >= 60:
            mins = 0
            deg += 1
        hemi = (
            ("S" if sign < 0 else "N")
            if kind == "lat"
            else ("W" if sign < 0 else "E")
        )
        return '%d°%d\'%.1f"%s' % (deg, mins, sec, hemi)

    return "%s %s" % (part(latitude, "lat"), part(longitude, "lon"))


def _update_live_track_from_position(device_id: str, latitude: float, longitude: float) -> None:
    """Refresh device_tracks from any ingest that includes GPS (not only POST /api/track).

    Emergency alerts from LoRa → receiver → Flask never hit /api/track on the sender, so without
    this the green "live" marker would stay empty even when red alert pins exist.
    """
    if not device_id or (latitude == 0.0 and longitude == 0.0):
        return
    try:
        upsert_device_track(str(device_id), float(latitude), float(longitude))
    except Exception as e:
        print("device_tracks update failed: %s" % e)


def _poll_receiver():
    """Background thread: poll ESP32 receiver IP for alerts and insert into DB. Uses dashboard settings."""
    try:
        import urllib.request
    except ImportError:
        return
    global _receiver_seen, _receiver_last_ok
    while True:
        interval = _receiver_poll_interval()
        time.sleep(interval)
        ip = _receiver_ip()
        if not ip:
            continue
        port = _receiver_port()
        try:
            url = "http://%s:%d/api/alerts" % (ip, port)
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = resp.read().decode()
            _receiver_last_ok = time.time()
            import json
            parsed = json.loads(data)
            alerts = parsed.get("alerts") or []
            for a in alerts:
                device_id = str(a.get("device_id", ""))
                try:
                    lat = float(a.get("latitude", 0))
                    lon = float(a.get("longitude", 0))
                except (TypeError, ValueError):
                    continue
                alert_type = str(a.get("alert_type", "patrol_emergency"))
                # Match insert_alert / has_recent_alert_at rounding (4 decimals)
                key = (device_id, round(lat, 4), round(lon, 4))
                if key in _receiver_seen:
                    continue
                with app.app_context():
                    insert_alert(device_id, lat, lon, alert_type)
                    _update_live_track_from_position(device_id, lat, lon)
                # Remember key even if DB skipped duplicate (insert returned None)
                _receiver_seen.add(key)
                if len(_receiver_seen) > _receiver_seen_max:
                    _receiver_seen = set(list(_receiver_seen)[-_receiver_seen_max // 2 :])
                print("Alert from receiver: %s at %.5f, %.5f -> dashboard" % (device_id, lat, lon))
        except Exception as e:
            print("Receiver poll failed (check IP/port and that receiver is running main.py): %s" % e)


with app.app_context():
    init_db()

# Always start poller; it reads receiver IP from dashboard settings (or env) each cycle
t = threading.Thread(target=_poll_receiver, daemon=True)
t.start()


def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            if get_user_count() == 0:
                return redirect(url_for("register"))
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped


@app.route("/register", methods=["GET", "POST"])
def register():
    if get_user_count() > 0:
        return redirect(url_for("login"))
    if request.method == "GET":
        return render_template("register.html")
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    if not username or not password:
        return render_template("register.html", error="Username and password are required.")
    if len(username) < 2:
        return render_template("register.html", error="Username must be at least 2 characters.")
    if len(password) < 6:
        return render_template("register.html", error="Password must be at least 6 characters.")
    if get_user_count() > 0:
        return redirect(url_for("login"))
    password_hash = generate_password_hash(password, method="scrypt")
    try:
        create_user(username, password_hash)
    except Exception:
        return render_template("register.html", error="Registration failed. Try another username.")
    session["user_id"] = get_user_by_username(username)["id"]
    session["username"] = username
    return redirect(url_for("dashboard"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    if get_user_count() == 0:
        return redirect(url_for("register"))
    if request.method == "GET":
        return render_template("login.html")
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    user = get_user_by_username(username)
    if not user or not check_password_hash(user["password_hash"], password):
        return render_template("login.html", error="Invalid username or password.")
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html", username=session.get("username"))


@app.route("/history")
@login_required
def history():
    return render_template("history.html", username=session.get("username"))


@app.route("/api/history", methods=["GET"])
@login_required
def api_history():
    limit = request.args.get("limit", 200, type=int)
    limit = min(max(limit, 1), 1000)
    alerts = get_alert_history(limit=limit)
    for a in alerts:
        if a.get("created_at") is not None:
            a["created_at"] = _created_at_to_iso_utc(a["created_at"])
        if a.get("acknowledged_at") is not None:
            a["acknowledged_at"] = _created_at_to_iso_utc(a["acknowledged_at"])
    return jsonify({"alerts": alerts})


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """Dashboard settings: ESP32 receiver IP so the web server connects to the receiver."""
    if request.method == "POST":
        receiver_ip = (request.form.get("receiver_ip") or "").strip()
        receiver_port = (request.form.get("receiver_port") or "8080").strip()
        receiver_poll_interval = (request.form.get("receiver_poll_interval") or "5").strip()
        set_setting("receiver_ip", receiver_ip)
        set_setting("receiver_port", receiver_port)
        set_setting("receiver_poll_interval", receiver_poll_interval)
        respondent_loc = (request.form.get("respondent_location") or "").strip()
        try:
            parsed = parse_respondent_location(respondent_loc)
        except ValueError:
            return redirect(url_for("settings", err="coords"))
        if parsed is None:
            set_setting("respondent_latitude", "")
            set_setting("respondent_longitude", "")
        else:
            rla, rlo = parsed
            if not (-90.0 <= rla <= 90.0 and -180.0 <= rlo <= 180.0):
                return redirect(url_for("settings", err="coords"))
            set_setting("respondent_latitude", str(rla))
            set_setting("respondent_longitude", str(rlo))
        return redirect(url_for("settings", saved=1))
    r_lat_s = get_setting("respondent_latitude")
    r_lon_s = get_setting("respondent_longitude")
    respondent_location = ""
    if r_lat_s and r_lon_s:
        try:
            respondent_location = format_respondent_dms(float(r_lat_s), float(r_lon_s))
        except (TypeError, ValueError):
            respondent_location = ""
    return render_template(
        "settings.html",
        username=session.get("username"),
        receiver_ip=get_setting("receiver_ip") or os.environ.get("RECEIVER_IP", ""),
        receiver_port=get_setting("receiver_port") or os.environ.get("RECEIVER_PORT", "8080"),
        receiver_poll_interval=get_setting("receiver_poll_interval") or os.environ.get("RECEIVER_POLL_INTERVAL", "5"),
        respondent_location=respondent_location,
        saved=request.args.get("saved"),
        err=request.args.get("err"),
    )


@app.route("/api/track", methods=["POST"])
def api_track():
    """Receive a GPS position ping from a patrol device (no auth — called by ESP32 over WiFi)."""
    data = request.get_json(force=True, silent=True)
    if data is None and request.data:
        import json
        try:
            data = json.loads(request.data.decode("utf-8"))
        except Exception:
            data = None
    if not data:
        return jsonify({"error": "Invalid or empty JSON"}), 400
    device_id = data.get("device_id")
    latitude = data.get("latitude")
    longitude = data.get("longitude")
    if device_id is None or latitude is None or longitude is None:
        return jsonify({"error": "Missing device_id, latitude, or longitude"}), 400
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return jsonify({"error": "latitude and longitude must be numbers"}), 400
    upsert_device_track(str(device_id), latitude, longitude)
    print("Track ping: %s at %.5f, %.5f" % (device_id, latitude, longitude))
    return jsonify({"success": True}), 200


@app.route("/api/tracks", methods=["GET"])
@login_required
def api_tracks():
    """Return current positions of all recently-seen patrol devices."""
    stale = request.args.get("stale_seconds", 900, type=int)
    stale = min(max(stale, 60), 86400)
    tracks = get_device_tracks(stale_seconds=stale)
    for t in tracks:
        if t.get("last_seen"):
            t["last_seen"] = _created_at_to_iso_utc(t["last_seen"])
    return jsonify({"tracks": tracks})


@app.route("/api/emergency", methods=["POST"])
def api_emergency():
    if not request.is_json:
        return jsonify({"error": "Content-Type must be application/json"}), 400
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid or empty JSON"}), 400
    device_id = data.get("device_id")
    latitude = data.get("latitude")
    longitude = data.get("longitude")
    alert_type = data.get("alert_type", "patrol_emergency")
    if device_id is None or latitude is None or longitude is None:
        return jsonify({"error": "Missing required fields: device_id, latitude, longitude"}), 400
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return jsonify({"error": "latitude and longitude must be numbers"}), 400
    try:
        alert_id = insert_alert(str(device_id), latitude, longitude, str(alert_type))
        # WiFi emergency: also refresh last known position for the map (same as LoRa path).
        _update_live_track_from_position(str(device_id), latitude, longitude)
        return jsonify({"success": True, "alert_id": alert_id, "message": "Emergency alert recorded"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Consider receiver "connected" if last successful poll was within this many seconds
RECEIVER_CONNECTED_THRESHOLD_SEC = 30


@app.route("/api/receiver-test", methods=["GET"])
@login_required
def api_receiver_test():
    """Try to fetch GET /api/alerts from the receiver; return success or error message."""
    ip = _receiver_ip()
    if not ip:
        return jsonify({"ok": False, "message": "No receiver IP set. Enter it in Settings and save."})
    port = _receiver_port()
    try:
        import urllib.request
        url = "http://%s:%d/api/alerts" % (ip, port)
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = resp.read().decode()
        import json
        parsed = json.loads(data)
        alerts = parsed.get("alerts") or []
        return jsonify({
            "ok": True,
            "message": "Connected. Receiver returned %d alert(s). Alerts will appear on the dashboard when the button is pressed." % len(alerts),
        })
    except Exception as e:
        err = str(e)
        if "timed out" in err.lower() or "timeout" in err.lower():
            hint = "Timeout: receiver not responding. Same WiFi? Is main.py running on the ESP32?"
        elif "refused" in err.lower() or "111" in err:
            hint = "Connection refused. Is the receiver running main.py on port %d?" % port
        elif "no route" in err.lower() or "113" in err or "network" in err.lower():
            hint = "No route to receiver. Put this PC and the ESP32 on the same WiFi/LAN (e.g. both 192.168.1.x)."
        else:
            hint = "Check IP, port, and that main.py is running on the receiver (same network)."
        return jsonify({
            "ok": False,
            "message": "%s — %s" % (hint, err),
        })


@app.route("/api/receiver-status", methods=["GET"])
@login_required
def api_receiver_status():
    """Return whether the ESP32 receiver is reachable (for dashboard indicator)."""
    ip = _receiver_ip()
    if not ip:
        return jsonify({
            "connected": False,
            "receiver_ip": "",
            "last_ok": None,
            "message": "No receiver IP configured. Set it in Settings.",
        })
    last_ok = _receiver_last_ok
    now = time.time()
    connected = last_ok is not None and (now - last_ok) <= RECEIVER_CONNECTED_THRESHOLD_SEC
    return jsonify({
        "connected": connected,
        "receiver_ip": ip,
        "last_ok": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(last_ok)) if last_ok else None,
        "message": "Connected" if connected else "Waiting for receiver or receiver offline.",
    })


def _created_at_to_iso_utc(created_at):
    """Convert DB created_at (UTC 'YYYY-MM-DD HH:MM:SS' or already ISO) to ISO 8601 with Z for accurate client display."""
    if not created_at:
        return created_at
    s = str(created_at).strip()
    if "T" in s and s.endswith("Z"):
        return s
    if " " in s:
        return s.replace(" ", "T", 1) + ".000Z"
    return s + "Z"


@app.route("/api/alerts", methods=["GET"])
@login_required
def api_alerts():
    limit = request.args.get("limit", 100, type=int)
    limit = min(max(limit, 1), 500)
    alerts = get_all_alerts(limit=limit)
    recent_seconds = request.args.get("recent_seconds", 300, type=int)
    recent_device_ids = get_recent_device_ids(seconds=recent_seconds)
    track_stale = request.args.get("track_stale_seconds", 900, type=int)
    track_stale = min(max(track_stale, 60), 86400)
    tracks = get_device_tracks(stale_seconds=track_stale)
    for a in alerts:
        if a.get("created_at") is not None:
            a["created_at"] = _created_at_to_iso_utc(a["created_at"])
    for t in tracks:
        if t.get("last_seen") is not None:
            t["last_seen"] = _created_at_to_iso_utc(t["last_seen"])
    respondent = None
    _rls = get_setting("respondent_latitude")
    _ros = get_setting("respondent_longitude")
    if _rls and _ros:
        try:
            respondent = {
                "latitude": float(_rls),
                "longitude": float(_ros),
            }
        except (TypeError, ValueError):
            respondent = None
    return jsonify({
        "alerts": alerts,
        "tracks": tracks,
        "respondent": respondent,
        "total_count": get_alert_count(),
        "acknowledged_count": get_acknowledged_count(),
        "recent_device_ids": recent_device_ids,
    })


@app.route("/api/alerts/<int:alert_id>/acknowledge", methods=["POST"])
@login_required
def api_acknowledge_alert(alert_id):
    if set_alert_acknowledged(alert_id):
        return jsonify({"success": True, "message": "Alert acknowledged"})
    return jsonify({"error": "Alert not found or already acknowledged"}), 404


@app.route("/api/alerts/clear", methods=["POST"])
@login_required
def api_clear_all_alerts():
    """Remove all alerts from the database (dashboard and list will be empty)."""
    count = clear_all_alerts()
    return jsonify({"success": True, "message": "All alerts cleared", "deleted": count})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
