"""
Christmas Secret Santa 2026 - Flask + MongoDB Backend
"""
import secrets
import random
import os
from datetime import datetime, timezone, timedelta
from functools import wraps
from flask import Flask, request, jsonify, render_template, g
from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

# ── Config ────────────────────────────────────────────────────────────────────
MONGO_URI      = os.environ.get("MONGO_URI", "mongodb://localhost:27017/secretsanta")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin2026")

# Reveal: 22 Dec 2026, 09:00 AM IST (UTC+5:30)
IST       = timezone(timedelta(hours=5, minutes=30))
REVEAL_DT = datetime(2026, 12, 22, 9, 0, 0, tzinfo=IST)

# ── MongoDB connection (one client, reused across requests) ───────────────────
_client = None
_db     = None

def get_db():
    global _client, _db
    if _db is None:
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        _db     = _client.get_default_database()
        _ensure_indexes(_db)
    return _db

def _ensure_indexes(db):
    # Unique token per participant
    db.participants.create_index("token", unique=True)
    # Unique name (case-insensitive) — handled in code, plus a unique index
    db.participants.create_index(
        [("name_lower", ASCENDING)], unique=True
    )
    # Each giver and each receiver appears exactly once
    db.assignments.create_index("giver_id",   unique=True)
    db.assignments.create_index("receiver_id", unique=True)
    # Settings seeding
    if db.settings.count_documents({}) == 0:
        db.settings.insert_many([
            {"key": "registration_open",  "value": True},
            {"key": "assignments_locked", "value": False},
        ])

# ── Helpers ───────────────────────────────────────────────────────────────────
def get_setting(key):
    db  = get_db()
    doc = db.settings.find_one({"key": key})
    return doc["value"] if doc else None

def set_setting(key, value):
    get_db().settings.update_one({"key": key}, {"$set": {"value": value}})

def registration_open():
    return bool(get_setting("registration_open"))

def assignments_locked():
    return bool(get_setting("assignments_locked"))

def reveal_time_reached():
    return datetime.now(IST) >= REVEAL_DT

def get_participant_by_token(token):
    return get_db().participants.find_one({"token": token})

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        pw = request.headers.get("X-Admin-Password") or request.args.get("pw")
        if pw != ADMIN_PASSWORD:
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated

# ── Derangement ───────────────────────────────────────────────────────────────
def generate_derangement(ids):
    """
    Returns dict {giver_id: receiver_id}.
    Every participant gets exactly one unique recipient, nobody gets themselves.
    """
    if len(ids) < 2:
        raise ValueError("Need at least 2 participants")
    while True:
        perm = ids[:]
        random.shuffle(perm)
        if all(perm[i] != ids[i] for i in range(len(ids))):
            return {ids[i]: perm[i] for i in range(len(ids))}

# ── Pages ─────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/countdown")
def countdown():
    return render_template("countdown.html")

@app.route("/reveal")
def reveal():
    return render_template("reveal.html")

@app.route("/admin")
def admin_page():
    return render_template("admin.html")

# ── API: Registration ─────────────────────────────────────────────────────────
@app.route("/api/register", methods=["POST"])
def api_register():
    if not registration_open():
        return jsonify({"error": "Registration is closed"}), 403
    if assignments_locked():
        return jsonify({"error": "Assignments are locked. Registration is closed."}), 403

    data     = request.get_json()
    name     = (data.get("name") or "").strip()
    wishlist = (data.get("wishlist") or "").strip()

    if not name:
        return jsonify({"error": "Name is required"}), 400
    if len(name) > 100:
        return jsonify({"error": "Name too long (max 100 chars)"}), 400
    if not wishlist:
        return jsonify({"error": "Wishlist is required"}), 400
    if len(wishlist) > 2000:
        return jsonify({"error": "Wishlist too long (max 2000 chars)"}), 400

    db    = get_db()
    token = secrets.token_urlsafe(32)
    now   = datetime.now(IST).isoformat()

    try:
        result = db.participants.insert_one({
            "name":       name,
            "name_lower": name.lower(),
            "wishlist":   wishlist,
            "token":      token,
            "registered_at": now,
        })
    except DuplicateKeyError:
        return jsonify({"error": "This name is already registered"}), 409

    count = db.participants.count_documents({})
    return jsonify({
        "token": token,
        "name":  name,
        "count": count,
    }), 201

