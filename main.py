"""Study Room Reservation System - Phase 3 web server (CS 5200, Group 2).

Minimal Flask app for Google App Engine. It shows a homepage and a /health
route that runs SELECT 1 against the MySQL server on the Compute Engine VM.
"""
import os

import mysql.connector
from flask import Flask, jsonify, render_template

app = Flask(__name__)

DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_USER = os.environ.get("DB_USER", "studyapp")
DB_NAME = os.environ.get("DB_NAME", "study_room_db")

_password = None


def get_db_password():
    """Read the password from Secret Manager on App Engine, or DB_PASSWORD locally."""
    global _password
    if _password is not None:
        return _password

    secret_name = os.environ.get("DB_PASSWORD_SECRET")
    if secret_name:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        response = client.access_secret_version(name=secret_name)
        _password = response.payload.data.decode("utf-8")
    else:
        _password = os.environ.get("DB_PASSWORD", "")
    return _password


def get_connection(database=DB_NAME):
    return mysql.connector.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=get_db_password(),
        database=database,
        connection_timeout=5,
    )


@app.route("/")
def index():
    return render_template("index.html", db_name=DB_NAME)


@app.route("/health")
def health():
    try:
        # Connect to the server first, so the check works before the schema exists.
        conn = get_connection(database=None)
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.execute("SELECT VERSION()")
            version = cur.fetchone()[0]
            cur.execute("SHOW DATABASES LIKE %s", (DB_NAME,))
            db_exists = cur.fetchone() is not None
            cur.close()
        finally:
            conn.close()
    except Exception:
        # Log the real error for us, but never show it to the browser.
        app.logger.exception("Database health check failed")
        return jsonify(status="error", database="unreachable"), 503

    return jsonify(status="ok", database="reachable", db_name=DB_NAME,
                   db_exists=db_exists, mysql_version=version), 200


if __name__ == "__main__":
    # Local testing only. App Engine runs the app with gunicorn (see app.yaml).
    app.run(host="127.0.0.1", port=8080, debug=True)
