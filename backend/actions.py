"""
Following up on flagged members (C7) and the owner's answer to an escalation (C8).

The app never contacts members (FR-08): staff talk to them, then record what happened here.
Staff can only change the follow-ups assigned to them. Every change adds a flag_history row and an activity log line.
"""

import pandas as pd

SEVERITIES = ["High", "Medium", "Low"]
OUTCOMES = ["Re-engaged", "Canceled"]  # these close the follow-up

# The choices in the follow-up form, and the status each one sets (None = no change)
STEPS = {"Contacted": "Contacted", "Note only": None, "Escalate": "Escalated", "Dismiss": "Dismissed",
         "Re-engaged": None, "Canceled": None}
DECISIONS = {"Approve": "Approved", "Decline": "Declined"}  # the owner's answer to an escalation
NOTE_NEEDED = ["Note only", "Contacted", "Escalate"]

# The four tabs on the Follow-ups page, and which flags go in each
TABS = {
    "To do": "f.outcome = 'Open' AND f.status IN ('New', 'Confirmed')",  # Confirmed: older databases only
    "Contacted": "f.outcome = 'Open' AND f.status = 'Contacted'",
    "Escalated": "f.outcome = 'Open' AND f.status = 'Escalated'",
    "Done": "(f.outcome != 'Open' OR f.status = 'Dismissed')",
}
OPEN = "f.outcome = 'Open' AND f.status != 'Dismissed'"


def tab_of(status, outcome):
    if outcome != "Open" or status == "Dismissed":
        return "Done"
    return {"Contacted": "Contacted", "Escalated": "Escalated"}.get(status, "To do")


def steps_for(status, outcome, role):
    """The choices a role has for a follow-up right now."""
    if tab_of(status, outcome) == "Done":
        return []
    if status == "Escalated":
        return list(DECISIONS) if role == "Owner" else ["Note only"]
    return list(STEPS)


# ---------- changes ----------

def log(conn, username, action, details=""):
    """Write to the activity log on the same connection, so it's saved with the change."""
    conn.execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)", (username, action, details))


def refuse(conn, username, text):
    """Log a blocked change, then stop with an error."""
    log(conn, username, "blocked flag change", text)
    conn.commit()
    raise PermissionError(text)


def role_of(conn, username):
    row = conn.execute("SELECT role FROM users WHERE username = ?", (username,)).fetchone()
    return row["role"] if row else None


def get_flag_row(conn, flag_id):
    flag = conn.execute("SELECT f.status, f.outcome, f.assigned_to, decrypt(m.name) AS name FROM flags f "
                        "JOIN members m ON m.member_id = f.member_id WHERE f.id = ?", (flag_id,)).fetchone()
    if flag is None:
        raise ValueError(f"Flag {flag_id} doesn't exist.")
    return flag


