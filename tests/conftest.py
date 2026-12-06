import pytest

from backend import auth, database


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
    # Tests never see the real key: they start with no secrets (tests that need a key set a fake one)
    monkeypatch.setattr(st, "secrets", {})
