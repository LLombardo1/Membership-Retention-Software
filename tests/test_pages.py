import os

from streamlit.testing.v1 import AppTest

from backend.database import execute, fetch_value

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["dashboard", "at_risk", "member_detail", "follow_ups", "upload", "gym_setup", "help"]
OWNER_PAGES = ["at_risk", "upload", "gym_setup"]
STAFF_PAGES = [page for page in PAGES if page not in OWNER_PAGES]


def load(path, username=None, role=None, member=None):
    app = AppTest.from_file(os.path.join(ROOT, path), default_timeout=30)
    if username:
        app.session_state["username"] = username
        app.session_state["role"] = role
    if member:
        app.session_state["member_id"] = member
    return app.run()


def add_flagged_member():
    """One member with an escalated flag assigned to the staff login."""
    execute("INSERT INTO members (member_id, name, monthly_price) VALUES ('M1', 'Test (Member)', 39.5)")
    execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', '2026-11-30 09:00')")
    execute("INSERT INTO flags (member_id, flag_type, severity, reason, revenue_at_risk, status, assigned_to) "
            "VALUES ('M1', 'declining_regular', 'High', 'Visits dropped.', 474, 'Escalated', 'staff')")


def test_every_page_renders_on_an_empty_database_for_both_roles(empty_db):
    for username, role, pages in [("owner", "Owner", PAGES), ("staff", "Staff", STAFF_PAGES)]:
        for page in pages:
            app = load(f"pages/{page}.py", username, role)
            assert not app.exception, (role, page)
            assert not app.error, (role, page)


def test_every_page_renders_with_data_for_both_roles(empty_db):
    add_flagged_member()
    for username, role, pages in [("owner", "Owner", PAGES), ("staff", "Staff", STAFF_PAGES)]:
        for page in pages:
            app = load(f"pages/{page}.py", username, role, member="M1")
            assert not app.exception, (role, page)
            assert not app.error, (role, page)


def test_dashboard_cards(empty_db):
    app = load("pages/dashboard.py", "owner", "Owner")
    assert app.title[0].value == "Dashboard"
    assert [metric.label for metric in app.metric] == ["Open Flags", "High", "Follow-ups Due",
                                                       "Membership Revenue / Month", "Revenue at Risk / Year"]
    assert [metric.value for metric in app.metric] == ["0", "0", "0", "$0", "$0"]
    assert any("No members yet. Upload CSVs to get started." in info.value for info in app.info)

    add_flagged_member()
    app = load("pages/dashboard.py", "owner", "Owner")
    assert [metric.value for metric in app.metric] == ["1", "1", "0", "$39.50", "$474"]
    plans = app.dataframe[-1].value
    assert list(plans["Active members"]) == [1] and list(plans["Revenue at risk / year"]) == [474]
    app = load("pages/dashboard.py", "staff", "Staff")
    assert [metric.label for metric in app.metric] == ["Follow-ups Due", "High", "Contacted This Week",
                                                       "Done This Week"]
    assert not app.selectbox  # no staff filter for staff
    assert "$" not in " ".join([m.value for m in app.metric] + [m.value for m in app.markdown])  # no money for staff


def test_dashboard_money_by_month(empty_db):
    execute("INSERT INTO members (member_id, name, plan, status) VALUES ('M1', 'A', 'Basic', 'active'), "
            "('M2', 'B', 'Basic', 'inactive')")
    execute("INSERT INTO plan_prices (plan, monthly_price) VALUES ('Basic', 29)")
    execute("INSERT INTO purchases (member_id, item, amount, purchase_date) VALUES "
            "('M1', 'Basic', 29, '2026-10-01'), ('M1', 'Protein Shake', 5, '2026-10-03'), "
            "('M1', 'Basic', 29, '2026-11-01')")
    app = load("pages/dashboard.py", "owner", "Owner")
    assert not app.exception
    months = app.dataframe[0].value
    assert list(months["Month"]) == ["2026-10", "2026-11"]
    assert list(months["Memberships"]) == [29, 29] and list(months["Other sales"]) == [5, 0]
    assert app.metric[3].value == "$29"  # the inactive member isn't counted