def record(conn, flag_id, username, step, note=""):
    """Save one follow-up step (a word from steps_for) with its note. Returns the message for the page."""
    flag = get_flag_row(conn, flag_id)
    role = role_of(conn, username)
    note = (note or "").strip()
    if role != "Owner" and flag["assigned_to"] != username:
        refuse(conn, username, f"flag {flag_id} isn't assigned to {username}")
    if step not in steps_for(flag["status"], flag["outcome"], role):
        refuse(conn, username, f"flag {flag_id}: can't {step} now")
    if step in NOTE_NEEDED and not note:
        raise ValueError("Please write a note.")

    old = flag["status"]
    new = "Contacted" if step in DECISIONS else (STEPS.get(step) or old)  # after a decision staff tell the member
    outcome = step if step in OUTCOMES else None
    conn.execute("UPDATE flags SET status = ?, outcome = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                 (new, outcome or "Open", flag_id))
    conn.execute("INSERT INTO flag_history (flag_id, username, old_status, new_status, outcome, decision, note) "
                 "VALUES (?, ?, ?, ?, ?, ?, encrypt(?))",
                 (flag_id, username, old, new, outcome, DECISIONS.get(step), note or None))
    log(conn, username, step, f"flag {flag_id}")  # no names or notes in the log
    conn.commit()
    return f"Saved: {flag['name']} - {step}"


def assign(conn, flag_id, username, staff):
    """The owner gives an open follow-up to a staff member (staff None takes it back)."""
    if role_of(conn, username) != "Owner":
        refuse(conn, username, f"only the owner can assign follow-ups (flag {flag_id})")
    flag = get_flag_row(conn, flag_id)
    staff = staff or None
    if tab_of(flag["status"], flag["outcome"]) == "Done":
        raise ValueError(f"{flag['name']} is already done, so it can't be assigned.")
    if staff and role_of(conn, staff) != "Staff":
        raise ValueError(f"{staff} isn't a staff account.")
    if flag["assigned_to"] == staff:
        return None
    conn.execute("UPDATE flags SET assigned_to = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                 (staff, flag_id))
    # assigned_to is never NULL on an assignment row ("" = taken back), so the cards can skip these rows
    conn.execute("INSERT INTO flag_history (flag_id, username, old_status, new_status, assigned_to) "
                 "VALUES (?, ?, ?, ?, ?)", (flag_id, username, flag["status"], flag["status"], staff or ""))
    log(conn, username, "assigned follow-up", f"flag {flag_id} -> {staff or 'nobody'}")
    conn.commit()
    return f"Assigned {flag['name']} to {staff}" if staff else f"Unassigned {flag['name']}"


def assign_all(conn, username, staff):
    """Give every open, unassigned follow-up to one staff member. Returns how many."""
    ids = [row[0] for row in conn.execute(f"SELECT f.id FROM flags f WHERE {OPEN} AND f.assigned_to IS NULL")]
    for flag_id in ids:
        assign(conn, flag_id, username, staff)
    return len(ids)


# ---------- reading ----------

# One row per flag, with the member's profile and the flag's newest history row
ITEM_SQL = """
    SELECT f.id AS flag_id, f.member_id, decrypt(m.name) AS name, m.plan, COALESCE(f.severity, 'Low') AS severity, f.reason,
           f.flag_type, f.signals, f.flag_evidence, f.revenue_at_risk, f.status, f.outcome,
           f.assigned_to, f.created_at, f.explanation, f.explanation_source, f.suggested_step,
           p.days_since_last_visit, p.usual_days, p.usual_time_window, p.last_visit,
           p.baseline_visits_per_week, p.recent_visits_per_week,
           h.username AS last_by, h.changed_at AS last_at, COALESCE(h.decision, h.outcome, h.new_status) AS last_step,
           decrypt(h.note) AS last_note
    FROM flags f
    JOIN members m ON m.member_id = f.member_id
    LEFT JOIN member_profiles p ON p.member_id = f.member_id
    LEFT JOIN flag_history h ON h.id = (SELECT MAX(id) FROM flag_history
                                        WHERE flag_id = f.id AND assigned_to IS NULL)  -- skip assignment rows
"""
# Severity first, then revenue at risk (unknown last)
ORDER = """ORDER BY CASE COALESCE(f.severity, 'Low') WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
                    f.revenue_at_risk IS NULL, f.revenue_at_risk DESC, f.visit_drop IS NULL, f.visit_drop DESC, name"""


def get_tab(conn, tab, assigned_to=None):
    """The follow-ups in one tab, most urgent first. assigned_to: only this staff member's."""
    if assigned_to:
        rows = conn.execute(f"{ITEM_SQL} WHERE {TABS[tab]} AND f.assigned_to = ? {ORDER}", (assigned_to,))
    else:
        rows = conn.execute(f"{ITEM_SQL} WHERE {TABS[tab]} {ORDER}")
    return [dict(row) for row in rows]


def get_flag(conn, flag_id):
    """One flag in the same shape as get_tab's items, or None."""
    row = conn.execute(f"{ITEM_SQL} WHERE f.id = ?", (flag_id,)).fetchone()
    return dict(row) if row else None


def get_counts(conn, staff=None):
    """Numbers for the Dashboard (FR-09). staff: only the follow-ups assigned to that staff member."""
    mine = " AND f.assigned_to = ?" if staff else ""
    params = (staff,) if staff else ()

    def count(where, value="COUNT(*)"):
        return conn.execute(f"SELECT {value} FROM flags f WHERE {where}{mine}", params).fetchone()[0]

    counts = {tab: count(where) for tab, where in TABS.items()}
    counts["open"] = count(OPEN)
    counts["high"] = count(f"{OPEN} AND f.severity = 'High'")
    counts["revenue_open"] = count(OPEN, "COALESCE(SUM(f.revenue_at_risk), 0)")
    counts["Unassigned"] = count(f"{OPEN} AND f.assigned_to IS NULL")

    # What this person (or everyone) did in the last 7 days, from the history
    week = "h.changed_at >= datetime('now', 'localtime', '-7 days') AND h.assigned_to IS NULL"
    who = " AND h.username = ?" if staff else ""
    counts["contacted_week"] = conn.execute(
        f"SELECT COUNT(DISTINCT h.flag_id) FROM flag_history h WHERE {week} AND h.new_status = 'Contacted' "
        f"AND h.outcome IS NULL AND h.decision IS NULL{who}", params).fetchone()[0]
    counts["done_week"] = conn.execute(
        f"SELECT COUNT(*) FROM flag_history h WHERE {week} AND (h.outcome IS NOT NULL OR "
        f"(h.new_status = 'Dismissed' AND h.old_status != 'Dismissed')){who}", params).fetchone()[0]
    return counts


def get_recent_changes(conn, limit=10, staff=None):
    """The newest status changes (not assignments or notes): name, new status, who and when."""
    mine = " AND f.assigned_to = ?" if staff else ""
    rows = conn.execute(f"""
        SELECT decrypt(m.name) AS name, f.member_id, COALESCE(h.outcome, h.new_status) AS status, h.username, h.changed_at
        FROM flag_history h JOIN flags f ON f.id = h.flag_id JOIN members m ON m.member_id = f.member_id
        WHERE h.assigned_to IS NULL AND (h.old_status != h.new_status OR h.outcome IS NOT NULL
                                         OR h.decision IS NOT NULL){mine}
        ORDER BY h.id DESC LIMIT ?""", ((staff,) if staff else ()) + (limit,))
    return [dict(row) for row in rows]


def get_open_flags(conn):
    """Every open flag for the At-Risk table, most urgent first."""
    return [dict(row) for row in conn.execute(f"{ITEM_SQL} WHERE {OPEN} {ORDER}")]


def get_notes(conn, member_id, limit=3):
    """The newest notes written on a member's flags."""
    rows = conn.execute("""
        SELECT decrypt(h.note) AS note, h.username, h.changed_at FROM flag_history h JOIN flags f ON f.id = h.flag_id
        WHERE f.member_id = ? AND h.assigned_to IS NULL AND h.note IS NOT NULL ORDER BY h.id DESC""", (member_id,))
    notes = [dict(row) for row in rows if row["note"] and row["note"] != "Closed by the flagging run"]
    return notes[:limit]


def can_open_member(conn, username, role, member_id):
    """The owner can open anyone. Staff only members with a follow-up assigned to them."""
    if role == "Owner":
        return True
    return conn.execute("SELECT 1 FROM flags WHERE member_id = ? AND assigned_to = ?",
                        (member_id, username)).fetchone() is not None


HISTORY_SQL = """
    SELECT h.changed_at AS "When", h.username AS "Who", h.old_status AS "From",
           COALESCE(h.outcome, h.new_status) AS "To", h.decision AS "Decision", decrypt(h.note) AS "Note",
           NULLIF(h.assigned_to, '') AS "Assigned to"
    FROM flag_history h JOIN flags f ON f.id = h.flag_id
"""


def get_member_history(conn, member_id):
    """Every change to all of a member's flags, newest first."""
    return pd.read_sql_query(f"{HISTORY_SQL} WHERE f.member_id = ? ORDER BY h.id DESC", conn, params=(member_id,))
