import os
os.environ["DATABASE_PATH"] = "test_arena.db"   # tests use their own database
import pytest
import app as arena
import pricing


@pytest.fixture
def client():
    arena.init_db()                              # fresh tables + seed data for every test
    return arena.app.test_client()


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_quote_weekday_morning():
    assert pricing.quote(400, "2026-12-14", 7, 1)["total"] == 472


def test_peak_hours_start_at_18():
    # T3: 18:00 is the first peak hour.
    assert pricing.is_peak(17) is False
    assert pricing.is_peak(18) is True
    assert pricing.quote(1200, "2026-12-12", 18, 2)["subtotal"] == 3200


def test_booking_can_end_at_close():
    # T4: a 9 PM slot for 1 hour ends exactly at 22:00 and must be allowed.
    assert pricing.check_slot(21, 1) is None
    assert pricing.check_slot(20, 3) is not None
    assert pricing.quote(400, "2026-12-15", 21, 1)["total"] == 590


def test_gst_rounds_half_up():
    # T5: Cricket Net 7 PM weekday -> 375 subtotal, GST 67.5 rounds up to 68.
    q = pricing.quote(300, "2026-12-14", 19, 1)
    assert q["subtotal"] == 375
    assert q["gst"] == 68
    assert q["total"] == 443
