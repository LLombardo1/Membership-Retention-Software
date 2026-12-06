"""
C3 Pattern Builder: what is normal for each member, worked out from their own history.

as_of ("today") = the date of the newest check-in, so older uploads still work.
Recent window = the last 3 weeks. Baseline = the 8 weeks before that.
A field is None (NULL) when the data it needs wasn't uploaded. Nothing is guessed.
"""

import json
import math
import statistics
from collections import Counter
from datetime import datetime

import pandas as pd

WEEKS_NEEDED = 11  # 8 baseline weeks + 3 recent weeks
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
CATEGORIES = {"PT session": ["training", "pt ", "session", "coach"],
              "smoothie-food": ["shake", "smoothie", "protein", "bar", "water", "drink", "snack", "pre-workout"],
              "retail": ["shirt", "towel", "bottle", "hat", "hoodie", "bag", "gloves"]}


def to_date(text):
    return datetime.strptime(str(text)[:10], "%Y-%m-%d").date() if text else None


def days_ago(as_of, when):
    return (as_of - when.date()).days


def is_recent(as_of, when):
    return 0 <= days_ago(as_of, when) < 21


def is_baseline(as_of, when):
    return 21 <= days_ago(as_of, when) < 77


def time_window(hour):
    """7.2 -> '6-8 AM', 12 -> '11 AM-1 PM'"""
    def label(h):
        return f"{(h - 1) % 12 + 1} {'AM' if h % 24 < 12 else 'PM'}"
    start, end = label(round(hour) - 1), label(round(hour) + 1)
    return f"{start[:-3]}-{end}" if start[-2:] == end[-2:] else f"{start}-{end}"


