import os
import re
import sqlite3
from datetime import date
from functools import wraps

from flask import Flask, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import pricing

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

APP_ENV = os.environ.get("APP_ENV", "development")
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "arena.db")

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

if APP_ENV == "production":
    app.config["SESSION_COOKIE_SECURE"] = True
    if not SECRET_KEY or SECRET_KEY == "dev-only-secret":
        raise RuntimeError("SECRET_KEY must be set in production")

# Test accounts only - it is fine to keep these in the code.
SEED_PASSWORDS = {
    "nandhini@aadukalam.in": "Staff@2026",     # staff
    "arun@example.com": "Arun@2026",
    "divya@example.com": "Divya@2026",
    "farhan@example.com": "Farhan@2026",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

COURT_FIELDS = ("id", "name", "sport", "price_per_hour")
BOOKING_FIELDS = ("id", "user_id", "court_id", "court_name", "play_date",
                  "start_hour", "hours", "amount", "status")


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
def get_db():
    """Open the database for the current request (reused via flask.g)."""
    db = getattr(g, "_db", None)
    if db is None:
        db = sqlite3.connect(DATABASE_PATH)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        g._db = db
    return db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("_db", None)
    if db is not None:
        db.close()


def init_db():
    """Build the tables, load the seed rows and set the seed passwords."""
    db = sqlite3.connect(DATABASE_PATH)
    try:
        with open(os.path.join(BASE_DIR, "schema.sql"), "r", encoding="utf-8") as f:
            db.executescript(f.read())
        with open(os.path.join(BASE_DIR, "seed.sql"), "r", encoding="utf-8") as f:
            db.executescript(f.read())
        for email, password in SEED_PASSWORDS.items():
            db.execute(
                "UPDATE users SET password_hash = ? WHERE email = ?",
                (generate_password_hash(password), email),
            )
        db.commit()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def row_to_dict(row, fields):
    if row is None:
        return None
    keys = row.keys()
    return {field: (row[field] if field in keys else None) for field in fields}


def court_dict(row):
    return row_to_dict(row, COURT_FIELDS)


def booking_dict(row):
    data = row_to_dict(row, BOOKING_FIELDS)
    if data is not None:
        data["court_name"] = row["court_name"] if "court_name" in row.keys() else None
    return data


def is_valid_date(value):
    if not isinstance(value, str) or not DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def parse_int(value):
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute(
        "SELECT id, name, email, role FROM users WHERE id = ?", (uid,)
    ).fetchone()


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Login required"}), 401
        return view(*args, **kwargs)
    return wrapper


def staff_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Login required"}), 401
        user = current_user()
        if user is None:
            return jsonify({"error": "Login required"}), 401
        if user["role"] != "staff":
            return jsonify({"error": "Staff only"}), 403
        return view(*args, **kwargs)
    return wrapper


# --------------------------------------------------------------------------- #
# Pages and JSON error handlers
# --------------------------------------------------------------------------- #
@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({"error": "Method not allowed"}), 405


@app.errorhandler(500)
def server_error(error):
    return jsonify({"error": "Internal server error"}), 500


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "env": APP_ENV})


@app.get("/api/courts")
def list_courts():
    db = get_db()
    sport = request.args.get("sport")
    if sport:
        rows = db.execute(
            "SELECT * FROM courts WHERE is_active = 1 AND lower(sport) = lower(?) ORDER BY id",
            (sport,),
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM courts WHERE is_active = 1 ORDER BY id"
        ).fetchall()
    courts = [court_dict(r) for r in rows]
    return jsonify({"count": len(courts), "courts": courts})


@app.get("/api/courts/<int:court_id>")
def court_detail(court_id):
    row = get_db().execute(
        "SELECT * FROM courts WHERE id = ? AND is_active = 1", (court_id,)
    ).fetchone()
    if row is None:
        return jsonify({"error": "Court not found"}), 404
    return jsonify(court_dict(row))