@app.route("/api/status")
def api_status():
    db    = get_db()
    count = db.participants.count_documents({})
    return jsonify({
        "count":               count,
        "registration_open":   registration_open(),
        "assignments_locked":  assignments_locked(),
        "reveal_time_reached": reveal_time_reached(),
        "reveal_iso":          REVEAL_DT.isoformat(),
    })

@app.route("/api/me")
def api_me():
    token = request.headers.get("X-Token") or request.args.get("token")
    if not token:
        return jsonify({"error": "Token required"}), 401
    p = get_participant_by_token(token)
    if not p:
        return jsonify({"error": "Invalid token"}), 401
    return jsonify({"id": str(p["_id"]), "name": p["name"], "registered": True})

# ── API: Reveal / Spin ────────────────────────────────────────────────────────
@app.route("/api/my-assignment")
def api_my_assignment():
    """
    Read-only: returns the assignment if the person already spun.
    Does NOT mark revealed. Used on page load to check status safely.
    """
    if not assignments_locked():
        return jsonify({"error": "Assignments not ready"}), 403

    token = request.headers.get("X-Token") or request.args.get("token")
    if not token:
        return jsonify({"error": "Token required"}), 401

    p = get_participant_by_token(token)
    if not p:
        return jsonify({"error": "Invalid token"}), 401

    db         = get_db()
    giver_id   = str(p["_id"])
    assignment = db.assignments.find_one({"giver_id": giver_id})
    if not assignment:
        return jsonify({"error": "No assignment found"}), 404

    if not assignment.get("revealed", False):
        # Not yet revealed — don't expose the name
        return jsonify({"revealed": False})

    receiver = db.participants.find_one({"_id": assignment["receiver_oid"]})
    return jsonify({
        "revealed":      True,
        "receiver_id":   str(receiver["_id"]),
        "receiver_name": receiver["name"],
    })

@app.route("/api/spin", methods=["POST"])
def api_spin():
    if not reveal_time_reached():
        return jsonify({"error": "Reveal time not reached yet"}), 403
    if not assignments_locked():
        return jsonify({"error": "Assignments have not been generated yet"}), 403

    token = (request.headers.get("X-Token")
             or (request.get_json(silent=True, force=True) or {}).get("token", ""))
    if not token:
        return jsonify({"error": "Token required"}), 401

    p = get_participant_by_token(token)
    if not p:
        return jsonify({"error": "Invalid token"}), 401

    db         = get_db()
    giver_id   = str(p["_id"])
    assignment = db.assignments.find_one({"giver_id": giver_id})
    if not assignment:
        return jsonify({"error": "No assignment found for you"}), 404

    # Already spun — return saved result, do not re-mark
    if assignment.get("revealed", False):
        receiver = db.participants.find_one({"_id": assignment["receiver_oid"]})
        return jsonify({
            "already_revealed": True,
            "receiver_id":      str(receiver["_id"]),
            "receiver_name":    receiver["name"],
        })

    # First spin — mark revealed and return result
    db.assignments.update_one(
        {"giver_id": giver_id},
        {"$set": {"revealed": True}}
    )
    receiver = db.participants.find_one({"_id": assignment["receiver_oid"]})
    return jsonify({
        "already_revealed": False,
        "receiver_id":      str(receiver["_id"]),
        "receiver_name":    receiver["name"],
    })

@app.route("/api/wishlist/<receiver_id>")
def api_wishlist(receiver_id):
    token = request.headers.get("X-Token") or request.args.get("token")
    if not token:
        return jsonify({"error": "Token required"}), 401

    p = get_participant_by_token(token)
    if not p:
        return jsonify({"error": "Invalid token"}), 401

    db       = get_db()
    giver_id = str(p["_id"])
    assignment = db.assignments.find_one({
        "giver_id":   giver_id,
        "receiver_id": receiver_id,
    })
    if not assignment:
        return jsonify({"error": "Access denied"}), 403

    from bson import ObjectId
    try:
        oid = ObjectId(receiver_id)
    except Exception:
        return jsonify({"error": "Invalid id"}), 400

    receiver = db.participants.find_one({"_id": oid})
    if not receiver:
        return jsonify({"error": "Not found"}), 404

    return jsonify({"name": receiver["name"], "wishlist": receiver["wishlist"]})

