import os
from types import SimpleNamespace

import pytest
import streamlit as st
from cryptography.fernet import Fernet
from streamlit.testing.v1 import AppTest

from backend import auth, database, explain

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB_KEY = Fernet.generate_key().decode()
TEST_USERS = [("staff", auth.hash_password("staff123"), "Staff"),
              ("owner", auth.hash_password("owner123"), "Owner")]


@pytest.fixture
def empty_db(tmp_path, monkeypatch):
    """A new database with demo accounts and short test-only usernames."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("RETENTION_DB", str(path))
    database.create_tables()
    auth.create_default_users()
    for username, password_hash, role in TEST_USERS:
        database.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                         (username, password_hash, role))
    return path


@pytest.fixture
def open_page(empty_db):
    """open_page("pages/dashboard.py", "owner", "Owner", member="M1") runs a page as that user."""
    def load(path, username=None, role=None, member=None, timeout=30):
        app = AppTest.from_file(os.path.join(ROOT, path), default_timeout=timeout)
        if username:
            app.session_state["username"], app.session_state["role"] = username, role
        if member:
            app.session_state["member_id"] = member
        return app.run()
    return load


@pytest.fixture(autouse=True)
def never_call_gemini(monkeypatch):
    """Blocks the real Gemini API and the real keys. Returns the list of sleeps between requests."""
    def blocked(*args, **kwargs):
        pytest.fail("A test tried to send a real request to Gemini")  # can't be caught by "except Exception"
    monkeypatch.setattr(explain.requests, "post", blocked)
    monkeypatch.setattr(st, "secrets", {"DB_KEY": TEST_DB_KEY})
    sleeps = []
    monkeypatch.setattr(explain, "time", SimpleNamespace(sleep=sleeps.append))
    return sleeps
