"""Quick smoke test via Flask test client."""
import os
os.environ["DB_PATH"] = "test_smoke.db"
try:
    os.remove("test_smoke.db")
except FileNotFoundError:
    pass

import app as am
am.DB_PATH = "test_smoke.db"
from app import app, init_db

init_db()
app.config["TESTING"] = True
c = app.test_client()

# Status endpoint
r = c.get("/api/status")
d = r.get_json()
print(f"Status: count={d['count']}, reg_open={d['registration_open']}")
assert r.status_code == 200

# Register
r2 = c.post("/api/register", json={"name": "Alice", "wishlist": "Books and tea"})
d2 = r2.get_json()
print(f"Register Alice: status={r2.status_code}, count={d2['count']}")
assert r2.status_code == 201
tok = d2["token"]

# /api/me
r3 = c.get("/api/me", headers={"X-Token": tok})
d3 = r3.get_json()
print(f"Me: {d3['name']}")
assert d3["name"] == "Alice"

# Duplicate (case-insensitive)
r4 = c.post("/api/register", json={"name": "alice", "wishlist": "dup"})
print(f"Duplicate: {r4.status_code} (expect 409)")
assert r4.status_code == 409

# Pages load
for path in ["/", "/countdown", "/reveal", "/admin"]:
    pr = c.get(path)
    print(f"Page {path}: {pr.status_code}")
    assert pr.status_code == 200, f"Page {path} failed: {pr.status_code}"

# Admin unauthorized
r5 = c.get("/api/admin/stats", headers={"X-Admin-Password": "wrong"})
print(f"Admin wrong pw: {r5.status_code} (expect 401)")
assert r5.status_code == 401

# Admin stats
r6 = c.get("/api/admin/stats", headers={"X-Admin-Password": "admin2026"})
d6 = r6.get_json()
print(f"Admin stats: {d6['total_registered']} registered")
assert r6.status_code == 200

print("\nSmoke test: ALL OK")
os.remove("test_smoke.db")
