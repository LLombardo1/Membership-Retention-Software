"""Builds tiny, hand-made gyms for the pattern and flagging tests. "Today" is always 2026-11-30."""

from datetime import date, timedelta

from backend import patterns
from backend.database import execute, get_connection

AS_OF = date(2026, 11, 30)


def day(days_ago):
    return AS_OF - timedelta(days=days_ago)


def add_member(member_id, plan="Basic Monthly", price=29, status="active", join_date=None):
    execute("INSERT INTO members (member_id, name, plan, monthly_price, status, join_date) VALUES (?, ?, ?, ?, ?, ?)",
            (member_id, f"Member {member_id}", plan, price, status, join_date))


def add_checkin(member_id, days_ago, time="07:00"):
    execute("INSERT INTO checkins (member_id, checkin_time) VALUES (?, ?)", (member_id, f"{day(days_ago)} {time}:00"))


def add_weeks(member_id, counts, weekdays=(0, 2, 4), time="07:00"):
    """counts: visits in each of the last 11 weeks, oldest first. Visits go on `weekdays` first (0 = Monday)."""
    for i, visits in enumerate(counts):
        weeks_ago = len(counts) - 1 - i
        days = [7 * weeks_ago + d for d in range(7)]
        days.sort(key=lambda d: day(d).weekday() not in weekdays)
        for days_ago in days[:visits]:
            add_checkin(member_id, days_ago, time)


def add_class(member_id, class_name, days_ago, status="Attended"):
    attended = 1 if status == "Attended" else 0
    execute("INSERT INTO class_bookings (member_id, class_name, class_time, attended, booking_status) "
            "VALUES (?, ?, ?, ?, ?)", (member_id, class_name, f"{day(days_ago)} 18:00:00", attended, status))


def add_purchase(member_id, item, amount, days_ago):
    execute("INSERT INTO purchases (member_id, item, amount, purchase_date) VALUES (?, ?, ?, ?)",
            (member_id, item, amount, f"{day(days_ago)} 00:00:00"))


def add_declined(member_id, days_ago, item="Basic Monthly", amount=29):
    execute("INSERT INTO declined_payments (member_id, item, amount, payment_date) VALUES (?, ?, ?, ?)",
            (member_id, item, amount, f"{day(days_ago)} 00:00:00"))


def add_anchor(weeks=14):
    """A canceled member whose check-ins set "today" to AS_OF and give the gym `weeks` of history."""
    add_member("ANCHOR", status="inactive")
    add_checkin("ANCHOR", 0, "12:00")
    add_checkin("ANCHOR", weeks * 7 - 1, "12:00")


def build():
    """Build every profile. Returns an open connection (close it when done)."""
    conn = get_connection()
    patterns.build_profiles(conn)
    return conn


def profile(member_id):
    conn = build()
    result = patterns.get_profile(conn, member_id)
    conn.close()
    return result


STEADY = [3] * 11                      # 3 visits a week, every week
DECLINING = [3] * 8 + [1, 1, 0]        # 3 a week, then about 0.7 a week
