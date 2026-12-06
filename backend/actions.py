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

# Where a flag may go from each status (the design's status machine).
# Contacted -> Contacted adds another follow-up. Re-engaged and Canceled are outcomes: they close the flag.
ALLOWED_MOVES = {
    "New": ["Confirmed", "Dismissed"],
    "Confirmed": ["Contacted", "Escalated", "Dismissed"],
    "Contacted": ["Contacted", "Escalated", "Re-engaged", "Canceled"],
    "Escalated": ["Contacted"],  # only the owner, with a decision
}

# The button word for each move, so every page uses the same words
STEP_NAMES = {"Confirmed": "Confirm", "Contacted": "Contacted", "Escalated": "Escalate", "Dismissed": "Dismiss",
              "Re-engaged": "Re-engaged", "Canceled": "Canceled"}

# The four tabs on the follow-up pages, and which flags go in each
TABS = {
    "To do": "f.outcome = 'Open' AND f.status IN ('New', 'Confirmed')",
    "Contacted": "f.outcome = 'Open' AND f.status = 'Contacted'",
    "Escalated": "f.outcome = 'Open' AND f.status = 'Escalated'",
    "Done": "(f.outcome != 'Open' OR f.status = 'Dismissed')",
}
OPEN = "f.outcome = 'Open' AND f.status != 'Dismissed'"


class NotAllowed(Exception):
    """A move that ALLOWED_MOVES doesn't allow, or staff trying to make the owner's decision."""


def tab_of(status, outcome):
    """Which tab a flag belongs in."""
    if outcome != "Open" or status == "Dismissed":
        return "Done"
    return {"Contacted": "Contacted", "Escalated": "Escalated"}.get(status, "To do")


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
    return f"Moved {flag['name']} to {outcome or new}"  # the status word, like Confirmed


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


def confirm(conn, flag_id, username, note=""):
    """Staff agree the member is drifting. The note is optional."""
    return move(conn, flag_id, username, "Confirmed", (note or "").strip())


def follow_up(conn, flag_id, username, how, note):
    """Staff talked to the member (outside the app). Can be done again to add another note."""
    check_choice(how, HOW_OPTIONS, "How")
    return move(conn, flag_id, username, "Contacted", check_note(note, "what happened"), how=how)


def dismiss(conn, flag_id, username, reason, note=""):
    """Dismiss: not a concern. Flagging leaves the member alone for 28 days unless a High signal appears."""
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


def add_note(conn, flag_id, username, note):
    """A note on a flag without changing its status. Staff can only add notes to their own follow-ups."""
    note = check_note(note)
    flag = get_flag_row(conn, flag_id)
    if role_of(conn, username) != "Owner" and flag["assigned_to"] != username:
        refuse(conn, username, f"{flag['name']} isn't assigned to {username} (flag {flag_id})")
    conn.execute("INSERT INTO flag_history (flag_id, username, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
                 (flag_id, username, flag["status"], flag["status"], note))
    log(conn, username, "added note", f"{flag['name']} (flag {flag_id}). {note}")
    conn.commit()
    return f"Added a note for {flag['name']}"


def next_steps(status, outcome, role):
    """The buttons a role may use on a flag right now, like ["Confirm", "Dismiss"]."""
    if outcome != "Open" or status == "Dismissed":
        return []
    if status == "Escalated":
        return ["Approve", "Decline"] if role == "Owner" else []
    return [STEP_NAMES[to] for to in ALLOWED_MOVES[status]]


def update_status(conn, flag_id, username, role, step, note="", how=None, reason=None, request_type=None):
    """One way in for every status button (step is a word from next_steps)."""
    if step == "Confirm":
        return confirm(conn, flag_id, username, note)
    if step == "Contacted":
        return follow_up(conn, flag_id, username, how, note)
    if step == "Escalate":
        return escalate(conn, flag_id, username, request_type, note)
    if step == "Dismiss":
        return dismiss(conn, flag_id, username, reason, note)
    if step in OUTCOMES:
        return set_outcome(conn, flag_id, username, step)
    if step in ("Approve", "Decline"):
        return owner_decide(conn, flag_id, username, role, "Approved" if step == "Approve" else "Declined", note)
    raise ValueError(f"Unknown step: {step}")


# ---------- reading ----------

