import sqlite3

from backend import auth, database
from backend.database import execute, fetch_value

ALL_TABLES = ["users", "members", "checkins", "class_bookings", "purchases", "member_profiles",
              "profile_history", "flags", "flag_history", "imports", "plan_prices", "column_mappings", "audit_log",
              "declined_payments", "app_settings"]


def count(table):
    return fetch_value(f"SELECT COUNT(*) FROM {table}")


def test_every_table_is_created(empty_db):
    tables = database.run_query("SELECT name FROM sqlite_master WHERE type = 'table'")["name"].tolist()
    for table in ALL_TABLES:
        assert table in tables


def test_new_database_has_only_the_two_logins(empty_db):
    assert count("users") == 2
    assert count("members") == 0
    assert count("flags") == 0
    assert count("checkins") == 0


def test_running_setup_twice_duplicates_nothing(empty_db):
    database.create_tables()
    auth.create_default_users()
    assert count("users") == 2


def test_database_path_comes_from_env(empty_db):
    assert database.get_db_path() == str(empty_db)
    assert empty_db.exists()


def test_delete_all_data_keeps_users(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Test Member')")
    execute("INSERT INTO flags (member_id, flag_type) VALUES ('M1', 'declining_regular')")
    database.delete_all_data()
    assert count("members") == 0
    assert count("flags") == 0
    assert count("users") == 2


def test_old_database_gets_new_columns_and_tables(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE members (member_id TEXT PRIMARY KEY, name TEXT NOT NULL, plan TEXT)")
    old.execute("INSERT INTO members VALUES ('M1', 'Old Member', 'Basic Monthly')")
    old.commit()
    old.close()

    monkeypatch.setenv("RETENTION_DB", str(path))
    database.create_tables()

    conn = database.get_connection()
    columns = database.table_columns(conn, "members")
    conn.close()
    assert "barcode" in columns and "monthly_price" in columns
    assert fetch_value("SELECT name FROM members WHERE member_id = 'M1'") == "Old Member"
    assert fetch_value("SELECT COUNT(*) FROM plan_prices") == 0
