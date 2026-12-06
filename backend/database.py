"""Connecting to the SQLite database and running SQL.

Every use opens a connection, commits and closes it again (with closing(get_connection()) as conn).
No connection is ever kept open in a global or in st.cache_resource, so one page can't lock out another.
"""

import os
import sqlite3
from contextlib import closing

import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BACKEND_DIR)
SCHEMA_FILE = os.path.join(BACKEND_DIR, "schema.sql")

# Tables holding gym data. Child tables come first so deleting doesn't break foreign keys.
DATA_TABLES = ["flag_history", "flags", "profile_history", "member_profiles", "declined_payments",
               "purchases", "class_bookings", "checkins", "members", "imports"]
OLD_FLAG_CHECK = "flag_type IN ('declining_regular', 'new_no_routine')"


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
    return conn


def create_tables():
    """Create missing tables, and add columns that an older retention.db doesn't have yet."""
    with open(SCHEMA_FILE) as file:
        schema = file.read()
    with closing(get_connection()) as conn:
        rebuild_old_flags_table(conn, schema)
        add_missing_columns(conn, schema)
        conn.executescript(schema)
        # The old AI on/off switch: AI is always on now (only a missing key means templates)
        conn.execute("DELETE FROM app_settings WHERE key = 'ai_explanations'")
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


def rebuild_old_flags_table(conn, schema):
    """
    Older databases only allowed two flag types. SQLite can't change a CHECK,
    so the flags table is renamed, created again from schema.sql, and its rows copied over.
    """
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'flags'").fetchone()
    if not row or OLD_FLAG_CHECK not in row[0]:
        return
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")  # keeps flag_history pointing at "flags"
    conn.execute("ALTER TABLE flags RENAME TO old_flags")
    conn.executescript(schema)
    columns = ", ".join(column for column in table_columns(conn, "old_flags") if column in table_columns(conn, "flags"))
    conn.execute(f"INSERT INTO flags ({columns}) SELECT {columns} FROM old_flags")
    conn.execute("DROP TABLE old_flags")
    conn.commit()
    conn.execute("PRAGMA legacy_alter_table = OFF")
    conn.execute("PRAGMA foreign_keys = ON")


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
