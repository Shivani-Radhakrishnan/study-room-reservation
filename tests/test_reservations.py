"""Tests for update, cancel and check-in.

They need a MySQL server you can wipe. Point them at it with env vars:
    TEST_DB_HOST (127.0.0.1)  TEST_DB_PORT (3306)  TEST_DB_USER (root)  TEST_DB_PASSWORD ('')
Each test builds a fresh `study_room_test` database from sql/dbDDL.sql.
Run:  .venv/bin/python -m pytest tests
"""
import os
import pathlib
import subprocess
from datetime import datetime

import mysql.connector
import pytest

from reservations import ReservationError, cancel_reservation, check_in, update_reservation

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = "study_room_test"
CFG = dict(
    host=os.environ.get("TEST_DB_HOST", "127.0.0.1"),
    port=int(os.environ.get("TEST_DB_PORT", "3306")),
    user=os.environ.get("TEST_DB_USER", "root"),
    password=os.environ.get("TEST_DB_PASSWORD", ""),
)
NOW = datetime(2026, 12, 1, 9, 0)

SEED = """
INSERT INTO `USER` (user_id, email, first_name, last_name) VALUES
  ('U1','ann@neu.edu','Ann','Lee'), ('U2','bob@neu.edu','Bob','Ray'), ('U3','cat@neu.edu','Cat','Kim');
INSERT INTO STUDENT VALUES ('U1','S001'), ('U2','S002');
INSERT INTO ADMINISTRATOR VALUES ('U3','E001');
INSERT INTO BUILDING VALUES ('B1','SNL','Snell Library','360 Huntington');
INSERT INTO ROOM VALUES ('RM1','B1','101',4), ('RM2','B1','102',8), ('RM3','B1','103',2);
INSERT INTO RESERVATION (reservation_id, student_id, room_id, number_of_people, start_time, end_time, status) VALUES
  ('R1','U1','RM1',2,'2026-12-01 10:00','2026-12-01 12:00','booked'),
  ('R2','U2','RM2',3,'2026-12-01 13:00','2026-12-01 15:00','booked'),
  ('R3','U1','RM1',1,'2026-12-01 08:00','2026-12-01 09:00','completed');
INSERT INTO ROOM_CLOSURE (closure_id, room_id, created_by_admin_id, start_time, end_time, reason) VALUES
  ('CL1','RM3','U3','2026-12-01 16:00','2026-12-01 18:00','Cleaning');
"""


def _mysql_cli(sql, database=None):
    cmd = ["mysql", "-h", CFG["host"], "-P", str(CFG["port"]), "-u", CFG["user"]]
    if CFG["password"]:
        cmd.append(f"-p{CFG['password']}")
    if database:
        cmd.append(database)
    subprocess.run(cmd, input=sql, text=True, check=True)


@pytest.fixture
def conn():
    _mysql_cli(f"DROP DATABASE IF EXISTS {DB}; CREATE DATABASE {DB};")
    _mysql_cli((ROOT / "sql" / "dbDDL.sql").read_text(), DB)
    _mysql_cli(SEED, DB)
    c = mysql.connector.connect(database=DB, **CFG)
    yield c
    c.close()
    _mysql_cli(f"DROP DATABASE IF EXISTS {DB};")


def _one(conn, sql, *args):
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, args)
    row = cur.fetchone()
    cur.close()
    conn.commit()
    return row


def _update(conn, **kw):
    args = dict(student_id="U1", reservation_id="R1", room_id="RM1",
                start_time=datetime(2026, 12, 1, 10, 0), end_time=datetime(2026, 12, 1, 11, 0),
                number_of_people=2, now=NOW)
    args.update(kw)
    update_reservation(conn, **args)


# --- update --------------------------------------------------------------

