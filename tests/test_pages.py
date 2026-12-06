import os

from streamlit.testing.v1 import AppTest

from backend.database import execute

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["dashboard", "upload", "at_risk", "member_detail", "owner_review", "owner_summary", "members", "settings",
         "help", "my_followups"]
OWNER_PAGES = [page for page in PAGES if page not in ("help", "my_followups")]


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
    app = load("pages/dashboard.py", "owner", "Owner")
    assert [metric.value for metric in app.metric] == ["0", "0", "0", "$0"] + ["0", "0", "0", "$0", "0", "0", "0", "0"]
    assert any("No members yet" in info.value for info in app.info)


def test_staff_only_get_their_follow_up_page_and_help(empty_db):
    for page in OWNER_PAGES:
        app = load(f"pages/{page}.py", "staff", "Staff")
        assert not app.exception, page
        assert "Only the owner" in app.error[0].value, page
        assert app.title == [], page
    for page in ["my_followups", "help"]:
        app = load(f"pages/{page}.py", "staff", "Staff")
        assert not app.exception and not app.error, page


def test_pages_ask_for_login(empty_db):
    app = load("pages/dashboard.py")
    assert app.warning[0].value == "Please log in"


def test_logged_out_shows_only_login_screen(empty_db):
    app = load("app.py")
    assert not app.exception
    assert app.title[0].value == "Member Retention Advisor"
    assert len(app.text_input) == 2
    assert len(app.sidebar) == 0


def test_each_role_starts_on_its_home_page(empty_db):
    assert load("app.py", "staff", "Staff").title[0].value == "My Follow-ups"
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

    app = load("pages/at_risk.py", "owner", "Owner")
    assert not app.exception
    assert app.tabs[0].label == "To do (1)"
    assert any(":orange-badge[Medium]" in text.value and "$708/yr" in text.value for text in app.markdown)

    app = load("pages/member_detail.py", "owner", "Owner", member="DOWN")
    assert not app.exception
    assert any("Went from about 3 to 0.7 visits a week." in text.value for text in app.markdown)

    app = load("pages/member_detail.py", "owner", "Owner", member="OK")
    assert not app.exception

    app = load("pages/settings.py", "owner", "Owner")
    assert not app.exception
    rerun = [button for button in app.button if button.label == "Re-run flagging"]
    assert rerun
    rerun[0].click().run()
    assert any("Flagging run: 0 new, 0 updated" in success.value for success in app.success)



def test_all_members_table_and_filters(empty_db):
    execute("INSERT INTO members (member_id, name, plan, monthly_price, status) VALUES "
            "('M1', 'Ana Ruiz', 'Basic', 29, 'active'), ('M2', 'Ben Cho', 'Premium', 59, 'active'), "
            "('M3', 'Cal Diaz', 'Basic', 29, 'inactive')")
    execute("INSERT INTO flags (member_id, flag_type, severity) VALUES ('M2', 'gone_silent', 'High')")
    app = load("pages/members.py", "owner", "Owner")
    assert not app.exception
    table = app.dataframe[0].value
    assert list(table["Name"]) == ["Ana Ruiz", "Ben Cho", "Cal Diaz"]
    assert list(table["At risk"].fillna("")) == ["", "High", ""]

    app.checkbox[0].check().run()  # At risk only
    assert list(app.dataframe[0].value["Name"]) == ["Ben Cho"]
    app.checkbox[0].uncheck().run()
    app.multiselect[0].select("Basic").run()
    app.text_input[0].input("cal").run()
    assert list(app.dataframe[0].value["Name"]) == ["Cal Diaz"]
    assert app.session_state["back_to"] == "pages/members.py"


def test_settings_gym_name_saves(empty_db):
    from backend import queries

    app = load("pages/settings.py", "owner", "Owner")
    assert [tab.label for tab in app.tabs] == ["Plans and prices", "Staff accounts", "Gym", "Flagging rules",
                                              "Column mappings"]
    gym = [box for box in app.text_input if box.label == "Gym name"][0]
    gym.input("Iron Oak Fitness")
    [button for button in app.button if button.label == "Save"][0].click().run()
    assert not app.exception
    assert queries.get_setting("gym_name") == "Iron Oak Fitness"
    assert app.success[0].value == "Gym details saved."



def test_settings_adds_a_staff_account(empty_db):
    from backend import auth

    app = load("pages/settings.py", "owner", "Owner")
    [box for box in app.text_input if box.label == "New staff username"][0].input("sam")
    [box for box in app.text_input if box.label.startswith("Password")][0].input("password1")
    [button for button in app.button if button.label == "Add staff account"][0].click().run()
    assert not app.exception
    assert app.success[0].value == "Added staff account sam."
    assert auth.check_login("sam", "password1")["role"] == "Staff"


def test_owner_review_assigns_everything_to_one_staff_member(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana'), ('M2', 'Ben')")
    execute("INSERT INTO flags (member_id, flag_type, severity) VALUES ('M1', 'gone_silent', 'High'), "
            "('M2', 'gone_silent', 'Low')")
    app = load("pages/owner_review.py", "owner", "Owner")
    assert not app.exception
    give = [button for button in app.button if button.label.startswith("Give all 2")][0]
    give.click().run()
    assert app.success[0].value == "Assigned 2 follow-ups to staff"
    assert list(app.dataframe[-1].value["To do"]) == [2]  # staff workload, the last table

    app = load("pages/my_followups.py", "staff", "Staff")
    assert app.tabs[0].label == "To do (2)"


def test_member_detail_back_button_returns_to_the_list(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Ana')")
    app = AppTest.from_file(os.path.join(ROOT, "pages/member_detail.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = "owner", "Owner"
    app.session_state["selected_member"] = "M1"
    app.session_state["back_to"] = "pages/members.py"
    app.run()
    assert [button for button in app.button if button.label == "Back to All Members"]


def test_menu_loads_for_both_roles(empty_db):
    app = load("app.py", "staff", "Staff")
    assert not app.exception
    app = load("app.py", "owner", "Owner")
    assert not app.exception
