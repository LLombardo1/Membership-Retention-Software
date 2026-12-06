"""Connecting to the SQLite database and running SQL."""

import os
import sqlite3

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
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    """Create missing tables, and add columns that an older retention.db doesn't have yet."""
    with open(SCHEMA_FILE) as file:
        schema = file.read()
    conn = get_connection()
    rebuild_old_flags_table(conn, schema)
    add_missing_columns(conn, schema)
    conn.executescript(schema)
    conn.close()


def table_columns(conn, table):
    """{column name: column type} for one table."""
    return {row[1]: row[2] for row in conn.execute(f"PRAGMA table_info({table})")}


def add_missing_columns(conn, schema):
    """Compare each existing table with schema.sql and ALTER TABLE ADD COLUMN for anything missing."""
    expected = sqlite3.connect(":memory:")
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
