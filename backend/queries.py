"""Everything the pages read from the database, plus the activity log."""

from backend.database import execute, fetch_one, fetch_value, run_query


def log_action(username, action, details="", conn=None):
    """With conn, the log row is saved in the same transaction as the change."""
    sql, params = "INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)", (username, action, details)
    if conn is None:
        execute(sql, params)
    else:
        conn.execute(sql, params)


def get_recent_activity(limit=20):
    return run_query("SELECT created_at, username, action, details FROM audit_log "
                     "ORDER BY created_at DESC, id DESC LIMIT ?", (limit,))


def get_setting(key, default=""):
    row = fetch_one("SELECT value FROM app_settings WHERE key = ?", (key,))
    return row["value"] if row and row["value"] else default


def set_setting(key, value, username):
    execute("""INSERT INTO app_settings (key, value, updated_by) VALUES (?, ?, ?)
               ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by,
                   updated_at = datetime('now', 'localtime')""", (key, value, username))
    log_action(username, "changed setting", f"{key}: {value}")


def count_members():
    return fetch_value("SELECT COUNT(*) FROM members")


def get_all_members(assigned_to=None):
    """assigned_to: only members with a follow-up assigned to this staff member."""
    return run_query("""
        SELECT m.member_id, decrypt(m.name) AS name, m.plan, COALESCE(m.monthly_price, p.monthly_price) AS monthly_price,
               m.join_date, m.status,
               (SELECT MAX(checkin_time) FROM checkins c WHERE c.member_id = m.member_id) AS last_visit,
               (SELECT severity FROM flags f WHERE f.member_id = m.member_id AND f.outcome = 'Open'
                AND f.status != 'Dismissed' ORDER BY f.id DESC LIMIT 1) AS at_risk
        FROM members m
        LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE ? IS NULL OR m.member_id IN (SELECT member_id FROM flags WHERE assigned_to = ?)
        ORDER BY name
    """, (assigned_to, assigned_to))


def get_member(member_id):
    """With their plan's price, last visit and latest flag, or None."""
    member = fetch_one("""
        SELECT m.member_id, decrypt(m.name) AS name, decrypt(m.barcode) AS barcode, m.join_date, m.plan,
               m.monthly_price, m.status, p.monthly_price AS plan_price
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.member_id = ?
    """, (member_id,))
    if member is None:
        return None
    member["last_visit"] = fetch_value("SELECT MAX(checkin_time) FROM checkins WHERE member_id = ?", (member_id,))
    member["flag"] = fetch_one(
        "SELECT * FROM flags WHERE member_id = ? ORDER BY created_at DESC, id DESC LIMIT 1", (member_id,))
    return member


def get_visits(member_id):
    return run_query("SELECT checkin_time AS \"Check-in\" FROM checkins WHERE member_id = ? "
                     "ORDER BY checkin_time DESC", (member_id,))


def get_classes(member_id):
    return run_query("""
        SELECT class_time AS "When", class_name AS "Class",
               COALESCE(booking_status, CASE attended WHEN 1 THEN 'Attended' WHEN 0 THEN 'Missed' END) AS "Status"
        FROM class_bookings WHERE member_id = ? ORDER BY class_time DESC
    """, (member_id,))


def get_purchases(member_id):
    return run_query("SELECT purchase_date AS \"Date\", item AS \"Item\", amount AS \"Amount\" "
                     "FROM purchases WHERE member_id = ? ORDER BY purchase_date DESC", (member_id,))
