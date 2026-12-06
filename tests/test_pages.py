# test_pages.py
# Load real pages with Streamlit's AppTest against an empty temp database.

import os

from streamlit.testing.v1 import AppTest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(page, username=None, role=None):
    at = AppTest.from_file(os.path.join(ROOT, page), default_timeout=30)
    if username:
        at.session_state["username"] = username
        at.session_state["role"] = role
    return at.run()


def test_dashboard_loads_for_staff_with_empty_db(empty_db):
    at = load("pages/1_Dashboard.py", "staff", "Staff")
    assert not at.exception
    values = [m.value for m in at.metric]
    assert values == ["0", "$0", "0"]
    assert any("No members yet" in i.value for i in at.info)


def test_owner_summary_blocks_staff(empty_db):
    at = load("pages/5_Owner_Summary.py", "staff", "Staff")
    assert not at.exception
    assert "Only the owner" in at.error[0].value
    assert at.title == []  # the rest of the page never drew


def test_every_page_loads_on_empty_db(empty_db):
    # 0_Login.py is skipped here: it only runs through app.py (see the login tests below)
    pages = ["app.py"] + sorted("pages/" + p for p in os.listdir(os.path.join(ROOT, "pages"))
                                if p.endswith(".py") and p != "0_Login.py")
    for page in pages:
        at = load(page, "owner", "Owner")
        assert not at.exception, page


def test_pages_ask_for_login(empty_db):
    at = load("pages/1_Dashboard.py")
    assert at.warning[0].value == "Please log in"


def test_login_form(empty_db):
    at = load("app.py")
    at.text_input[0].input("owner")
    at.text_input[1].input("wrong")
    at.button[0].click().run()
    assert at.error[0].value == "Wrong username or password."
    assert "username" not in at.session_state

    at.text_input[1].input("owner123")
    at.button[0].click().run()
    assert at.session_state["role"] == "Owner"
    # After logging in, the app opens on the Dashboard
    assert at.title[0].value == "Dashboard"


def test_logged_out_shows_only_login_screen(empty_db):
    at = load("app.py")
    assert not at.exception
    assert at.title[0].value == "Member Retention Advisor"
    assert len(at.text_input) == 2  # username + password
    assert len(at.sidebar) == 0  # no sidebar menu or logout button


def test_logged_in_starts_on_dashboard(empty_db):
    at = load("app.py", "staff", "Staff")
    assert not at.exception
    assert at.title[0].value == "Dashboard"


def test_logout_returns_to_login_screen(empty_db):
    at = load("app.py", "staff", "Staff")
    at.sidebar.button[0].click().run()  # Logout
    assert "username" not in at.session_state
    assert at.title[0].value == "Member Retention Advisor"


def test_pages_load_with_one_member(empty_db):
    # Test-only rows in the temp database, so the non-empty code paths run too
    import db
    conn = db.get_connection()
    conn.execute("INSERT INTO members (member_id, name, monthly_price) VALUES ('M1', 'Test (Member)', 39.5)")
    conn.execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', '2026-11-30 09:00')")
    conn.execute("INSERT INTO flags (member_id, flag_type, reason, revenue_at_risk, status) "
                 "VALUES ('M1', 'declining_regular', 'Visits dropped.', 474, 'Escalated')")
    conn.commit()
    conn.close()

    for page in ["pages/1_Dashboard.py", "pages/3_At_Risk_Members.py", "pages/4_Member_Detail.py",
                 "pages/5_Owner_Summary.py", "pages/6_Members.py"]:
        at = AppTest.from_file(os.path.join(ROOT, page), default_timeout=30)
        at.session_state["username"] = "owner"
        at.session_state["role"] = "Owner"
        at.session_state["selected_member"] = "M1"
        at.run()
        assert not at.exception, page

    at = load("pages/1_Dashboard.py", "owner", "Owner")
    assert [m.value for m in at.metric] == ["1", "$474", "1"]
