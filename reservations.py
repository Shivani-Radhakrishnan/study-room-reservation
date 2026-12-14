"""Room search and creation (Meixuan), updates, cancellation and check-in (Shivani).

The rules live in plain functions that take a DB connection, so they can be
tested without Flask. The routes at the bottom only read the form, call those
functions and show the result.

Each function can also take a `log` list. It collects the SQL that ran,
including the transaction steps, so the page can show it ("Show SQL").
"""
import os
import re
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

    def __init__(self, message, status=400, suggestions=None, times=None, can_wait=False):
        super().__init__(message)
        self.status = status
        self.suggestions = suggestions or []  # other rooms at the same time
        self.times = times or []              # other times the same day
        self.can_wait = can_wait              # room fits, just taken: the waitlist is an option


def campus_now():
    return datetime.now(CAMPUS_TZ).replace(tzinfo=None, microsecond=0)


def check_in_window(start_time, end_time):
    """Check-in is open for the first 15 minutes, or until the end if shorter."""
    return start_time, min(start_time + CHECK_IN_WINDOW, end_time)


def _new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _x(cur, log, sql, params=()):
    """Execute and, if asked, remember the statement with its values filled in."""
    cur.execute(sql, params)
    if log is not None:
        log.append(cur.statement)


def _begin(conn, log):
    conn.start_transaction()
    if log is not None:
        log.append("START TRANSACTION")


def _commit(conn, log):
    conn.commit()
    if log is not None:
        log.append("COMMIT")


def _rollback(conn, log):
    conn.rollback()
    if log is not None and log and log[-1] != "ROLLBACK":
        log.append("ROLLBACK")


def _load_owned(cur, log, reservation_id, student_id):
    """Lock the reservation row and check it belongs to this student."""
    _x(cur, log,
       "SELECT reservation_id, student_id, room_id, number_of_people, start_time, end_time, status "
       "FROM RESERVATION WHERE reservation_id = %s FOR UPDATE",
       (reservation_id,))
    row = cur.fetchone()
    if row is None:
        raise ReservationError("Reservation not found.", 404)
    if row["student_id"] != student_id:
        raise ReservationError("You can only change your own reservations.", 403)
    return row


def _next_event_no(cur, log, reservation_id):
    _x(cur, log,
       "SELECT COALESCE(MAX(event_no), 0) + 1 AS n FROM RESERVATION_STATUS_HISTORY WHERE reservation_id = %s",
       (reservation_id,))
    return cur.fetchone()["n"]


def free_rooms(cur, log, start_time, end_time, number_of_people, exclude_room_id, limit=3):
    """Rooms big enough and free for the whole time, using room_is_available()."""
    _x(cur, log,
       "SELECT rm.room_id, b.building_code, rm.room_number, rm.capacity "
       "FROM ROOM rm JOIN BUILDING b ON b.building_id = rm.building_id "
       "WHERE rm.capacity >= %s AND rm.room_id <> %s AND room_is_available(rm.room_id, %s, %s) "
       "ORDER BY rm.capacity, b.building_code, rm.room_number LIMIT %s",
       (number_of_people, exclude_room_id, start_time, end_time, limit))
    return cur.fetchall()


def other_times(cur, log, start_time, end_time, number_of_people, now, limit=3,
                first_hour=8, last_hour=22, step=timedelta(minutes=30)):
    """Same day, same length: the slots nearest the requested start where some
    room big enough is free. Each slot comes with the smallest room that fits."""
    length = end_time - start_time
    day = start_time.replace(hour=first_hour, minute=0, second=0, microsecond=0)
    close = start_time.replace(hour=last_hour, minute=0, second=0, microsecond=0)
    candidates = []
    t = day
    while t + length <= close:
        if t != start_time and t >= now:
            candidates.append(t)
        t += step
    candidates.sort(key=lambda c: (abs(c - start_time), c))

    found = []
    for t in candidates:
        _x(cur, log,
           "SELECT rm.room_id, b.building_code, rm.room_number, rm.capacity "
           "FROM ROOM rm JOIN BUILDING b ON b.building_id = rm.building_id "
           "WHERE rm.capacity >= %s AND room_is_available(rm.room_id, %s, %s) "
           "ORDER BY rm.capacity, b.building_code, rm.room_number LIMIT 1",
           (number_of_people, t, t + length))
        room = cur.fetchone()
        if room:
            found.append(dict(room, start_time=t, end_time=t + length))
            if len(found) == limit:
                break
    return sorted(found, key=lambda f: f["start_time"])


