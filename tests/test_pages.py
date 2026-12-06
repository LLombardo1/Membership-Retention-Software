import os

from streamlit.testing.v1 import AppTest

from backend.database import execute

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["dashboard", "upload", "at_risk", "member_detail", "owner_summary", "members", "settings", "help"]


def load(path, username=None, role=None, member=None):
    app = AppTest.from_file(os.path.join(ROOT, path), default_timeout=30)
    if username:
        app.session_state["username"] = username
        app.session_state["role"] = role
    if member:
        app.session_state["selected_member"] = member
    return app.run()


def test_every_page_loads_on_empty_database(empty_db):
    for page in PAGES:
        app = load(f"pages/{page}.py", "owner", "Owner")
        assert not app.exception, page


def test_every_page_loads_with_data(empty_db):
    execute("INSERT INTO members (member_id, name, monthly_price) VALUES ('M1', 'Test (Member)', 39.5)")
    execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', '2026-11-30 09:00')")
    execute("INSERT INTO flags (member_id, flag_type, reason, revenue_at_risk, status) "
            "VALUES ('M1', 'declining_regular', 'Visits dropped.', 474, 'Escalated')")
    for page in PAGES:
        app = load(f"pages/{page}.py", "owner", "Owner", member="M1")
        assert not app.exception, page

    app = load("pages/dashboard.py", "owner", "Owner")
    # To do, Followed up, Waiting on owner, Revenue at risk, Re-engaged, Canceled, Dismissed, New this week
    assert [metric.value for metric in app.metric][-8:] == ["0", "0", "1", "$474", "0", "0", "0", "1"]


def test_dashboard_on_empty_database(empty_db):
    app = load("pages/dashboard.py", "staff", "Staff")
    assert [metric.value for metric in app.metric] == ["0", "0", "0", "$0"] + ["0", "0", "0", "$0", "0", "0", "0", "0"]
    assert any("No members yet" in info.value for info in app.info)


def test_owner_summary_blocks_staff(empty_db):
    app = load("pages/owner_summary.py", "staff", "Staff")
    assert "Only the owner" in app.error[0].value
    assert app.title == []


def test_pages_ask_for_login(empty_db):
    app = load("pages/dashboard.py")
    assert app.warning[0].value == "Please log in"


def test_logged_out_shows_only_login_screen(empty_db):
    app = load("app.py")
    assert not app.exception
    assert app.title[0].value == "Member Retention Advisor"
    assert len(app.text_input) == 2
    assert len(app.sidebar) == 0


def test_logged_in_starts_on_dashboard(empty_db):
    app = load("app.py", "staff", "Staff")
    assert app.title[0].value == "Dashboard"


def test_login_form(empty_db):
    app = load("app.py")
    app.text_input[0].input("owner")
    app.text_input[1].input("wrong")
    app.button[0].click().run()
    assert app.error[0].value == "Wrong username or password."
    assert "username" not in app.session_state

    app.text_input[1].input("owner123")
    app.button[0].click().run()
    assert app.session_state["role"] == "Owner"
    assert app.title[0].value == "Dashboard"


def test_logout_returns_to_login_screen(empty_db):
    app = load("app.py", "staff", "Staff")
    app.sidebar.button[0].click().run()
    assert "username" not in app.session_state
    assert app.title[0].value == "Member Retention Advisor"


def test_pages_after_a_flagging_run(empty_db):
    from backend import flags
    from gym_builder import DECLINING, STEADY, add_anchor, add_class, add_member, add_weeks

    add_anchor()
    add_member("OK")
    add_weeks("OK", STEADY)
    add_member("DOWN", price=59)
    add_weeks("DOWN", DECLINING)
    add_class("DOWN", "Spin", 30)
    flags.run_all("owner")

    app = load("pages/at_risk.py", "staff", "Staff")
    assert not app.exception
    assert app.tabs[0].label == "To do (1)"
    assert any(":orange-badge[Medium]" in text.value and "$708/yr" in text.value for text in app.markdown)

    app = load("pages/member_detail.py", "staff", "Staff", member="DOWN")
    assert not app.exception
    assert any("Went from about 3 to 0.7 visits a week." in text.value for text in app.markdown)

    app = load("pages/member_detail.py", "staff", "Staff", member="OK")
    assert not app.exception

    app = load("pages/settings.py", "owner", "Owner")
    assert not app.exception
    rerun = [button for button in app.button if button.label == "Re-run flagging"]
    assert rerun
    rerun[0].click().run()
    assert any("Flagging run: 0 new, 0 updated" in success.value for success in app.success)

    app = load("pages/settings.py", "staff", "Staff")
    assert not [button for button in app.button if button.label == "Re-run flagging"]
