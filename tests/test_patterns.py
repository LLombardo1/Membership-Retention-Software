from contextlib import closing
from backend import patterns
from backend.database import fetch_value
from gym_builder import (DECLINING, STEADY, add_anchor, add_checkin, add_class, add_declined, add_member,
                         add_purchase, add_weeks, build, profile)


def test_baseline_and_recent_visits(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", DECLINING)
    p = profile("M1")
    assert p["as_of"] == "2026-11-30"
    assert p["baseline_visits_per_week"] == 3.0
    assert p["recent_visits_per_week"] == round(2 / 3, 2)
    assert p["visits_last_week"] == 0
    assert p["weekly_counts"] == DECLINING
    assert p["total_checkins"] == 26


def test_usual_days_time_window_and_consistency(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", STEADY, weekdays=(0, 2, 4), time="07:10")  # Mon, Wed, Fri mornings
    add_checkin("M1", 30, "13:00")  # one lunchtime visit in the baseline
    p = profile("M1")
    assert p["usual_days"] == "Mon, Wed, Fri"
    assert p["usual_hour"] == round(7 + 10 / 60, 2)
    assert p["usual_time_window"] == "6-8 AM"
    assert p["time_consistency"] == round(24 / 25, 2)
    assert p["recent_usual_day_hits"] == 9
    assert p["days_per_week_pattern"] >= 3


def test_time_window_across_noon():
    assert patterns.time_window(12) == "11 AM-1 PM"
    assert patterns.time_window(18.4) == "5-7 PM"


def test_checkins_without_a_time_dont_set_a_usual_hour(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", STEADY, time="00:00")
    p = profile("M1")
    assert p["usual_days"] is not None
    assert p["usual_hour"] is None and p["time_consistency"] is None


def test_trend(empty_db):
    add_anchor()
    for member_id, counts in [("UP", [1] * 5 + [1, 2, 3, 4, 5, 6]), ("DOWN", [6] * 5 + [6, 5, 4, 3, 2, 1]),
                              ("FLAT", STEADY)]:
        add_member(member_id)
        add_weeks(member_id, counts, weekdays=range(7))
    with closing(build()) as conn:
        trends = {m: patterns.get_profile(conn, m)["trend"] for m in ["UP", "DOWN", "FLAT"]}
    assert trends == {"UP": "rising", "DOWN": "falling", "FLAT": "steady"}


def test_gaps_and_days_since_last_visit(empty_db):
    add_anchor()
    add_member("M1")
    for days_ago in [70, 60, 40, 39, 5]:
        add_checkin("M1", days_ago)
    p = profile("M1")
    assert p["days_since_last_visit"] == 5
    assert p["current_gap_days"] == p["days_since_last_visit"]
    assert p["longest_gap_days"] == 20  # 60 -> 40 days ago


def test_classes_favorite_regular_and_attendance(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", STEADY)
    for days_ago in [30, 37, 44, 51]:
        add_class("M1", "Spin", days_ago)
    add_class("M1", "Yoga", 60)
    add_class("M1", "Spin", 3, "No Show")
    add_class("M1", "Spin", 10, "Late Cancel")
    add_class("M1", "Spin", 17, "Cancelled")  # cancelled in time: not a miss
    p = profile("M1")
    assert p["favorite_class"] == "Spin"
    assert p["regular_class"] == "Spin"
    assert p["attended_regular_class_recent"] == 0
    assert (p["no_shows_recent"], p["late_cancels_recent"]) == (1, 1)
    assert p["attendance_rate"] == round(5 / 7, 2)
    assert (p["classes_attended_baseline"], p["classes_attended_recent"]) == (5, 0)


def test_purchases_skip_dues_and_find_a_recurring_item(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", STEADY)
    for days_ago in [25, 32, 39, 46]:
        add_purchase("M1", "Protein Shake", 7, days_ago)
    add_purchase("M1", "Basic Monthly", 29, 30)  # membership dues are not a purchase
    add_purchase("M1", "Personal Training - Single Session", 70, 5)
    p = profile("M1")
    assert p["recurring_purchase"] == "Protein Shake"
    assert p["purchases_baseline"] == 4 and p["purchases_recent"] == 1
    assert p["spend_baseline_per_month"] == round(28 * 30.4 / 56, 2)
    assert p["spend_recent_per_month"] == round(70 * 30.4 / 21, 2)
    assert p["top_purchase_category"] == "smoothie-food"
    assert p["last_purchase_date"] == "2026-11-25"


def test_membership_details(empty_db):
    add_anchor()
    add_member("M1", plan="Basic Monthly", price=None)
    add_member("M2", plan="10 Class Pack", price=0, join_date="2026-01-05")
    add_weeks("M1", STEADY)
    add_declined("M1", 3)
    add_declined("M1", 45)
    from backend.prices import set_plan_price
    set_plan_price("Basic Monthly", 29, "owner")
    with closing(build()) as conn:
        m1, m2 = patterns.get_profile(conn, "M1"), patterns.get_profile(conn, "M2")
    assert (m1["monthly_price"], m1["is_recurring"], m1["join_date_source"]) == (29, 1, "first check-in")
    assert m1["declined_payments_30d"] == 1
    assert (m2["is_recurring"], m2["join_date"], m2["join_date_source"]) == (0, "2026-01-05", "members file")


def test_missing_data_is_null_not_zero(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", STEADY)
    p = profile("M1")
    for field in ["classes_attended_baseline", "favorite_class", "attendance_rate", "purchases_baseline",
                  "spend_baseline_per_month", "declined_payments_30d"]:
        assert p[field] is None, field


def test_new_member_has_no_baseline(empty_db):
    add_anchor()
    add_member("NEW")
    add_checkin("NEW", 20)
    add_checkin("NEW", 3)
    p = profile("NEW")
    assert p["baseline_visits_per_week"] is None
    assert (p["tenure_days"], p["visits_first_14_days"], p["join_date_source"]) == (20, 1, "first check-in")


def test_each_run_adds_history_and_updates_profiles(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", STEADY)
    build().close()
    build().close()
    assert fetch_value("SELECT COUNT(*) FROM member_profiles") == 2
    assert fetch_value("SELECT COUNT(*) FROM profile_history WHERE member_id = 'M1'") == 2


def test_no_checkins_builds_nothing(empty_db):
    add_member("M1")
    with closing(build()) as conn:
        assert patterns.build_profiles(conn) == {"members": 0, "as_of": None, "weeks": 0}