def update_reservation(conn, student_id, reservation_id, room_id, start_time, end_time,
                       number_of_people, now=None, log=None):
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
        _begin(conn, log)
        res = _load_owned(cur, log, reservation_id, student_id)
        if res["status"] != "booked":
            raise ReservationError(f"Only booked reservations can be changed (this one is {res['status']}).", 409)

        # Lock both rooms in a fixed order to avoid deadlocks.
        rooms = {}
        for rid in sorted({res["room_id"], room_id}):
            _x(cur, log, "SELECT room_id, capacity FROM ROOM WHERE room_id = %s FOR UPDATE", (rid,))
            row = cur.fetchone()
            if row:
                rooms[rid] = row
        if room_id not in rooms:
            raise ReservationError("That room does not exist.", 404)

        capacity = rooms[room_id]["capacity"]
        if number_of_people > capacity:
            raise ReservationError(
                f"This room fits {capacity} people, but you asked for {number_of_people}.",
                suggestions=free_rooms(cur, log, start_time, end_time, number_of_people, room_id),
                times=other_times(cur, log, start_time, end_time, number_of_people, now))

        _x(cur, log,
           "SELECT reservation_id FROM RESERVATION "
           "WHERE room_id = %s AND status IN (%s, %s) AND start_time < %s AND end_time > %s "
           "AND reservation_id <> %s LIMIT 1",
           (room_id, *ACTIVE_STATUSES, end_time, start_time, reservation_id))
        if cur.fetchone():
            raise ReservationError(
                "The room is already booked for part of that time.", 409, can_wait=True,
                suggestions=free_rooms(cur, log, start_time, end_time, number_of_people, room_id),
                times=other_times(cur, log, start_time, end_time, number_of_people, now))

        _x(cur, log,
           "SELECT reason FROM ROOM_CLOSURE WHERE room_id = %s AND start_time < %s AND end_time > %s LIMIT 1",
           (room_id, end_time, start_time))
        closure = cur.fetchone()
        if closure:
            raise ReservationError(
                f"The room is closed for part of that time ({closure['reason']}).", 409,
                suggestions=free_rooms(cur, log, start_time, end_time, number_of_people, room_id),
                times=other_times(cur, log, start_time, end_time, number_of_people, now))

        _x(cur, log,
           "UPDATE RESERVATION SET room_id = %s, start_time = %s, end_time = %s, number_of_people = %s "
           "WHERE reservation_id = %s",
           (room_id, start_time, end_time, number_of_people, reservation_id))
        _x(cur, log,
           "INSERT INTO NOTIFICATION (notification_id, reservation_id, student_id, notification_type, message) "
           "VALUES (%s, %s, %s, 'reservation_update', %s)",
           (_new_id("N"), reservation_id, student_id,
            f"Reservation {reservation_id} now runs {start_time:%Y-%m-%d %H:%M} to {end_time:%H:%M}."))
        if (room_id, start_time, end_time) != (res["room_id"], res["start_time"], res["end_time"]):
            # The old slot is free now: whoever waited longest for it gets it.
            _x(cur, log, "CALL promote_waitlist(%s, %s, %s)",
               (res["room_id"], res["start_time"], res["end_time"]))
        _commit(conn, log)
    except Exception:
        _rollback(conn, log)
        raise
    finally:
        cur.close()


