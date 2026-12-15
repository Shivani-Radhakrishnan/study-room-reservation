from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, session, url_for)
from db import get_connection
import mysql.connector
from mysql.connector import errorcode
import uuid

def _current_admin():
    """The administrator chosen on /admin/act-as."""
    admin_id = session.get("admin_id")
    if not admin_id:
        abort(redirect(url_for("admin.act_as", next=request.path)))
    return admin_id

def _new_id(prefix):
    # Same format as reservations.py: IDs are VARCHAR, not AUTO_INCREMENT.
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _buildings(cur):
    cur.execute("SELECT building_id, building_code, building_name "
                "FROM BUILDING ORDER BY building_code")
    return cur.fetchall()

def _read_room_form():
    """Read and check the room form. Returns: (values, errors)."""
    form = {
        "building_id": request.form.get("building_id", "").strip(),
        "room_number": request.form.get("room_number", "").strip(),
        "capacity": request.form.get("capacity", "").strip(),
    }
    errors = []
    if not form["building_id"]:
        errors.append("Choose a building.")
    if not form["room_number"]:
        errors.append("Room number is required.")
    elif len(form["room_number"]) > 50:
        errors.append("Room number can be at most 50 characters.")
    try:
        if int(form["capacity"]) <= 0:
            raise ValueError
    except ValueError:
        errors.append("Capacity must be a whole number greater than 0.")
    return form, errors


def _room_error_message(err):
    """Turn a MySQL error from saving a room into a sentence for the user."""
    if err.errno == errorcode.ER_DUP_ENTRY:                  # UNIQUE (building_id, room_number)
        return "This building already has a room with that number."
    if err.errno == errorcode.ER_NO_REFERENCED_ROW_2:        # FK building_id -> BUILDING
        return "That building does not exist."
    if err.errno == errorcode.ER_CHECK_CONSTRAINT_VIOLATED:  # CHECK (capacity > 0)
        return "Capacity must be greater than 0."
    return "Something went wrong with the database. Please try again."



bp = Blueprint("admin", __name__, url_prefix="/admin")
@bp.route("/rooms", methods=["GET"])
def rooms():
    _current_admin()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT r.room_id, b.building_code, r.room_number, r.capacity "
            "FROM ROOM r JOIN BUILDING b ON b.building_id = r.building_id "
            "ORDER BY b.building_code, r.room_number")
        rows = cur.fetchall()
        return render_template("admin/rooms.html", rooms=rows)
    finally:
        conn.close() 


@bp.route("/act-as", methods=["GET", "POST"])
def act_as():
    """Acts as administrator. Stands in for a real login in this demo."""
    if request.method == "POST":
        admin_id = request.form.get("admin_id", "")

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM ADMINISTRATOR WHERE user_id = %s", (admin_id,))
            found = cur.fetchone() is not None
        finally:
            conn.close()

        if not found:
            flash("Please choose an administrator from the list.", "error")
            return redirect(url_for("admin.act_as"))

        session["admin_id"] = admin_id
        return redirect(request.args.get("next") or url_for("admin.rooms"))

    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT a.user_id, a.employee_number, CONCAT(u.first_name, ' ', u.last_name) AS name "
            "FROM ADMINISTRATOR a JOIN `USER` u ON u.user_id = a.user_id ORDER BY u.first_name")
        admin = cur.fetchall()
    finally:
        conn.close()
    return render_template("admin/act_as.html", admins=admin)

@bp.route("/rooms/new", methods=["GET", "POST"])
def room_new():
    _current_admin()
    form = {"building_id": "", "room_number": "", "capacity": ""}
    errors = []
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        if request.method == "POST":
            form, errors = _read_room_form()
            if not errors:
                try:
                    cur.execute(
                        "INSERT INTO ROOM (room_id, building_id, room_number, capacity) "
                        "VALUES (%s, %s, %s, %s)",
                        (_new_id("RM"), form["building_id"], form["room_number"],
                         int(form["capacity"])))
                    conn.commit()
                    flash(f"Room {form['room_number']} created.", "ok")
                    return redirect(url_for("admin.rooms"))
                except mysql.connector.Error as err:
                    conn.rollback()
                    errors.append(_room_error_message(err))
        for message in errors:
            flash(message, "error")
        return render_template("admin/room_form.html", form=form,
                               buildings=_buildings(cur), room_id=None)
    finally:
        conn.close()