@app.route("/api/participants")
def api_participants():
    db   = get_db()
    rows = db.participants.find({}, {"name": 1}).sort("registered_at", ASCENDING)
    return jsonify({"participants": [r["name"] for r in rows]})

# ── API: Admin ────────────────────────────────────────────────────────────────
@app.route("/api/admin/stats")
@admin_required
def admin_stats():
    db       = get_db()
    total    = db.participants.count_documents({})
    assigned = db.assignments.count_documents({})
    revealed = db.assignments.count_documents({"revealed": True})

    pipeline = [
        {"$lookup": {
            "from":         "assignments",
            "localField":   "_id_str",
            "foreignField": "giver_id",
            "as":           "assignment"
        }}
    ]
    # Simpler: fetch both collections and join in Python
    participants = list(db.participants.find({}, {"name":1,"registered_at":1}))
    assignments  = {a["giver_id"]: a for a in db.assignments.find({})}

    rows = []
    for p in participants:
        pid = str(p["_id"])
        a   = assignments.get(pid)
        rows.append({
            "id":             pid,
            "name":           p["name"],
            "registered_at":  p.get("registered_at",""),
            "has_assignment": bool(a),
            "has_revealed":   bool(a and a.get("revealed")),
        })

    return jsonify({
        "total_registered":      total,
        "assignments_generated": assigned,
        "assignments_revealed":  revealed,
        "registration_open":     registration_open(),
        "assignments_locked":    assignments_locked(),
        "participants":          rows,
    })

@app.route("/api/admin/close-registration", methods=["POST"])
@admin_required
def admin_close_registration():
    set_setting("registration_open", False)
    return jsonify({"ok": True, "message": "Registration closed"})

@app.route("/api/admin/open-registration", methods=["POST"])
@admin_required
def admin_open_registration():
    if assignments_locked():
        return jsonify({"error": "Cannot reopen: assignments are already locked"}), 403
    set_setting("registration_open", True)
    return jsonify({"ok": True, "message": "Registration opened"})

@app.route("/api/admin/generate-assignments", methods=["POST"])
@admin_required
def admin_generate_assignments():
    if assignments_locked():
        return jsonify({"error": "Assignments already locked"}), 409

    db   = get_db()
    rows = list(db.participants.find({}, {"_id": 1}))
    ids  = [str(r["_id"]) for r in rows]

    if len(ids) < 2:
        return jsonify({"error": "Need at least 2 participants"}), 400

    db.assignments.delete_many({})

    mapping = generate_derangement(ids)

    from bson import ObjectId
    docs = []
    for giver_id, receiver_id in mapping.items():
        docs.append({
            "giver_id":    giver_id,
            "receiver_id": receiver_id,
            "receiver_oid": ObjectId(receiver_id),
            "revealed":    False,
        })
    db.assignments.insert_many(docs)

    set_setting("assignments_locked",  True)
    set_setting("registration_open",   False)

    return jsonify({
        "ok":      True,
        "message": f"Assignments generated and locked for {len(ids)} participants",
        "count":   len(ids),
    })

@app.route("/api/admin/all-assignments")
@admin_required
def admin_all_assignments():
    db          = get_db()
    assignments = list(db.assignments.find({}))
    participants = {str(p["_id"]): p["name"]
                    for p in db.participants.find({}, {"name":1})}
    result = []
    for a in assignments:
        result.append({
            "giver_name":    participants.get(a["giver_id"],   "?"),
            "receiver_name": participants.get(a["receiver_id"],"?"),
            "revealed":      a.get("revealed", False),
        })
    result.sort(key=lambda x: x["giver_name"])
    return jsonify({"assignments": result})

# ── Entry ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    get_db()   # connect + ensure indexes on startup
    port  = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
