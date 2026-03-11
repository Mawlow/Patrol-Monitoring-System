"""Patrol Monitoring System - Flask application."""
import os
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
    get_user_count,
    create_user,
    get_user_by_username,
    seed_mock_alerts,
    set_alert_acknowledged,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production-patrol-monitoring")

with app.app_context():
    init_db()
    seed_mock_alerts()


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
        return jsonify({"success": True, "alert_id": alert_id, "message": "Emergency alert recorded"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/alerts", methods=["GET"])
@login_required
def api_alerts():
    limit = request.args.get("limit", 100, type=int)
    limit = min(max(limit, 1), 500)
    alerts = get_all_alerts(limit=limit)
    recent_seconds = request.args.get("recent_seconds", 300, type=int)
    recent_device_ids = get_recent_device_ids(seconds=recent_seconds)
    return jsonify({
        "alerts": alerts,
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


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
