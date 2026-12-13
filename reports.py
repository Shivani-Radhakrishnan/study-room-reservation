"""Read-only reports for the course sample database (Yuqing Lei)."""
from contextlib import closing
from datetime import date, timedelta
import re

from flask import Blueprint, current_app, render_template, request
from mysql.connector import Error

from db import get_connection

bp = Blueprint("reports", __name__)

TITLES = {
    "7": "Reservations starting on a date",
    "9": "Reservation counts by room",
    "12": "Most frequently reserved rooms",
    "13": "Students above a booking threshold",
    "14": "Average group size by room",
    "15": "Cancelled reservations",
}

# Same filters as dbSQL.sql. Omit personal details from the public demo.
SQL = {
    "7": """SELECT v.reservation_id, v.room_id, b.building_code, rm.room_number,
       v.start_time, v.end_time, v.number_of_people, v.status
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE v.room_id = %s
  AND v.start_time >= %s
  AND v.start_time < %s
ORDER BY v.start_time, v.reservation_id""",
    "9": """SELECT rm.room_id, b.building_code, rm.room_number,
       COUNT(v.reservation_id) AS booking_count
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
GROUP BY rm.room_id, b.building_code, rm.room_number
HAVING COUNT(v.reservation_id) > 0
ORDER BY booking_count DESC, rm.room_id""",
    "12": """SELECT rm.room_id, b.building_code, rm.room_number,
       COUNT(v.reservation_id) AS booking_count
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
GROUP BY rm.room_id, b.building_code, rm.room_number
HAVING COUNT(v.reservation_id) = (
    SELECT MAX(counts.booking_count)
    FROM (
        SELECT COUNT(v2.reservation_id) AS booking_count
        FROM RESERVATION AS v2
        GROUP BY v2.room_id
    ) AS counts
)
ORDER BY rm.room_id""",
    "13": """SELECT v.student_id, COUNT(v.reservation_id) AS booking_count
FROM RESERVATION AS v
WHERE v.status = 'booked'
GROUP BY v.student_id
HAVING COUNT(v.reservation_id) > %s
ORDER BY booking_count DESC, v.student_id""",
    "14": """SELECT rm.room_id, b.building_code, rm.room_number,
       AVG(v.number_of_people) AS avg_people
FROM ROOM AS rm
JOIN BUILDING AS b ON b.building_id = rm.building_id
LEFT JOIN RESERVATION AS v ON v.room_id = rm.room_id
GROUP BY rm.room_id, b.building_code, rm.room_number
ORDER BY rm.room_id""",
    "15": """SELECT v.reservation_id, v.room_id, b.building_code, rm.room_number,
       v.start_time, v.end_time, v.number_of_people, v.status
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE v.status = 'cancelled'
ORDER BY v.start_time, v.reservation_id""",
}


@bp.get("/reports")
def index():
    q = request.args.get("q", "9")
    if q not in SQL:
        return "Unknown report", 400
    room = request.args.get("room", "").strip()
    day = request.args.get("day", "")
    limit = request.args.get("limit", "1")
    data = dict(q=q, titles=TITLES, room=room, day=day, limit=limit,
                rooms=[], rows=None, sql=SQL[q])
    params = ()
    run = "run" in request.args
    if run and q == "7":
        try:
            start = date.fromisoformat(day)
            if start.year < 1000 or day != start.isoformat():
                raise ValueError
            params = (room, start, start + timedelta(days=1))
        except (ValueError, OverflowError):
            data["error"] = "Choose a valid date."
    if run and q == "13":
        if not re.fullmatch(r"[0-9]{1,9}", limit):
            data["error"] = "Enter a whole number from 0 to 999999999."
        else:
            params = (int(limit),)

    if q == "7" or (run and not data.get("error")):
        try:
            with closing(get_connection()) as conn, closing(conn.cursor()) as cur:
                if q == "7":
                    cur.execute("SELECT room_id FROM ROOM ORDER BY room_id")
                    data["rooms"] = [r[0] for r in cur.fetchall()]
                    if run and not data.get("error") and room not in data["rooms"]:
                        data["error"] = "Choose an existing room."
                if run and not data.get("error"):
                    cur.execute(SQL[q], params)
                    data.update(columns=cur.column_names, rows=cur.fetchall())
        except Error:
            current_app.logger.exception("Report query failed")
            data["error"] = "Could not load report. Check the database connection."
            return render_template("reports.html", **data), 503
    return render_template("reports.html", **data), 400 if data.get("error") else 200
