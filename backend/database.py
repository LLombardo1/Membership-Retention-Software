"""Connecting to the SQLite database and running SQL."""

import os
import sqlite3

import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BACKEND_DIR)
SCHEMA_FILE = os.path.join(BACKEND_DIR, "schema.sql")

# Tables holding gym data. Child tables come first so deleting doesn't break foreign keys.
DATA_TABLES = ["flag_history", "flags", "profile_history", "member_profiles",
               "purchases", "class_bookings", "checkins", "members", "imports"]


def get_db_path():
    """The RETENTION_DB environment variable, or retention.db in the project folder."""
    return os.environ.get("RETENTION_DB", os.path.join(PROJECT_DIR, "retention.db"))


def get_connection():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    with open(SCHEMA_FILE) as file:
        schema = file.read()
    conn = get_connection()
    conn.executescript(schema)
    conn.close()


def delete_all_data():
    """Delete every member, check-in, flag and import. Users, mappings and the audit log stay."""
    conn = get_connection()
    with conn:
        for table in DATA_TABLES:
            conn.execute(f"DELETE FROM {table}")
    conn.close()


def run_query(sql, params=()):
    """Run a SELECT and return the rows as a pandas DataFrame."""
    conn = get_connection()
    df = pd.read_sql_query(sql, conn, params=params)
    conn.close()
    return df


def fetch_one(sql, params=()):
    """Run a SELECT and return the first row as a dict, or None."""
    conn = get_connection()
    row = conn.execute(sql, params).fetchone()
    conn.close()
    return dict(row) if row else None


def fetch_value(sql, params=()):
    """Run a SELECT that returns a single value, like a COUNT."""
    conn = get_connection()
    value = conn.execute(sql, params).fetchone()[0]
    conn.close()
    return value


def execute(sql, params=()):
    """Run an INSERT, UPDATE or DELETE and save it."""
    conn = get_connection()
    with conn:
        conn.execute(sql, params)
    conn.close()