@bp.route("/rooms/<room_id>/edit", methods=["GET", "POST"])
def room_edit(room_id):
    _current_admin()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Same row lock as booking, so no booking slips in between the capacity check and the UPDATE.
        row_lock = " FOR UPDATE" if request.method == "POST" else ""
        cur.execute("SELECT building_id, room_number, capacity FROM ROOM WHERE room_id = %s"
                    + row_lock, (room_id,))
        form = cur.fetchone()
        if form is None:
            abort(404)

        if request.method == "POST":
            form, errors = _read_room_form()

            # The reservation trigger checks capacity when a booking changes, not
            # when the room changes, so check active bookings here.
            if not errors:
                cur.execute(
                    "SELECT MAX(number_of_people) AS people FROM RESERVATION "
                    "WHERE room_id = %s AND status IN ('booked', 'checked_in')",
                    (room_id,))
                largest = cur.fetchone()["people"]
                if largest is not None and int(form["capacity"]) < largest:
                    errors.append(f"An active booking is for {largest} people, "
                                  f"so capacity cannot go below {largest}.")

            if not errors:
                try:
                    cur.execute(
                        "UPDATE ROOM SET building_id = %s, room_number = %s, capacity = %s "
                        "WHERE room_id = %s",
                        (form["building_id"], form["room_number"], int(form["capacity"]),
                         room_id))
                    conn.commit()
                    flash(f"Room {form['room_number']} updated.", "ok")
                    return redirect(url_for("admin.rooms"))
                except mysql.connector.Error as err:
                    conn.rollback()
                    errors.append(_room_error_message(err))
            for message in errors:
                flash(message, "error")

        return render_template("admin/room_form.html", form=form,
                               buildings=_buildings(cur), room_id=room_id)
    finally:
        conn.close()


@bp.route("/rooms/<room_id>/delete", methods=["POST"])
def room_delete(room_id):
    _current_admin()
    conn = get_connection()
    try:
        cur = conn.cursor()
        try:
            # A real DELETE. ROOM_AMENITY rows go with it (ON DELETE CASCADE).
            cur.execute("DELETE FROM ROOM WHERE room_id = %s", (room_id,))
            deleted = cur.rowcount
            conn.commit()
        except mysql.connector.Error as err:
            conn.rollback()
            # RESERVATION / ROOM_CLOSURE / WAITLIST rows still point at this room
            if err.errno == errorcode.ER_ROW_IS_REFERENCED_2:
                flash("This room still has reservations, closures or waitlist entries, "
                      "so it cannot be deleted. Their history must be kept.", "error")
            else:
                flash("Something went wrong with the database. Please try again.", "error")
            return redirect(url_for("admin.rooms"))
    finally:
        conn.close()

    if deleted == 0:
        flash("That room does not exist.", "error")
    else:
        flash("Room deleted, together with its amenities list.", "ok")
    return redirect(url_for("admin.rooms"))


# ---------- Amenities ----------

def _read_amenity_form():
    """Read and check the amenity form. Returns: (values, errors)."""
    form = {
        "amenity_name": request.form.get("amenity_name", "").strip(),
        "description": request.form.get("description", "").strip(),
    }
    errors = []
    if not form["amenity_name"]:
        errors.append("Name is required.")
    elif len(form["amenity_name"]) > 50:
        errors.append("Name can be at most 50 characters.")
    if len(form["description"]) > 50:
        errors.append("Description can be at most 50 characters.")
    return form, errors


def _amenity_error_message(err):
    """Turn a MySQL error from saving an amenity into a sentence for the user."""
    if err.errno == errorcode.ER_DUP_ENTRY:       # amenity_name is UNIQUE
        return "An amenity with that name already exists."
    if err.errno == errorcode.ER_DATA_TOO_LONG:   # VARCHAR(50)
        return "Name and description can be at most 50 characters."
    return "Something went wrong with the database. Please try again."