def test_update_changes_room_time_and_people(conn):
    _update(conn, room_id="RM2", start_time=datetime(2026, 12, 1, 16, 0),
            end_time=datetime(2026, 12, 1, 17, 0), number_of_people=5)
    r = _one(conn, "SELECT room_id, number_of_people, start_time FROM RESERVATION WHERE reservation_id='R1'")
    assert (r["room_id"], r["number_of_people"], r["start_time"]) == ("RM2", 5, datetime(2026, 12, 1, 16, 0))
    n = _one(conn, "SELECT COUNT(*) AS n FROM NOTIFICATION WHERE reservation_id='R1' AND notification_type='reservation_update'")
    assert n["n"] == 1


@pytest.mark.parametrize("kw, message", [
    (dict(end_time=datetime(2026, 12, 1, 9, 30)), "End time must be after start time"),
    (dict(start_time=datetime(2026, 12, 1, 8, 0)), "in the past"),
    (dict(number_of_people=0), "at least 1"),
    (dict(number_of_people=5), "fits 4 people"),
    (dict(room_id="RM2", start_time=datetime(2026, 12, 1, 14, 0), end_time=datetime(2026, 12, 1, 16, 0)), "already booked"),
    (dict(room_id="RM3", start_time=datetime(2026, 12, 1, 17, 0), end_time=datetime(2026, 12, 1, 19, 0)), "closed"),
    (dict(room_id="NOPE"), "does not exist"),
])
def test_update_rejects_bad_input(conn, kw, message):
    with pytest.raises(ReservationError, match=message):
        _update(conn, **kw)
    r = _one(conn, "SELECT room_id, start_time, number_of_people FROM RESERVATION WHERE reservation_id='R1'")
    assert (r["room_id"], r["start_time"], r["number_of_people"]) == ("RM1", datetime(2026, 12, 1, 10, 0), 2)


def test_update_back_to_back_is_allowed(conn):
    # R2 starts at 13:00 in RM2; ending exactly at 13:00 does not overlap.
    _update(conn, room_id="RM2", start_time=datetime(2026, 12, 1, 12, 0), end_time=datetime(2026, 12, 1, 13, 0))


def test_update_someone_elses_reservation_is_refused(conn):
    with pytest.raises(ReservationError, match="your own") as exc:
        _update(conn, student_id="U2")
    assert exc.value.status == 403


def test_update_not_booked_is_refused(conn):
    with pytest.raises(ReservationError, match="Only booked"):
        _update(conn, reservation_id="R3", start_time=datetime(2026, 12, 2, 10, 0), end_time=datetime(2026, 12, 2, 11, 0))


# --- cancel --------------------------------------------------------------

def test_cancel_sets_status_and_history(conn):
    cancel_reservation(conn, "U1", "R1", "Plans changed")
    assert _one(conn, "SELECT status FROM RESERVATION WHERE reservation_id='R1'")["status"] == "cancelled"
    h = _one(conn, "SELECT status, change_reason FROM RESERVATION_STATUS_HISTORY WHERE reservation_id='R1' AND event_no=2")
    assert (h["status"], h["change_reason"]) == ("cancelled", "Plans changed")


def test_cancel_twice_is_refused(conn):
    cancel_reservation(conn, "U1", "R1")
    with pytest.raises(ReservationError, match="Only booked"):
        cancel_reservation(conn, "U1", "R1")


def test_cancel_someone_elses_reservation_is_refused(conn):
    with pytest.raises(ReservationError, match="your own"):
        cancel_reservation(conn, "U2", "R1")
    assert _one(conn, "SELECT status FROM RESERVATION WHERE reservation_id='R1'")["status"] == "booked"


def test_cancel_missing_reservation(conn):
    with pytest.raises(ReservationError, match="not found"):
        cancel_reservation(conn, "U1", "R999")


# --- check-in ------------------------------------------------------------