def test_staff_cant_open_owner_pages_directly(empty_db):
    """Typing an owner page's address still hits the page's own role check."""
    for page in OWNER_PAGES:
        app = load(f"pages/{page}.py", "staff", "Staff")
        assert not app.exception, page
        assert "Only the owner" in app.error[0].value, page
        assert app.title == [], page
    from backend.database import fetch_value
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'blocked from owner page'") == len(OWNER_PAGES)


def test_staff_can_only_open_their_own_members(empty_db):
    add_flagged_member()
    execute("INSERT INTO members (member_id, name) VALUES ('M2', 'Someone Else')")
    app = load("pages/member_detail.py", "staff", "Staff", member="M2")
    assert "You can only open members with a follow-up assigned to you." in app.error[0].value
    app = load("pages/member_detail.py", "staff", "Staff")  # the search only lists their members
    assert list(app.dataframe[0].value["Name"]) == ["Test (Member)"]


def test_staff_help_only_talks_about_staff_work(empty_db):
    app = load("pages/help.py", "staff", "Staff")
    text = " ".join(e.value for kind in ["markdown", "caption", "title"] for e in getattr(app, kind)).lower()
    text += " ".join(expander.label.lower() for expander in app.expander)
    for word in ["upload", "gym setup", "settings", "price", "api", "key", "approve", "assign"]:
        assert word not in text, word
    assert "questions? ask the owner." in text
    assert "escalate" in text and "28 days" in text

    app = load("pages/help.py", "owner", "Owner")
    owner_text = " ".join(e.value for e in app.markdown).lower()
    assert "upload csvs" in owner_text and "plan prices" in owner_text and "activity log" in owner_text


def test_pages_ask_for_login(empty_db):
    app = load("pages/dashboard.py")
    assert app.warning[0].value == "Please log in"


def test_logged_out_shows_only_login_screen(empty_db):
    app = load("app.py")
    assert not app.exception
    assert app.header[0].value == "Member Retention Advisor"
    assert len(app.text_input) == 2
    assert len(app.sidebar) == 0


def test_both_roles_start_on_the_dashboard(empty_db):
    assert load("app.py", "staff", "Staff").title[0].value == "Dashboard"
    assert load("app.py", "owner", "Owner").title[0].value == "Dashboard"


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


def test_sidebar_shows_who_is_logged_in_and_logs_out(empty_db):
    app = load("app.py", "staff", "Staff")
    assert app.sidebar.caption[0].value == "Logged in as staff (Staff)"
    app.sidebar.button[0].click().run()
    assert "username" not in app.session_state
    assert app.header[0].value == "Member Retention Advisor"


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

    app = load("pages/at_risk.py", "owner", "Owner")
    assert not app.exception
    assert [metric.value for metric in app.metric] == ["1", "0", "1", "0"]  # Open, High, Medium, Low
    assert names(app) == ["Member DOWN"]
    text = " ".join(m.value for m in app.markdown)
    assert "**3 → 0.7**" in text and "a week (down)" in text
    assert "**$708/yr**" in text and "without a visit" in text

    app = load("pages/follow_ups.py", "owner", "Owner")
    assert app.title[0].value == "Follow-ups"
    assert app.tabs[0].label == "To do (1)"
    assert any(":gray-badge[Medium]" in text.value and "$708/yr" in text.value for text in app.markdown)

    app = load("pages/member_detail.py", "owner", "Owner", member="DOWN")
    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["Overview", "Visits", "Classes", "Purchases", "History"]
    assert any("Went from about 3 to 0.7 visits a week." in text.value for text in app.markdown)
    assert app.metric[1].value == "3 -> 0.7"

    app = load("pages/member_detail.py", "owner", "Owner", member="OK")
    assert not app.exception

    # Re-running from At-Risk Members (Run report; no key, so AI is off): nothing new, the same flag stays
    app = load("pages/at_risk.py", "owner", "Owner")
    app.button(key="run_report").click().run()
    [b for b in app.button if b.label == "Run"][0].click().run()
    assert not app.exception
    assert app.status[0].label == "Done: 1 members flagged"
    assert [b.label for b in app.button if b.label == "Re-run flagging"] == []  # gone from Gym Setup


