"""Following up on flags and the owner's decisions (backend/actions.py), and the Follow-ups page."""

import os

import pytest
from streamlit.testing.v1 import AppTest

from backend import actions, auth
from backend.database import execute, fetch_one, fetch_value, get_connection

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_flag(member_id, status="New", severity="High", revenue=348, outcome="Open", assigned_to="staff"):
    """A member with one flag, assigned to the default staff login. Returns the flag id."""
    execute("INSERT INTO members (member_id, name, plan) VALUES (?, encrypt(?), 'Basic Monthly')",
            (member_id, f"Member {member_id}"))
    execute("INSERT INTO flags (member_id, flag_type, severity, reason, revenue_at_risk, status, outcome, assigned_to) "
            "VALUES (?, 'declining_regular', ?, 'Went from about 3 to 1 visits a week.', ?, ?, ?, ?)",
            (member_id, severity, revenue, status, outcome, assigned_to))
    return fetch_value("SELECT MAX(id) FROM flags")


def run(action, *args):
    conn = get_connection()
    try:
        return action(conn, *args)
    finally:
        conn.close()


def flag(flag_id):
    row = fetch_one("SELECT status, outcome FROM flags WHERE id = ?", (flag_id,))
    return row["status"], row["outcome"]


def last_history(flag_id):
    return fetch_one("SELECT username, old_status, new_status, outcome, decision, decrypt(note) AS note "
                     "FROM flag_history WHERE flag_id = ? ORDER BY id DESC LIMIT 1", (flag_id,))


# (step, note, status after, outcome after)
STEPS = [
    ("Note only", "Left a voicemail", "New", "Open"),
    ("Contacted", "Talked at the desk", "Contacted", "Open"),
    ("Escalate", "Asked for 20% off", "Escalated", "Open"),
    ("Dismiss", "", "Dismissed", "Open"),
    ("Re-engaged", "", "New", "Re-engaged"),
    ("Canceled", "", "New", "Canceled"),
]


@pytest.mark.parametrize("step, note, status, outcome", STEPS)
def test_each_step_saves_history_and_the_log(empty_db, step, note, status, outcome):
    flag_id = make_flag("M1")
    assert run(actions.record, flag_id, "staff", step, note) == f"Saved: Member M1 - {step}"
    assert flag(flag_id) == (status, outcome)
    history = last_history(flag_id)
    assert (history["username"], history["old_status"], history["new_status"]) == ("staff", "New", status)
    assert history["note"] == (note or None)
    log = fetch_one("SELECT action, details FROM audit_log WHERE username = 'staff'")
    assert log == {"action": step, "details": f"flag {flag_id}"}  # no names or notes in the log


def test_some_steps_need_a_note(empty_db):
    flag_id = make_flag("M1")
    for step in actions.NOTE_NEEDED:
        with pytest.raises(ValueError, match="Please write a note"):
            run(actions.record, flag_id, "staff", step, "  ")
    assert flag(flag_id) == ("New", "Open")
    assert fetch_value("SELECT COUNT(*) FROM flag_history") == 0


def test_owner_approves_or_declines_escalations(empty_db):
    flag_id = make_flag("M1")
    run(actions.record, flag_id, "staff", "Escalate", "Wants a freeze")
    assert run(actions.record, flag_id, "owner", "Approve", "OK for one month") == "Saved: Member M1 - Approve"
    assert flag(flag_id) == ("Contacted", "Open")  # back to staff, to tell the member
    history = last_history(flag_id)
    assert (history["old_status"], history["decision"], history["note"]) == ("Escalated", "Approved",
                                                                             "OK for one month")


def test_staff_cant_decide_or_skip_the_owner(empty_db):
    flag_id = make_flag("M1", "Escalated")
    for step in ["Approve", "Decline", "Contacted", "Dismiss"]:
        with pytest.raises(PermissionError):
            run(actions.record, flag_id, "staff", step, "x")
    run(actions.record, flag_id, "staff", "Note only", "Still waiting")  # a note is fine
    assert flag(flag_id) == ("Escalated", "Open")
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'blocked flag change'") == 4


@pytest.mark.parametrize("status, outcome", [("Dismissed", "Open"), ("Contacted", "Re-engaged"),
                                             ("Contacted", "Canceled")])
