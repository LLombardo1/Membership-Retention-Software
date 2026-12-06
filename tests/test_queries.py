from backend import queries
from backend.database import execute
from page_helpers import STATUSES


def add_member(member_id, name):
    execute("INSERT INTO members (member_id, name) VALUES (?, ?)", (member_id, name))


def add_flag(member_id, revenue, status="New"):
    execute("INSERT INTO flags (member_id, flag_type, reason, revenue_at_risk, status) "
            "VALUES (?, 'declining_regular', 'Visits dropped.', ?, ?)", (member_id, revenue, status))


def test_everything_works_on_an_empty_database(empty_db):
    assert queries.get_flagged_members(STATUSES).empty
    assert queries.get_flagged_members([]).empty
    assert queries.get_all_members().empty
    assert queries.get_member("M1") is None
    assert queries.get_weekly_visits("M1").empty
    assert queries.get_escalated().empty
    assert queries.get_recent_activity().empty
    assert queries.count_members() == 0
    assert queries.get_outcome_counts() == {"Re-engaged": 0, "Canceled": 0}
    assert queries.get_dashboard_numbers() == {
        "members_flagged": 0, "revenue_at_risk": 0, "new_flags_this_week": 0, "total_members": 0,
    }


def test_search_with_special_characters(empty_db):
    add_member("M1", "Pat (Test)")
    for text in ["(", "[", ")", "*", "%", "_", "\\", "'"]:
        queries.get_all_members(text)
    assert len(queries.get_all_members("(")) == 1
    assert queries.get_all_members("%").empty


def test_flagged_members_sorted_by_revenue(empty_db):
    add_member("M1", "Test Member")
    for revenue in [100, 900, 500]:
        add_flag("M1", revenue)
    assert list(queries.get_flagged_members(STATUSES)["revenue_at_risk"]) == [900, 500, 100]


def test_flagged_members_status_filter(empty_db):
    add_member("M1", "Test Member")
    add_flag("M1", 100, status="New")
    add_flag("M1", 200, status="Dismissed")
    assert list(queries.get_flagged_members(["New"])["status"]) == ["New"]


def test_weekly_visits(empty_db):
    add_member("M1", "Test Member")
    for time in ["2026-11-30 09:00", "2026-11-29 09:00", "2026-11-20 09:00"]:
        execute("INSERT INTO checkins (member_id, checkin_time) VALUES ('M1', ?)", (time,))
    visits = queries.get_weekly_visits("M1")
    assert len(visits) == 8
    assert list(visits["Visits"])[-2:] == [1, 2]
    assert visits["Visits"].sum() == 3


def test_log_action_shows_in_recent_activity(empty_db):
    queries.log_action("staff", "logged in")
    log = queries.get_recent_activity()
    assert list(log["action"]) == ["logged in"]