def visit_stats(visits, as_of, start):
    """visits: the member's check-in times, oldest first. start: join date or first check-in."""
    counts = [0] * WEEKS_NEEDED  # visits per week, oldest first, last week at the end
    for when in visits:
        if days_ago(as_of, when) // 7 < WEEKS_NEEDED:
            counts[WEEKS_NEEDED - 1 - days_ago(as_of, when) // 7] += 1
    # Baseline weeks the member was around for (a week counts if they'd started by its end); under 4 = too new
    weeks = min(8, math.ceil(((as_of - start).days - 20) / 7)) if start else 0
    weeks = weeks if weeks >= 4 else None
    last6 = counts[-6:]
    slope = sum((x - 2.5) * (y - sum(last6) / 6) for x, y in enumerate(last6)) / 17.5  # least squares

    stats = dict.fromkeys(["usual_days", "recent_usual_day_hits", "usual_day_hits_before", "days_per_week_pattern",
                           "usual_hour", "usual_time_window", "time_consistency", "recent_off_hours_share",
                           "longest_gap_days"])
    stats.update({
        "total_checkins": len(visits),
        "first_checkin": str(visits[0]) if visits else None,
        "last_visit": str(visits[-1]) if visits else None,
        "days_since_last_visit": days_ago(as_of, visits[-1]) if visits else None,
        "current_gap_days": days_ago(as_of, visits[-1]) if visits else None,
        "tenure_days": (as_of - start).days if start else None,
        "baseline_weeks": weeks,
        "baseline_visits_per_week": round(sum(counts[:8]) / weeks, 2) if weeks else None,
        "recent_visits_per_week": round(sum(counts[8:]) / 3, 2),
        "visits_last_week": counts[-1],
        "weekly_counts": json.dumps(counts),
        "visits_first_14_days": len([v for v in visits if start and 0 <= (v.date() - start).days < 14]),
        "trend": "rising" if slope >= 0.2 else "falling" if slope <= -0.2 else "steady",
    })

    baseline = [v for v in visits if is_baseline(as_of, v)] if weeks else []
    recent = [v for v in visits if is_recent(as_of, v)]
    if not baseline:
        return stats

    # Usual days: weekdays with at least 25% of their baseline visits
    usual = sorted(day for day, n in Counter(v.weekday() for v in baseline).items() if n / len(baseline) >= 0.25)
    if usual:
        stats["usual_days"] = ", ".join(DAY_NAMES[day] for day in usual)
        stats["recent_usual_day_hits"] = len({v.date() for v in recent if v.weekday() in usual})
        stats["usual_day_hits_before"] = round(len({v.date() for v in baseline if v.weekday() in usual}) / weeks * 3, 1)
    stats["days_per_week_pattern"] = round(len({v.date() for v in baseline}) / weeks, 1)

    # Usual time: the median hour of baseline visits that have a time (date-only uploads are at midnight)
    hours = [v.hour + v.minute / 60 for v in baseline if (v.hour, v.minute) != (0, 0)]
    if len(hours) >= 3:
        usual_hour = statistics.median(hours)
        stats["usual_hour"] = round(usual_hour, 2)
        stats["usual_time_window"] = time_window(usual_hour)
        stats["time_consistency"] = round(len([h for h in hours if abs(h - usual_hour) <= 1.5]) / len(hours), 2)
        recent_hours = [v.hour + v.minute / 60 for v in recent if (v.hour, v.minute) != (0, 0)]
        if recent_hours:
            off = [h for h in recent_hours if abs(h - usual_hour) >= 3]
            stats["recent_off_hours_share"] = round(len(off) / len(recent_hours), 2)

    # Longest gap between baseline visits (counting from the visit just before the baseline)
    before = sorted({v.date() for v in visits if days_ago(as_of, v) >= 77})[-1:]
    days = before + sorted({v.date() for v in baseline})
    if len(days) >= 2:
        stats["longest_gap_days"] = max((b - a).days for a, b in zip(days, days[1:]))
    return stats


def class_stats(bookings, as_of):
    """bookings: the member's class rows, or None if no class file was ever uploaded."""
    fields = ["classes_attended_baseline", "classes_attended_recent", "favorite_class", "regular_class",
              "attended_regular_class_recent", "no_shows_recent", "late_cancels_recent", "attendance_rate"]
    if bookings is None:
        return dict.fromkeys(fields)
    for b in bookings:
        text = b["booking_status"].lower() if isinstance(b["booking_status"], str) else ""
        b["kind"] = ("late cancel" if "late" in text else "cancelled" if "cancel" in text  # cancelled in time
                     else "attended" if b["attended"] == 1 else "no show" if b["attended"] == 0 else "unknown")
    attended = [b for b in bookings if b["kind"] == "attended"]
    recent = [b for b in bookings if is_recent(as_of, b["when"])]
    regular = Counter(b["class_name"] for b in attended if is_baseline(as_of, b["when"])).most_common(1)
    regular = regular[0][0] if regular and regular[0][1] >= 3 else None  # attended 3+ times in the baseline
    favorite = Counter(b["class_name"] for b in attended).most_common(1)
    booked = len([b for b in bookings if b["kind"] != "cancelled"])
    return dict(zip(fields, [
        len([b for b in attended if is_baseline(as_of, b["when"])]),
        len([b for b in recent if b["kind"] == "attended"]),
        favorite[0][0] if favorite else None,
        regular,
        len([b for b in recent if b["kind"] == "attended" and b["class_name"] == regular]) if regular else None,
        len([b for b in recent if b["kind"] == "no show"]),
        len([b for b in recent if b["kind"] == "late cancel"]),
        round(len(attended) / booked, 2) if booked else None,
    ]))


def category(item):
    text = (item or "").lower() + " "
    return next((name for name, words in CATEGORIES.items() if any(word in text for word in words)), "other")


def purchase_stats(purchases, as_of, plans, weeks):
    """purchases: the member's payments, or None if no payment file. Membership dues are left out."""
    fields = ["purchases_baseline", "purchases_recent", "spend_baseline_per_month", "spend_recent_per_month",
              "top_purchase_category", "recurring_purchase", "last_purchase_date"]
    if purchases is None:
        return dict.fromkeys(fields)
    # Dues aren't "purchases": items named after a plan, or that say dues/membership
    bought = [p for p in purchases if (p["item"] or "").lower() not in plans
              and not any(word in (p["item"] or "").lower() for word in ["dues", "membership"])]
    baseline = [p for p in bought if is_baseline(as_of, p["when"])]
    recent = [p for p in bought if is_recent(as_of, p["when"])]
    repeat = Counter(p["item"] for p in baseline).most_common(1)
    return dict(zip(fields, [
        len(baseline),
        len(recent),
        round(sum(p["amount"] for p in baseline) * 30.4 / (weeks * 7), 2) if weeks else None,
        round(sum(p["amount"] for p in recent) * 30.4 / 21, 2),
        Counter(category(p["item"]) for p in bought).most_common(1)[0][0] if bought else None,
        repeat[0][0] if repeat and repeat[0][1] >= 3 else None,  # bought 3+ times in the baseline
        str(bought[-1]["when"])[:10] if bought else None,
    ]))


def membership_stats(member, first_visit, declined, as_of, data_start):
    """member: the members row plus plan_price. declined: declined payment dates, or None if no payment file."""
    price = member["monthly_price"] if member["monthly_price"] is not None else member["plan_price"]
    if member["join_date"]:
        join_date, source = member["join_date"], "members file"
    elif first_visit is not None:
        join_date, source = str(first_visit)[:10], "first check-in"
        if (to_date(join_date) - data_start).days < 14:
            source = "unknown (visited since the data starts)"  # can't tell if they're new
    else:
        join_date, source = None, None
    return {
        "plan": member["plan"],
        "monthly_price": price,
        "is_recurring": 0 if "class pack" in (member["plan"] or "").lower() else None if price is None else int(price > 0),
        "join_date": join_date,
        "join_date_source": source,
        "status": member["status"],
        "declined_payments_30d": None if declined is None else len([d for d in declined if 0 <= days_ago(as_of, d) < 30]),
    }


def read_rows(conn, sql, date_column):
    """{member_id: [row dict, ...]} oldest first, with a "when" timestamp on each row."""
    df = pd.read_sql_query(sql, conn)
    df["when"] = pd.to_datetime(df[date_column], errors="coerce")
    groups = {}
    for row in df.dropna(subset=["when"]).sort_values("when").to_dict("records"):
        groups.setdefault(row["member_id"], []).append(row)
    return groups


def weeks_of_checkins(conn):
    """Whole weeks between the first and last check-in in the database."""
    first, last = conn.execute("SELECT MIN(checkin_time), MAX(checkin_time) FROM checkins").fetchone()
    return ((to_date(last) - to_date(first)).days + 1) // 7 if first else 0


def build_profiles(conn):
    """Save every member's profile to member_profiles, plus one profile_history row each."""
    first, last = conn.execute("SELECT MIN(checkin_time), MAX(checkin_time) FROM checkins").fetchone()
    if not last:
        return {"members": 0, "as_of": None, "weeks": 0}
    as_of, data_start = to_date(last), to_date(first)

    members = pd.read_sql_query("SELECT m.*, p.monthly_price AS plan_price FROM members m "
                                "LEFT JOIN plan_prices p ON p.plan = m.plan", conn)
    members = members.astype(object).where(members.notna(), None).to_dict("records")  # NaN -> None
    visits = read_rows(conn, "SELECT member_id, checkin_time FROM checkins", "checkin_time")
    classes = read_rows(conn, "SELECT * FROM class_bookings", "class_time")
    purchases = read_rows(conn, "SELECT * FROM purchases", "purchase_date")
    declined = read_rows(conn, "SELECT * FROM declined_payments", "payment_date")
    has_payments = bool(purchases or declined)
    plans = {row[0].lower() for row in conn.execute("SELECT plan FROM plan_prices UNION "
                                                    "SELECT plan FROM members WHERE plan IS NOT NULL")}

    profiles = []
    for member in members:
        member_id = member["member_id"]
        times = [row["when"] for row in visits.get(member_id, [])]
        profile = {"member_id": member_id, "as_of": str(as_of), "updated_at": f"{datetime.now():%Y-%m-%d %H:%M:%S}"}
        profile.update(membership_stats(member, times[0] if times else None,
                                        [d["when"] for d in declined.get(member_id, [])] if has_payments else None,
                                        as_of, data_start))
        # They may have visited before the join date on file
        starts = [d for d in [to_date(profile["join_date"]), times[0].date() if times else None] if d]
        profile.update(visit_stats(times, as_of, min(starts) if starts else None))
        profile.update(class_stats(classes.get(member_id, []) if classes else None, as_of))
        profile.update(purchase_stats(purchases.get(member_id, []) if has_payments else None, as_of, plans,
                                      profile["baseline_weeks"]))
        profiles.append(profile)

    columns = list(profiles[0]) if profiles else []
    updates = ", ".join(f"{c} = excluded.{c}" for c in columns if c != "member_id")
    with conn:
        conn.executemany(f"INSERT INTO member_profiles ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))}) "
                         f"ON CONFLICT (member_id) DO UPDATE SET {updates}", [[p[c] for c in columns] for p in profiles])
        conn.executemany("INSERT INTO profile_history (member_id, as_of, baseline_visits_per_week, "
                         "recent_visits_per_week, days_since_last_visit) VALUES (?, ?, ?, ?, ?)",
                         [(p["member_id"], p["as_of"], p["baseline_visits_per_week"], p["recent_visits_per_week"],
                           p["days_since_last_visit"]) for p in profiles])
    return {"members": len(profiles), "as_of": as_of, "weeks": weeks_of_checkins(conn)}


def get_profile(conn, member_id):
    """One member's saved profile as a dict (weekly_counts as a list), or None."""
    row = conn.execute("SELECT * FROM member_profiles WHERE member_id = ?", (member_id,)).fetchone()
    return None if row is None else {**dict(row), "weekly_counts": json.loads(row["weekly_counts"] or "[]")}
