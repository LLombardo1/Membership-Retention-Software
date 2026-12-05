import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    # Each test gets its own fresh database with the demo data.
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite")})


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password})


@pytest.fixture
def staff_client(client):
    login(client, "staff", "staff123")
    return client


@pytest.fixture
def owner_client(client):
    login(client, "owner", "owner123")
    return client
