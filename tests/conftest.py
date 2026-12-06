# conftest.py
# Shared test setup: every test gets its own empty database in a temp folder.

import pytest

import db


@pytest.fixture
def empty_db(tmp_path, monkeypatch):
    """Point RETENTION_DB at a fresh temp file and create the tables."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("RETENTION_DB", str(path))
    db.init_db()
    return path
