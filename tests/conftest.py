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