def cancel_reservation(conn, student_id, reservation_id, reason="Cancelled by student", log=None):
    """Cancel through the cancel_reservation procedure after checking ownership.

    The procedure also hands the freed slot to the waitlist. Returns the names
    of the students who got it, so the page can say so."""
    reason = reason[:50]
    cur = conn.cursor(dictionary=True)
    try:
        _begin(conn, log)
        res = _load_owned(cur, log, reservation_id, student_id)
        cur.execute(
            "SELECT waitlist_id FROM WAITLIST WHERE room_id = %s AND status = 'waiting' "
            "AND start_time < %s AND end_time > %s",
            (res["room_id"], res["end_time"], res["start_time"]))
        waiting = [w["waitlist_id"] for w in cur.fetchall()]
        _commit(conn, log)  # the procedure runs its own transaction
        cur.callproc("cancel_reservation", (reservation_id, reason))
        if log is not None:
            log.append(f"CALL cancel_reservation('{reservation_id}', '{reason}')")
            log.append(f"-- inside it: CALL promote_waitlist('{res['room_id']}', "
                       f"'{res['start_time']:%Y-%m-%d %H:%M}', '{res['end_time']:%Y-%m-%d %H:%M}')")
        conn.commit()
        if not waiting:
            return []
        cur.execute(
            "SELECT CONCAT(u.first_name, ' ', u.last_name) AS name FROM WAITLIST w "
            "JOIN `USER` u ON u.user_id = w.student_id "
            f"WHERE w.status = 'promoted' AND w.waitlist_id IN ({', '.join(['%s'] * len(waiting))}) "
            "ORDER BY w.created_at", waiting)
        promoted = [row["name"] for row in cur.fetchall()]
        conn.commit()
        return promoted
    except mysql.connector.Error as err:
        _rollback(conn, log)
        if err.errno == 1644:  # SIGNAL from the procedure, e.g. not booked
            raise ReservationError(err.msg, 409) from err
        raise
    except Exception:
        _rollback(conn, log)
        raise
    finally:
        cur.close()


def waitlist_position(cur, waitlist_id):
    """1 = next in line for that room and time."""
    cur.execute(
        "SELECT COUNT(*) AS ahead FROM WAITLIST me JOIN WAITLIST o ON o.room_id = me.room_id "
        "AND o.status = 'waiting' AND o.start_time < me.end_time AND o.end_time > me.start_time "
        "AND (o.created_at < me.created_at OR (o.created_at = me.created_at AND o.waitlist_id < me.waitlist_id)) "
        "WHERE me.waitlist_id = %s", (waitlist_id,))
    return cur.fetchone()["ahead"] + 1


def join_waitlist(conn, student_id, reservation_id, room_id, start_time, end_time,
                  number_of_people, now=None, log=None):
    """Wait for a room and time that is taken. If it frees up, the booking
    reservation_id moves there automatically. Returns (waitlist_id, position)."""
    now = now or campus_now()
    if start_time >= end_time:
        raise ReservationError("End time must be after start time.")
    if start_time < now:
        raise ReservationError("That time has already started.")
    if number_of_people < 1:
        raise ReservationError("Number of people must be at least 1.")
    cur = conn.cursor(dictionary=True)
    try:
        _begin(conn, log)
        res = _load_owned(cur, log, reservation_id, student_id)
        if res["status"] != "booked":
            raise ReservationError("Only a booked reservation can wait for another room.", 409)
        _x(cur, log, "SELECT capacity FROM ROOM WHERE room_id = %s FOR UPDATE", (room_id,))
        room = cur.fetchone()
        if room is None:
            raise ReservationError("That room does not exist.", 404)
        if number_of_people > room["capacity"]:
            raise ReservationError(f"That room fits {room['capacity']} people, so waiting for it won't help.")
        _x(cur, log, "SELECT room_is_available(%s, %s, %s) AS free", (room_id, start_time, end_time))
        if cur.fetchone()["free"]:
            raise ReservationError("That room is free right now, so you can switch to it directly.", 409)
        _x(cur, log,
           "SELECT waitlist_id FROM WAITLIST WHERE student_id = %s AND room_id = %s AND status = 'waiting' "
           "AND start_time = %s AND end_time = %s", (student_id, room_id, start_time, end_time))
        if cur.fetchone():
            raise ReservationError("You are already waiting for that room and time.", 409)
        wid = _new_id("W")
        _x(cur, log,
           "INSERT INTO WAITLIST (waitlist_id, student_id, room_id, start_time, end_time, number_of_people, "
           "status, replaces_reservation_id, created_at) VALUES (%s, %s, %s, %s, %s, %s, 'waiting', %s, %s)",
           (wid, student_id, room_id, start_time, end_time, number_of_people, reservation_id, now))
        position = waitlist_position(cur, wid)
        _commit(conn, log)
        return wid, position
    except Exception:
        _rollback(conn, log)
        raise
    finally:
        cur.close()


