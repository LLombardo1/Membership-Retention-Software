"""Everything the pages read from the database, plus the activity log."""

from backend.database import execute, fetch_one, fetch_value, run_query


# ---------- activity log ----------

def log_action(username, action, details=""):
    execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)",
            (username, action, details))


def get_recent_activity(limit=20):
    return run_query("SELECT created_at, username, action, details FROM audit_log "
                     "ORDER BY created_at DESC, id DESC LIMIT ?", (limit,))


# ---------- settings ----------

def get_setting(key, default=""):
    row = fetch_one("SELECT value FROM app_settings WHERE key = ?", (key,))
    return row["value"] if row and row["value"] else default


def set_setting(key, value, username):
    execute("""INSERT INTO app_settings (key, value, updated_by) VALUES (?, ?, ?)
               ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by,
                   updated_at = datetime('now', 'localtime')""", (key, value, username))
    log_action(username, "changed setting", f"{key}: {value}")


# ---------- members ----------

def count_members():
    return fetch_value("SELECT COUNT(*) FROM members")


def get_all_members(search=""):
    """All members whose name contains the search text, with their last visit and open flag severity."""
    # Escape LIKE's wildcards so "%" and "_" are searched for as normal characters
    search = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return run_query("""
        SELECT m.member_id, m.name, m.plan, COALESCE(m.monthly_price, p.monthly_price) AS monthly_price,
               m.join_date, m.status,
               (SELECT MAX(checkin_time) FROM checkins c WHERE c.member_id = m.member_id) AS last_visit,
               (SELECT severity FROM flags f WHERE f.member_id = m.member_id AND f.outcome = 'Open'
                AND f.status != 'Dismissed' ORDER BY f.id DESC LIMIT 1) AS at_risk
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