def test_check_in_inside_window(conn):
    check_in(conn, "U1", "R1", now=datetime(2026, 12, 1, 10, 5))
    assert _one(conn, "SELECT status FROM RESERVATION WHERE reservation_id='R1'")["status"] == "checked_in"
    assert _one(conn, "SELECT COUNT(*) AS n FROM CHECK_IN WHERE reservation_id='R1'")["n"] == 1
    assert _one(conn, "SELECT status FROM RESERVATION_STATUS_HISTORY WHERE reservation_id='R1' AND event_no=2")["status"] == "checked_in"


@pytest.mark.parametrize("when", [datetime(2026, 12, 1, 9, 59), datetime(2026, 12, 1, 10, 15)])
def test_check_in_outside_window_is_refused(conn, when):
    with pytest.raises(ReservationError, match="Check-in is open from"):
        check_in(conn, "U1", "R1", now=when)
    assert _one(conn, "SELECT COUNT(*) AS n FROM CHECK_IN")["n"] == 0


def test_check_in_twice_is_refused(conn):
    check_in(conn, "U1", "R1", now=datetime(2026, 12, 1, 10, 5))
    with pytest.raises(ReservationError, match="Only booked"):
        check_in(conn, "U1", "R1", now=datetime(2026, 12, 1, 10, 6))


def test_check_in_someone_elses_reservation_is_refused(conn):
    with pytest.raises(ReservationError, match="your own"):
        check_in(conn, "U2", "R1", now=datetime(2026, 12, 1, 10, 5))


# --- suggestions, SQL log and page helpers --------------------------------

def test_conflict_suggests_free_rooms(conn):
    with pytest.raises(ReservationError, match="already booked") as exc:
        _update(conn, room_id="RM2", start_time=datetime(2026, 12, 1, 14, 0), end_time=datetime(2026, 12, 1, 16, 0))
    assert [r["room_id"] for r in exc.value.suggestions] == ["RM3", "RM1"]


def test_too_many_people_suggests_bigger_room(conn):
    with pytest.raises(ReservationError, match="fits 4") as exc:
        _update(conn, number_of_people=5)
    assert [r["room_id"] for r in exc.value.suggestions] == ["RM2"]


def test_sql_log_shows_transaction_steps(conn):
    log = []
    _update(conn, log=log, end_time=datetime(2026, 12, 1, 11, 30))
    assert log[0] == "START TRANSACTION" and log[-1] == "COMMIT"
    assert any("FOR UPDATE" in s for s in log)
    assert any(s.startswith("UPDATE RESERVATION") and "'R1'" in s for s in log)

    bad = []
    with pytest.raises(ReservationError):
        _update(conn, log=bad, number_of_people=9)
    assert bad[-1] == "ROLLBACK"


def test_cancel_log_shows_procedure_call(conn):
    log = []
    cancel_reservation(conn, "U1", "R1", "Plans changed", log=log)
    assert "CALL cancel_reservation('R1', 'Plans changed')" in log


def test_check_in_window_is_shorter_for_short_bookings():
    from reservations import check_in_window
    start = datetime(2026, 12, 1, 10, 0)
    assert check_in_window(start, datetime(2026, 12, 1, 10, 10))[1] == datetime(2026, 12, 1, 10, 10)
    assert check_in_window(start, datetime(2026, 12, 1, 12, 0))[1] == datetime(2026, 12, 1, 10, 15)


def test_span_shows_both_dates_past_midnight():
    from reservations import span_filter
    assert span_filter(datetime(2026, 12, 1, 10, 0), datetime(2026, 12, 1, 12, 0)) == "2026-12-01 10:00 to 12:00"
    assert span_filter(datetime(2026, 12, 1, 23, 0), datetime(2026, 12, 2, 1, 0)) == "2026-12-01 23:00 to 2026-12-02 01:00"


# --- pages -----------------------------------------------------------------

@pytest.fixture
def client(conn, monkeypatch):
    import reservations
    from main import app
    monkeypatch.setattr(reservations, "get_connection", lambda: mysql.connector.connect(database=DB, **CFG))
    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s["student_id"] = "U1"
    return c


