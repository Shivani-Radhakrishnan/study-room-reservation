"""Shared MySQL connection helpers for the Flask app."""
import os

import mysql.connector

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
