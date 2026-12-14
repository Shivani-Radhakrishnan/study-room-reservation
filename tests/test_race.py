"""The live race page: 20 bookings at once, then it deletes its own rows."""
import re

import mysql.connector
import pytest

import race
from test_reservations import CFG, DB, _one, conn  # noqa: F401  (conn is a fixture)


@pytest.fixture
def page(conn, monkeypatch):
    from main import app
    monkeypatch.setattr(race, "get_connection", lambda: mysql.connector.connect(database=DB, **CFG))
    app.config["TESTING"] = True
    return app.test_client()


def _stat(body, label):
    return int(re.search(rf'<div class="k">{label}</div><div class="v">(\d+)', body).group(1))


def _left_in_slot(conn):
    return _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION WHERE start_time = %s", race.SLOT_START)["n"]


def test_with_the_lock_only_one_is_saved_and_cleaned_up(page, conn):
    before = _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION")["n"]
    body = page.post("/race", data={"mode": "locked"}).get_data(as_text=True)
    assert _stat(body, "Saved") == 1
    assert _stat(body, "Refused") == race.PARALLEL - 1
    assert _stat(body, "Bookings for that hour") == 1
    assert "DELETE FROM RESERVATION" in body
    assert _left_in_slot(conn) == 0
    assert _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION")["n"] == before


def test_without_the_lock_the_room_is_double_booked(page, conn):
    body = page.post("/race", data={"mode": "unlocked"}).get_data(as_text=True)
    assert _stat(body, "Bookings for that hour") > 1
    assert _left_in_slot(conn) == 0


def test_page_loads_without_running(page):
    body = page.get("/race").get_data(as_text=True)
    assert "Run with our lock" in body and "Saved" not in body
