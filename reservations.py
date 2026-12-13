"""Reservation changes: update, cancel and check in (Shivani's Phase 5 part).

The rules live in plain functions that take a DB connection, so they can be
tested without Flask. The routes at the bottom only read the form, call those
functions and show the result.
"""
import os
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import mysql.connector
from flask import (Blueprint, abort, current_app, flash, redirect,
                   render_template, request, session, url_for)

from db import get_connection

bp = Blueprint("reservations", __name__, url_prefix="/reservations")

# Times in the database are stored in campus time, not UTC.
CAMPUS_TZ = ZoneInfo(os.environ.get("CAMPUS_TZ", "America/Los_Angeles"))
CHECK_IN_WINDOW = timedelta(minutes=15)
ACTIVE_STATUSES = ("booked", "checked_in")


class ReservationError(Exception):
    """A rule was broken. The message is safe to show to the user."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def campus_now():
    return datetime.now(CAMPUS_TZ).replace(tzinfo=None, microsecond=0)


def _new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _load_owned(cur, reservation_id, student_id):
    """Lock the reservation row and check it belongs to this student."""
    cur.execute(
        "SELECT reservation_id, student_id, room_id, number_of_people, start_time, end_time, status "
        "FROM RESERVATION WHERE reservation_id = %s FOR UPDATE",
        (reservation_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ReservationError("Reservation not found.", 404)
    if row["student_id"] != student_id:
        # Same message as "not found" would leak less, but this is clearer for the demo.
        raise ReservationError("You can only change your own reservations.", 403)
    return row


def _next_event_no(cur, reservation_id):
    cur.execute(
        "SELECT COALESCE(MAX(event_no), 0) + 1 AS n FROM RESERVATION_STATUS_HISTORY WHERE reservation_id = %s",
        (reservation_id,),
    )
    return cur.fetchone()["n"]


def update_reservation(conn, student_id, reservation_id, room_id, start_time, end_time,
                       number_of_people, now=None):
    """Change the room, time or group size of a booked reservation.

    Runs in one transaction. The reservation and the affected room rows are
    locked first, so two people cannot book the same slot at the same time.
    """
    now = now or campus_now()

    if start_time >= end_time:
        raise ReservationError("End time must be after start time.")
    if start_time < now:
        raise ReservationError("The new start time is in the past.")
    if number_of_people < 1:
        raise ReservationError("Number of people must be at least 1.")

    cur = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        res = _load_owned(cur, reservation_id, student_id)
        if res["status"] != "booked":
            raise ReservationError(f"Only booked reservations can be changed (this one is {res['status']}).", 409)

        # Lock both rooms in a fixed order to avoid deadlocks.
        rooms = {}
        for rid in sorted({res["room_id"], room_id}):
            cur.execute("SELECT room_id, capacity FROM ROOM WHERE room_id = %s FOR UPDATE", (rid,))
            row = cur.fetchone()
            if row:
                rooms[rid] = row
        if room_id not in rooms:
            raise ReservationError("That room does not exist.", 404)

        capacity = rooms[room_id]["capacity"]
        if number_of_people > capacity:
            raise ReservationError(f"This room fits {capacity} people, but you asked for {number_of_people}.")

        cur.execute(
            "SELECT reservation_id FROM RESERVATION "
            "WHERE room_id = %s AND status IN (%s, %s) AND start_time < %s AND end_time > %s "
            "AND reservation_id <> %s LIMIT 1",
            (room_id, *ACTIVE_STATUSES, end_time, start_time, reservation_id),
        )
        if cur.fetchone():
            raise ReservationError("The room is already booked for part of that time.", 409)

        cur.execute(
            "SELECT reason FROM ROOM_CLOSURE WHERE room_id = %s AND start_time < %s AND end_time > %s LIMIT 1",
            (room_id, end_time, start_time),
        )
        closure = cur.fetchone()
        if closure:
            raise ReservationError(f"The room is closed for part of that time ({closure['reason']}).", 409)

        cur.execute(
            "UPDATE RESERVATION SET room_id = %s, start_time = %s, end_time = %s, number_of_people = %s "
            "WHERE reservation_id = %s",
            (room_id, start_time, end_time, number_of_people, reservation_id),
        )
        cur.execute(
            "INSERT INTO NOTIFICATION (notification_id, reservation_id, student_id, notification_type, message) "
            "VALUES (%s, %s, %s, 'reservation_update', %s)",
            (_new_id("N"), reservation_id, student_id,
             f"Reservation {reservation_id} now runs {start_time:%Y-%m-%d %H:%M} to {end_time:%H:%M}."),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def cancel_reservation(conn, student_id, reservation_id, reason="Cancelled by student"):
    """Cancel through the cancel_reservation procedure after checking ownership."""
    cur = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        _load_owned(cur, reservation_id, student_id)
        conn.commit()  # the procedure runs its own transaction
        cur.callproc("cancel_reservation", (reservation_id, reason[:50]))
        conn.commit()
    except mysql.connector.Error as err:
        conn.rollback()
        if err.errno == 1644:  # SIGNAL from the procedure, e.g. not booked
            raise ReservationError(err.msg, 409) from err
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def check_in(conn, student_id, reservation_id, now=None):
    """Check in during the first 15 minutes of a booked reservation."""
    now = now or campus_now()
    cur = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        res = _load_owned(cur, reservation_id, student_id)
        if res["status"] != "booked":
            raise ReservationError(f"Only booked reservations can be checked in (this one is {res['status']}).", 409)

        opens = res["start_time"]
        closes = min(opens + CHECK_IN_WINDOW, res["end_time"])
        if not opens <= now < closes:
            raise ReservationError(
                f"Check-in is open from {opens:%Y-%m-%d %H:%M} to {closes:%H:%M}.", 409)

        cur.execute(
            "INSERT INTO CHECK_IN (checkin_id, reservation_id, checked_in_at) VALUES (%s, %s, %s)",
            (_new_id("C"), reservation_id, now),
        )
        cur.execute("UPDATE RESERVATION SET status = 'checked_in' WHERE reservation_id = %s", (reservation_id,))
        cur.execute(
            "INSERT INTO RESERVATION_STATUS_HISTORY (reservation_id, event_no, status, changed_at, change_reason) "
            "VALUES (%s, %s, 'checked_in', %s, 'Checked in by student')",
            (reservation_id, _next_event_no(cur, reservation_id), now),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def _current_student():
    student_id = session.get("student_id")
    if not student_id:
        abort(redirect(url_for("reservations.act_as", next=request.path)))
    return student_id


def _parse_dt(value, label):
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        raise ReservationError(f"Please enter a valid {label}.")


def _run(action, reservation_id, success):
    """Call one of the functions above and turn the result into a message."""
    conn = get_connection()
    try:
        action(conn)
        flash(success, "ok")
    except ReservationError as err:
        flash(str(err), "error")
    except mysql.connector.Error:
        current_app.logger.exception("Database error on reservation %s", reservation_id)
        flash("Something went wrong with the database. Please try again.", "error")
    finally:
        conn.close()
    return redirect(url_for("reservations.detail", reservation_id=reservation_id))


@bp.route("/act-as", methods=["GET", "POST"])
def act_as():
    """Pick which student you are. Stands in for a real login in this demo."""
    if request.method == "POST":
        session["student_id"] = request.form["student_id"]
        return redirect(request.args.get("next") or url_for("reservations.mine"))

    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT s.user_id, s.student_number, CONCAT(u.first_name, ' ', u.last_name) AS name "
            "FROM STUDENT s JOIN `USER` u ON u.user_id = s.user_id ORDER BY u.first_name"
        )
        students = cur.fetchall()
    finally:
        conn.close()
    return render_template("reservations/act_as.html", students=students)


@bp.route("/mine")
def mine():
    student_id = _current_student()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT r.reservation_id, r.status, r.start_time, r.end_time, r.number_of_people, "
            "       b.building_code, rm.room_number "
            "FROM RESERVATION r JOIN ROOM rm ON rm.room_id = r.room_id "
            "JOIN BUILDING b ON b.building_id = rm.building_id "
            "WHERE r.student_id = %s ORDER BY r.start_time DESC",
            (student_id,),
        )
        rows = cur.fetchall()
    finally:
        conn.close()
    return render_template("reservations/mine.html", reservations=rows)


@bp.route("/<reservation_id>")
def detail(reservation_id):
    student_id = _current_student()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT r.*, b.building_code, rm.room_number, rm.capacity "
            "FROM RESERVATION r JOIN ROOM rm ON rm.room_id = r.room_id "
            "JOIN BUILDING b ON b.building_id = rm.building_id WHERE r.reservation_id = %s",
            (reservation_id,),
        )
        res = cur.fetchone()
        if res is None:
            abort(404)
        if res["student_id"] != student_id:
            abort(403)
        cur.execute(
            "SELECT event_no, status, changed_at, change_reason FROM RESERVATION_STATUS_HISTORY "
            "WHERE reservation_id = %s ORDER BY event_no",
            (reservation_id,),
        )
        history = cur.fetchall()
        cur.execute(
            "SELECT rm.room_id, b.building_code, rm.room_number, rm.capacity "
            "FROM ROOM rm JOIN BUILDING b ON b.building_id = rm.building_id "
            "ORDER BY b.building_code, rm.room_number"
        )
        rooms = cur.fetchall()
    finally:
        conn.close()
    return render_template("reservations/detail.html", r=res, history=history, rooms=rooms)


@bp.route("/<reservation_id>/update", methods=["POST"])
def update(reservation_id):
    student_id = _current_student()
    try:
        start = _parse_dt(request.form.get("start_time"), "start time")
        end = _parse_dt(request.form.get("end_time"), "end time")
        people = int(request.form.get("number_of_people", ""))
    except ReservationError as err:
        flash(str(err), "error")
        return redirect(url_for("reservations.detail", reservation_id=reservation_id))
    except ValueError:
        flash("Number of people must be a whole number.", "error")
        return redirect(url_for("reservations.detail", reservation_id=reservation_id))

    room_id = request.form.get("room_id", "")
    return _run(lambda c: update_reservation(c, student_id, reservation_id, room_id, start, end, people),
                reservation_id, "Reservation updated.")


@bp.route("/<reservation_id>/cancel", methods=["POST"])
def cancel(reservation_id):
    student_id = _current_student()
    reason = request.form.get("reason", "").strip() or "Cancelled by student"
    return _run(lambda c: cancel_reservation(c, student_id, reservation_id, reason),
                reservation_id, "Reservation cancelled.")


@bp.route("/<reservation_id>/check-in", methods=["POST"])
def checkin(reservation_id):
    student_id = _current_student()
    return _run(lambda c: check_in(c, student_id, reservation_id),
                reservation_id, "Checked in. Enjoy the room!")