@app.get("/api/courts/<int:court_id>/slots")
def court_slots(court_id):
    db = get_db()
    row = db.execute(
        "SELECT * FROM courts WHERE id = ? AND is_active = 1", (court_id,)
    ).fetchone()
    if row is None:
        return jsonify({"error": "Court not found"}), 404

    day = request.args.get("date")
    if not is_valid_date(day):
        return jsonify({
            "error": "Validation failed",
            "details": {"date": "Enter a valid date (YYYY-MM-DD)"},
        }), 400

    taken = set()
    booked = db.execute(
        "SELECT start_hour, hours FROM bookings "
        "WHERE court_id = ? AND play_date = ? AND status = 'booked'",
        (court_id, day),
    ).fetchall()
    for b in booked:
        for hour in range(b["start_hour"], b["start_hour"] + b["hours"]):
            taken.add(hour)

    slots = [{"hour": hour, "available": hour not in taken}
             for hour in range(pricing.OPEN_HOUR, pricing.CLOSE_HOUR)]
    return jsonify({"court_id": court_id, "date": day, "slots": slots})


@app.get("/api/quote")
def get_quote():
    db = get_db()
    details = {}

    court_id = parse_int(request.args.get("court_id"))
    start_hour = parse_int(request.args.get("start_hour"))
    hours = parse_int(request.args.get("hours"))
    day = request.args.get("date")

    if court_id is None:
        details["court_id"] = "Must be a number"
    if start_hour is None or not (pricing.OPEN_HOUR <= start_hour <= 21):
        details["start_hour"] = "Must be a whole hour from 6 to 21"
    if hours is None or not (1 <= hours <= 3):
        details["hours"] = "Must be 1 to 3 hours"
    if not is_valid_date(day):
        details["date"] = "Enter a valid date (YYYY-MM-DD)"

    if details:
        return jsonify({"error": "Validation failed", "details": details}), 400

    row = db.execute(
        "SELECT * FROM courts WHERE id = ? AND is_active = 1", (court_id,)
    ).fetchone()
    if row is None:
        return jsonify({"error": "Court not found"}), 404

    message = pricing.check_slot(start_hour, hours)
    if message:
        return jsonify({"error": "Validation failed", "details": {"slot": message}}), 400

    result = pricing.quote(row["price_per_hour"], day, start_hour, hours)
    return jsonify({
        "court_id": court_id,
        "date": day,
        "start_hour": start_hour,
        "hours": hours,
        "lines": result["lines"],
        "subtotal": result["subtotal"],
        "gst": result["gst"],
        "total": result["total"],
    })