def leave_waitlist(conn, student_id, waitlist_id, log=None):
    cur = conn.cursor(dictionary=True)
    try:
        _begin(conn, log)
        _x(cur, log, "UPDATE WAITLIST SET status = 'cancelled' "
                     "WHERE waitlist_id = %s AND student_id = %s AND status = 'waiting'",
           (waitlist_id, student_id))
        if cur.rowcount == 0:
            raise ReservationError("That waitlist entry is not active.", 404)
        _commit(conn, log)
    except Exception:
        _rollback(conn, log)
        raise
    finally:
        cur.close()


def check_in(conn, student_id, reservation_id, now=None, log=None):
    """Check in during the first 15 minutes of a booked reservation."""
    now = now or campus_now()
    cur = conn.cursor(dictionary=True)
    try:
        _begin(conn, log)
        res = _load_owned(cur, log, reservation_id, student_id)
        if res["status"] != "booked":
            raise ReservationError(f"Only booked reservations can be checked in (this one is {res['status']}).", 409)

        opens, closes = check_in_window(res["start_time"], res["end_time"])
        if not opens <= now < closes:
            raise ReservationError(
                f"Check-in is open from {opens:%Y-%m-%d %H:%M} to {closes:%H:%M}.", 409)

        _x(cur, log, "INSERT INTO CHECK_IN (checkin_id, reservation_id, checked_in_at) VALUES (%s, %s, %s)",
           (_new_id("C"), reservation_id, now))
        _x(cur, log, "UPDATE RESERVATION SET status = 'checked_in' WHERE reservation_id = %s", (reservation_id,))
        _x(cur, log,
           "INSERT INTO RESERVATION_STATUS_HISTORY (reservation_id, event_no, status, changed_at, change_reason) "
           "VALUES (%s, %s, 'checked_in', %s, 'Checked in by student')",
           (reservation_id, _next_event_no(cur, log, reservation_id), now))
        _commit(conn, log)
    except Exception:
        _rollback(conn, log)
        raise
    finally:
        cur.close()


# ---------------------------------------------------------------------------
# Page helpers
# ---------------------------------------------------------------------------

@bp.app_template_filter("span")
def span_filter(start, end):
    """'2026-12-01 10:00 to 12:00', or both dates when it runs past midnight."""
    if start.date() == end.date():
        return f"{start:%Y-%m-%d %H:%M} to {end:%H:%M}"
    return f"{start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M}"


def _compact_log(log):
    """Keep the SQL log small enough for the session cookie."""
    lines = [re.sub(r"\s+", " ", s).strip()[:300] for s in log]
    return lines[-15:]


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


