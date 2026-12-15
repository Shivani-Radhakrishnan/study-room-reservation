"""Twenty students try to book the same room for the same hour at the same instant.

The real booking code locks the room row (SELECT ... FOR UPDATE) before it checks
room_is_available(), so exactly one booking may succeed. The control test does the
same check without the lock and shows that the room then gets double booked.
"""
import threading
import time

import mysql.connector
import pytest

import reservations as r
from test_reservations import CFG, DB, NOW, _one, conn  # noqa: F401  (conn is a fixture)

PARALLEL = 20
SLOT = dict(start="2026-12-01T10:00", end="2026-12-01T11:00", people="3")
STUDENTS = ["U1", "U2"]


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(r, "campus_now", lambda: NOW)


def _fire(book):
    """Open one connection per student, release them together, collect what happened."""
    conns = [mysql.connector.connect(database=DB, **CFG) for _ in range(PARALLEL)]
    gate = threading.Barrier(PARALLEL)
    results = [None] * PARALLEL

    def worker(i):
        gate.wait()
        try:
            results[i] = ("ok", book(conns[i], STUDENTS[i % 2]))
        except r.ReservationError as err:
            results[i] = ("refused", str(err))
        except mysql.connector.Error as err:
            results[i] = ("db error", str(err))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(PARALLEL)]
    started = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - started
    for c in conns:
        c.close()
    return results, elapsed


def _saved(conn):
    return _one(conn, "SELECT COUNT(*) AS n FROM RESERVATION WHERE room_id = 'RM2' "
                      "AND start_time < '2026-12-01 11:00' AND end_time > '2026-12-01 10:00' "
                      "AND status IN ('booked', 'checked_in')")["n"]


def test_twenty_at_once_only_one_wins(conn):
    results, elapsed = _fire(lambda c, s: r.create_reservation(c, s, "RM2", SLOT))
    ok = [x for x in results if x[0] == "ok"]
    refused = [x for x in results if x[0] == "refused"]
    print(f"\nWITH LOCK: {PARALLEL} at once -> {len(ok)} saved, {len(refused)} refused, "
          f"{_saved(conn)} row(s) in the table, {elapsed:.2f}s")
    assert len(ok) == 1
    assert len(refused) == PARALLEL - 1
    assert all("booked or closed" in msg for _, msg in refused)
    assert _saved(conn) == 1


def test_without_the_lock_the_room_is_double_booked(conn):
    """Control: same check and insert, but the availability read does not lock the room."""
    def unlocked_booking(c, student):
        cur = c.cursor(dictionary=True)
        try:
            c.start_transaction()
            cur.execute("SELECT room_is_available('RM2', '2026-12-01 10:00', '2026-12-01 11:00') AS free")
            if not cur.fetchone()["free"]:
                raise r.ReservationError("booked or closed")
            time.sleep(0.05)  # the app doing its other work between "check" and "save"
            cur.execute(
                "INSERT INTO RESERVATION (reservation_id, student_id, room_id, number_of_people, "
                "start_time, end_time, status) VALUES (%s, %s, 'RM2', 3, '2026-12-01 10:00', "
                "'2026-12-01 11:00', 'booked')", (r._new_id("R"), student))
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            cur.close()

    results, elapsed = _fire(unlocked_booking)
    ok = [x for x in results if x[0] == "ok"]
    print(f"\nWITHOUT LOCK: {PARALLEL} at once -> {len(ok)} saved, {_saved(conn)} row(s) "
          f"for the same room and hour, {elapsed:.2f}s")
    assert _saved(conn) > 1
