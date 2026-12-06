"""Staff follow-ups and owner decisions (backend/actions.py), and the At-Risk to-do page."""

import os

import pytest
from streamlit.testing.v1 import AppTest

from backend import actions
from backend.database import execute, fetch_one, fetch_value, get_connection

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_flag(member_id, status="New", severity="High", revenue=348, outcome="Open"):
    """A member with one flag. Returns the flag id."""
    execute("INSERT INTO members (member_id, name, plan) VALUES (?, ?, 'Basic Monthly')", (member_id, f"Member {member_id}"))
    execute("INSERT INTO flags (member_id, flag_type, severity, reason, revenue_at_risk, status, outcome) "
            "VALUES (?, 'declining_regular', ?, 'Went from about 3 to 1 visits a week.', ?, ?, ?)",
            (member_id, severity, revenue, status, outcome))
    return fetch_value("SELECT MAX(id) FROM flags")


def run(action, *args):
    conn = get_connection()
    try:
        return action(conn, *args)
    finally:
        conn.close()


def flag(flag_id):
    return fetch_one("SELECT status, outcome, request_type FROM flags WHERE id = ?", (flag_id,))


def last_history(flag_id):
    return fetch_one("SELECT * FROM flag_history WHERE flag_id = ? ORDER BY id DESC LIMIT 1", (flag_id,))


# Every allowed move: (starting status, action, its arguments, status after, outcome after)
MOVES = [
    ("New", actions.follow_up, ("Phone call", "Left a voicemail"), "Contacted", "Open"),
    ("New", actions.dismiss, ("Vacation", "Back in January"), "Dismissed", "Open"),
    ("New", actions.escalate, ("Freeze", "Wants a 2 month freeze"), "Escalated", "Open"),
    ("Confirmed", actions.follow_up, ("In person", "Talked at the desk"), "Contacted", "Open"),
    ("Confirmed", actions.dismiss, ("Injury", ""), "Dismissed", "Open"),
    ("Confirmed", actions.escalate, ("Discount", "Asked for 20% off"), "Escalated", "Open"),
    ("Contacted", actions.follow_up, ("Text from staff phone", "Texted again"), "Contacted", "Open"),
    ("Contacted", actions.escalate, ("Other", "Wants to switch plans"), "Escalated", "Open"),
    ("Contacted", actions.set_outcome, ("Re-engaged",), "Contacted", "Re-engaged"),
    ("Contacted", actions.set_outcome, ("Canceled",), "Contacted", "Canceled"),
]


@pytest.mark.parametrize("start, action, args, status, outcome", MOVES)
def test_each_allowed_move_writes_history_and_audit_log(empty_db, start, action, args, status, outcome):
    flag_id = make_flag("M1", start)
    message = run(action, flag_id, "staff", *args)
    assert (flag(flag_id)["status"], flag(flag_id)["outcome"]) == (status, outcome)
    assert message.startswith("Moved Member M1 to ")
    history = last_history(flag_id)
    assert (history["username"], history["old_status"], history["new_status"]) == ("staff", start, status)
    assert history["changed_at"]
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE username = 'staff' AND details LIKE 'Member M1%'") == 1


def test_owner_decision_moves_escalated_to_contacted(empty_db):
    flag_id = make_flag("M1")
    run(actions.escalate, flag_id, "staff", "Discount", "Asked for 20% off")
    assert flag(flag_id)["request_type"] == "Discount"
    message = run(actions.owner_decide, flag_id, "owner", "Owner", "Approved", "OK, 20% for 3 months")
    assert message == "Moved Member M1 to Followed up"
    assert flag(flag_id)["status"] == "Contacted"
    history = last_history(flag_id)
    assert (history["old_status"], history["decision"], history["note"]) == ("Escalated", "Approved",
                                                                             "OK, 20% for 3 months")


