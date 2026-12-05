"""Database access: one SQLite connection per request, plus setup and demo seed data."""

import sqlite3
from datetime import date, datetime, timedelta

import click
from flask import current_app, g
from werkzeug.security import generate_password_hash


def get_db():
    """Return the SQLite connection for the current request, opening it if needed."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def log_action(user_id, action, detail=None):
    """Write one row to the audit log (C9)."""
    db = get_db()
    db.execute(
        "INSERT INTO audit_log (user_id, action, detail, happened_at) VALUES (?, ?, ?, ?)",
        (user_id, action, detail, now_iso()),
    )
    db.commit()


def init_db(with_demo_data=True):
    """Create every table from schema.sql and, by default, load the demo data."""
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))
    if with_demo_data:
        seed_demo_data(db)
    db.commit()


# Demo accounts. Passwords are only for the local prototype and are listed in the README.
DEMO_USERS = [
    ("staff", "staff123", "Front Desk Staff", "staff"),
    ("owner", "owner123", "Gym Owner", "owner"),
]

# A few synthetic members so every page has something to show.
# These are placeholders until the synthetic data generator and CSV import are built.
DEMO_MEMBERS = [
    ("M0001", "Alex Rivera", 400, "Premium", 79.00),
    ("M0002", "Jordan Lee", 220, "Standard", 49.00),
    ("M0003", "Sam Patel", 25, "Standard", 49.00),
    ("M0004", "Casey Nguyen", 610, "Premium", 79.00),
    ("M0005", "Taylor Brooks", 150, "Basic", 29.00),
    ("M0006", "Morgan Diaz", 12, "Premium", 79.00),
]

# (member_id, flag_type, status, template explanation, request_type)
DEMO_FLAGS = [
    ("M0001", "declining_regular", "New",
     "Visits dropped from about 4 per week to 1 per week over the last 3 weeks.", None),
    ("M0004", "declining_regular", "Confirmed",
     "Visits dropped from about 3 per week to 1 per week, and the usual Tuesday spin class was missed 3 weeks in a row.", None),
    ("M0006", "new_no_routine", "Escalated",
     "Joined 12 days ago and has checked in only once.", "freeze"),
    ("M0002", "declining_regular", "Contacted",
     "Visits dropped from about 2 per week to none over the last 3 weeks.", None),
]


def seed_demo_data(db):
    for username, password, display_name, role in DEMO_USERS:
        db.execute(
            "INSERT INTO users (username, password_hash, display_name, role) VALUES (?, ?, ?, ?)",
            (username, generate_password_hash(password), display_name, role),
        )

    today = date.today()
    for member_id, name, days_ago, plan, price in DEMO_MEMBERS:
        db.execute(
            "INSERT INTO members (id, name, join_date, plan, monthly_price) VALUES (?, ?, ?, ?, ?)",
            (member_id, name, (today - timedelta(days=days_ago)).isoformat(), plan, price),
        )

    for member_id, flag_type, status, explanation, request_type in DEMO_FLAGS:
        price = db.execute("SELECT monthly_price FROM members WHERE id = ?", (member_id,)).fetchone()[0]
        db.execute(
            """INSERT INTO flags (member_id, flag_type, created_at, status, explanation,
                                  explanation_source, revenue_at_risk, request_type)
               VALUES (?, ?, ?, ?, ?, 'template', ?, ?)""",
            (member_id, flag_type, now_iso(), status, explanation, price * 12, request_type),
        )


@click.command("init-db")
@click.option("--empty", is_flag=True, help="Create the tables without demo data.")
def init_db_command(empty):
    """Delete all data and recreate the database."""
    init_db(with_demo_data=not empty)
    click.echo("Database ready" + (" (empty)." if empty else " with demo data."))


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
