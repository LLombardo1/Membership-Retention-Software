import os

from streamlit.testing.v1 import AppTest

from backend import auth, flags, queries
from backend.database import execute, fetch_value

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER_PAGES = ["at_risk", "upload", "gym_setup"]
STAFF_PAGES = ["dashboard", "member_detail", "follow_ups", "help"]


def load(path, username=None, role=None, member=None):
    app = AppTest.from_file(os.path.join(ROOT, path), default_timeout=30)
    if username:
        app.session_state["username"], app.session_state["role"] = username, role
    if member:
        app.session_state["member_id"] = member
    return app.run()


def click(app, label):
    [b for b in app.button if b.label == label][-1].click().run()
    return app


def add_flagged_member():
    """Escalated and assigned to the staff login."""
    execute("INSERT INTO members (member_id, name, monthly_price) VALUES ('M1', 'Test (Member)', 39.5)")
    execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', '2026-11-30 09:00')")
    execute("INSERT INTO flags (member_id, flag_type, severity, reason, revenue_at_risk, status, assigned_to) "
            "VALUES ('M1', 'declining_regular', 'High', 'Visits dropped.', 474, 'Escalated', 'staff')")


def names(app):
    """The member names on the At-Risk rows."""
    return [m.value.split("**")[1] for m in app.markdown if m.value.startswith("**") and ":gray-badge[" in m.value]


def test_every_page_renders_for_both_roles(empty_db):
    for with_data in [False, True]:
        if with_data:
            add_flagged_member()
        for username, role, pages in [("owner", "Owner", OWNER_PAGES + STAFF_PAGES), ("staff", "Staff", STAFF_PAGES)]:
            for page in pages:
                app = load(f"pages/{page}.py", username, role, member="M1" if with_data else None)
                assert not app.exception and not app.error, (role, page)


def test_owner_dashboard(empty_db):
    add_flagged_member()
    app = load("pages/dashboard.py", "owner", "Owner")
    assert [m.label for m in app.metric] == ["Open Flags", "High", "Follow-ups Due", "Revenue at Risk / Year"]
    assert [m.value for m in app.metric] == ["1", "1", "0", "$474"]


def test_staff_dashboard_has_no_money(empty_db):
    add_flagged_member()
    app = load("pages/dashboard.py", "staff", "Staff")
    assert [m.label for m in app.metric] == ["Follow-ups Due", "High", "Contacted This Week", "Done This Week"]
    assert "$" not in " ".join([m.value for m in app.metric] + [m.value for m in app.markdown])


def test_staff_access(empty_db):
    add_flagged_member()
    execute("INSERT INTO members (member_id, name) VALUES ('M2', 'Someone Else')")
    for page in OWNER_PAGES:
        app = load(f"pages/{page}.py", "staff", "Staff")
        assert "Only the owner" in app.error[0].value and not app.title, page
        assert not [b for b in app.button if b.label in ("Run report", "Import files")]
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'blocked from owner page'") == 3
    app = load("pages/member_detail.py", "staff", "Staff", member="M2")
    assert "You can only open members with a follow-up assigned to you." in app.error[0].value
    app = load("pages/member_detail.py", "staff", "Staff")
    assert list(app.dataframe[0].value["Name"]) == ["Test (Member)"]


def test_staff_help_only_talks_about_staff_work(empty_db):
    app = load("pages/help.py", "staff", "Staff")
    text = " ".join([e.value for e in app.markdown] + [e.label for e in app.expander]).lower()
    for word in ["upload", "gym setup", "price", "key", "approve", "assign"]:
        assert word not in text, word
    assert "escalate" in text and "28 days" in text


def test_login_and_logout(empty_db):
    app = load("app.py")
    assert app.header[0].value == "Member Retention Advisor" and len(app.sidebar) == 0
    app.text_input[0].input("owner")
    app.text_input[1].input("wrong")
    app.button[0].click().run()
    assert app.error[0].value == "Wrong username or password."
    app.text_input[1].input("owner123")
    app.button[0].click().run()
    assert app.title[0].value == "Dashboard"
    click(app, "Log out")
    assert "username" not in app.session_state


def test_pages_ask_for_login(empty_db):
    assert load("pages/dashboard.py").warning[0].value == "Please log in"


def test_gym_name_is_the_sidebar_title(empty_db):
    assert load("app.py", "staff", "Staff").sidebar.title[0].value == "Member Retention Advisor"
    queries.set_setting("gym_name", "Iron Works Gym", "owner")
    assert load("app.py", "staff", "Staff").sidebar.title[0].value == "Iron Works Gym"