def test_done_follow_ups_cant_change(empty_db, status, outcome):
    flag_id = make_flag("M1", status, outcome=outcome)
    with pytest.raises(PermissionError):
        run(actions.record, flag_id, "staff", "Contacted", "Called")
    assert flag(flag_id) == (status, outcome)


@pytest.mark.parametrize("status, outcome, role, steps", [
    ("New", "Open", "Staff", list(actions.STEPS)),
    ("Contacted", "Open", "Staff", list(actions.STEPS)),
    ("Escalated", "Open", "Staff", ["Note only"]),
    ("Escalated", "Open", "Owner", ["Approve", "Decline"]),
    ("Dismissed", "Open", "Owner", []),
    ("Contacted", "Re-engaged", "Owner", []),
])
def test_steps_for_each_status_and_role(status, outcome, role, steps):
    assert actions.steps_for(status, outcome, role) == steps


def test_staff_can_only_change_their_own_follow_ups(empty_db):
    auth.add_staff("sam", "password1")
    mine, other, nobody = make_flag("A"), make_flag("B", assigned_to="sam"), make_flag("C", assigned_to=None)
    run(actions.record, mine, "staff", "Contacted", "Called")
    for flag_id in [other, nobody]:
        with pytest.raises(PermissionError, match="isn't assigned to staff"):
            run(actions.record, flag_id, "staff", "Contacted", "Called")
    run(actions.record, nobody, "owner", "Dismiss", "")  # the owner can act on any flag
    assert flag(nobody) == ("Dismissed", "Open")


def test_owner_assigns_one_or_all(empty_db):
    auth.add_staff("sam", "password1")
    a, b = make_flag("A", assigned_to=None), make_flag("B", assigned_to=None)
    make_flag("C", "Dismissed", assigned_to=None)  # done: never handed out
    assert run(actions.assign, a, "owner", "sam") == "Assigned Member A to sam"
    assert run(actions.assign, a, "owner", "sam") is None  # no change, nothing written
    assert run(actions.assign_all, "owner", "staff") == 1
    assert fetch_value("SELECT assigned_to FROM flags WHERE id = ?", (b,)) == "staff"
    run(actions.assign, a, "owner", None)
    assert fetch_value("SELECT assigned_to FROM flags WHERE id = ?", (a,)) is None
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'assigned follow-up'") == 3


def test_assignment_rules(empty_db):
    flag_id = make_flag("A", assigned_to=None)
    with pytest.raises(PermissionError):
        run(actions.assign, flag_id, "staff", "staff")  # staff can't assign
    for name in ["owner", "nobody"]:
        with pytest.raises(ValueError, match="isn't a staff account"):
            run(actions.assign, flag_id, "owner", name)
    with pytest.raises(ValueError, match="already done"):
        run(actions.assign, make_flag("B", "Dismissed"), "owner", "staff")


def test_assigning_doesnt_hide_the_last_note(empty_db):
    auth.add_staff("sam", "password1")
    flag_id = make_flag("A")
    run(actions.record, flag_id, "staff", "Contacted", "Left a voicemail")
    run(actions.assign, flag_id, "owner", "sam")
    conn = get_connection()
    item = actions.get_flag(conn, flag_id)
    conn.close()
    assert (item["assigned_to"], item["last_step"], item["last_note"], item["last_by"]) == \
        ("sam", "Contacted", "Left a voicemail", "staff")


def test_tabs_counts_and_order(empty_db):
    for member_id, status, outcome, severity, revenue in [
            ("A", "New", "Open", "Low", 500), ("B", "New", "Open", "High", None), ("C", "New", "Open", "High", 300),
            ("D", "Confirmed", "Open", "High", 900), ("E", "Contacted", "Open", "High", 708),
            ("F", "Escalated", "Open", "High", 100), ("G", "Dismissed", "Open", "High", 50),
            ("H", "Contacted", "Re-engaged", "High", 200)]:
        make_flag(member_id, status, severity, revenue, outcome)
    make_flag("I", assigned_to="nobody_else")
    conn = get_connection()
    tabs = {tab: [item["member_id"] for item in actions.get_tab(conn, tab)] for tab in actions.TABS}
    mine = actions.get_tab(conn, "To do", assigned_to="staff")
    counts = actions.get_counts(conn)
    conn.close()
    assert tabs == {"To do": ["D", "I", "C", "B", "A"], "Contacted": ["E"], "Escalated": ["F"], "Done": ["H", "G"]}
    assert len(mine) == 4
    assert {tab: counts[tab] for tab in tabs} == {tab: len(ids) for tab, ids in tabs.items()}
    assert counts["revenue_open"] == 500 + 300 + 900 + 708 + 100 + 348  # unknown, dismissed and closed don't count


