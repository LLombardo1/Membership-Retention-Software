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