def names(app):
    """The member names on the At-Risk rows, in order."""
    return [m.value.split("**")[1] for m in app.markdown if m.value.startswith("**") and ":gray-badge[" in m.value]


def test_at_risk_opens_a_member_and_pages(empty_db):
    rows = ", ".join(f"('M{n}', 'Member {n:02}')" for n in range(20))
    execute(f"INSERT INTO members (member_id, name) VALUES {rows}")
    execute("INSERT INTO flags (member_id, flag_type, severity) VALUES "
            + ", ".join(f"('M{n}', 'gone_silent', 'High')" for n in range(20)))
    app = load("pages/at_risk.py", "owner", "Owner")
    assert len(names(app)) == 15
    [box for box in app.selectbox if box.label == "Page"][0].select(2).run()
    assert len(names(app)) == 5
    app.button(key="open_20").click().run()
    assert app.session_state["member_id"] == "M19"


def test_gym_name_is_the_sidebar_title(empty_db):
    from backend import queries

    queries.set_setting("gym_name", "Iron Works Gym", "owner")
    app = load("app.py", "owner", "Owner")
    assert not app.exception
    assert app.sidebar.title[0].value == "Iron Works Gym"
    assert app.sidebar.title[0].value == "Iron Works Gym"


def test_at_risk_filters(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana Ruiz'), ('M2', 'Ben Cho'), ('M3', 'Cal Diaz')")
    execute("INSERT INTO flags (member_id, flag_type, severity, assigned_to) VALUES "
            "('M1', 'gone_silent', 'High', 'staff'), ('M2', 'declining_regular', 'Medium', NULL), "
            "('M3', 'gone_silent', 'Low', NULL)")
    app = load("pages/at_risk.py", "owner", "Owner")
    assert names(app) == ["Ana Ruiz", "Ben Cho", "Cal Diaz"]
    [box for box in app.selectbox if box.label == "Flag type"][0].select("Gone silent").run()
    assert names(app) == ["Ana Ruiz", "Cal Diaz"]
    [box for box in app.selectbox if box.label == "Assigned staff"][0].select("Not assigned").run()
    assert names(app) == ["Cal Diaz"]
    app.text_input[0].input("nobody").run()
    assert names(app) == []
    assert any("No open flags match these filters." in info.value for info in app.info)


def test_member_search_when_nobody_is_picked(empty_db):
    execute("INSERT INTO members (member_id, name, plan, status) VALUES ('M1', 'Ana Ruiz', 'Basic', 'active'), "
            "('M2', 'Ben Cho', 'Premium', 'active')")
    app = load("pages/member_detail.py", "owner", "Owner")
    assert app.title[0].value == "Members"
    assert list(app.dataframe[0].value["Name"]) == ["Ana Ruiz", "Ben Cho"]
    app.text_input[0].input("ben").run()
    assert list(app.dataframe[0].value["Name"]) == ["Ben Cho"]


def test_gym_setup_gym_name_saves(empty_db):
    from backend import queries

    app = load("pages/gym_setup.py", "owner", "Owner")
    assert [tab.label for tab in app.tabs] == ["Plan prices", "Staff accounts", "Gym", "Column mappings",
                                              "Activity log"]
    [box for box in app.text_input if box.label == "Gym name"][0].input("Iron Oak Fitness")
    [button for button in app.button if button.label == "Save"][-1].click().run()  # the Gym tab's Save
    assert not app.exception
    assert queries.get_setting("gym_name") == "Iron Oak Fitness"
    assert app.toast[0].value == "Gym details saved."


def test_gym_setup_adds_a_staff_account(empty_db):
    from backend import auth

    app = load("pages/gym_setup.py", "owner", "Owner")
    [box for box in app.text_input if box.label == "New staff username"][0].input("sam")
    [box for box in app.text_input if box.label.startswith("Password")][0].input("password1")
    [button for button in app.button if button.label == "Add staff account"][0].click().run()
    assert not app.exception
    assert app.toast[0].value == "Added staff account sam."
    assert auth.check_login("sam", "password1")["role"] == "Staff"


def test_gym_setup_activity_log_and_clear_data(empty_db):
    from backend import queries

    add_flagged_member()
    queries.log_action("owner", "logged in")
    app = load("pages/gym_setup.py", "owner", "Owner")
    assert "logged in" in list(app.dataframe[-1].value["Action"])
    app.checkbox[0].check().run()
    [button for button in app.button if button.label == "Clear data"][0].click().run()
    assert queries.count_members() == 0
    assert app.toast[0].value == "All member data was deleted."


def test_member_detail_back_button_returns_to_the_list(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana')")
    app = AppTest.from_file(os.path.join(ROOT, "pages/member_detail.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.session_state["member_id"] = "M1"
    app.session_state["back_to"] = ("pages/at_risk.py", "At-Risk Members")
    app.run()
    assert [button for button in app.button if button.label == "Back to At-Risk Members"]
    assert app.title[0].value == "Ana"
    [button for button in app.button if button.label == "All members"][0].click().run()
    assert app.title[0].value == "Members"  # back to the member list


def test_menu_loads_for_both_roles(empty_db):
    app = load("app.py", "staff", "Staff")
    assert not app.exception
    app = load("app.py", "owner", "Owner")
    assert not app.exception
    assert app.sidebar.title[0].value == "Member Retention Advisor"  # no gym name saved yet


def test_plan_price_file_alone_shows_no_column_form(empty_db):
    """plan_prices.csv is a "Plan price list": no "Match the columns" form for it, and it can be imported."""
    path = os.path.join(ROOT, "tests", "test_files", "01_clubready", "plan_prices.csv")
    app = AppTest.from_file(os.path.join(ROOT, "pages/upload.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.run()
    with open(path, "rb") as file:
        app.file_uploader[0].set_value(("plan_prices.csv", file.read(), "text/csv")).run()
    assert not app.exception
    assert not [s for s in app.subheader if s.value.startswith("Match the columns")]
    assert [b for b in app.button if b.label == "Import files"][0].disabled is False


def test_staff_never_see_upload_or_run_report(empty_db):
    """Upload and At-Risk (the two pages with Run report) are owner only, and not in the staff menu."""
    for page in ["pages/upload.py", "pages/at_risk.py"]:
        app = load(page, "staff", "Staff")
        assert "Only the owner can view this page." in [e.value for e in app.error]
        assert not [b for b in app.button if b.label in ("Run report", "Import files")]
    app = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "staff", "Staff"
    app.run()
    assert not [b for b in app.button if b.label == "Run report"]


def test_demo_button_loads_a_sample_gym(empty_db):
    """The ClubReady (Main build) button clears the data and imports every month of the sample files."""
    execute("INSERT INTO members (member_id, name) VALUES ('OLD', 'Old Member')")
    app = load("pages/upload.py", "owner", "Owner")
    app.button(key="sample_01_clubready").click().run()
    assert not app.exception and not app.error
    assert app.status[0].label == "Done: ClubReady (Main build) loaded"
    assert fetch_value("SELECT COUNT(*) FROM members WHERE member_id = 'OLD'") == 0  # replaced
    assert fetch_value("SELECT COUNT(*) FROM checkins") > 10000
    assert fetch_value("SELECT COUNT(*) FROM flags") == 0  # the report is still its own button
    assert app.button(key="run_report")
