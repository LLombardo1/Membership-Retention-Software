"""Everything the pages read from the database, plus the activity log."""

import pandas as pd

from backend.database import execute, fetch_one, fetch_value, run_query


# ---------- activity log ----------

def log_action(username, action, details=""):
    execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)",
            (username, action, details))


def get_recent_activity(limit=20):
    return run_query("SELECT created_at, username, action, details FROM audit_log "
                     "ORDER BY created_at DESC, id DESC LIMIT ?", (limit,))


# ---------- members ----------

def count_members():
    return fetch_value("SELECT COUNT(*) FROM members")


def get_all_members(search=""):
    """All members whose name contains the search text, with their last visit."""
    # Escape LIKE's wildcards so "%" and "_" are searched for as normal characters
    search = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return run_query("""
        SELECT m.member_id, m.name, m.plan, COALESCE(m.monthly_price, p.monthly_price) AS monthly_price,
               m.join_date, m.status,
               (SELECT MAX(checkin_time) FROM checkins c WHERE c.member_id = m.member_id) AS last_visit
        FROM members m
        LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.name LIKE ? ESCAPE '\\'
        ORDER BY m.name
    """, ("%" + search + "%",))


def get_member(member_id):
    """One member with their plan's price, last visit and latest flag, or None if not found."""
    member = fetch_one("""
        SELECT m.*, p.monthly_price AS plan_price
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.member_id = ?
    """, (member_id,))
    if member is None:
        return None
    member["last_visit"] = fetch_value(
        "SELECT MAX(checkin_time) FROM checkins WHERE member_id = ?", (member_id,))
    member["flag"] = fetch_one(
        "SELECT * FROM flags WHERE member_id = ? ORDER BY created_at DESC, id DESC LIMIT 1", (member_id,))
    return member


def get_weekly_visits(member_id, weeks=8):
    """
    Visits per week for the last few weeks, oldest week first.
    The newest check-in in the database counts as "today", so older uploads still chart.
    """
    latest = fetch_value("SELECT MAX(checkin_time) FROM checkins")
    if latest is None:
        return pd.DataFrame(columns=["Week", "Visits"])

    counts = run_query("""
        SELECT CAST((julianday(:latest) - julianday(checkin_time)) / 7 AS INTEGER) AS weeks_ago,
               COUNT(*) AS visits
        FROM checkins
        WHERE member_id = :member_id
          AND julianday(checkin_time) > julianday(:latest) - :weeks * 7
        GROUP BY weeks_ago
    """, {"latest": latest, "member_id": member_id, "weeks": weeks})
    visits_by_week = dict(zip(counts["weeks_ago"], counts["visits"]))

    rows = []
    for week in range(1, weeks + 1):
        weeks_ago = weeks - week
        rows.append({"Week": f"Week {week}", "Visits": visits_by_week.get(weeks_ago, 0)})
    return pd.DataFrame(rows)


# ---------- flags ----------

def get_flagged_members(statuses):
    """Flags with one of the given statuses, biggest revenue at risk first."""
    placeholders = ", ".join("?" for _ in statuses) or "NULL"
    return run_query(f"""
        SELECT f.id AS flag_id, m.member_id, m.name, f.status, f.reason, f.revenue_at_risk
        FROM flags f
        JOIN members m ON m.member_id = f.member_id
        WHERE f.status IN ({placeholders})
        ORDER BY f.revenue_at_risk DESC
    """, list(statuses))


def get_dashboard_numbers():
    open_flags = fetch_one("""
        SELECT COUNT(DISTINCT member_id) AS members, COALESCE(SUM(revenue_at_risk), 0) AS revenue
        FROM flags
        WHERE status != 'Dismissed' AND outcome = 'Open'
    """)
    return {
        "members_flagged": open_flags["members"],
        "revenue_at_risk": open_flags["revenue"],
        "new_flags_this_week": fetch_value(
            "SELECT COUNT(*) FROM flags WHERE created_at >= datetime('now', 'localtime', '-7 days')"),
        "total_members": count_members(),
    }


# A member counts as active unless their status says otherwise (members made from check-ins have none)
ACTIVE = "(m.status IS NULL OR LOWER(m.status) = 'active')"
PRICED_MEMBERS = "members m LEFT JOIN plan_prices p ON p.plan = m.plan"


def get_gym_numbers():
    """Totals for the top of the Dashboard. Monthly income only counts active members with a known price."""
    numbers = fetch_one(f"""
        SELECT COUNT(*) AS total,
               COALESCE(SUM({ACTIVE}), 0) AS active,
               COALESCE(SUM(CASE WHEN {ACTIVE} THEN COALESCE(m.monthly_price, p.monthly_price) END), 0) AS income,
               COALESCE(SUM({ACTIVE} AND m.monthly_price IS NULL AND p.monthly_price IS NULL), 0) AS unpriced
        FROM {PRICED_MEMBERS}
    """)
    numbers["visits_30_days"] = fetch_value(
        "SELECT COUNT(*) FROM checkins WHERE checkin_time >= datetime('now', 'localtime', '-30 days')")
    return numbers


def get_plan_breakdown():
    """Active members and monthly income per plan, biggest earners first."""
    return run_query(f"""
        SELECT COALESCE(m.plan, 'No plan') AS Plan,
               COUNT(*) AS "Active members",
               SUM(COALESCE(m.monthly_price, p.monthly_price)) AS "Expected monthly income"
        FROM {PRICED_MEMBERS}
        WHERE {ACTIVE}
        GROUP BY COALESCE(m.plan, 'No plan')
        ORDER BY "Expected monthly income" DESC, "Active members" DESC
    """)


# A payment is membership income if it's named after a plan ("Basic Monthly") or says dues/membership
IS_MEMBERSHIP = """(item IN (SELECT plan FROM plan_prices UNION SELECT plan FROM members WHERE plan IS NOT NULL)
                   OR LOWER(item) LIKE '%dues%' OR LOWER(item) LIKE '%membership%')"""


def get_income_by_month():
    """Money actually paid each month (from the payments export), split into membership and other sales."""
    return run_query(f"""
        SELECT SUBSTR(purchase_date, 1, 7) AS Month,
               SUM(CASE WHEN {IS_MEMBERSHIP} THEN amount ELSE 0 END) AS Membership,
               SUM(CASE WHEN {IS_MEMBERSHIP} THEN 0 ELSE amount END) AS "Other sales",
               SUM(amount) AS Total
        FROM purchases
        GROUP BY Month
        ORDER BY Month DESC
    """)


def get_escalated():
    """Escalated flags still waiting for the owner."""
    return run_query("""
        SELECT f.id AS flag_id, m.member_id, m.name, f.reason, f.revenue_at_risk, f.request_type
        FROM flags f
        JOIN members m ON m.member_id = f.member_id
        WHERE f.status = 'Escalated' AND f.outcome = 'Open'
        ORDER BY f.revenue_at_risk DESC
    """)


def get_outcome_counts():
    """How many flags ended as Re-engaged or Canceled this month."""
    counts = run_query("""
        SELECT outcome, COUNT(*) AS total
        FROM flags
        WHERE outcome != 'Open' AND updated_at >= date('now', 'localtime', 'start of month')
        GROUP BY outcome
    """)
    totals = dict(zip(counts["outcome"], counts["total"]))
    return {"Re-engaged": int(totals.get("Re-engaged", 0)), "Canceled": int(totals.get("Canceled", 0))}
