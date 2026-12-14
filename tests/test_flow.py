import os
os.environ["DATABASE_PATH"] = "test_arena.db"   # integration test uses its own database
import app as arena


def fresh_client():
    arena.init_db()
    return arena.app.test_client()


def test_full_customer_journey():
    client = fresh_client()

    # Register
    r = client.post("/api/auth/register", json={
        "name": "Flow Customer", "email": "flow@example.com", "password": "Flow@2026",
    })
    assert r.status_code == 201

    # me
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.get_json()["user"]["email"] == "flow@example.com"

    date = "2026-12-16"
    court_id = 3

    # A free slot before booking
    slots = {s["hour"]: s["available"]
             for s in client.get(f"/api/courts/{court_id}/slots?date={date}").get_json()["slots"]}
    assert slots[10] is True

    # Book it
    r = client.post("/api/bookings", json={
        "court_id": court_id, "date": date, "start_hour": 10, "hours": 1,
    })
    assert r.status_code == 201
    booking_id = r.get_json()["id"]

    # The slot is now unavailable
    slots = {s["hour"]: s["available"]
             for s in client.get(f"/api/courts/{court_id}/slots?date={date}").get_json()["slots"]}
    assert slots[10] is False

    # It appears in my bookings
    mine = client.get("/api/bookings/mine").get_json()
    assert mine["count"] == 1
    assert mine["bookings"][0]["id"] == booking_id

    # Cancel it
    r = client.post(f"/api/bookings/{booking_id}/cancel")
    assert r.status_code == 200

    # The slot is free again
    slots = {s["hour"]: s["available"]
             for s in client.get(f"/api/courts/{court_id}/slots?date={date}").get_json()["slots"]}
    assert slots[10] is True

    # Log out, and my bookings now needs a login
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/bookings/mine").status_code == 401


def test_customer_cannot_cancel_another_customers_booking():
    owner = fresh_client()
    other = fresh_client()

    owner.post("/api/auth/login",
               json={"email": "arun@example.com", "password": "Arun@2026"})
    r = owner.post("/api/bookings", json={
        "court_id": 2, "date": "2026-12-18", "start_hour": 8, "hours": 1,
    })
    assert r.status_code == 201
    booking_id = r.get_json()["id"]

    other.post("/api/auth/login",
               json={"email": "divya@example.com", "password": "Divya@2026"})
    r = other.post(f"/api/bookings/{booking_id}/cancel")
    assert r.status_code == 403
