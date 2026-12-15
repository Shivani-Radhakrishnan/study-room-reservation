"""Shared MySQL connection helpers for the Flask app."""
import os

import mysql.connector

DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_USER = os.environ.get("DB_USER", "studyapp")
DB_NAME = os.environ.get("DB_NAME", "study_room_db")

_password = None


def read_secret(secret_env, plain_env, default=""):
    """Read from Secret Manager when <secret_env> names a secret (App Engine),
    otherwise from the plain <plain_env> variable (local runs)."""
    secret_name = os.environ.get(secret_env)
    if secret_name:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        response = client.access_secret_version(name=secret_name)
        return response.payload.data.decode("utf-8").strip()
    return os.environ.get(plain_env, default)


def get_db_password():
    global _password
    if _password is None:
        _password = read_secret("DB_PASSWORD_SECRET", "DB_PASSWORD")
    return _password


def _campus_offset():
    """'-08:00' style offset, so NOW() inside procedures uses campus time, not the VM's UTC."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    offset = datetime.now(ZoneInfo(os.environ.get("CAMPUS_TZ", "America/Los_Angeles"))).utcoffset()
    minutes = int(offset.total_seconds() // 60)
    sign = "-" if minutes < 0 else "+"
    return f"{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def get_connection(database=DB_NAME):
    conn = mysql.connector.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=get_db_password(),
        database=database,
        connection_timeout=5,
    )
    cur = conn.cursor()
    cur.execute("SET time_zone = %s", (_campus_offset(),))
    cur.close()
    return conn
