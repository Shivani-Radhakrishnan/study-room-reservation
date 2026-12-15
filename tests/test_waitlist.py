"""Waitlist: when a slot frees up, MySQL gives it to whoever waited longest.

Seed (from test_reservations): R1 = U1 (Ann Lee) in RM1 (fits 4) 10:00-12:00,
R2 = U2 (Bob Ray) in RM2 (fits 8) 13:00-15:00, all on 2026-12-01.
"""
from datetime import datetime

import pytest

import reservations as r
from reservations import ReservationError, cancel_reservation, join_waitlist
from test_reservations import NOW, _one, client, conn  # noqa: F401  (fixtures)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(r, "campus_now", lambda: NOW)


def _wait(conn, wid, student, room, start, end, people, created, replaces=None):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO WAITLIST (waitlist_id, student_id, room_id, start_time, end_time, number_of_people, "
        "status, replaces_reservation_id, created_at) VALUES (%s, %s, %s, %s, %s, %s, 'waiting', %s, %s)",
        (wid, student, room, f"2026-12-01 {start}", f"2026-12-01 {end}", people, replaces, f"2026-11-30 {created}"))
    conn.commit()
    cur.close()


def _status(conn, wid):
    return _one(conn, "SELECT status, promoted_reservation_id AS res FROM WAITLIST WHERE waitlist_id = %s", wid)


def test_cancel_gives_the_room_to_the_first_in_line(conn):
    _wait(conn, "WA", "U2", "RM1", "10:00", "11:00", 3, "08:00")
    _wait(conn, "WB", "U2", "RM1", "10:30", "11:30", 2, "09:00")
    assert cancel_reservation(conn, "U1", "R1") == ["Bob Ray"]

    assert _status(conn, "WA") == {"status": "promoted", "res": "R-WA"}
    assert _status(conn, "WB")["status"] == "waiting"  # overlaps the new booking, so it keeps waiting
    new = _one(conn, "SELECT student_id, room_id, number_of_people, status FROM RESERVATION WHERE reservation_id = 'R-WA'")
    assert new == {"student_id": "U2", "room_id": "RM1", "number_of_people": 3, "status": "booked"}
    # The procedure made the booking; the trigger wrote its first history row.
    hist = _one(conn, "SELECT status, change_reason FROM RESERVATION_STATUS_HISTORY WHERE reservation_id = 'R-WA' AND event_no = 1")
    assert hist == {"status": "booked", "change_reason": "Reservation created"}
    note = _one(conn, "SELECT notification_type, message FROM NOTIFICATION WHERE reservation_id = 'R-WA'")
    assert note["notification_type"] == "booking_confirmation" and note["message"].startswith("A spot opened up")


def test_several_short_waits_can_all_fit(conn):
    _wait(conn, "WA", "U2", "RM1", "10:00", "11:00", 3, "08:00")
    _wait(conn, "WB", "U2", "RM1", "11:00", "12:00", 2, "09:00")
    cancel_reservation(conn, "U1", "R1")
    assert _status(conn, "WA")["status"] == "promoted"
    assert _status(conn, "WB")["status"] == "promoted"


def test_a_group_too_big_for_the_room_is_skipped(conn):
    _wait(conn, "WA", "U2", "RM1", "10:00", "11:00", 5, "08:00")  # RM1 fits 4
    _wait(conn, "WB", "U2", "RM1", "10:00", "11:00", 3, "09:00")
    cancel_reservation(conn, "U1", "R1")
    assert _status(conn, "WA")["status"] == "waiting"
    assert _status(conn, "WB")["status"] == "promoted"


def test_nobody_waiting_changes_nothing(conn):
    assert cancel_reservation(conn, "U1", "R1") == []
    assert _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION")["n"] == 3


def test_waiting_with_a_booking_moves_that_booking(conn):
    _wait(conn, "WA", "U2", "RM1", "10:00", "11:00", 3, "08:00", replaces="R2")
    cancel_reservation(conn, "U1", "R1")
    moved = _one(conn, "SELECT room_id, start_time, number_of_people, status FROM RESERVATION WHERE reservation_id = 'R2'")
    assert moved == {"room_id": "RM1", "start_time": datetime(2026, 12, 1, 10, 0), "number_of_people": 3, "status": "booked"}
    assert _status(conn, "WA") == {"status": "promoted", "res": "R2"}
    assert _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION")["n"] == 3  # moved, not duplicated
    note = _one(conn, "SELECT notification_type FROM NOTIFICATION WHERE notification_id = 'N-WA'")
    assert note["notification_type"] == "reservation_update"


