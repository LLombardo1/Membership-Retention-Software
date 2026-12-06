"""
C7 Staff Review Workspace and C8 Owner Decisions: what staff record after they talk to a flagged
member, and the owner's answer to an escalation.

The app never contacts members itself (FR-08). Staff call or talk to them outside the app and record it here.
Every change is checked against ALLOWED_MOVES, adds a flag_history row and is written to the activity log.
The owner assigns each follow-up to a staff member, and staff can only change the ones assigned to them.
"""

import pandas as pd

HOW_OPTIONS = ["Phone call", "In person", "Text from staff phone", "Other"]
DISMISS_REASONS = ["Vacation", "Injury", "Moved", "Schedule change", "Other"]
REQUEST_TYPES = ["Discount", "Freeze", "Other"]
DECISIONS = ["Approved", "Declined"]
OUTCOMES = ["Re-engaged", "Canceled"]
SEVERITIES = ["High", "Medium", "Low"]

# Where a flag may go from each status. Re-engaged and Canceled are outcomes: they close the flag.
ALLOWED_MOVES = {
    "New": ["Contacted", "Dismissed", "Escalated"],
    "Confirmed": ["Contacted", "Dismissed", "Escalated"],
    "Contacted": ["Contacted", "Escalated", "Re-engaged", "Canceled"],
    "Escalated": ["Contacted"],  # only the owner, with a decision
}

# The four tabs on the At-Risk page, and which flags go in each
TABS = {
    "To do": "f.outcome = 'Open' AND f.status IN ('New', 'Confirmed')",
    "Followed up": "f.outcome = 'Open' AND f.status = 'Contacted'",
    "Waiting on owner": "f.outcome = 'Open' AND f.status = 'Escalated'",
    "Done": "(f.outcome != 'Open' OR f.status = 'Dismissed')",
}


class NotAllowed(Exception):
    """A move that ALLOWED_MOVES doesn't allow, or staff trying to make the owner's decision."""


def tab_of(status, outcome):
    """Which tab a flag belongs in."""
    if outcome != "Open" or status == "Dismissed":
        return "Done"
    return {"Contacted": "Followed up", "Escalated": "Waiting on owner"}.get(status, "To do")


# ---------- checks ----------

def log(conn, username, action, details=""):
    """Write to the activity log on the same connection, so it's saved with the change."""
    conn.execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)", (username, action, details))


def refuse(conn, username, text):
    """Log a blocked change, then stop with an error."""
    log(conn, username, "blocked flag change", text)
    conn.commit()
    raise NotAllowed(text)


def role_of(conn, username):
    row = conn.execute("SELECT role FROM users WHERE username = ?", (username,)).fetchone()
    return row["role"] if row else None


def check_choice(value, options, what):
    if value not in options:
        raise ValueError(f"{what} must be one of: {', '.join(options)}.")


def check_note(note, what="a note"):
    note = (note or "").strip()
    if not note:
        raise ValueError(f"Please write {what}.")
    return note


# ---------- the changes ----------

def move(conn, flag_id, username, to, note="", **details):
    """
    Move a flag to a new status (or close it with an outcome) if ALLOWED_MOVES allows it.
    details can be how, reason, request_type and decision. Returns the message for the page.
    """
    flag = get_flag_row(conn, flag_id)
    if role_of(conn, username) != "Owner" and flag["assigned_to"] != username:
        refuse(conn, username, f"{flag['name']} isn't assigned to {username} (flag {flag_id})")
    old = flag["status"]
    now = old if flag["outcome"] == "Open" else flag["outcome"]
    if flag["outcome"] != "Open" or to not in ALLOWED_MOVES.get(old, []):
        refuse(conn, username, f"{flag['name']}: can't go from {now} to {to} (flag {flag_id})")
    if old == "Escalated" and not details.get("decision"):
        refuse(conn, username, f"{flag['name']}: waiting for the owner's decision (flag {flag_id})")

    outcome = to if to in OUTCOMES else None
    new = old if outcome else to
    conn.execute("UPDATE flags SET status = ?, outcome = ?, request_type = COALESCE(?, request_type), "
                 "updated_at = datetime('now', 'localtime') WHERE id = ?",
                 (new, outcome or "Open", details.get("request_type"), flag_id))
    conn.execute("INSERT INTO flag_history (flag_id, username, old_status, new_status, outcome, note, how, reason, "
                 "request_type, decision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (flag_id, username, old, new, outcome, note, details.get("how"), details.get("reason"),
                  details.get("request_type"), details.get("decision")))
    extra = " / ".join(value for value in details.values() if value)
    log(conn, username, f"flag {old} -> {to}", f"{flag['name']} (flag {flag_id}). {extra} {note}".strip())
    conn.commit()
    return f"Moved {flag['name']} to {tab_of(new, outcome or 'Open')}"