def test_staff_cant_approve_or_decline(empty_db):
    flag_id = make_flag("M1", "Escalated")
    for decision in actions.DECISIONS:
        with pytest.raises(actions.NotAllowed):
            run(actions.owner_decide, flag_id, "staff", "Staff", decision, "")
    # Staff can't skip the owner with a follow-up either
    with pytest.raises(actions.NotAllowed):
        run(actions.follow_up, flag_id, "staff", "Phone call", "Called")
    assert flag(flag_id)["status"] == "Escalated"
    assert fetch_value("SELECT COUNT(*) FROM flag_history") == 0
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'blocked flag change'") == 3


@pytest.mark.parametrize("start, outcome, action, args", [
    ("Dismissed", "Open", actions.follow_up, ("Phone call", "Called")),
    ("Dismissed", "Open", actions.escalate, ("Discount", "Asking")),
    ("New", "Open", actions.set_outcome, ("Re-engaged",)),
    ("Escalated", "Open", actions.dismiss, ("Vacation", "")),
    ("Contacted", "Re-engaged", actions.follow_up, ("Phone call", "Called")),
    ("Contacted", "Canceled", actions.set_outcome, ("Re-engaged",)),
])
def test_disallowed_moves_raise_and_are_logged(empty_db, start, outcome, action, args):
    flag_id = make_flag("M1", start, outcome=outcome)
    with pytest.raises(actions.NotAllowed):
        run(action, flag_id, "staff", *args)
    assert (flag(flag_id)["status"], flag(flag_id)["outcome"]) == (start, outcome)
    assert fetch_value("SELECT COUNT(*) FROM flag_history") == 0
    assert "can't go from" in fetch_value("SELECT details FROM audit_log WHERE action = 'blocked flag change'")


def test_follow_up_needs_a_note_and_real_choices(empty_db):
    flag_id = make_flag("M1")
    for note in ["", "   ", None]:
        with pytest.raises(ValueError, match="Please write"):
            run(actions.follow_up, flag_id, "staff", "Phone call", note)
    with pytest.raises(ValueError):
        run(actions.follow_up, flag_id, "staff", "Email blast", "Sent")  # not a way staff reach members
    with pytest.raises(ValueError):
        run(actions.escalate, flag_id, "staff", "Discount", "")
    with pytest.raises(ValueError):
        run(actions.dismiss, flag_id, "staff", "Other", "")  # Other needs a note
    assert flag(flag_id)["status"] == "New"
    assert fetch_value("SELECT COUNT(*) FROM flag_history") == 0


def test_allowed_moves_cover_every_open_status():
    assert set(actions.ALLOWED_MOVES) == {"New", "Confirmed", "Contacted", "Escalated"}
    assert "Dismissed" not in actions.ALLOWED_MOVES  # a dismissed flag can't move


def test_re_engaged_moves_the_item_to_done(empty_db):
    flag_id = make_flag("M1", "Contacted")
    conn = get_connection()
    assert [item["flag_id"] for item in actions.get_tab(conn, "Followed up")] == [flag_id]
    actions.set_outcome(conn, flag_id, "staff", "Re-engaged")
    assert actions.get_tab(conn, "Followed up") == []
    done = actions.get_tab(conn, "Done")
    conn.close()
    assert [(item["flag_id"], item["outcome"], item["last_by"]) for item in done] == [(flag_id, "Re-engaged", "staff")]


def test_counts_for_each_tab(empty_db):
    make_flag("A", "New", revenue=348)
    make_flag("B", "Confirmed", revenue=None)
    make_flag("C", "Contacted", revenue=708)
    make_flag("D", "Escalated", revenue=100)
    make_flag("E", "Dismissed", revenue=500)
    make_flag("F", "Contacted", outcome="Re-engaged", revenue=200)
    make_flag("G", "Contacted", outcome="Canceled", revenue=300)
    conn = get_connection()
    counts = actions.get_counts(conn)
    tab_sizes = {tab: len(actions.get_tab(conn, tab)) for tab in actions.TABS}
    conn.close()
    assert tab_sizes == {"To do": 2, "Followed up": 1, "Waiting on owner": 1, "Done": 3}
    assert {key: counts[key] for key in tab_sizes} == tab_sizes
    assert (counts["Re-engaged"], counts["Canceled"], counts["Dismissed"]) == (1, 1, 1)
    assert counts["revenue_open"] == 348 + 708 + 100  # unknown revenue, dismissed and closed don't count