def _detail_context(conn, reservation_id, student_id):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT r.*, b.building_code, rm.room_number, rm.capacity "
        "FROM RESERVATION r JOIN ROOM rm ON rm.room_id = r.room_id "
        "JOIN BUILDING b ON b.building_id = rm.building_id WHERE r.reservation_id = %s",
        (reservation_id,))
    res = cur.fetchone()
    if res is None:
        abort(404)
    if res["student_id"] != student_id:
        abort(403)
    cur.execute(
        "SELECT event_no, status, changed_at, change_reason FROM RESERVATION_STATUS_HISTORY "
        "WHERE reservation_id = %s ORDER BY event_no",
        (reservation_id,))
    history = cur.fetchall()
    cur.execute(
        "SELECT notification_type, message, created_at FROM NOTIFICATION "
        "WHERE reservation_id = %s ORDER BY created_at DESC, notification_id",
        (reservation_id,))
    notifications = cur.fetchall()
    cur.execute(
        "SELECT rm.room_id, b.building_code, rm.room_number, rm.capacity "
        "FROM ROOM rm JOIN BUILDING b ON b.building_id = rm.building_id "
        "ORDER BY b.building_code, rm.room_number")
    rooms = cur.fetchall()
    cur.close()

    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT COUNT(*) AS n FROM WAITLIST WHERE room_id = %s AND status = 'waiting' "
        "AND start_time < %s AND end_time > %s",
        (res["room_id"], res["end_time"], res["start_time"]))
    waiting_here = cur.fetchone()["n"]
    cur.execute(
        "SELECT w.waitlist_id, w.start_time, w.end_time, w.number_of_people, b.building_code, rm.room_number "
        "FROM WAITLIST w JOIN ROOM rm ON rm.room_id = w.room_id JOIN BUILDING b ON b.building_id = rm.building_id "
        "WHERE w.replaces_reservation_id = %s AND w.status = 'waiting' ORDER BY w.start_time",
        (reservation_id,))
    my_waits = cur.fetchall()
    for w in my_waits:
        w["position"] = waitlist_position(cur, w["waitlist_id"])
    cur.close()

    opens, closes = check_in_window(res["start_time"], res["end_time"])
    now = campus_now()
    return dict(
        r=res, history=history, notifications=notifications, rooms=rooms,
        waiting_here=waiting_here, my_waits=my_waits,
        checkin=dict(opens=opens, closes=closes, open=opens <= now < closes,
                     early=now < opens),
        # Values shown in the change form; replaced by what was typed after an error.
        form=dict(room_id=res["room_id"], number_of_people=res["number_of_people"],
                  start_time=f"{res['start_time']:%Y-%m-%dT%H:%M}",
                  end_time=f"{res['end_time']:%Y-%m-%dT%H:%M}"),
    )


def _run(action, reservation_id, success):
    """Call cancel or check-in and turn the result into a message."""
    log = []
    conn = get_connection()
    try:
        action(conn, log)
        flash(success, "ok")
    except ReservationError as err:
        flash(str(err), "error")
    except mysql.connector.Error:
        current_app.logger.exception("Database error on reservation %s", reservation_id)
        flash("Something went wrong with the database. Please try again.", "error")
    finally:
        conn.close()
    session["sql_log"] = _compact_log(log)
    return redirect(url_for("reservations.detail", reservation_id=reservation_id))


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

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
            "FROM STUDENT s JOIN `USER` u ON u.user_id = s.user_id ORDER BY u.first_name")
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
            (student_id,))
        rows = cur.fetchall()
        cur.execute(
            "SELECT w.waitlist_id, w.status, w.start_time, w.end_time, w.number_of_people, "
            "       w.promoted_reservation_id, b.building_code, rm.room_number "
            "FROM WAITLIST w JOIN ROOM rm ON rm.room_id = w.room_id "
            "JOIN BUILDING b ON b.building_id = rm.building_id "
            "WHERE w.student_id = %s AND w.status IN ('waiting', 'promoted') ORDER BY w.start_time DESC",
            (student_id,))
        waits = cur.fetchall()
        for w in waits:
            w["position"] = waitlist_position(cur, w["waitlist_id"]) if w["status"] == "waiting" else None
    finally:
        conn.close()
    return render_template("reservations/mine.html", reservations=rows, waits=waits)


@bp.route("/<reservation_id>")
def detail(reservation_id):
    student_id = _current_student()
    conn = get_connection()
    try:
        ctx = _detail_context(conn, reservation_id, student_id)
    finally:
        conn.close()
    return render_template("reservations/detail.html", sql_log=session.pop("sql_log", None), **ctx)