def test_pages_after_a_flagging_run(empty_db):
    from gym_builder import DECLINING, STEADY, add_anchor, add_class, add_member, add_weeks

    add_anchor()
    add_member("OK")
    add_weeks("OK", STEADY)
    add_member("DOWN", price=59)
    add_weeks("DOWN", DECLINING)
    add_class("DOWN", "Spin", 30)
    flags.run_all("owner")

    app = load("pages/at_risk.py", "owner", "Owner")
    assert names(app) == ["Member DOWN"]
    assert [m.value for m in app.metric] == ["1", "0", "1", "0", "3 → 0.7", app.metric[5].value, "$708/yr",
                                             "Not assigned"]
    app = load("pages/follow_ups.py", "owner", "Owner")
    assert app.tabs[0].label == "To do (1)"
    app = load("pages/member_detail.py", "owner", "Owner", member="DOWN")
    assert any("Went from about 3 to 0.7 visits a week." in text.value for text in app.markdown)


def test_run_report_from_at_risk(empty_db):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    app = load("pages/at_risk.py", "owner", "Owner")
    app.button(key="run_report").click().run()
    click(app, "Run")
    assert app.status[0].label == "Done: 1 members flagged"


def test_at_risk_pages_and_opens_a_member(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES " + ", ".join(f"('M{n}', 'Member {n:02}')" for n in range(20)))
    execute("INSERT INTO flags (member_id, flag_type, severity) VALUES "
            + ", ".join(f"('M{n}', 'gone_silent', 'High')" for n in range(20)))
    app = load("pages/at_risk.py", "owner", "Owner")
    assert len(names(app)) == 15
    [box for box in app.selectbox if box.label == "Page"][0].select(2).run()
    assert len(names(app)) == 5
    app.button(key="open_20").click().run()
    assert app.session_state["member_id"] == "M19"


def test_at_risk_filters(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana Ruiz'), ('M2', 'Ben Cho'), ('M3', 'Cal Diaz')")
    execute("INSERT INTO flags (member_id, flag_type, severity, assigned_to) VALUES "
            "('M1', 'gone_silent', 'High', 'staff'), ('M2', 'declining_regular', 'Medium', NULL), "
            "('M3', 'gone_silent', 'Low', NULL)")
    app = load("pages/at_risk.py", "owner", "Owner")
    [box for box in app.selectbox if box.label == "Flag type"][0].select("Gone silent").run()
    assert names(app) == ["Ana Ruiz", "Cal Diaz"]
    [box for box in app.selectbox if box.label == "Assigned staff"][0].select("Not assigned").run()
    assert names(app) == ["Cal Diaz"]
    app.text_input[0].input("nobody").run()
    assert names(app) == []


def test_member_search(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana Ruiz'), ('M2', 'Ben Cho')")
    app = load("pages/member_detail.py", "owner", "Owner")
    app.text_input[0].input("ben").run()
    assert list(app.dataframe[0].value["Name"]) == ["Ben Cho"]


def test_member_back_buttons(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana')")
    app = AppTest.from_file(os.path.join(ROOT, "pages/member_detail.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"], app.session_state["member_id"] = "owner", "Owner", "M1"
    app.session_state["back_to"] = ("pages/at_risk.py", "At-Risk Members")
    app.run()
    assert app.title[0].value == "Ana" and [b for b in app.button if b.label == "Back to At-Risk Members"]
    assert click(app, "All members").title[0].value == "Members"


def test_gym_setup_saves_gym_name_and_staff(empty_db):
    app = load("pages/gym_setup.py", "owner", "Owner")
    [box for box in app.text_input if box.label == "Gym name"][0].input("Iron Oak Fitness")
    click(app, "Save")
    assert queries.get_setting("gym_name") == "Iron Oak Fitness"
    [box for box in app.text_input if box.label == "New staff username"][0].input("sam")
    [box for box in app.text_input if box.label.startswith("Password")][0].input("password1")
    click(app, "Add staff account")
    assert auth.check_login("sam", "password1")["role"] == "Staff"


def test_gym_setup_clear_data(empty_db):
    add_flagged_member()
    app = load("pages/gym_setup.py", "owner", "Owner")
    app.checkbox[0].check().run()
    click(app, "Clear data")
    assert queries.count_members() == 0


def test_plan_price_file_needs_no_column_form(empty_db):
    path = os.path.join(ROOT, "tests", "test_files", "01_clubready", "plan_prices.csv")
    app = load("pages/upload.py", "owner", "Owner")
    app.file_uploader[0].set_value(("plan_prices.csv", open(path, "rb").read(), "text/csv")).run()
    assert not [s for s in app.subheader if s.value.startswith("Match the columns")]
    assert [b for b in app.button if b.label == "Import files"][0].disabled is False


def test_demo_button_replaces_the_data(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('OLD', 'Old Member')")
    app = load("pages/upload.py", "owner", "Owner")
    app.button(key="sample_01_clubready").click().run()
    assert app.status[0].label == "Done: ClubReady (Main build) loaded"
    assert fetch_value("SELECT COUNT(*) FROM members WHERE member_id = 'OLD'") == 0
    assert fetch_value("SELECT COUNT(*) FROM checkins") > 10000
