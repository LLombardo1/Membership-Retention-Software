import os
from backend import auth, flags, queries
from backend.database import execute, fetch_value

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER_PAGES = ["at_risk", "upload", "gym_setup"]
STAFF_PAGES = ["dashboard", "member_detail", "follow_ups", "help"]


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
    """Get member names shown in the risk list."""
    return [m.value.split("**")[1] for m in app.markdown if m.value.startswith("**") and ":gray-badge[" in m.value]


def test_every_page_renders_for_both_roles(open_page):
    for with_data in [False, True]:
        if with_data:
            add_flagged_member()
        for username, role, pages in [("owner", "Owner", OWNER_PAGES + STAFF_PAGES), ("staff", "Staff", STAFF_PAGES)]:
            for page in pages:
                app = open_page(f"pages/{page}.py", username, role, member="M1" if with_data else None)
                assert not app.exception and not app.error, (role, page)


def test_owner_dashboard(open_page):
    add_flagged_member()
    app = open_page("pages/dashboard.py", "owner", "Owner")
    assert [m.label for m in app.metric] == ["Open Flags", "High", "Follow-ups Due", "Revenue at Risk / Year"]
    assert [m.value for m in app.metric] == ["1", "1", "0", "$474"]


def test_staff_dashboard_has_no_money(open_page):
    add_flagged_member()
    app = open_page("pages/dashboard.py", "staff", "Staff")
    assert [m.label for m in app.metric] == ["Follow-ups Due", "High", "Contacted This Week", "Done This Week"]
    assert "$" not in " ".join([m.value for m in app.metric] + [m.value for m in app.markdown])


def test_staff_access(open_page):
    add_flagged_member()
    execute("INSERT INTO members (member_id, name) VALUES ('M2', 'Someone Else')")
    for page in OWNER_PAGES:
        app = open_page(f"pages/{page}.py", "staff", "Staff")
        assert "Only the owner" in app.error[0].value and not app.title, page
        assert not [b for b in app.button if b.label in ("Run report", "Import files")]
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'blocked from owner page'") == 3
    app = open_page("pages/member_detail.py", "staff", "Staff", member="M2")
    assert "You can only open members with a follow-up assigned to you." in app.error[0].value
    app = open_page("pages/member_detail.py", "staff", "Staff")
    assert list(app.dataframe[0].value["Name"]) == ["Test (Member)"]


def test_staff_help_only_talks_about_staff_work(open_page):
    app = open_page("pages/help.py", "staff", "Staff")
    text = " ".join([e.value for e in app.markdown] + [e.label for e in app.expander]).lower()
    for word in ["upload", "gym setup", "price", "key", "approve", "assign"]:
        assert word not in text, word
    assert "escalate" in text and "28 days" in text


def test_login_and_logout(open_page):
    app = open_page("app.py")
    assert app.header[0].value == "Member Retention Advisor" and len(app.sidebar) == 0
    app.text_input[0].input("Owner(Demo)")
    app.text_input[1].input("wrong")
    app.button[0].click().run()
    assert app.error[0].value == "Wrong username or password."
    app.text_input[1].input("123")
    app.button[0].click().run()
    assert app.title[0].value == "Dashboard"
    click(app, "Log out")
    assert "username" not in app.session_state


def test_demo_login_buttons(open_page):
    for label, username, role in [
        ("Log in as Owner (Demo)", "Owner(Demo)", "Owner"),
        ("Log in as Staff (Demo)", "Staff(Demo)", "Staff"),
    ]:
        app = open_page("pages/login.py")
        [button for button in app.button if button.label == label][0].click().run()
        assert app.session_state["username"] == username
        assert app.session_state["role"] == role

def test_login_shows_reset_notice(open_page):
    message = "Everything was cleared. Sign in with the default owner or staff account."
    app = open_page("pages/login.py")
    app.session_state["reset_notice"] = message
    app.run()
    assert app.info[0].value == message
    assert "reset_notice" not in app.session_state


def test_pages_ask_for_login(open_page):
    assert open_page("pages/dashboard.py").warning[0].value == "Please log in"


def test_gym_name_is_the_sidebar_title(open_page):
    assert open_page("app.py", "staff", "Staff").sidebar.title[0].value == "Member Retention Advisor"
    queries.set_setting("gym_name", "Iron Works Gym", "owner")
    assert open_page("app.py", "staff", "Staff").sidebar.title[0].value == "Iron Works Gym"


def test_pages_after_a_flagging_run(open_page):
    from gym_builder import DECLINING, STEADY, add_anchor, add_class, add_member, add_weeks

    add_anchor()
    add_member("OK")
    add_weeks("OK", STEADY)
    add_member("DOWN", price=59)
    add_weeks("DOWN", DECLINING)
    add_class("DOWN", "Spin", 30)
    flags.run_all("owner")

    app = open_page("pages/at_risk.py", "owner", "Owner")
    assert names(app) == ["Member DOWN"]
    assert [m.value for m in app.metric] == ["1", "0", "1", "0", "3 → 0.7", app.metric[5].value, "$708/yr",
                                             "Not assigned"]
    app = open_page("pages/follow_ups.py", "owner", "Owner")
    assert [button.label for button in app.button if button.label == "To do (1)"]
    app = open_page("pages/member_detail.py", "owner", "Owner", member="DOWN")
    assert any("Went from about 3 to 0.7 visits a week." in text.value for text in app.markdown)


def test_run_report_from_at_risk(open_page):
    from gym_builder import DECLINING, add_anchor, add_member, add_weeks

    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    app = open_page("pages/at_risk.py", "owner", "Owner")
    app.button(key="run_report").click().run()
    click(app, "Run")
    assert app.status[0].label == "Done: 1 members flagged"