@bp.route("/<reservation_id>/update", methods=["POST"])
def update(reservation_id):
    student_id = _current_student()
    typed = dict(room_id=request.form.get("room_id", ""),
                 start_time=request.form.get("start_time", ""),
                 end_time=request.form.get("end_time", ""),
                 number_of_people=request.form.get("number_of_people", ""))
    log = []
    conn = get_connection()
    try:
        try:
            start = _parse_dt(typed["start_time"], "start time")
            end = _parse_dt(typed["end_time"], "end time")
            try:
                people = int(typed["number_of_people"])
            except ValueError:
                raise ReservationError("Number of people must be a whole number.")
            update_reservation(conn, student_id, reservation_id, typed["room_id"], start, end, people, log=log)
        except ReservationError as err:
            # Show the page again with what the student typed, next to the error.
            ctx = _detail_context(conn, reservation_id, student_id)
            ctx["form"] = typed
            return render_template("reservations/detail.html", error=str(err),
                                   suggestions=err.suggestions, times=err.times, can_wait=err.can_wait,
                                   sql_log=_compact_log(log), **ctx), err.status
        except mysql.connector.Error:
            current_app.logger.exception("Database error updating %s", reservation_id)
            flash("Something went wrong with the database. Please try again.", "error")
            return redirect(url_for("reservations.detail", reservation_id=reservation_id))
    finally:
        conn.close()

    flash("Reservation updated.", "ok")
    session["sql_log"] = _compact_log(log)
    return redirect(url_for("reservations.detail", reservation_id=reservation_id))


@bp.route("/<reservation_id>/cancel", methods=["POST"])
def cancel(reservation_id):
    student_id = _current_student()
    reason = request.form.get("reason", "").strip() or "Cancelled by student"
    promoted = []

    def do_cancel(c, log):
        promoted.extend(cancel_reservation(c, student_id, reservation_id, reason, log=log))

    response = _run(do_cancel, reservation_id, "Reservation cancelled.")
    if promoted:
        flash(f"{' and '.join(promoted)} {'was' if len(promoted) == 1 else 'were'} waiting for this room "
              "and got it automatically.", "ok")
    return response


@bp.route("/<reservation_id>/waitlist", methods=["POST"])
def join(reservation_id):
    student_id = _current_student()
    log = []
    conn = get_connection()
    try:
        start = _parse_dt(request.form.get("start_time"), "start time")
        end = _parse_dt(request.form.get("end_time"), "end time")
        people = int(request.form.get("number_of_people", "0"))
        room_id = request.form.get("room_id", "")
        _, position = join_waitlist(conn, student_id, reservation_id, room_id, start, end, people, log=log)
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT b.building_code, rm.room_number FROM ROOM rm "
                    "JOIN BUILDING b ON b.building_id = rm.building_id WHERE rm.room_id = %s", (room_id,))
        rm = cur.fetchone()
        flash(f"You're #{position} in line for {rm['building_code']} {rm['room_number']}. "
              "If it frees up, your booking moves there automatically.", "ok")
    except (ReservationError, ValueError) as err:
        flash(str(err) if isinstance(err, ReservationError) else "Please check the numbers.", "error")
    except mysql.connector.Error:
        current_app.logger.exception("Waitlist join failed for %s", reservation_id)
        flash("Something went wrong with the database. Please try again.", "error")
    finally:
        conn.close()
    session["sql_log"] = _compact_log(log)
    return redirect(url_for("reservations.detail", reservation_id=reservation_id))


@bp.route("/waitlist/<waitlist_id>/leave", methods=["POST"])
def leave(waitlist_id):
    student_id = _current_student()
    conn = get_connection()
    try:
        leave_waitlist(conn, student_id, waitlist_id)
        flash("You left the waitlist.", "ok")
    except ReservationError as err:
        flash(str(err), "error")
    finally:
        conn.close()
    return redirect(request.form.get("back") or url_for("reservations.mine"))


@bp.route("/<reservation_id>/check-in", methods=["POST"])
def checkin(reservation_id):
    student_id = _current_student()
    return _run(lambda c, log: check_in(c, student_id, reservation_id, log=log),
                reservation_id, "Checked in. Enjoy the room!")


# Room search and creation share the same campus clock and student session.
def _booking_slot(fields, now):
    start = _parse_dt(fields.get("start"), "start time")
    end = _parse_dt(fields.get("end"), "end time")
    if start <= now:
        raise ReservationError("Choose a future start time.")
    if end <= start:
        raise ReservationError("End time must be after start time.")
    try:
        people = int(fields.get("people", ""))
    except (ValueError, TypeError):
        people = 0
    if not 1 <= people <= 2147483647:
        raise ReservationError("Enter a positive whole number of people.")
    return start, end, people


