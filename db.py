# db.py
# Everything that talks to the SQLite database lives here.
# The pages never write SQL themselves - they call these helper functions.

import os
import sqlite3

import pandas as pd

# Folder this file is in (the project folder)
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

# The two login accounts. These are accounts, not member data.
DEFAULT_USERS = [
    ("staff", "staff123", "Staff"),
    ("owner", "owner123", "Owner"),
]

# Every table the app uses
TABLES_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('Staff', 'Owner')),
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS members (
    member_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT,
    join_date TEXT,
    plan TEXT,
    monthly_price REAL,
    status TEXT
);

CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    checkin_time TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS class_bookings (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    class_name TEXT,
    class_time TEXT,
    attended INTEGER
);

CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    item TEXT,
    amount REAL,
    purchase_date TEXT
);

-- Per-member "behavior memory", filled in later by the pattern builder
CREATE TABLE IF NOT EXISTS member_profiles (
    member_id TEXT PRIMARY KEY REFERENCES members(member_id),
    avg_weekly_visits REAL,
    usual_checkin_times TEXT,
    regular_classes TEXT,
    typical_purchases TEXT,
    is_new_member INTEGER,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS profile_history (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    avg_weekly_visits REAL,
    regular_classes TEXT,
    recorded_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS flags (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    flag_type TEXT NOT NULL CHECK (flag_type IN ('declining_regular', 'new_no_routine')),
    reason TEXT,
    explanation_source TEXT CHECK (explanation_source IN ('ai', 'template')),
    revenue_at_risk REAL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'New'
        CHECK (status IN ('New', 'Confirmed', 'Contacted', 'Escalated', 'Dismissed')),
    outcome TEXT NOT NULL DEFAULT 'Open'
        CHECK (outcome IN ('Open', 'Re-engaged', 'Canceled')),
    request_type TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS flag_history (
    id INTEGER PRIMARY KEY,
    flag_id INTEGER NOT NULL REFERENCES flags(id),
    username TEXT,
    old_status TEXT,
    new_status TEXT,
    reason TEXT,
    changed_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY,
    filename TEXT,
    record_type TEXT,
    rows_loaded INTEGER,
    rows_rejected INTEGER,
    imported_by TEXT,
    imported_at TEXT DEFAULT (datetime('now', 'localtime'))
);

-- Column mappings the user picked for CSV files we couldn't detect automatically
CREATE TABLE IF NOT EXISTS column_mappings (
    id INTEGER PRIMARY KEY,
    header_signature TEXT NOT NULL,
    record_type TEXT NOT NULL,
    mapping_json TEXT NOT NULL,
    created_by TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);

-- These stop the same CSV row from being imported twice
CREATE UNIQUE INDEX IF NOT EXISTS unique_checkin
    ON checkins (member_id, checkin_time);
CREATE UNIQUE INDEX IF NOT EXISTS unique_booking
    ON class_bookings (member_id, class_name, class_time);
CREATE UNIQUE INDEX IF NOT EXISTS unique_purchase
    ON purchases (member_id, purchase_date, item, amount);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    username TEXT,
    action TEXT NOT NULL,
    details TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);
"""


def get_db_path():
    """Database file path: RETENTION_DB env variable, or retention.db in the project folder."""
    return os.environ.get("RETENTION_DB", os.path.join(PROJECT_DIR, "retention.db"))


def get_connection():
    """Open a connection. Rows act like dicts and foreign keys are enforced."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables and the two login accounts. Safe to run many times."""
    import auth  # imported here because auth.py also imports db.py

    conn = get_connection()
    conn.executescript(TABLES_SQL)
    for username, password, role in DEFAULT_USERS:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, auth.hash_password(password), role),
        )
    conn.commit()
    conn.close()


def reset_db():
    """Delete all member, flag and import data. Users, saved column mappings and the audit log are kept."""
    conn = get_connection()
    # Child tables first so the foreign keys don't complain
    for table in ["flag_history", "flags", "profile_history", "member_profiles",
                  "purchases", "class_bookings", "checkins", "members", "imports"]:
        conn.execute(f"DELETE FROM {table}")
    conn.commit()
    conn.close()


def run_query(sql, params=()):
    """Run a SELECT and return the result as a pandas DataFrame."""
    conn = get_connection()
    df = pd.read_sql_query(sql, conn, params=params)
    conn.close()
    return df


# ---------- users and audit log ----------

