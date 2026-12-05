# Basic tests to make sure the pages load and the login works.
# Run with: python -m pytest

import os
import sys
import tempfile

import pytest

# use a separate test database so the real one doesn't get touched
os.environ["DATABASE"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app, init_db


@pytest.fixture
def client():
    app.config["TESTING"] = True
    init_db()  # start with a fresh database every test
    return app.test_client()


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=True)


def test_home_redirects_to_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_login_page_loads(client):
    response = client.get("/login")
    assert b"Log In" in response.data


def test_wrong_password(client):
    response = login(client, "staff", "wrongpassword")
    assert b"Wrong username or password" in response.data


def test_staff_login(client):
    response = login(client, "staff", "staff123")
    assert b"At-Risk Members" in response.data


def test_pages_need_login(client):
    for page in ["/flags", "/members", "/import", "/flags/1"]:
        response = client.get(page)
        assert response.status_code == 302


def test_staff_pages_load(client):
    login(client, "staff", "staff123")
    for page in ["/flags", "/flags/1", "/members", "/import"]:
        response = client.get(page)
        assert response.status_code == 200


def test_staff_cannot_see_owner_pages(client):
    login(client, "staff", "staff123")
    for page in ["/escalations", "/summary", "/audit"]:
        response = client.get(page)
        assert response.status_code == 403


def test_owner_pages_load(client):
    login(client, "owner", "owner123")
    for page in ["/escalations", "/summary", "/audit", "/flags"]:
        response = client.get(page)
        assert response.status_code == 200


def test_flags_sorted_by_revenue(client):
    login(client, "staff", "staff123")
    page = client.get("/flags").data.decode()
    # Alex is Premium ($948) and Jordan is Standard ($588), so Alex should be first
    assert page.index("Alex Rivera") < page.index("Jordan Lee")


def test_logins_go_in_audit_log(client):
    login(client, "staff", "staff123")
    client.get("/logout")
    login(client, "owner", "owner123")
    page = client.get("/audit").data.decode()
    assert "logged in" in page
    assert "logged out" in page


def test_missing_flag_gives_404(client):
    login(client, "staff", "staff123")
    assert client.get("/flags/999").status_code == 404


def test_logout(client):
    login(client, "staff", "staff123")
    client.get("/logout")
    assert client.get("/flags").status_code == 302