# One row per flag, with the member's profile and the flag's newest history row
ITEM_SQL = """
    SELECT f.id AS flag_id, f.member_id, m.name, m.plan, COALESCE(f.severity, 'Low') AS severity, f.reason,
           f.flag_type, f.signals, f.flag_evidence, f.revenue_at_risk, f.status, f.outcome, f.request_type,
           f.assigned_to, f.created_at, f.explanation, f.explanation_source, f.suggested_step,
           p.days_since_last_visit, p.usual_days, p.usual_time_window, p.last_visit,
           p.baseline_visits_per_week, p.recent_visits_per_week,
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


def get_counts(conn, staff=None):
    """Numbers for the Dashboard (FR-09). staff: only the follow-ups assigned to that staff member."""
    mine = " AND f.assigned_to = ?" if staff else ""
    params = (staff,) if staff else ()

    def count(where, value="COUNT(*)"):
        return conn.execute(f"SELECT {value} FROM flags f WHERE {where}{mine}", params).fetchone()[0]

    counts = {tab: count(where) for tab, where in TABS.items()}
    for outcome in OUTCOMES:
        counts[outcome] = count(f"f.outcome = '{outcome}'")
    counts["Dismissed"] = count("f.status = 'Dismissed'")
    counts["open"] = count(OPEN)
    counts["high"] = count(f"{OPEN} AND f.severity = 'High'")
    counts["revenue_open"] = count(OPEN, "COALESCE(SUM(f.revenue_at_risk), 0)")
    counts["Unassigned"] = count(f"{OPEN} AND f.assigned_to IS NULL")
    counts["new_this_week"] = count("f.created_at >= datetime('now', 'localtime', '-7 days')")

    # What this person (or everyone) did in the last 7 days, from the history
    week = "h.changed_at >= datetime('now', 'localtime', '-7 days') AND h.assigned_to IS NULL"
    who = " AND h.username = ?" if staff else ""
    counts["contacted_week"] = conn.execute(
        f"SELECT COUNT(*) FROM flag_history h WHERE {week} AND h.new_status = 'Contacted' AND h.outcome IS NULL "
        f"AND h.decision IS NULL{who}", params).fetchone()[0]
    counts["done_week"] = conn.execute(
        f"SELECT COUNT(*) FROM flag_history h WHERE {week} AND (h.outcome IS NOT NULL OR "
        f"(h.new_status = 'Dismissed' AND h.old_status != 'Dismissed')){who}", params).fetchone()[0]
    return counts


def get_status_summary(conn, this_month=False):
    """For the Dashboard's Summary box: members, open flags and flags in each status.
    this_month: only members who joined and flags created this calendar month."""
    month = "strftime('%Y-%m', {}) = strftime('%Y-%m', 'now', 'localtime')"
    flags_when = f" AND {month.format('f.created_at')}" if this_month else ""
    members_when = f" WHERE {month.format('join_date')}" if this_month else ""
    # "Members 0" next to 102 open flags looked broken, so this month's row says what it counts
    members_label = "New members this month" if this_month else "Members"
    rows = {members_label: conn.execute(f"SELECT COUNT(*) FROM members{members_when}").fetchone()[0],
            "Open flags": conn.execute(f"SELECT COUNT(*) FROM flags f WHERE {OPEN}{flags_when}").fetchone()[0]}
    for status in ["Confirmed", "Contacted", "Escalated", "Dismissed"]:
        rows[status] = conn.execute(f"SELECT COUNT(*) FROM flags f WHERE f.status = ?{flags_when}",
                                    (status,)).fetchone()[0]
    return rows


def get_recent_changes(conn, limit=10, staff=None):
    """The newest status changes (not assignments or notes): name, new status, who and when."""
    mine = " AND f.assigned_to = ?" if staff else ""
    rows = conn.execute(f"""
        SELECT m.name, f.member_id, COALESCE(h.outcome, h.new_status) AS status, h.username, h.changed_at
        FROM flag_history h JOIN flags f ON f.id = h.flag_id JOIN members m ON m.member_id = f.member_id
        WHERE h.assigned_to IS NULL AND (h.old_status != h.new_status OR h.outcome IS NOT NULL
                                         OR h.decision IS NOT NULL OR h.how IS NOT NULL){mine}
        ORDER BY h.id DESC LIMIT ?""", ((staff,) if staff else ()) + (limit,))
    return [dict(row) for row in rows]


def get_open_flags(conn):
    """Every open flag for the At-Risk table, most urgent first."""
    return [dict(row) for row in conn.execute(f"{ITEM_SQL} WHERE {OPEN} {ORDER}")]


def get_notes(conn, member_id, limit=3):
    """The newest notes written on a member's flags."""
    rows = conn.execute("""
        SELECT h.note, h.username, h.changed_at FROM flag_history h JOIN flags f ON f.id = h.flag_id
        WHERE f.member_id = ? AND h.assigned_to IS NULL AND COALESCE(h.note, '') != ''
              AND h.note != 'Closed by the flagging run'
        ORDER BY h.id DESC LIMIT ?""", (member_id, limit))
    return [dict(row) for row in rows]


def can_open_member(conn, username, role, member_id):
    """The owner can open anyone. Staff only members with a follow-up assigned to them."""
    if role == "Owner":
        return True
    return conn.execute("SELECT 1 FROM flags WHERE member_id = ? AND assigned_to = ?",
                        (member_id, username)).fetchone() is not None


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


def get_member_history(conn, member_id):
    """Every change to all of a member's flags, newest first."""
    return pd.read_sql_query(f"{HISTORY_SQL} WHERE f.member_id = ? ORDER BY h.id DESC", conn, params=(member_id,))
