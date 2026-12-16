"""Integration tests for Secret Santa app."""
import os
import tempfile
import sqlite3
from app import app, init_db, generate_derangement

# Use temp DB for tests
tmp = tempfile.mktemp(suffix=".db")
os.environ["DB_PATH"] = tmp
app.config["TESTING"] = True
app.config["DB_PATH"] = tmp

def fresh_client():
    """Re-init DB and return test client."""
    # Remove old DB
    if os.path.exists(tmp):
        os.remove(tmp)
    # Patch app's DB_PATH
    import app as app_module
    app_module.DB_PATH = tmp
    init_db()
    return app.test_client()

def test_derangement():
    ids = list(range(1, 41))
    mapping = generate_derangement(ids)
    assert set(mapping.keys()) == set(ids)
    assert set(mapping.values()) == set(ids)
    assert all(mapping[k] != k for k in mapping)
    print("PASS: derangement 40 items")

def test_derangement_small():
    for n in [2, 3, 5, 10]:
        ids = list(range(1, n+1))
        mapping = generate_derangement(ids)
        assert len(mapping) == n
        assert all(mapping[k] != k for k in mapping)
    print("PASS: derangement small sizes 2-10")

def test_register_and_duplicate():
    client = fresh_client()
    r = client.post("/api/register", json={"name": "Alice", "wishlist": "Books"})
    assert r.status_code == 201
    data = r.get_json()
    assert "token" in data
    assert data["name"] == "Alice"

    # Duplicate
    r2 = client.post("/api/register", json={"name": "alice", "wishlist": "Again"})
    assert r2.status_code == 409
    print("PASS: register + duplicate blocked")

def test_admin_generate_lock():
    client = fresh_client()
    # Register 5 users
    for i in range(1, 6):
        r = client.post("/api/register", json={"name": f"User{i}", "wishlist": f"Wish{i}"})
        assert r.status_code == 201

    r = client.post("/api/admin/generate-assignments",
                    headers={"X-Admin-Password": "admin2026"})
    assert r.status_code == 200, r.get_json()
    data = r.get_json()
    assert data["count"] == 5

    # Cannot regenerate
    r2 = client.post("/api/admin/generate-assignments",
                     headers={"X-Admin-Password": "admin2026"})
    assert r2.status_code == 409
    print("PASS: generate+lock, can't regenerate")

def test_no_self_assignments():
    client = fresh_client()
    names = ["Alice","Bob","Carol","Dave","Eve","Frank"]
    for n in names:
        client.post("/api/register", json={"name": n, "wishlist": f"{n} wishes"})
    client.post("/api/admin/generate-assignments",
                headers={"X-Admin-Password": "admin2026"})
    r = client.get("/api/admin/all-assignments",
                   headers={"X-Admin-Password": "admin2026"})
    assignments = r.get_json()["assignments"]
    assert len(assignments) == len(names)
    for a in assignments:
        assert a["giver_name"] != a["receiver_name"], f"Self: {a}"
    receivers = [a["receiver_name"] for a in assignments]
    assert len(set(receivers)) == len(names), "Duplicate receivers!"
    print(f"PASS: no self-assignments, all unique receivers ({len(names)} pairs)")

def test_spin_before_reveal_blocked():
    client = fresh_client()
    r = client.post("/api/register", json={"name": "Tester", "wishlist": "Toys"})
    token = r.get_json()["token"]
    # Generate assignment for another
    client.post("/api/register", json={"name": "Other", "wishlist": "Stuff"})
    client.post("/api/admin/generate-assignments",
                headers={"X-Admin-Password": "admin2026"})
    r2 = client.post("/api/spin",
                     json={"token": token},
                     headers={"X-Token": token})
    assert r2.status_code == 403
    print("PASS: spin before reveal is blocked (403)")

def test_wishlist_access_control():
    client = fresh_client()
    tokens = []
    for i in range(1, 4):
        r = client.post("/api/register", json={"name": f"P{i}", "wishlist": f"W{i}"})
        tokens.append(r.get_json()["token"])
    # Token 0 tries wishlist of participant 2 (id=2) without assignment
    r2 = client.get("/api/wishlist/2", headers={"X-Token": tokens[0]})
    assert r2.status_code in (403, 404), f"Should be denied, got {r2.status_code}"
    print("PASS: wishlist access control works")

def test_admin_unauthorized():
    client = fresh_client()
    r = client.get("/api/admin/stats", headers={"X-Admin-Password": "wrong"})
    assert r.status_code == 401
    print("PASS: admin unauthorized blocked")

def test_status_endpoint():
    client = fresh_client()
    r = client.get("/api/status")
    assert r.status_code == 200
    data = r.get_json()
    assert "count" in data
    assert "registration_open" in data
    print("PASS: /api/status works")

if __name__ == "__main__":
    test_derangement()
    test_derangement_small()
    test_register_and_duplicate()
    test_admin_generate_lock()
    test_no_self_assignments()
    test_spin_before_reveal_blocked()
    test_wishlist_access_control()
    test_admin_unauthorized()
    test_status_endpoint()
    print("\n✅ All tests passed!")
    # Clean up
    if os.path.exists(tmp):
        os.remove(tmp)
