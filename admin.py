from flask import Flask, jsonify, render_template
from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, session, url_for)
from db import get_connection

bp = Blueprint("admin", __name__, url_prefix="/admin")
@bp.route("/rooms", methods=["GET"])
def rooms():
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