def test_history_notes_and_dashboard_numbers(empty_db):
    auth.add_staff("sam", "password1")
    a = make_flag("A", revenue=300)
    make_flag("B", severity="Low", revenue=100, assigned_to="sam")
    make_flag("C", revenue=None, assigned_to=None)
    run(actions.record, a, "staff", "Contacted", "Called")
    run(actions.record, a, "staff", "Note only", "Will come Friday")
    conn = get_connection()
    history = actions.get_member_history(conn, "A")
    notes = actions.get_notes(conn, "A")
    everyone, mine = actions.get_counts(conn), actions.get_counts(conn, "staff")
    recent = actions.get_recent_changes(conn)
    conn.close()
    assert list(history["Note"]) == ["Will come Friday", "Called"]  # newest first
    assert [n["note"] for n in notes] == ["Will come Friday", "Called"]
    assert (everyone["open"], everyone["high"], everyone["To do"], everyone["revenue_open"]) == (3, 2, 2, 400)
    assert (mine["open"], mine["To do"], mine["contacted_week"], mine["done_week"]) == (1, 0, 1, 0)
    assert [(r["name"], r["status"]) for r in recent] == [("Member A", "Contacted")]  # notes aren't changes


def test_staff_can_only_open_their_own_members(empty_db):
    make_flag("A")
    make_flag("B", assigned_to=None)
    conn = get_connection()
    assert actions.can_open_member(conn, "staff", "Staff", "A")
    assert not actions.can_open_member(conn, "staff", "Staff", "B")
    assert actions.can_open_member(conn, "owner", "Owner", "B")
    conn.close()


# ---------- the Follow-ups page ----------

def load_page(username, role):
    app = AppTest.from_file(os.path.join(ROOT, "pages/follow_ups.py"), default_timeout=30)
    app.session_state["username"], app.session_state["role"] = username, role
    return app.run()


def test_staff_record_a_follow_up_on_the_card(empty_db):
    make_flag("A")
    make_flag("B", "Contacted")
    make_flag("C", "Escalated")
    make_flag("D", "Dismissed")
    make_flag("E", assigned_to=None)  # not theirs: not shown
    app = load_page("staff", "Staff")
    assert not app.exception
    assert app.title[0].value == "My Follow-ups"
    assert [tab.label for tab in app.tabs] == ["To do (1)", "Contacted (1)", "Escalated (1)", "Done (1)"]
    assert not app.selectbox(key="step_3").options == ["Approve", "Decline"]  # staff never decide
    assert not [box for box in app.selectbox if box.label == "Assigned to"]  # only the owner assigns

    flag_id = fetch_value("SELECT id FROM flags WHERE member_id = 'A'")
    app.selectbox(key=f"step_{flag_id}").select("Contacted")
    app.text_input(key=f"note_{flag_id}").input("Left a voicemail")
    [b for b in app.button if b.label == "Save"][0].click().run()
    assert not app.exception
    assert app.toast[0].value == "Saved: Member A - Contacted"
    assert [tab.label for tab in app.tabs][:2] == ["To do (0)", "Contacted (2)"]


def test_owner_assigns_and_decides_on_the_page(empty_db):
    auth.add_staff("sam", "password1")
    escalated = make_flag("C", "Escalated")
    open_flag = make_flag("A", assigned_to=None)
    app = load_page("owner", "Owner")
    assert app.title[0].value == "Follow-ups"
    assert app.selectbox(key=f"step_{escalated}").options == ["Approve", "Decline"]

    app.selectbox(key=f"assign_{open_flag}").select("sam").run()  # saved as soon as it's picked
    assert fetch_value("SELECT assigned_to FROM flags WHERE id = ?", (open_flag,)) == "sam"
    assert app.toast[0].value == "Assigned Member A to sam"

    make_flag("B", assigned_to=None)
    app.run()
    [box for box in app.selectbox if box.label == "Give all unassigned to"][0].select("staff")
    [b for b in app.button if b.label == "Assign"][0].click().run()
    assert app.toast[0].value == "Assigned 1 follow-ups to staff"
