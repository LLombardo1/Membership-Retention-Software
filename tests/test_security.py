import io
import sqlite3
from contextlib import closing

import pytest
import streamlit as st
from cryptography.fernet import Fernet

from backend import actions, auth, csv_import, csv_reader, database

MEMBERS = "member_id,barcode,name,plan\nM1,0004821937,Ana Ruiz,Basic\n"
CHECKINS = "barcode,checkin_time\n0004821937,2026-11-01 08:00\n0004821937,2026-11-03 08:00\n"


def upload(*files):
    prepared = [csv_reader.prepare_file(name, io.StringIO(text)) for name, text in files]
    return csv_import.import_files(prepared, "owner")


def raw_dump(path):
    """Every value in every table, read with plain sqlite3 (no decrypt function)."""
    conn = sqlite3.connect(path)
    tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    text = " ".join(str(row) for table in tables for row in conn.execute(f"SELECT * FROM {table}"))
    conn.close()
    return text


def test_raw_database_never_has_names_barcodes_or_notes(empty_db):
    upload(("m.csv", MEMBERS), ("c.csv", CHECKINS))
    database.execute("INSERT INTO flags (member_id, flag_type, severity, status, assigned_to) "
                     "VALUES ('M1', 'declining_regular', 'High', 'New', 'staff')")
    with closing(database.get_connection()) as conn:
        actions.record(conn, 1, "staff", "Note only", "Said her knee hurts")
    raw = raw_dump(empty_db)
    assert "M1" in raw  # member_id stays plain: it's only an internal key
    for secret in ["Ana Ruiz", "0004821937", "knee hurts"]:
        assert secret not in raw


def test_app_still_shows_the_real_name(open_page):
    upload(("m.csv", MEMBERS))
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
    upload(("m.csv", MEMBERS))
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
    for username, password in [("staff", "staff123"), ("owner", "owner123")]:
        stored = auth.get_user(username)["password_hash"]
        assert stored != password
        assert stored.startswith("$2")
        assert auth.check_password(password, stored)


def test_right_password_logs_in(empty_db):
    assert auth.check_login("staff", "staff123")["role"] == "Staff"
    assert auth.check_login("owner", "owner123")["role"] == "Owner"


def test_wrong_password_or_unknown_user_fails(empty_db):
    assert auth.check_login("staff", "wrong") is None
    assert auth.check_login("owner", "staff123") is None
    assert auth.check_login("nobody", "staff123") is None
    assert auth.check_login("", "") is None
    assert auth.check_login("staff", "x" * 100) is None


def test_owner_can_add_staff_accounts(empty_db):
    assert auth.add_staff("Jo.Smith", "password1") is None
    assert auth.check_login("jo.smith", "password1")["role"] == "Staff"
    assert "already" in auth.add_staff("jo.smith", "password2")
    assert "8 to 72" in auth.add_staff("samuel", "short")
    assert "Usernames" in auth.add_staff("a b", "password1")
    assert auth.list_staff() == ["jo.smith", "staff"]