def test_moving_a_booking_away_frees_its_slot_for_the_waitlist(conn):
    _wait(conn, "WA", "U2", "RM1", "10:00", "11:00", 3, "08:00")
    r.update_reservation(conn, "U1", "R1", "RM2", datetime(2026, 12, 1, 16, 0), datetime(2026, 12, 1, 17, 0), 2, now=NOW)
    assert _status(conn, "WA") == {"status": "promoted", "res": "R-WA"}


def test_join_gives_a_place_in_line(conn):
    wid, pos = join_waitlist(conn, "U2", "R2", "RM1", datetime(2026, 12, 1, 10, 0), datetime(2026, 12, 1, 11, 0), 3)
    assert pos == 1
    _wait(conn, "WZ", "U2", "RM1", "10:30", "11:30", 2, "23:59")  # created the day before, so it is ahead
    assert r.waitlist_position(conn.cursor(dictionary=True), wid) == 2
    conn.commit()
    with pytest.raises(ReservationError, match="already waiting"):
        join_waitlist(conn, "U2", "R2", "RM1", datetime(2026, 12, 1, 10, 0), datetime(2026, 12, 1, 11, 0), 3)


@pytest.mark.parametrize("room, start, end, people, message", [
    ("RM1", "10:00", "11:00", 5, "fits 4"),           # too big for the room it waits for
    ("RM2", "10:00", "11:00", 3, "free right now"),   # nothing to wait for
    ("RM1", "11:00", "10:00", 3, "after start"),
    ("RM1", "08:00", "09:00", 3, "already started"),
    ("NOPE", "10:00", "11:00", 3, "does not exist"),
])
def test_join_rejects_pointless_waits(conn, room, start, end, people, message):
    with pytest.raises(ReservationError, match=message):
        join_waitlist(conn, "U2", "R2", room, datetime.fromisoformat(f"2026-12-01 {start}"),
                      datetime.fromisoformat(f"2026-12-01 {end}"), people)


def test_join_only_for_your_own_booking(conn):
    with pytest.raises(ReservationError, match="your own"):
        join_waitlist(conn, "U1", "R2", "RM1", datetime(2026, 12, 1, 10, 0), datetime(2026, 12, 1, 11, 0), 3)


# --- pages ----------------------------------------------------------------

def test_page_taken_room_offers_the_waitlist_and_cancel_names_who_got_it(client, conn):
    with client.session_transaction() as s:
        s["student_id"] = "U2"
    # Bob tries to move R2 into Ann's room and time: taken, so he can wait for it.
    r1 = client.post("/reservations/R2/update", data={
        "room_id": "RM1", "start_time": "2026-12-01T10:00", "end_time": "2026-12-01T11:00", "number_of_people": "3"})
    assert r1.status_code == 409 and "Join the waitlist" in r1.get_data(as_text=True)
    r2 = client.post("/reservations/R2/waitlist", data={
        "room_id": "RM1", "start_time": "2026-12-01T10:00", "end_time": "2026-12-01T11:00", "number_of_people": "3"},
        follow_redirects=True)
    body = r2.get_data(as_text=True)
    assert "#1 in line for SNL 101" in body and "On the waitlist" in body

    # Ann sees someone is waiting, cancels, and the page says who got it.
    with client.session_transaction() as s:
        s["student_id"] = "U1"
    assert "1 student is waiting" in client.get("/reservations/R1").get_data(as_text=True)
    r3 = client.post("/reservations/R1/cancel", data={"reason": "Exam moved"}, follow_redirects=True)
    assert "Bob Ray was waiting for this room and got it automatically." in r3.get_data(as_text=True)
    assert _one(conn, "SELECT room_id FROM RESERVATION WHERE reservation_id = 'R2'")["room_id"] == "RM1"