def test_at_risk_pages_and_opens_a_member(open_page):
    execute("INSERT INTO members (member_id, name) VALUES " + ", ".join(f"('M{n}', 'Member {n:02}')" for n in range(20)))
    execute("INSERT INTO flags (member_id, flag_type, severity) VALUES "
            + ", ".join(f"('M{n}', 'gone_silent', 'High')" for n in range(20)))
    app = open_page("pages/at_risk.py", "owner", "Owner")
    assert len(names(app)) == 15
    [box for box in app.selectbox if box.label == "Page"][0].select(2).run()
    assert len(names(app)) == 5
    app.button(key="open_20").click().run()
    assert app.session_state["member_id"] == "M19"


def test_at_risk_filters(open_page):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana Ruiz'), ('M2', 'Ben Cho'), ('M3', 'Cal Diaz')")
    execute("INSERT INTO flags (member_id, flag_type, severity, assigned_to) VALUES "
            "('M1', 'gone_silent', 'High', 'staff'), ('M2', 'declining_regular', 'Medium', NULL), "
            "('M3', 'gone_silent', 'Low', NULL)")
    app = open_page("pages/at_risk.py", "owner", "Owner")
    [box for box in app.selectbox if box.label == "Flag type"][0].select("Gone silent").run()
    assert names(app) == ["Ana Ruiz", "Cal Diaz"]
    [box for box in app.selectbox if box.label == "Assigned staff"][0].select("Not assigned").run()
    assert names(app) == ["Cal Diaz"]
    app.text_input[0].input("nobody").run()
    assert names(app) == []


def test_assign_from_at_risk_saves_selected_staff(open_page):
    add_flagged_member()
    execute("UPDATE flags SET assigned_to = NULL WHERE member_id = 'M1'")
    app = open_page("pages/at_risk.py", "owner", "Owner")
    [button for button in app.button if button.label == "Assign staff"][0].click().run()
    [box for box in app.selectbox if box.label == "Staff member"][0].select("Staff(Demo)").run()
    [button for button in app.button if button.label == "Save assignment"][0].click().run()
    assert fetch_value("SELECT assigned_to FROM flags WHERE member_id = 'M1'") == "Staff(Demo)"


def test_member_search(open_page):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana Ruiz'), ('M2', 'Ben Cho')")
    app = open_page("pages/member_detail.py", "owner", "Owner")
    app.text_input[0].input("ben").run()
    assert list(app.dataframe[0].value["Name"]) == ["Ben Cho"]


def test_member_back_buttons(open_page):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana')")
    app = open_page("pages/member_detail.py", "owner", "Owner", member="M1")
    app.session_state["back_to"] = ("pages/at_risk.py", "At-Risk Members")
    app.run()
    assert app.title[0].value == "Ana" and [b for b in app.button if b.label == "Back to At-Risk Members"]
    assert click(app, "All members").title[0].value == "Members"


def test_gym_setup_saves_gym_name_and_staff(open_page):
    app = open_page("pages/gym_setup.py", "owner", "Owner")
    [box for box in app.text_input if box.label == "Gym name"][0].input("Iron Oak Fitness")
    click(app, "Save")
    assert queries.get_setting("gym_name") == "Iron Oak Fitness"
    [box for box in app.text_input if box.label == "New staff username"][0].input("sam")
    [box for box in app.text_input if box.label.startswith("Password")][0].input("password1")
    click(app, "Add staff account")
    assert auth.check_login("sam", "password1")["role"] == "Staff"


def test_gym_setup_resets_everything(open_page):
    add_flagged_member()
    queries.set_setting("gym_name", "Test Gym", "owner")
    auth.add_staff("sam", "password1")
    execute("INSERT INTO plan_prices (plan, monthly_price) VALUES ('Basic', 29)")
    execute("INSERT INTO column_mappings (header_signature, record_type, mapping_json) VALUES ('h', 'members', '{}')")
    queries.log_action("owner", "test")
    app = open_page("pages/gym_setup.py", "owner", "Owner")
    app.checkbox[0].check().run()
    click(app, "Reset everything")
    assert queries.count_members() == 0
    assert queries.get_setting("gym_name") == ""
    assert auth.check_login("sam", "password1") is None
    assert auth.check_login("Owner(Demo)", "123")["role"] == "Owner"
    assert fetch_value("SELECT COUNT(*) FROM plan_prices") == 0
    assert fetch_value("SELECT COUNT(*) FROM column_mappings") == 0
    assert fetch_value("SELECT COUNT(*) FROM audit_log") == 0
    assert app.session_state["reset_notice"] == "Everything was cleared. Sign in with the default owner or staff account."
    assert "username" not in app.session_state


def test_plan_price_file_needs_no_column_form(open_page):
    path = os.path.join(ROOT, "tests", "test_files", "01_clubready", "plan_prices.csv")
    app = open_page("pages/upload.py", "owner", "Owner")
    app.file_uploader[0].set_value(("plan_prices.csv", open(path, "rb").read(), "text/csv")).run()
    assert not [s for s in app.subheader if s.value.startswith("Match the columns")]
    assert [b for b in app.button if b.label == "Import files"][0].disabled is False


def test_demo_button_replaces_the_data(open_page):
    execute("INSERT INTO members (member_id, name) VALUES ('OLD', 'Old Member')")
    app = open_page("pages/upload.py", "owner", "Owner")
    app.button(key="sample_01_clubready").click().run()
    assert app.status[0].label == "Done: ClubReady (Main build) loaded"
    assert fetch_value("SELECT COUNT(*) FROM members WHERE member_id = 'OLD'") == 0
    assert fetch_value("SELECT COUNT(*) FROM checkins") > 10000
