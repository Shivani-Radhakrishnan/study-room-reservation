"""Live race test: 20 students book the same room and hour at the same instant.

"With our lock" uses the real booking code (create_reservation: lock the room row,
check room_is_available(), insert). "Without a lock" does the same check with a
plain read. Each run uses a slot nobody books (the biggest room, far in the future)
and deletes its own rows afterwards with a real DELETE, so the demo data is untouched.
"""
import threading
import time

import mysql.connector
from flask import Blueprint, current_app, render_template, request

import reservations as r
from db import get_connection

bp = Blueprint("race", __name__, url_prefix="/race")

PARALLEL = 20
SLOT_START, SLOT_END = "2027-01-20 18:00:00", "2027-01-20 19:00:00"
_one_run_at_a_time = threading.Lock()


def _unlocked_booking(conn, student, room_id):
    """The naive version: check with a plain read, then save. No lock."""
    cur = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cur.execute("SELECT room_is_available(%s, %s, %s) AS free", (room_id, SLOT_START, SLOT_END))
        if not cur.fetchone()["free"]:
            raise r.ReservationError("This room is now booked or closed.", 409)
        time.sleep(0.05)  # the app doing its other work between "check" and "save"
        rid = r._new_id("R")
        cur.execute(
            "INSERT INTO RESERVATION (reservation_id, student_id, room_id, number_of_people, start_time, end_time, status) "
            "VALUES (%s, %s, %s, 4, %s, %s, 'booked')", (rid, student, room_id, SLOT_START, SLOT_END))
        conn.commit()
        return rid
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def _cleanup(cur, room_id):
    """Remove every booking in the race slot. History rows go with them (ON DELETE CASCADE)."""
    sql = []
    cur.execute("SELECT reservation_id FROM RESERVATION WHERE room_id = %s AND start_time = %s AND end_time = %s",
                (room_id, SLOT_START, SLOT_END))
    ids = [row["reservation_id"] for row in cur.fetchall()]
    if not ids:
        return sql, 0
    marks = ", ".join(["%s"] * len(ids))
    cur.execute(f"DELETE FROM NOTIFICATION WHERE reservation_id IN ({marks})", ids)
    sql.append(f"DELETE FROM NOTIFICATION WHERE reservation_id IN (…{len(ids)} ids…);  -- {cur.rowcount} rows")
    cur.execute("DELETE FROM RESERVATION WHERE room_id = %s AND start_time = %s AND end_time = %s",
                (room_id, SLOT_START, SLOT_END))
    sql.append(f"DELETE FROM RESERVATION WHERE room_id = '{room_id}' AND start_time = '{SLOT_START}' "
               f"AND end_time = '{SLOT_END}';  -- {cur.rowcount} rows (their history rows cascade)")
    return sql, len(ids)


def run_race(locked):
    """Fire PARALLEL bookings at once and report what happened."""
    admin = get_connection()
    cur = admin.cursor(dictionary=True)
    cur.execute("SELECT rm.room_id, b.building_code, rm.room_number, rm.capacity FROM ROOM rm "
                "JOIN BUILDING b ON b.building_id = rm.building_id ORDER BY rm.capacity DESC, rm.room_id LIMIT 1")
    room = cur.fetchone()
    cur.execute("SELECT user_id FROM STUDENT ORDER BY user_id")
    students = [row["user_id"] for row in cur.fetchall()]
    _cleanup(cur, room["room_id"])  # in case an earlier run was interrupted
    admin.commit()

    conns = [get_connection() for _ in range(PARALLEL)]
    gate = threading.Barrier(PARALLEL)
    attempts = [None] * PARALLEL
    fields = dict(start=SLOT_START[:16].replace(" ", "T"), end=SLOT_END[:16].replace(" ", "T"), people="4")

    def worker(i):
        student = students[i % len(students)]
        gate.wait()
        t0 = time.perf_counter()
        try:
            if locked:
                r.create_reservation(conns[i], student, room["room_id"], fields)
            else:
                _unlocked_booking(conns[i], student, room["room_id"])
            outcome = "saved"
        except r.ReservationError:
            outcome = "refused"
        except mysql.connector.Error as err:
            outcome = f"error {err.errno}"
        attempts[i] = dict(n=i + 1, student=student, outcome=outcome,
                           ms=round((time.perf_counter() - t0) * 1000))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(PARALLEL)]
    started = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    total_ms = round((time.perf_counter() - started) * 1000)
    for c in conns:
        c.close()

    cur.execute("SELECT COUNT(*) AS n FROM RESERVATION WHERE room_id = %s AND start_time = %s AND end_time = %s",
                (room["room_id"], SLOT_START, SLOT_END))
    in_table = cur.fetchone()["n"]
    cleanup_sql, _ = _cleanup(cur, room["room_id"])
    admin.commit()
    cur.close()
    admin.close()

    return dict(
        locked=locked, room=room, slot=(SLOT_START[:16], SLOT_END[11:16]), attempts=attempts, total_ms=total_ms,
        saved=sum(a["outcome"] == "saved" for a in attempts),
        refused=sum(a["outcome"] == "refused" for a in attempts),
        errors=sum(a["outcome"].startswith("error") for a in attempts),
        in_table=in_table, cleanup_sql=cleanup_sql,
    )


@bp.route("", methods=["GET", "POST"])
def index():
    result = None
    if request.method == "POST":
        if not _one_run_at_a_time.acquire(blocking=False):
            return render_template("race.html", busy=True, parallel=PARALLEL), 429
        try:
            result = run_race(locked=request.form.get("mode") != "unlocked")
        except mysql.connector.Error:
            current_app.logger.exception("Race test failed")
            return render_template("race.html", failed=True, parallel=PARALLEL), 503
        finally:
            _one_run_at_a_time.release()
    return render_template("race.html", result=result, parallel=PARALLEL)