def get_user(username):
    """Return one user as a dict, or None if the username doesn't exist."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None


def log_action(username, action, details=""):
    """Save one line to the audit log."""
    conn = get_connection()
    conn.execute(
        "INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)",
        (username, action, details),
    )
    conn.commit()
    conn.close()


def get_recent_activity(limit=20):
    """Newest audit log rows first."""
    return run_query(
        "SELECT created_at, username, action, details FROM audit_log "
        "ORDER BY created_at DESC, id DESC LIMIT ?",
        (limit,),
    )


# ---------- members ----------

def count_members():
    """How many members are in the database."""
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
    conn.close()
    return n


def get_all_members(search=""):
    """All members (with their last visit), optionally filtered by part of the name."""
    # Escape LIKE wildcards so searching for "%" or "_" matches them literally
    safe = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return run_query(
        """
        SELECT m.member_id, m.name, m.email, m.plan, m.monthly_price, m.join_date, m.status,
               (SELECT MAX(c.checkin_time) FROM checkins c WHERE c.member_id = m.member_id)
                   AS last_visit
        FROM members m
        WHERE m.name LIKE ? ESCAPE '\\'
        ORDER BY m.name
        """,
        ("%" + safe + "%",),
    )


def get_member(member_id):
    """One member as a dict (plus last visit and latest flag), or None if not found."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM members WHERE member_id = ?", (member_id,)).fetchone()
    if row is None:
        conn.close()
        return None
    member = dict(row)

    last = conn.execute(
        "SELECT MAX(checkin_time) FROM checkins WHERE member_id = ?", (member_id,)
    ).fetchone()[0]
    member["last_visit"] = last

    # Most recent flag for this member (None if never flagged)
    flag = conn.execute(
        "SELECT * FROM flags WHERE member_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
        (member_id,),
    ).fetchone()
    member["flag"] = dict(flag) if flag else None
    conn.close()
    return member


def get_weekly_visits(member_id, weeks=8):
    """
    Visits per week for one member over the last `weeks` weeks.
    "Now" is the newest check-in in the database, so older CSV data still charts.
    Returns an empty DataFrame if there are no check-ins at all.
    """
    conn = get_connection()
    latest = conn.execute("SELECT MAX(checkin_time) FROM checkins").fetchone()[0]
    if latest is None:
        conn.close()
        return pd.DataFrame(columns=["Week", "Visits"])

    # weeks_ago = 0 for the newest week, 1 for the week before, ...
    rows = conn.execute(
        """
        SELECT CAST((julianday(?) - julianday(checkin_time)) / 7 AS INTEGER) AS weeks_ago,
               COUNT(*) AS visits
        FROM checkins
        WHERE member_id = ?
          AND julianday(checkin_time) > julianday(?) - ? * 7
        GROUP BY weeks_ago
        """,
        (latest, member_id, latest, weeks),
    ).fetchall()
    conn.close()

    counts = {r["weeks_ago"]: r["visits"] for r in rows}
    # Oldest week first so the chart reads left to right
    data = []
    for i in range(weeks):
        weeks_ago = weeks - 1 - i
        data.append({"Week": f"Week {i + 1}", "Visits": counts.get(weeks_ago, 0)})
    return pd.DataFrame(data)


# ---------- flags ----------

def get_flagged_members(statuses):
    """Flags with the given statuses, joined with member info, biggest revenue at risk first."""
    if not statuses:
        statuses = ["(none)"]  # matches nothing, but still returns the right columns
    placeholders = ", ".join("?" for _ in statuses)
    return run_query(
        f"""
        SELECT f.id AS flag_id, m.member_id, m.name, f.status, f.reason, f.revenue_at_risk
        FROM flags f
        JOIN members m ON m.member_id = f.member_id
        WHERE f.status IN ({placeholders})
        ORDER BY f.revenue_at_risk DESC
        """,
        list(statuses),
    )


def get_dashboard_numbers():
    """Numbers for the dashboard tiles. Everything is 0 on an empty database."""
    conn = get_connection()
    # "Open" flags are ones that aren't dismissed and don't have an outcome yet
    row = conn.execute(
        """
        SELECT COUNT(DISTINCT member_id) AS flagged,
               COALESCE(SUM(revenue_at_risk), 0) AS revenue
        FROM flags
        WHERE status != 'Dismissed' AND outcome = 'Open'
        """
    ).fetchone()
    new_this_week = conn.execute(
        "SELECT COUNT(*) FROM flags WHERE created_at >= datetime('now', 'localtime', '-7 days')"
    ).fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
    conn.close()
    return {
        "members_flagged": row["flagged"],
        "revenue_at_risk": row["revenue"],
        "new_flags_this_week": new_this_week,
        "total_members": total,
    }


def get_escalated():
    """Escalated flags still waiting for an owner decision."""
    return run_query(
        """
        SELECT f.id AS flag_id, m.member_id, m.name, f.reason, f.revenue_at_risk, f.request_type
        FROM flags f
        JOIN members m ON m.member_id = f.member_id
        WHERE f.status = 'Escalated' AND f.outcome = 'Open'
        ORDER BY f.revenue_at_risk DESC
        """
    )


def get_outcome_counts():
    """How many flags ended as Re-engaged or Canceled this month."""
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT outcome, COUNT(*) AS n
        FROM flags
        WHERE outcome != 'Open' AND updated_at >= date('now', 'localtime', 'start of month')
        GROUP BY outcome
        """
    ).fetchall()
    conn.close()
    counts = {"Re-engaged": 0, "Canceled": 0}
    for r in rows:
        counts[r["outcome"]] = r["n"]
    return counts
