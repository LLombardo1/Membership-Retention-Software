from backend import auth, database, queries
from backend.database import execute, fetch_value

ALL_TABLES = ["users", "members", "checkins", "class_bookings", "purchases", "member_profiles",
              "profile_history", "flags", "flag_history", "imports", "plan_prices", "column_mappings", "audit_log",
              "declined_payments", "app_settings"]


def count(table):
    return fetch_value(f"SELECT COUNT(*) FROM {table}")


def test_every_table_is_created(empty_db):
    tables = database.run_query("SELECT name FROM sqlite_master WHERE type = 'table'")["name"].tolist()
    for table in ALL_TABLES:
        assert table in tables


def test_new_database_has_demo_and_test_logins(empty_db):
    assert count("users") == 4
    assert auth.check_login("Staff(Demo)", "123")["role"] == "Staff"
    assert auth.check_login("Owner(Demo)", "123")["role"] == "Owner"
    assert count("members") == 0
    assert count("flags") == 0
    assert count("checkins") == 0


def test_running_setup_twice_duplicates_nothing(empty_db):
    database.create_tables()
    auth.create_default_users()
    assert count("users") == 4


def test_database_path_comes_from_env(empty_db):
    assert database.get_db_path() == str(empty_db)
    assert empty_db.exists()


def test_delete_all_data_keeps_users(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Test Member')")
    execute("INSERT INTO flags (member_id, flag_type) VALUES ('M1', 'declining_regular')")
    database.delete_all_data()
    assert count("members") == 0
    assert count("flags") == 0
    assert count("users") == 4


def test_reset_all_data_clears_every_table_and_default_users_can_be_restored(empty_db):
    execute("INSERT INTO members (member_id, name) VALUES ('M1', 'Test Member')")
    execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', '2026-11-01 09:00')")
    execute("INSERT INTO class_bookings (member_id) VALUES ('M1')")
    execute("INSERT INTO purchases (member_id) VALUES ('M1')")
    execute("INSERT INTO declined_payments (member_id) VALUES ('M1')")
    execute("INSERT INTO member_profiles (member_id) VALUES ('M1')")
    execute("INSERT INTO profile_history (member_id) VALUES ('M1')")
    execute("INSERT INTO flags (member_id, flag_type) VALUES ('M1', 'declining_regular')")
    execute("INSERT INTO flag_history (flag_id) VALUES (1)")
    execute("INSERT INTO imports DEFAULT VALUES")
    execute("INSERT INTO plan_prices (plan, monthly_price) VALUES ('Basic', 29)")
    execute("INSERT INTO column_mappings (header_signature, record_type, mapping_json) VALUES ('h', 'members', '{}')")
    execute("INSERT INTO app_settings (key, value) VALUES ('gym_name', 'Test Gym')")
    execute("INSERT INTO audit_log (action) VALUES ('test')")

    database.reset_all_data()
    assert all(count(table) == 0 for table in ALL_TABLES)

    database.create_tables()
    auth.create_default_users()
    assert count("users") == 2


def add_member(member_id, name):
    execute("INSERT INTO members (member_id, name) VALUES (?, ?)", (member_id, name))


def test_everything_works_on_an_empty_database(empty_db):
    assert queries.get_all_members().empty
    assert queries.get_member("M1") is None
    assert queries.get_recent_activity().empty
    assert queries.count_members() == 0
    assert queries.get_visits("M1").empty
    assert queries.get_classes("M1").empty
    assert queries.get_purchases("M1").empty


def test_member_tables_newest_first(empty_db):
    add_member("M1", "Test Member")
    execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', '2026-11-01 09:00'), "
            "('M1', '2026-11-03 09:00')")
    execute("INSERT INTO class_bookings (member_id, class_name, class_time, attended) VALUES "
            "('M1', 'Spin', '2026-11-02 18:00', 1)")
    execute("INSERT INTO purchases (member_id, item, amount, purchase_date) VALUES "
            "('M1', 'Protein Shake', 6, '2026-11-03 00:00:00')")
    assert list(queries.get_visits("M1")["Check-in"]) == ["2026-11-03 09:00", "2026-11-01 09:00"]
    assert list(queries.get_classes("M1")["Status"]) == ["Attended"]
    assert list(queries.get_purchases("M1")["Amount"]) == [6]


def test_staff_member_search_only_finds_their_members(empty_db):
    add_member("M1", "Ana")
    add_member("M2", "Ben")
    execute("INSERT INTO flags (member_id, flag_type, assigned_to) VALUES ('M1', 'gone_silent', 'staff')")
    assert list(queries.get_all_members()["name"]) == ["Ana", "Ben"]
    assert list(queries.get_all_members(assigned_to="staff")["name"]) == ["Ana"]


def test_log_action_shows_in_recent_activity(empty_db):
    queries.log_action("staff", "logged in")
    log = queries.get_recent_activity()
    assert list(log["action"]) == ["logged in"]