def get_flag_row(conn, flag_id):
    flag = conn.execute("SELECT f.status, f.outcome, f.assigned_to, m.name FROM flags f "
                        "JOIN members m ON m.member_id = f.member_id WHERE f.id = ?", (flag_id,)).fetchone()
    if flag is None:
        raise ValueError(f"Flag {flag_id} doesn't exist.")
    return flag


def assign(conn, flag_id, username, role, staff):
    """The owner gives an open follow-up to a staff member (staff "" or None takes it back)."""
    if role != "Owner":
        refuse(conn, username, f"only the owner can assign follow-ups (flag {flag_id})")
    flag = get_flag_row(conn, flag_id)
    staff = staff or None
    if tab_of(flag["status"], flag["outcome"]) == "Done":
        raise ValueError(f"{flag['name']} is already done, so it can't be assigned.")
    if staff and role_of(conn, staff) != "Staff":
        raise ValueError(f"{staff} isn't a staff account.")
    if flag["assigned_to"] == staff:
        return None  # nothing changed
    conn.execute("UPDATE flags SET assigned_to = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                 (staff, flag_id))
    # assigned_to is never NULL on an assignment row ("" = taken back), so the cards can skip these rows
    conn.execute("INSERT INTO flag_history (flag_id, username, old_status, new_status, assigned_to, note) "
                 "VALUES (?, ?, ?, ?, ?, ?)", (flag_id, username, flag["status"], flag["status"], staff or "",
                                               f"Assigned to {staff}" if staff else "Unassigned"))
    log(conn, username, "assigned follow-up", f"{flag['name']} (flag {flag_id}) -> {staff or 'nobody'}")
    conn.commit()
    return f"Assigned {flag['name']} to {staff}" if staff else f"Unassigned {flag['name']}"


def follow_up(conn, flag_id, username, how, note):
    """Staff talked to the member (outside the app). Can be done again to add another note."""
    check_choice(how, HOW_OPTIONS, "How")
    return move(conn, flag_id, username, "Contacted", check_note(note, "what happened"), how=how)


def dismiss(conn, flag_id, username, reason, note=""):
    """Not a concern. Flagging leaves the member alone for 28 days unless a High signal appears."""
    check_choice(reason, DISMISS_REASONS, "Reason")
    if reason == "Other":
        note = check_note(note, "why this isn't a concern")
    return move(conn, flag_id, username, "Dismissed", (note or "").strip(), reason=reason)


def escalate(conn, flag_id, username, request_type, note):
    """Ask the owner for something, like a discount or a freeze."""
    check_choice(request_type, REQUEST_TYPES, "Request type")
    return move(conn, flag_id, username, "Escalated", check_note(note, "what you're asking for"),
                request_type=request_type)


def owner_decide(conn, flag_id, username, role, decision, note=""):
    """The owner approves or declines an escalation. The flag goes back to Contacted so staff can tell the member."""
    if role != "Owner":
        refuse(conn, username, f"only the owner can approve or decline (flag {flag_id})")
    check_choice(decision, DECISIONS, "Decision")
    return move(conn, flag_id, username, "Contacted", (note or "").strip(), decision=decision)


def set_outcome(conn, flag_id, username, outcome):
    """Close a followed-up flag as Re-engaged or Canceled."""
    check_choice(outcome, OUTCOMES, "Outcome")
    return move(conn, flag_id, username, outcome)


# ---------- reading ----------

# One row per flag, with the member's profile and the flag's newest history row
ITEM_SQL = """
    SELECT f.id AS flag_id, f.member_id, m.name, m.plan, COALESCE(f.severity, 'Low') AS severity, f.reason,
           f.revenue_at_risk, f.status, f.outcome, f.request_type, f.assigned_to, f.created_at,
           f.explanation, f.explanation_source, f.talking_points, f.suggested_step,
           p.days_since_last_visit, p.usual_days, p.usual_time_window,
           h.username AS last_by, h.changed_at AS last_at, h.how AS last_how, h.reason AS last_reason,
           h.decision AS last_decision, h.note AS last_note
    FROM flags f
    JOIN members m ON m.member_id = f.member_id
    LEFT JOIN member_profiles p ON p.member_id = f.member_id
    LEFT JOIN flag_history h ON h.id = (SELECT MAX(id) FROM flag_history
                                        WHERE flag_id = f.id AND assigned_to IS NULL)  -- skip assignment rows
"""
# Severity first, then revenue at risk (unknown last)
ORDER = """ORDER BY CASE COALESCE(f.severity, 'Low') WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
                    f.revenue_at_risk IS NULL, f.revenue_at_risk DESC, f.visit_drop IS NULL, f.visit_drop DESC, m.name"""


def get_tab(conn, tab, severities=SEVERITIES, search="", assigned_to=None):
    """
    The items in one tab as a list of dicts. search is plain text (not a pattern) matched inside names.
    assigned_to: only this staff member's items (for the My Follow-ups page).
    """
    severities = list(severities) or [""]
    sql = (f"{ITEM_SQL} WHERE {TABS[tab]} AND COALESCE(f.severity, 'Low') IN ({', '.join('?' * len(severities))}) "
           "AND instr(lower(m.name), lower(?)) > 0")
    params = severities + [search.strip()]
    if assigned_to:
        sql += " AND f.assigned_to = ?"
        params.append(assigned_to)
    return [dict(row) for row in conn.execute(f"{sql} {ORDER}", params)]


def get_flag(conn, flag_id):
    """One flag in the same shape as get_tab's items, or None."""
    row = conn.execute(f"{ITEM_SQL} WHERE f.id = ?", (flag_id,)).fetchone()
    return dict(row) if row else None


def get_counts(conn):
    """Numbers for the Dashboard and Owner Summary (FR-09)."""
    counts = {tab: conn.execute(f"SELECT COUNT(*) FROM flags f WHERE {where}").fetchone()[0]
              for tab, where in TABS.items()}
    for outcome in OUTCOMES:
        counts[outcome] = conn.execute("SELECT COUNT(*) FROM flags WHERE outcome = ?", (outcome,)).fetchone()[0]
    counts["Dismissed"] = conn.execute("SELECT COUNT(*) FROM flags WHERE status = 'Dismissed'").fetchone()[0]
    counts["revenue_open"] = conn.execute("SELECT COALESCE(SUM(revenue_at_risk), 0) FROM flags "
                                          "WHERE outcome = 'Open' AND status != 'Dismissed'").fetchone()[0]
    counts["Unassigned"] = conn.execute("SELECT COUNT(*) FROM flags WHERE outcome = 'Open' AND status != 'Dismissed' "
                                        "AND assigned_to IS NULL").fetchone()[0]
    counts["new_this_week"] = conn.execute("SELECT COUNT(*) FROM flags "
                                           "WHERE created_at >= datetime('now', 'localtime', '-7 days')").fetchone()[0]
    return counts


def get_workload(conn):
    """How many follow-ups each staff member has in each tab, for the Owner Review page."""
    columns = ", ".join(f'COALESCE(SUM({where}), 0) AS "{tab}"' for tab, where in TABS.items())
    return pd.read_sql_query(f"""
        SELECT u.username AS Staff, {columns}
        FROM users u LEFT JOIN flags f ON f.assigned_to = u.username
        WHERE u.role = 'Staff'
        GROUP BY u.username ORDER BY u.username
    """, conn)


HISTORY_SQL = """
    SELECT h.changed_at AS "When", h.username AS "Who", h.old_status AS "From",
           COALESCE(h.outcome, h.new_status) AS "To", h.how AS "How", h.reason AS "Reason",
           h.request_type AS "Request", h.decision AS "Decision", h.note AS "Note",
           NULLIF(h.assigned_to, '') AS "Assigned to"
    FROM flag_history h JOIN flags f ON f.id = h.flag_id
"""


def get_history(conn, flag_id):
    """Every change to one flag, newest first."""
    return pd.read_sql_query(f"{HISTORY_SQL} WHERE h.flag_id = ? ORDER BY h.id DESC", conn, params=(flag_id,))


def get_member_history(conn, member_id):
    """Every change to all of a member's flags, newest first."""
    return pd.read_sql_query(f"{HISTORY_SQL} WHERE f.member_id = ? ORDER BY h.id DESC", conn, params=(member_id,))
