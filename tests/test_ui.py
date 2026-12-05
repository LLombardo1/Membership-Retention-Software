"""Checks that the initial UI flows end to end: browser -> Flask route -> SQLite -> page."""

import pytest

from app.db import get_db
from tests.conftest import login


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


def test_start_page_sends_visitors_to_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_protected_page_requires_login(client):
    response = client.get("/staff/flags")
    assert response.status_code == 302
    assert "/login?next=/staff/flags" in response.headers["Location"]


def test_wrong_password_is_refused_and_logged(client, app):
    response = login(client, "staff", "wrong")
    assert b"Incorrect username or password" in response.data
    with app.app_context():
        row = get_db().execute("SELECT action FROM audit_log ORDER BY id DESC").fetchone()
    assert row["action"] == "login_failed"


def test_staff_login_lands_on_flags(client):
    response = login(client, "staff", "staff123")
    assert response.headers["Location"] == "/"
    page = client.get("/", follow_redirects=True)
    assert b"Flagged members" in page.data


def test_owner_login_lands_on_escalations(client):
    login(client, "owner", "owner123")
    page = client.get("/", follow_redirects=True)
    assert b"Escalated requests" in page.data


def test_login_follows_next_to_local_page_only(client):
    response = client.post("/login?next=/staff/members", data={"username": "staff", "password": "staff123"})
    assert response.headers["Location"] == "/staff/members"
    client.post("/logout")
    response = client.post("/login?next=//evil.example", data={"username": "staff", "password": "staff123"})
    assert response.headers["Location"] == "/"


@pytest.mark.parametrize("path, text", [
    ("/staff/flags", b"Flagged members"),
    ("/staff/flags/1", b"Why this member was flagged"),
    ("/staff/members", b"Members"),
    ("/staff/import", b"Import weekly data"),
])
def test_staff_pages_load(staff_client, path, text):
    response = staff_client.get(path)
    assert response.status_code == 200
    assert text in response.data


@pytest.mark.parametrize("path, text", [
    ("/owner/escalations", b"Escalated requests"),
    ("/owner/summary", b"Outcome summary"),
    ("/owner/audit", b"Audit log"),
    ("/staff/flags", b"Flagged members"),
])
def test_owner_pages_load(owner_client, path, text):
    response = owner_client.get(path)
    assert response.status_code == 200
    assert text in response.data


@pytest.mark.parametrize("path", ["/owner/escalations", "/owner/summary", "/owner/audit"])
def test_staff_cannot_open_owner_pages(staff_client, app, path):
    assert staff_client.get(path).status_code == 403
    with app.app_context():
        row = get_db().execute("SELECT action, detail FROM audit_log ORDER BY id DESC").fetchone()
    assert (row["action"], row["detail"]) == ("access_refused", path)


def test_flags_are_ranked_by_revenue_at_risk(staff_client):
    page = staff_client.get("/staff/flags").data.decode()
    # Alex Rivera is Premium ($948 at risk); Jordan Lee is Standard ($588 at risk).
    assert page.index("Alex Rivera") < page.index("Jordan Lee")


def test_dismissed_flags_are_hidden(staff_client, app):
    with app.app_context():
        db = get_db()
        db.execute("UPDATE flags SET status = 'Dismissed' WHERE member_id = 'M0002'")
        db.commit()
    assert b"Jordan Lee" not in staff_client.get("/staff/flags").data


def test_missing_flag_is_404(staff_client):
    assert staff_client.get("/staff/flags/999").status_code == 404


def test_placeholder_actions_redirect_back(staff_client):
    response = staff_client.post("/staff/flags/1/action", data={"action": "confirm"}, follow_redirects=True)
    assert b"not built yet" in response.data


def test_import_form_checks_input(staff_client):
    response = staff_client.post("/staff/import", data={"record_type": "members"}, follow_redirects=True)
    assert b"Choose a CSV file" in response.data


def test_logout(staff_client):
    staff_client.post("/logout")
    assert staff_client.get("/staff/flags").status_code == 302
