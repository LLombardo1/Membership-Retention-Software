from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from backend import auth, database

TEST_DB_KEY = Fernet.generate_key().decode()  # made fresh for every test run, never saved


@pytest.fixture
def empty_db(tmp_path, monkeypatch):
    """A brand-new database in a temp folder, with tables and the two login accounts."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("RETENTION_DB", str(path))
    database.create_tables()
    auth.create_default_users()
    return path


@pytest.fixture(autouse=True)
def never_call_gemini(monkeypatch):
    """No test may reach the real Gemini API, even if a real key is in .streamlit/secrets.toml."""
    import streamlit as st

    from backend import explain

    def blocked(*args, **kwargs):
        # pytest.fail can't be caught by explain's "except Exception", so the test really fails
        pytest.fail("A test tried to send a real request to Gemini")
    monkeypatch.setattr(explain.requests, "post", blocked)
    # Tests never see the real keys: they only get a throwaway database key (tests that need an AI key add a fake one)
    monkeypatch.setattr(st, "secrets", {"DB_KEY": TEST_DB_KEY})
    # ...and never really wait between Gemini requests: every sleep is just written down
    sleeps = []
    monkeypatch.setattr(explain, "time", SimpleNamespace(sleep=sleeps.append))
    # ...and never use the real data/saved_explanations.csv (tests that need one write their own)
    monkeypatch.setattr(explain, "SAVED_FILE", "no_saved_file_in_tests.csv")
    return sleeps
