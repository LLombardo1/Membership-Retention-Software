"""Names, barcodes and notes are encrypted in the database (DB_KEY), and the app still works with them."""

import io
import os
import sqlite3
from contextlib import closing

import pytest
import streamlit as st
from cryptography.fernet import Fernet
from streamlit.testing.v1 import AppTest

from backend import actions, auth, csv_import, csv_reader, database

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


def test_app_still_shows_the_real_name(empty_db):
    upload(("m.csv", MEMBERS))
    app = AppTest.from_file(os.path.join(ROOT, "pages/member_detail.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"], app.session_state["member_id"] = "owner", "Owner", "M1"
    app.run()
    assert not app.exception
    assert app.title[0].value == "Ana Ruiz"


def test_reimport_still_finds_duplicates_and_barcodes(empty_db):
    upload(("m.csv", MEMBERS), ("c.csv", CHECKINS))
    result = upload(("m.csv", MEMBERS), ("c.csv", CHECKINS))
    assert database.fetch_value("SELECT COUNT(*) FROM members") == 1
    assert database.fetch_value("SELECT COUNT(*) FROM checkins") == 2  # check-ins found M1 from the barcode
    assert list(result["summary"]["Already imported"]) == [1, 2]  # the member and both check-ins
    assert list(result["summary"]["Records added"]) == [0, 0]


def test_a_bad_key_counts_as_missing(monkeypatch):
    monkeypatch.setitem(st.secrets, "DB_KEY", "not a real key")
    assert auth.get_db_key() is None


def test_missing_key_stops_the_app(empty_db, monkeypatch):
    monkeypatch.delitem(st.secrets, "DB_KEY")
    app = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=30).run()
    assert [e.value for e in app.error] == [
        "Encryption key missing. Add DB_KEY to Streamlit Secrets (Streamlit Cloud: your app > Settings > Secrets; "
        "locally: .streamlit/secrets.toml)."]
    assert "Fernet.generate_key()" in app.code[0].value
    assert not app.text_input  # no login form


def test_a_different_key_raises_instead_of_showing_gibberish(empty_db, monkeypatch):
    upload(("m.csv", MEMBERS))
    saved_name = database.fetch_value("SELECT name FROM members")
    assert auth.decrypt(saved_name) == "Ana Ruiz"
    monkeypatch.setitem(st.secrets, "DB_KEY", Fernet.generate_key().decode())  # a new key
    with pytest.raises(RuntimeError, match="DB_KEY doesn't match this database"):
        auth.decrypt(saved_name)
    assert auth.decrypt("Plain Name") == "Plain Name"  # text saved before encryption still reads

    app = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=30).run()
    assert [e.value for e in app.error] == ["This database was saved with a different DB_KEY. Put the old key "
                                            "back in Secrets, or delete retention.db and load the data again."]
    assert not app.text_input  # no login form