def test_order_filters_and_plain_text_search(empty_db):
    rows = [("A", "Low", 500), ("B", "High", None), ("C", "High", 300), ("D", "High", 900), ("E", "Medium", 50)]
    for member_id, severity, revenue in rows:
        make_flag(member_id, severity=severity, revenue=revenue)
    execute("UPDATE members SET name = 'Pat 50%_off' WHERE member_id = 'E'")
    conn = get_connection()
    order = [item["member_id"] for item in actions.get_tab(conn, "To do")]
    only_high = [item["member_id"] for item in actions.get_tab(conn, "To do", ["High"])]
    found = [item["member_id"] for item in actions.get_tab(conn, "To do", search="member c")]
    special = [item["member_id"] for item in actions.get_tab(conn, "To do", search="%_")]
    nothing = actions.get_tab(conn, "To do", [])
    conn.close()
    assert order == ["D", "C", "B", "E", "A"]  # severity, then revenue with Unknown last
    assert only_high == ["D", "C", "B"]
    assert found == ["C"]
    assert special == ["E"]  # % and _ are plain characters, not patterns
    assert nothing == []


def test_history_for_a_flag_and_a_member(empty_db):
    flag_id = make_flag("M1")
    run(actions.follow_up, flag_id, "staff", "Phone call", "Left a voicemail")
    run(actions.escalate, flag_id, "staff", "Freeze", "Wants a freeze")
    conn = get_connection()
    history = actions.get_history(conn, flag_id)
    by_member = actions.get_member_history(conn, "M1")
    conn.close()
    assert list(history["To"]) == ["Escalated", "Contacted"]  # newest first
    assert list(history["How"].fillna("-")) == ["-", "Phone call"]
    assert history.equals(by_member)


def load_at_risk(username, role):
    app = AppTest.from_file(os.path.join(ROOT, "pages/at_risk.py"), default_timeout=30)
    app.session_state["username"] = username
    app.session_state["role"] = role
    return app.run()


def test_at_risk_page_shows_each_tab_for_staff(empty_db):
    make_flag("A", "New")
    make_flag("B", "Contacted")
    make_flag("C", "Escalated")
    make_flag("D", "Dismissed")
    app = load_at_risk("staff", "Staff")
    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["To do (1)", "Followed up (1)", "Waiting on owner (1)", "Done (1)"]
    assert any(caption.value == "Waiting for the owner" for caption in app.caption)
    assert not [button for button in app.button if button.label in ("Approve", "Decline")]

    # Record a follow-up: the item moves from To do to Followed up
    flag_id = fetch_value("SELECT id FROM flags WHERE member_id = 'A'")
    app.text_area(key=f"follow_note_{flag_id}").input("Left a voicemail")
    save = [button for button in app.button if button.label == "Save"][0]  # the first card's Followed up form
    save.click().run()
    assert not app.exception
    assert app.success[0].value == "Moved Member A to Followed up"
    assert [tab.label for tab in app.tabs][:2] == ["To do (0)", "Followed up (2)"]
    assert fetch_value("SELECT how FROM flag_history WHERE flag_id = ?", (flag_id,)) == "Phone call"


def test_owner_sees_approve_and_decline(empty_db):
    make_flag("C", "Escalated")
    app = load_at_risk("owner", "Owner")
    assert {"Approve", "Decline"} <= {button.label for button in app.button}
    [button for button in app.button if button.label == "Approve"][0].click().run()
    assert app.success[0].value == "Moved Member C to Followed up"
    assert fetch_value("SELECT decision FROM flag_history") == "Approved"
