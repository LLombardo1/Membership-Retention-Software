import sqlite3
from contextlib import closing
import pytest
import streamlit as st
from cryptography.fernet import Fernet
from backend import actions, auth, database
from csv_upload import upload
from page_helpers import setup_database

MEMBERS = "member_id,barcode,name,plan\nM1,0004821937,Ana Ruiz,Basic\n"
CHECKINS = "barcode,checkin_time\n0004821937,2026-11-01 08:00\n0004821937,2026-11-03 08:00\n"


def raw_dump(path):
    """Every value in every table, read with plain sqlite3 (no decrypt function)."""
    with closing(sqlite3.connect(path)) as conn:
        tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return " ".join(str(row) for table in tables for row in conn.execute(f"SELECT * FROM {table}"))


def test_raw_database_never_has_names_barcodes_or_notes(empty_db):
    upload(("m.csv", MEMBERS), ("c.csv", CHECKINS), user="owner")
    database.execute("INSERT INTO flags (member_id, flag_type, severity, status, assigned_to) "
                     "VALUES ('M1', 'declining_regular', 'High', 'New', 'staff')")
    with closing(database.get_connection()) as conn:
        actions.record(conn, 1, "staff", "Note only", "Said her knee hurts")
    raw = raw_dump(empty_db)
    assert "M1" in raw  # member_id stays plain: it's only an internal key
    for secret in ["Ana Ruiz", "0004821937", "knee hurts"]:
        assert secret not in raw


def test_app_still_shows_the_real_name(open_page):
    upload(("m.csv", MEMBERS), user="owner")
    assert open_page("pages/member_detail.py", "owner", "Owner", member="M1").title[0].value == "Ana Ruiz"


def test_a_bad_key_counts_as_missing(monkeypatch):
    monkeypatch.setitem(st.secrets, "DB_KEY", "not a real key")
    assert auth.get_db_key() is None


def test_missing_key_stops_the_app(open_page, monkeypatch):
    monkeypatch.delitem(st.secrets, "DB_KEY")
    app = open_page("app.py")
    assert [e.value for e in app.error] == [
        "Encryption key missing. Add DB_KEY to Streamlit Secrets (Cloud: app > Settings > Secrets; "
        "locally: .streamlit/secrets.toml)."]
    assert "Fernet.generate_key()" in app.code[0].value
    assert not app.text_input


def test_a_different_key_raises_instead_of_showing_gibberish(open_page, monkeypatch):
    upload(("m.csv", MEMBERS), user="owner")
    saved_name = database.fetch_value("SELECT name FROM members")
    assert auth.decrypt(saved_name) == "Ana Ruiz"
    monkeypatch.setitem(st.secrets, "DB_KEY", Fernet.generate_key().decode())
    with pytest.raises(RuntimeError, match="DB_KEY doesn't match this database"):
        auth.decrypt(saved_name)
    assert auth.decrypt("Plain Name") == "Plain Name"  # text saved before encryption still reads

    app = open_page("app.py")
    assert [e.value for e in app.error] == ["This database was saved with a different DB_KEY. Put the old key "
                                            "back in Secrets, or delete retention.db and load the data again."]
    assert not app.text_input


def test_passwords_are_stored_as_bcrypt_hashes(empty_db):
    for username, password in [("Staff(Demo)", "123"), ("Owner(Demo)", "123")]:
        stored = auth.get_user(username)["password_hash"]
        assert stored != password
        assert stored.startswith("$2")
        assert auth.check_password(password, stored)


def test_right_password_logs_in(empty_db):
    assert auth.check_login("Staff(Demo)", "123")["role"] == "Staff"
    assert auth.check_login("Owner(Demo)", "123")["role"] == "Owner"


def test_old_default_accounts_are_renamed_and_staff_assignments_are_kept(empty_db):
    database.execute("DELETE FROM users WHERE username IN ('Staff(Demo)', 'Owner(Demo)')")
    database.execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Test Member')")
    database.execute("INSERT INTO flags (member_id, flag_type, assigned_to) "
                     "VALUES ('M1', 'declining_regular', 'staff')")

    setup_database()

    assert auth.get_user("staff") is None and auth.get_user("owner") is None
    assert auth.check_login("Staff(Demo)", "123")["role"] == "Staff"
    assert auth.check_login("Owner(Demo)", "123")["role"] == "Owner"
    assert database.fetch_value("SELECT assigned_to FROM flags WHERE member_id = 'M1'") == "Staff(Demo)"


def test_wrong_password_or_unknown_user_fails(empty_db):
    assert auth.check_login("Staff(Demo)", "wrong") is None
    assert auth.check_login("Owner(Demo)", "wrong") is None
    assert auth.check_login("nobody", "123") is None
    assert auth.check_login("", "") is None
    assert auth.check_login("Staff(Demo)", "x" * 100) is None


def test_owner_can_add_staff_accounts(empty_db):
    assert auth.add_staff("Jo.Smith", "password1") is None
    assert auth.check_login("jo.smith", "password1")["role"] == "Staff"
    assert "already" in auth.add_staff("jo.smith", "password2")
    assert "8 to 72" in auth.add_staff("samuel", "short")
    assert "Usernames" in auth.add_staff("a b", "password1")
    assert set(auth.list_staff()) == {"Staff(Demo)", "jo.smith", "staff"}
