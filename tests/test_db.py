# test_db.py
# Tests for db.py and auth.py.

import db
from auth import check_login, check_password
from common import STATUSES

ALL_TABLES = ["users", "members", "checkins", "class_bookings", "purchases",
              "member_profiles", "profile_history", "flags", "flag_history",
              "imports", "audit_log", "column_mappings"]


def count(table):
    conn = db.get_connection()
    n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    conn.close()
    return n


def add_member(member_id, name):
    """Insert one member directly (test data only, lives in the temp database)."""
    conn = db.get_connection()
    conn.execute("INSERT INTO members (member_id, name, plan, monthly_price) VALUES (?, ?, ?, ?)",
                 (member_id, name, "Basic", 40))
    conn.commit()
    conn.close()


def add_flag(member_id, revenue, status="New"):
    conn = db.get_connection()
    conn.execute(
        "INSERT INTO flags (member_id, flag_type, reason, explanation_source, revenue_at_risk, status) "
        "VALUES (?, 'declining_regular', 'Visits dropped.', 'template', ?, ?)",
        (member_id, revenue, status),
    )
    conn.commit()
    conn.close()


# ---------- init_db ----------

def test_init_db_creates_every_table(empty_db):
    conn = db.get_connection()
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    conn.close()
    names = [r["name"] for r in rows]
    for table in ALL_TABLES:
        assert table in names


def test_init_db_only_adds_two_users(empty_db):
    assert count("users") == 2
    assert count("members") == 0
    assert count("flags") == 0
    assert count("checkins") == 0


def test_init_db_twice_duplicates_nothing(empty_db):
    db.init_db()
    db.init_db()
    assert count("users") == 2
    assert count("members") == 0


def test_database_path_comes_from_env(empty_db):
    assert db.get_db_path() == str(empty_db)
    assert empty_db.exists()


# ---------- passwords and login ----------

def test_passwords_are_bcrypt_hashes(empty_db):
    for username, password in [("staff", "staff123"), ("owner", "owner123")]:
        user = db.get_user(username)
        assert user["password_hash"] != password
        assert user["password_hash"].startswith("$2")  # bcrypt prefix
        assert check_password(password, user["password_hash"])


def test_check_login_right_password(empty_db):
    assert check_login("staff", "staff123")["role"] == "Staff"
    assert check_login("owner", "owner123")["role"] == "Owner"


def test_check_login_wrong_password_or_unknown_user(empty_db):
    assert check_login("staff", "wrong") is None
    assert check_login("owner", "staff123") is None
    assert check_login("nobody", "staff123") is None
    assert check_login("staff", "x" * 100) is None  # too long for bcrypt, must not crash


# ---------- helpers on an empty database ----------

def test_helpers_work_on_empty_database(empty_db):
    assert db.get_flagged_members(STATUSES).empty
    assert db.get_flagged_members([]).empty
    assert db.get_all_members().empty
    assert db.get_member("M1") is None
    assert db.get_weekly_visits("M1").empty
    assert db.get_escalated().empty
    assert db.get_recent_activity().empty
    assert db.count_members() == 0
    assert db.get_outcome_counts() == {"Re-engaged": 0, "Canceled": 0}
    assert db.get_dashboard_numbers() == {
        "members_flagged": 0, "revenue_at_risk": 0,
        "new_flags_this_week": 0, "total_members": 0,
    }


def test_search_with_special_characters_does_not_crash(empty_db):
    add_member("M1", "Pat (Test)")
    for text in ["(", "[", ")", "*", "%", "_", "\\", "'"]:
        db.get_all_members(text)  # must not raise
    assert len(db.get_all_members("(")) == 1
    assert db.get_all_members("%").empty  # % is a normal character, not a wildcard


def test_log_action_shows_in_recent_activity(empty_db):
    db.log_action("staff", "logged in")
    log = db.get_recent_activity()
    assert len(log) == 1
    assert log.iloc[0]["action"] == "logged in"


# ---------- with a little test data ----------

def test_flagged_members_sorted_by_revenue(empty_db):
    add_member("M1", "Test Member")
    add_flag("M1", 100)
    add_flag("M1", 900)
    add_flag("M1", 500)
    df = db.get_flagged_members(STATUSES)
    assert list(df["revenue_at_risk"]) == [900, 500, 100]


def test_flagged_members_status_filter(empty_db):
    add_member("M1", "Test Member")
    add_flag("M1", 100, status="New")
    add_flag("M1", 200, status="Dismissed")
    df = db.get_flagged_members(["New"])
    assert list(df["status"]) == ["New"]


def test_weekly_visits_counts_checkins(empty_db):
    add_member("M1", "Test Member")
    conn = db.get_connection()
    for t in ["2026-11-30 09:00", "2026-11-29 09:00", "2026-11-20 09:00"]:
        conn.execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', ?)", (t,))
    conn.commit()
    conn.close()
    visits = db.get_weekly_visits("M1", weeks=8)
    assert len(visits) == 8
    assert list(visits["Visits"])[-2:] == [1, 2]  # newest week last
    assert visits["Visits"].sum() == 3


def test_reset_db_keeps_users(empty_db):
    add_member("M1", "Test Member")
    add_flag("M1", 100)
    db.reset_db()
    assert count("members") == 0
    assert count("flags") == 0
    assert count("users") == 2
