"""Connecting to the SQLite database and running SQL.
Each use opens a connection and closes it, so one page can't lock out another."""

import os
import sqlite3
from contextlib import closing
import pandas as pd
from backend import auth

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BACKEND_DIR)
SCHEMA_FILE = os.path.join(BACKEND_DIR, "schema.sql")

# Child tables first, so deleting doesn't break foreign keys
DATA_TABLES = ["flag_history", "flags", "profile_history", "member_profiles", "declined_payments",
               "purchases", "class_bookings", "checkins", "members", "imports"]


def get_db_path():
    return os.environ.get("RETENTION_DB", os.path.join(PROJECT_DIR, "retention.db"))


def get_connection():
    """Waits up to 30 s for another writer instead of failing with "database is locked"."""
    conn = sqlite3.connect(get_db_path(), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys = ON")
    # So SQL can say encrypt(:name), decrypt(m.name) and hash_id(:barcode)
    conn.create_function("encrypt", 1, auth.encrypt)
    conn.create_function("decrypt", 1, auth.decrypt)
    conn.create_function("hash_id", 1, auth.hash_id)
    return conn


def create_tables():
    with open(SCHEMA_FILE) as file, closing(get_connection()) as conn:
        conn.executescript(file.read())
        conn.commit()


def delete_all_data():
    """Users, column mappings and the activity log stay."""
    with closing(get_connection()) as conn, conn:
        for table in DATA_TABLES:
            conn.execute(f"DELETE FROM {table}")


def reset_all_data():
    """Delete every row; setup recreates the default accounts on the next run."""
    tables = DATA_TABLES + ["plan_prices", "column_mappings", "app_settings", "audit_log", "users"]
    with closing(get_connection()) as conn, conn:
        for table in tables:
            conn.execute(f"DELETE FROM {table}")


def run_query(sql, params=()):
    with closing(get_connection()) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def fetch_one(sql, params=()):
    with closing(get_connection()) as conn:
        row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def fetch_value(sql, params=()):
    with closing(get_connection()) as conn:
        return conn.execute(sql, params).fetchone()[0]


def execute(sql, params=()):
    with closing(get_connection()) as conn, conn:
        conn.execute(sql, params)
