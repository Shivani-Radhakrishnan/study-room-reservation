"""Run with the existing MySQL test database fixture in GitHub Actions."""
from datetime import datetime
import re

import pytest
from test_reservations import conn, NOW, _one
import reservations as r
from main import app


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(r, "campus_now", lambda: NOW)


SLOT = dict(start="2026-12-01T10:00", end="2026-12-01T11:00", people="3")


def test_search_and_create(conn):
    rooms = r.search_rooms(conn, *r._booking_slot(SLOT, NOW), log=[])
    assert [room["room_id"] for room in rooms] == ["RM2"]
    conn.commit()
    rid = r.create_reservation(conn, "U1", "RM2", SLOT, log=[])
    assert _one(conn, "SELECT student_id, status FROM RESERVATION WHERE reservation_id=%s",
                rid) == {"student_id": "U1", "status": "booked"}
    assert _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION_STATUS_HISTORY WHERE reservation_id=%s", rid)["n"] == 1
    assert _one(conn, "SELECT notification_type FROM NOTIFICATION WHERE reservation_id=%s", rid)["notification_type"] == "booking_confirmation"
    with pytest.raises(r.ReservationError, match="booked or closed"):
        r.create_reservation(conn, "U2", "RM2", SLOT)


@pytest.mark.parametrize("room, changes, message", [
    ("RM1", {}, "booked or closed"),
    ("RM3", dict(start="2026-12-01T16:00", end="2026-12-01T17:00", people="2"), "booked or closed"),
    ("RM3", {}, "capacity"),
    ("missing", {}, "not found"),
    ("RM2", dict(people="0"), "positive"),
    ("RM2", dict(people="2.5"), "positive"),
    ("RM2", dict(start="2026-12-01T08:30"), "future"),
    ("RM2", dict(end=SLOT["start"]), "after"),
    ("RM2", dict(start="invalid"), "valid"),
])
def test_rejected_booking(conn, room, changes, message):
    with pytest.raises(r.ReservationError, match=message):
        r.create_reservation(conn, "U1", room, SLOT | changes)
    assert _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION")["n"] == 3


def test_adjacent_slot(conn):
    r.create_reservation(conn, "U2", "RM1", dict(
        start="2026-12-01T12:00", end="2026-12-01T13:00", people="4"))


def test_student_flow(conn, monkeypatch):
    # Use the same isolated schema as the fixture, with one connection per request.
    from test_reservations import CFG, DB
    monkeypatch.setattr(r, "get_connection", lambda: r.mysql.connector.connect(database=DB, **CFG))
    client = app.test_client()
    path = "/reservations/search"
    assert "/act-as" in client.get(path).location
    with client.session_transaction() as s:
        s["student_id"] = "U1"
    results = client.get(path, query_string=SLOT)
    assert b"SNL 102" in results.data
    token = re.search(rb'name="token" value="([^"]+)"', results.data)[1].decode()
    fields = dict(**SLOT, room_id="RM2", student="U1", token=token)
    assert client.post(path, data=fields | {"student": "U2"}).status_code == 403
    detail = client.post(path, data=fields, follow_redirects=True)
    assert b"Room booked." in detail.data
    assert b"SNL 102" in client.get("/reservations/mine").data
    assert client.post(path, data=fields).status_code == 409
