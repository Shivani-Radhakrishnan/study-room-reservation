"""Study Room Reservation System - Phase 3 web server (CS 5200, Group 2).

Minimal Flask app for Google App Engine. It shows a homepage and a /health
route that runs SELECT 1 against the MySQL server on the Compute Engine VM.
"""
from flask import Flask, jsonify, render_template

from db import DB_NAME, get_connection, read_secret
from reports import bp as reports_bp
from admin import bp as admin_bp
from reservations import bp as reservations_bp
from race import bp as race_bp

app = Flask(__name__)
# Signs the session cookie (who is acting) and flash messages.
# On App Engine it comes from Secret Manager; locally a dev key is fine.
app.secret_key = read_secret("FLASK_SECRET_KEY_SECRET", "FLASK_SECRET_KEY", "dev-only-change-me")
app.register_blueprint(reservations_bp)
app.register_blueprint(race_bp)
app.register_blueprint(reports_bp)
app.register_blueprint(admin_bp)


@app.route("/")
def index():
    return render_template("index.html", db_name=DB_NAME)

@app.route("/home")
def home():
    """Start page with links to every feature."""
    return render_template("home.html")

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