def search_rooms(conn, start, end, people, log=None):
    cur = conn.cursor(dictionary=True)
    try:
        _x(cur, log, """
            SELECT rm.room_id, b.building_name, b.building_code, rm.room_number, rm.capacity,
                   GROUP_CONCAT(a.amenity_name ORDER BY a.amenity_name) AS amenities
            FROM ROOM rm JOIN BUILDING b ON b.building_id = rm.building_id
            LEFT JOIN ROOM_AMENITY ra ON ra.room_id = rm.room_id
            LEFT JOIN AMENITY a ON a.amenity_id = ra.amenity_id
            WHERE rm.capacity >= %s AND room_is_available(rm.room_id, %s, %s)
            GROUP BY rm.room_id, b.building_name, b.building_code, rm.room_number, rm.capacity
            ORDER BY rm.capacity, b.building_code, rm.room_number
        """, (people, start, end))
        return cur.fetchall()
    finally:
        cur.close()


def create_reservation(conn, student_id, room_id, fields, log=None):
    cur = conn.cursor(dictionary=True)
    try:
        _begin(conn, log)
        # Lock the same room row as update_reservation before reading availability.
        _x(cur, log, "SELECT capacity FROM ROOM WHERE room_id = %s FOR UPDATE", (room_id,))
        room = cur.fetchone()
        if not room:
            raise ReservationError("Room not found. Search again.", 404)
        now = campus_now()
        start, end, people = _booking_slot(fields, now)
        if people > room["capacity"]:
            raise ReservationError("The group exceeds this room's capacity.")
        _x(cur, log, "SELECT room_is_available(%s, %s, %s) AS available", (room_id, start, end))
        if not cur.fetchone()["available"]:
            raise ReservationError("This room is now booked or closed. Search again.", 409)
        rid = _new_id("R")
        # trg_reservation_initial_history supplies event 1.
        _x(cur, log, "INSERT INTO RESERVATION (reservation_id, student_id, room_id, "
           "number_of_people, start_time, end_time, status, created_at) "
           "VALUES (%s, %s, %s, %s, %s, %s, 'booked', %s)",
           (rid, student_id, room_id, people, start, end, now))
        _x(cur, log, "INSERT INTO NOTIFICATION (notification_id, reservation_id, student_id, "
           "notification_type, message, created_at) VALUES (%s, %s, %s, 'booking_confirmation', %s, %s)",
           (_new_id("N"), rid, student_id, "Your room is reserved.", now))
        _commit(conn, log)
        return rid
    except Exception:
        _rollback(conn, log)
        raise
    finally:
        cur.close()


@bp.route("/search", methods=["GET", "POST"])
def search():
    student = _current_student()
    fields = request.form if request.method == "POST" else request.args
    now = campus_now()
    default = now.replace(minute=0, second=0) + timedelta(hours=1)
    values = dict(start=default.strftime("%Y-%m-%dT%H:%M"),
                  end=(default + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"), people="2")
    log = []
    rooms, conn, status = None, None, 200
    if request.method == "GET":
        session.setdefault("booking_token", uuid.uuid4().hex)
    if fields or request.method == "POST":
        values = {key: fields.get(key, "") for key in values}
        try:
            if request.method == "POST" and (not session.get("booking_token")
                    or fields.get("token") != session["booking_token"]
                    or fields.get("student") != student):
                raise ReservationError("Student or session changed. Search again.", 403)
            slot = _booking_slot(values, now)
            conn = get_connection()
            if request.method == "POST":
                rid = create_reservation(conn, student, fields.get("room_id", ""), values, log)
                session["sql_log"] = _compact_log(log)
                flash("Room booked. You can view it in My reservations.", "ok")
                return redirect(url_for("reservations.detail", reservation_id=rid), code=303)
            rooms = search_rooms(conn, *slot, log=log)
        except ReservationError as err:
            flash(str(err), "error")
            status = err.status
        except mysql.connector.Error:
            current_app.logger.exception("Room search or booking failed")
            flash("Database unavailable. Check My reservations before retrying.", "error")
            status = 503
        finally:
            if conn is not None:
                conn.close()
    return render_template("reservations/search.html", form=values, rooms=rooms,
                           zone=str(CAMPUS_TZ), sql=log), status