@bp.route("/amenities", methods=["GET"])
def amenities():
    _current_admin()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # LEFT JOIN so an amenity that no room has yet still shows, with 0.
        cur.execute(
            "SELECT a.amenity_id, a.amenity_name, a.description, "
            "       COUNT(ra.room_id) AS room_count "
            "FROM AMENITY a LEFT JOIN ROOM_AMENITY ra ON ra.amenity_id = a.amenity_id "
            "GROUP BY a.amenity_id, a.amenity_name, a.description "
            "ORDER BY a.amenity_name")
        rows = cur.fetchall()
        return render_template("admin/amenities.html", amenities=rows)
    finally:
        conn.close()


@bp.route("/amenities/new", methods=["GET", "POST"])
def amenity_new():
    _current_admin()
    form = {"amenity_name": "", "description": ""}
    if request.method == "POST":
        form, errors = _read_amenity_form()
        if not errors:
            conn = get_connection()
            try:
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO AMENITY (amenity_id, amenity_name, description) "
                    "VALUES (%s, %s, %s)",
                    (_new_id("AM"), form["amenity_name"], form["description"] or None))
                conn.commit()
                flash(f"Amenity {form['amenity_name']} created.", "ok")
                return redirect(url_for("admin.amenities"))
            except mysql.connector.Error as err:
                conn.rollback()
                errors.append(_amenity_error_message(err))
            finally:
                conn.close()
        for message in errors:
            flash(message, "error")
    return render_template("admin/amenity_form.html", form=form, amenity_id=None)


@bp.route("/amenities/<amenity_id>/edit", methods=["GET", "POST"])
def amenity_edit(amenity_id):
    _current_admin()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT amenity_name, description FROM AMENITY WHERE amenity_id = %s",
                    (amenity_id,))
        form = cur.fetchone()
        if form is None:
            abort(404)

        if request.method == "POST":
            form, errors = _read_amenity_form()
            if not errors:
                try:
                    cur.execute(
                        "UPDATE AMENITY SET amenity_name = %s, description = %s "
                        "WHERE amenity_id = %s",
                        (form["amenity_name"], form["description"] or None, amenity_id))
                    conn.commit()
                    flash(f"Amenity {form['amenity_name']} updated.", "ok")
                    return redirect(url_for("admin.amenities"))
                except mysql.connector.Error as err:
                    conn.rollback()
                    errors.append(_amenity_error_message(err))
            for message in errors:
                flash(message, "error")

        return render_template("admin/amenity_form.html", form=form, amenity_id=amenity_id)
    finally:
        conn.close()


@bp.route("/amenities/<amenity_id>/delete", methods=["POST"])
def amenity_delete(amenity_id):
    _current_admin()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        try:
            # Count the rooms first so the message can say what the cascade removed.
            cur.execute(
                "SELECT a.amenity_name, COUNT(ra.room_id) AS room_count "
                "FROM AMENITY a LEFT JOIN ROOM_AMENITY ra ON ra.amenity_id = a.amenity_id "
                "WHERE a.amenity_id = %s GROUP BY a.amenity_name",
                (amenity_id,))
            found = cur.fetchone()
            # A real DELETE. ROOM_AMENITY rows go with it (ON DELETE CASCADE),
            # so unlike a room, an amenity can always be deleted.
            cur.execute("DELETE FROM AMENITY WHERE amenity_id = %s", (amenity_id,))
            deleted = cur.rowcount
            conn.commit()
        except mysql.connector.Error:
            conn.rollback()
            flash("Something went wrong with the database. Please try again.", "error")
            return redirect(url_for("admin.amenities"))
    finally:
        conn.close()

    if deleted == 0 or found is None:
        flash("That amenity does not exist.", "error")
    else:
        n = found["room_count"]
        flash(f"Amenity {found['amenity_name']} deleted. "
              f"It was also removed from {n} room{'' if n == 1 else 's'}.", "ok")
    return redirect(url_for("admin.amenities"))