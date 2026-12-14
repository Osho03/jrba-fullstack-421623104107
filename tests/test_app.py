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


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def test_courts_list(client):
    r = client.get("/api/courts")
    assert r.status_code == 200
    assert r.get_json()["count"] == 5


def test_courts_sport_filter_case_insensitive(client):
    r = client.get("/api/courts?sport=BADMINTON")
    assert r.get_json()["count"] == 2


def test_inactive_court_returns_404(client):
    r = client.get("/api/courts/6")
    assert r.status_code == 404
    assert r.get_json() == {"error": "Court not found"}


def test_unknown_route_returns_json_404(client):
    r = client.get("/api/nothing")
    assert r.status_code == 404
    assert r.get_json() == {"error": "Not found"}


def test_wrong_method_returns_json_405(client):
    r = client.delete("/api/courts")
    assert r.status_code == 405
    assert r.get_json() == {"error": "Method not allowed"}


def test_slots_marks_multihour_booking_unavailable(client):
    r = client.get("/api/courts/1/slots?date=2026-12-12")
    slots = {s["hour"]: s["available"] for s in r.get_json()["slots"]}
    assert len(slots) == 16
    assert slots[18] is False and slots[19] is False and slots[20] is False
    assert slots[21] is True


def test_slots_cancelled_booking_is_free(client):
    r = client.get("/api/courts/2/slots?date=2026-12-13")
    assert all(s["available"] for s in r.get_json()["slots"])


def test_slots_bad_date_returns_400(client):
    r = client.get("/api/courts/1/slots?date=2026-02-30")
    assert r.status_code == 400
    assert "date" in r.get_json()["details"]


def test_quote_endpoint_matches_contract(client):
    r = client.get("/api/quote?court_id=1&date=2026-12-12&start_hour=18&hours=2")
    assert r.status_code == 200
    q = r.get_json()
    assert [line["rate"] for line in q["lines"]] == [1600, 1600]
    assert q["subtotal"] == 3200
    assert q["gst"] == 576
    assert q["total"] == 3776


def test_quote_closing_slot_returns_400(client):
    r = client.get("/api/quote?court_id=3&date=2026-12-14&start_hour=20&hours=3")
    assert r.status_code == 400
    assert r.get_json()["details"]["slot"] == "Arena closes at 22:00"


# --------------------------------------------------------------------------- #
# Authentication
# --------------------------------------------------------------------------- #
def test_register_validation_reports_each_field(client):
    r = client.post("/api/auth/register",
                    json={"name": "K", "email": "bad", "password": "short"})
    assert r.status_code == 400
    assert set(r.get_json()["details"].keys()) == {"name", "email", "password"}


def test_register_ignores_role_and_forces_customer(client):
    r = client.post("/api/auth/register", json={
        "name": "New Person", "email": "new@example.com",
        "password": "Passw0rd1", "role": "staff",
    })
    assert r.status_code == 201
    assert r.get_json()["user"]["role"] == "customer"


def test_duplicate_email_returns_409(client):
    r = client.post("/api/auth/register", json={
        "name": "New Person", "email": "arun@example.com", "password": "Passw0rd1",
    })
    assert r.status_code == 409
    assert r.get_json() == {"error": "Email already registered"}


def test_login_wrong_email_and_password_same_message(client):
    a = login(client, "arun@example.com", "wrong")
    b = login(client, "nobody@example.com", "whatever")
    assert a.status_code == 401 and b.status_code == 401
    assert a.get_json() == b.get_json() == {"error": "Invalid email or password"}


def test_me_requires_login(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.get_json() == {"error": "Login required"}


def test_my_bookings_for_arun(client):
    login(client, "arun@example.com", "Arun@2026")
    data = client.get("/api/bookings/mine").get_json()
    assert data["count"] == 3
    assert sorted(b["id"] for b in data["bookings"]) == [1, 4, 8]


# --------------------------------------------------------------------------- #
# Bookings
# --------------------------------------------------------------------------- #
def test_booking_uses_server_amount_and_ignores_client(client):
    login(client, "arun@example.com", "Arun@2026")
    r = client.post("/api/bookings", json={
        "court_id": 1, "date": "2026-12-12", "start_hour": 16,
        "hours": 2, "amount": 1,
    })
    assert r.status_code == 201
    booking = r.get_json()
    assert booking["id"] == 9
    assert booking["amount"] == 3068


def test_booking_overlap_returns_409(client):
    login(client, "divya@example.com", "Divya@2026")
    r = client.post("/api/bookings", json={
        "court_id": 1, "date": "2026-12-12", "start_hour": 19, "hours": 1,
    })
    assert r.status_code == 409
    assert r.get_json() == {"error": "Slot already booked"}


def test_booking_rejects_string_numbers_and_bad_date(client):
    login(client, "arun@example.com", "Arun@2026")
    r = client.post("/api/bookings", json={
        "court_id": "1", "date": "12-12-2026", "start_hour": 5, "hours": 4,
    })
    assert r.status_code == 400
    assert set(r.get_json()["details"].keys()) == {
        "court_id", "date", "start_hour", "hours"}


def test_cancel_someone_elses_booking_is_403(client):
    login(client, "arun@example.com", "Arun@2026")
    r = client.post("/api/bookings/3/cancel")
    assert r.status_code == 403
    assert r.get_json() == {"error": "Not your booking"}


def test_cancel_already_cancelled_is_409(client):
    login(client, "arun@example.com", "Arun@2026")
    r = client.post("/api/bookings/8/cancel")
    assert r.status_code == 409
    assert r.get_json() == {"error": "Booking already cancelled"}


def test_admin_list_forbidden_for_customer(client):
    login(client, "arun@example.com", "Arun@2026")
    r = client.get("/api/admin/bookings?date=2026-12-12")
    assert r.status_code == 403
    assert r.get_json() == {"error": "Staff only"}


def test_admin_list_allowed_for_staff_with_customer_name(client):
    login(client, "nandhini@aadukalam.in", "Staff@2026")
    r = client.get("/api/admin/bookings?date=2026-12-12")
    assert r.status_code == 200
    bookings = r.get_json()["bookings"]
    assert bookings
    for booking in bookings:
        assert "customer_name" in booking


def test_staff_can_cancel_customer_booking(client):
    login(client, "nandhini@aadukalam.in", "Staff@2026")
    r = client.post("/api/bookings/3/cancel")
    assert r.status_code == 200
    assert r.get_json()["status"] == "cancelled"