# --------------------------------------------------------------------------- #
# Authentication
# --------------------------------------------------------------------------- #
@app.post("/api/auth/register")
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be JSON"}), 400

    details = {}
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not isinstance(name, str) or not (2 <= len(name.strip()) <= 60):
        details["name"] = "Name must be 2 to 60 characters"
    if not isinstance(email, str) or not EMAIL_RE.match(email.strip()):
        details["email"] = "Enter a valid email"
    if (not isinstance(password, str) or len(password) < 8
            or not re.search(r"[A-Za-z]", password)
            or not re.search(r"\d", password)):
        details["password"] = "Password must be 8+ characters with a letter and a digit"

    if details:
        return jsonify({"error": "Validation failed", "details": details}), 400

    email = email.strip().lower()
    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        return jsonify({"error": "Email already registered"}), 409

    # Any "role" sent by the browser is ignored - new users are always customers.
    cursor = db.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'customer')",
        (name.strip(), email, generate_password_hash(password)),
    )
    db.commit()

    session.clear()
    session["user_id"] = cursor.lastrowid
    user = db.execute(
        "SELECT id, name, email, role FROM users WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    return jsonify({"user": dict(user)}), 201


@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be JSON"}), 400

    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Invalid email or password"}), 401

    row = get_db().execute(
        "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
    ).fetchone()
    if row is None or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401

    session.clear()
    session["user_id"] = row["id"]
    return jsonify({"user": {"id": row["id"], "name": row["name"],
                             "email": row["email"], "role": row["role"]}})


@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify({"status": "logged out"})


@app.get("/api/auth/me")
@login_required
def me():
    user = current_user()
    return jsonify({"user": {"id": user["id"], "name": user["name"],
                             "email": user["email"], "role": user["role"]}})


# --------------------------------------------------------------------------- #
# Bookings
# --------------------------------------------------------------------------- #
@app.post("/api/bookings")
@login_required
def create_booking():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be JSON"}), 400

    details = {}
    court_id = data.get("court_id")
    day = data.get("date")
    start_hour = data.get("start_hour")
    hours = data.get("hours")

    if not is_int(court_id):
        details["court_id"] = "Must be a number"
    if not is_valid_date(day):
        details["date"] = "Enter a valid date (YYYY-MM-DD)"
    if not is_int(start_hour) or not (pricing.OPEN_HOUR <= start_hour <= 21):
        details["start_hour"] = "Must be a whole hour from 6 to 21"
    if not is_int(hours) or not (1 <= hours <= 3):
        details["hours"] = "Must be 1 to 3 hours"

    if details:
        return jsonify({"error": "Validation failed", "details": details}), 400

    db = get_db()
    court = db.execute(
        "SELECT * FROM courts WHERE id = ? AND is_active = 1", (court_id,)
    ).fetchone()
    if court is None:
        return jsonify({"error": "Court not found"}), 404

    message = pricing.check_slot(start_hour, hours)
    if message:
        return jsonify({"error": "Validation failed", "details": {"slot": message}}), 400

    end_hour = start_hour + hours
    clash = db.execute(
        "SELECT id FROM bookings "
        "WHERE court_id = ? AND play_date = ? AND status = 'booked' "
        "AND start_hour < ? AND start_hour + hours > ?",
        (court_id, day, end_hour, start_hour),
    ).fetchone()
    if clash:
        return jsonify({"error": "Slot already booked"}), 409

    # The server - not the browser - decides the money.
    amount = pricing.quote(court["price_per_hour"], day, start_hour, hours)["total"]

    cursor = db.execute(
        "INSERT INTO bookings (user_id, court_id, play_date, start_hour, hours, amount, status) "
        "VALUES (?, ?, ?, ?, ?, ?, 'booked')",
        (session["user_id"], court_id, day, start_hour, hours, amount),
    )
    db.commit()

    row = db.execute(
        "SELECT b.*, c.name AS court_name FROM bookings b "
        "JOIN courts c ON c.id = b.court_id WHERE b.id = ?", (cursor.lastrowid,)
    ).fetchone()
    return jsonify(booking_dict(row)), 201


@app.get("/api/bookings/mine")
@login_required
def my_bookings():
    rows = get_db().execute(
        "SELECT b.*, c.name AS court_name FROM bookings b "
        "JOIN courts c ON c.id = b.court_id "
        "WHERE b.user_id = ? ORDER BY b.play_date, b.start_hour",
        (session["user_id"],),
    ).fetchall()
    bookings = [booking_dict(r) for r in rows]
    return jsonify({"count": len(bookings), "bookings": bookings})


@app.post("/api/bookings/<int:booking_id>/cancel")
@login_required
def cancel_booking(booking_id):
    db = get_db()
    row = db.execute(
        "SELECT b.*, c.name AS court_name FROM bookings b "
        "JOIN courts c ON c.id = b.court_id WHERE b.id = ?", (booking_id,)
    ).fetchone()
    if row is None:
        return jsonify({"error": "Booking not found"}), 404

    user = current_user()
    if row["user_id"] != session["user_id"] and user["role"] != "staff":
        return jsonify({"error": "Not your booking"}), 403
    if row["status"] == "cancelled":
        return jsonify({"error": "Booking already cancelled"}), 409

    db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    db.commit()

    row = db.execute(
        "SELECT b.*, c.name AS court_name FROM bookings b "
        "JOIN courts c ON c.id = b.court_id WHERE b.id = ?", (booking_id,)
    ).fetchone()
    return jsonify(booking_dict(row))


@app.get("/api/admin/bookings")
@staff_required
def admin_bookings():
    day = request.args.get("date")
    if not is_valid_date(day):
        return jsonify({
            "error": "Validation failed",
            "details": {"date": "Enter a valid date (YYYY-MM-DD)"},
        }), 400

    rows = get_db().execute(
        "SELECT b.*, c.name AS court_name, u.name AS customer_name "
        "FROM bookings b "
        "JOIN courts c ON c.id = b.court_id "
        "JOIN users u ON u.id = b.user_id "
        "WHERE b.play_date = ? ORDER BY b.court_id, b.start_hour",
        (day,),
    ).fetchall()

    bookings = []
    for r in rows:
        item = booking_dict(r)
        item["customer_name"] = r["customer_name"]
        bookings.append(item)
    return jsonify({"count": len(bookings), "bookings": bookings})


# Build the database on first run (the live host needs this).
if not os.path.exists(DATABASE_PATH):
    init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
