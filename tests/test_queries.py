from backend import queries
from backend.database import execute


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
    assert queries.get_all_members("ben", assigned_to="staff").empty


def test_search_with_special_characters(empty_db):
    add_member("M1", "Pat (Test)")
    for text in ["(", "[", ")", "*", "%", "_", "\\", "'"]:
        queries.get_all_members(text)
    assert len(queries.get_all_members("(")) == 1
    assert queries.get_all_members("%").empty


def test_log_action_shows_in_recent_activity(empty_db):
    queries.log_action("staff", "logged in")
    log = queries.get_recent_activity()
    assert list(log["action"]) == ["logged in"]
