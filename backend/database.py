"""Connecting to the SQLite database and running SQL.

Every use opens a connection, commits and closes it again (with closing(get_connection()) as conn).
No connection is ever kept open in a global or in st.cache_resource, so one page can't lock out another.
"""

import os
import sqlite3
from contextlib import closing

import pandas as pd

from backend import auth

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BACKEND_DIR)
SCHEMA_FILE = os.path.join(BACKEND_DIR, "schema.sql")

# Tables holding gym data. Child tables come first so deleting doesn't break foreign keys.
DATA_TABLES = ["flag_history", "flags", "profile_history", "member_profiles", "declined_payments",
               "purchases", "class_bookings", "checkins", "members", "imports"]


def get_db_path():
    """The RETENTION_DB environment variable, or retention.db in the project folder."""
    return os.environ.get("RETENTION_DB", os.path.join(PROJECT_DIR, "retention.db"))


def get_connection():
    """
    timeout / busy_timeout: if another connection is writing, wait up to 30 seconds instead of failing
    with "database is locked". WAL lets pages read while something else writes.
    """
    conn = sqlite3.connect(get_db_path(), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys = ON")
    # So SQL can say encrypt(:name) / decrypt(m.name) / hash_id(:barcode): names never leave the backend unencrypted
    conn.create_function("encrypt", 1, auth.encrypt)
    conn.create_function("decrypt", 1, auth.decrypt)
    conn.create_function("hash_id", 1, auth.hash_id)
    return conn


def create_tables():
    """Create missing tables, and add columns that an older retention.db doesn't have yet."""
    with open(SCHEMA_FILE) as file:
        schema = file.read()
    with closing(get_connection()) as conn:
        add_missing_columns(conn, schema)
        conn.executescript(schema)
        conn.commit()


def table_columns(conn, table):
    """{column name: column type} for one table."""
    return {row[1]: row[2] for row in conn.execute(f"PRAGMA table_info({table})")}


def add_missing_columns(conn, schema):
    """Compare each existing table with schema.sql and ALTER TABLE ADD COLUMN for anything missing."""
    expected = sqlite3.connect(":memory:")  # a throwaway copy of schema.sql to compare with
    expected.executescript(schema)
    tables = [row[0] for row in expected.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in tables:
        existing = table_columns(conn, table)
        if not existing:
            continue  # brand-new table: the schema creates it
        for column, column_type in table_columns(expected, table).items():
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")
    conn.commit()
    expected.close()


def delete_all_data():
    """Delete every member, check-in, flag and import. Users, mappings and the audit log stay."""
    with closing(get_connection()) as conn, conn:
        for table in DATA_TABLES:
            conn.execute(f"DELETE FROM {table}")


def run_query(sql, params=()):
    """Run a SELECT and return the rows as a pandas DataFrame."""
    with closing(get_connection()) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def fetch_one(sql, params=()):
    """Run a SELECT and return the first row as a dict, or None."""
    with closing(get_connection()) as conn:
        row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def fetch_value(sql, params=()):
    """Run a SELECT that returns a single value, like a COUNT."""
    with closing(get_connection()) as conn:
        return conn.execute(sql, params).fetchone()[0]


def execute(sql, params=()):
    """Run an INSERT, UPDATE or DELETE and save it."""
    with closing(get_connection()) as conn, conn:
        conn.execute(sql, params)