def test_page_keeps_typed_values_after_error(client):
    r = client.post("/reservations/R1/update", data={
        "room_id": "RM1", "start_time": "2030-01-01T10:00", "end_time": "2030-01-01T11:00", "number_of_people": "5"})
    body = r.get_data(as_text=True)
    assert r.status_code == 400
    assert "fits 4 people" in body
    assert 'value="5"' in body and 'value="2030-01-01T10:00"' in body
    assert "Same time, another room" in body and "SNL 102" in body and "Use this" in body
    assert "Show SQL" in body and "ROLLBACK" in body


def test_page_shows_notifications_and_hides_forms_after_cancel(client):
    r = client.post("/reservations/R1/cancel", data={"reason": "Plans changed"}, follow_redirects=True)
    body = r.get_data(as_text=True)
    assert "Reservation cancelled." in body
    assert "Your reservation R1 was cancelled." in body
    assert "Save changes" not in body and "can't be changed" in body
    assert "CALL cancel_reservation" in body


def test_page_other_student_gets_403(client):
    assert client.get("/reservations/R2").status_code == 403


# --- other times the same day -------------------------------------------------

def test_group_too_big_for_any_free_room_now_offers_other_times(conn):
    # 7 people at 13:00: only RM2 (fits 8) is big enough, and R2 has it 13:00-15:00.
    with pytest.raises(ReservationError, match="fits 4") as exc:
        _update(conn, start_time=datetime(2026, 12, 1, 13, 0), end_time=datetime(2026, 12, 1, 14, 0),
                number_of_people=7)
    assert exc.value.suggestions == []
    times = [(t["room_id"], t["start_time"].strftime("%H:%M"), t["end_time"].strftime("%H:%M")) for t in exc.value.times]
    assert times == [("RM2", "11:00", "12:00"), ("RM2", "11:30", "12:30"), ("RM2", "12:00", "13:00")]


def test_nothing_fits_at_all_offers_nothing(conn):
    with pytest.raises(ReservationError) as exc:
        _update(conn, number_of_people=9)  # the biggest room fits 8
    assert exc.value.suggestions == [] and exc.value.times == []


def test_page_use_this_switches_in_one_click(client, conn):
    import re
    # Block RM2 for the requested hour so "Another time" has to be used.
    cur = conn.cursor()
    cur.execute("INSERT INTO RESERVATION (reservation_id, student_id, room_id, number_of_people, start_time, end_time, status) "
                "VALUES ('R9','U2','RM2',5,'2030-01-01 13:00','2030-01-01 15:00','booked')")
    conn.commit(); cur.close()
    r = client.post("/reservations/R1/update", data={
        "room_id": "RM1", "start_time": "2030-01-01T13:00", "end_time": "2030-01-01T14:00", "number_of_people": "7"})
    body = r.get_data(as_text=True)
    assert r.status_code == 400 and "Another time" in body and "Use this" in body
    # Press the first "another time" suggestion: it posts exactly what the page shows.
    form = re.search(r'<div class="option-title">Another time.*?<form[^>]*>(.*?)</form>', body, re.S).group(1)
    values = dict(re.findall(r'name="(\w+)" value="([^"]*)"', form))
    r2 = client.post("/reservations/R1/update", data=values, follow_redirects=True)
    assert "Reservation updated." in r2.get_data(as_text=True)
    row = _one(conn, "SELECT room_id, number_of_people, start_time FROM RESERVATION WHERE reservation_id='R1'")
    assert (row["room_id"], row["number_of_people"]) == ("RM2", 7)
    assert row["start_time"].strftime("%Y-%m-%dT%H:%M") == values["start_time"]


def test_page_says_when_nothing_fits(client):
    r = client.post("/reservations/R1/update", data={
        "room_id": "RM1", "start_time": "2030-01-01T10:00", "end_time": "2030-01-01T11:00", "number_of_people": "9"})
    assert "No room fits 9 people that day" in r.get_data(as_text=True)
