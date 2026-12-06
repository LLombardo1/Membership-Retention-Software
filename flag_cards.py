"""The card for one follow-up, used on the Dashboard, Follow-ups and Member Detail."""

from contextlib import closing

import streamlit as st

from backend import actions, auth, flags
from backend.database import get_connection
from page_helpers import money, open_member


def show_card(item, key="", compact=False, open_button=True):
    """Name and severity, why they were flagged, then the follow-up form.
    compact: just the name line and an Open button (for the Dashboard)."""
    role = st.session_state["role"]
    k = f"{key}{item['flag_id']}"
    with st.container(border=True):
        top = f"**{item['name']}** &nbsp; :gray-badge[{item['severity']}]"
        if role == "Owner":  # staff never see money
            top += " &nbsp; " + ("price unknown" if item["revenue_at_risk"] is None
                                 else f"{money(item['revenue_at_risk'])}/yr")
        if compact:
            left, right = st.columns([4, 1], vertical_alignment="center")
            left.markdown(top)
            if right.button("Open", key=f"open_{k}", width="stretch"):
                open_member(item["member_id"])
            return

        st.markdown(top)
        show_reason(item)
        if item["last_by"]:
            note = f": {item['last_note']}" if item["last_note"] else ""
            st.caption(f"Last: {item['last_step']} by {item['last_by']}, {item['last_at'][:16]}{note}")
        follow_up_form(item, k)

        left, right = st.columns([4, 1], vertical_alignment="bottom")
        if role == "Owner" and actions.tab_of(item["status"], item["outcome"]) != "Done":
            assign_box(item, k, left)
        elif item["assigned_to"]:
            left.caption(f"Assigned to {item['assigned_to']}")
        if open_button and right.button("Open", key=f"open_{k}", width="stretch"):
            open_member(item["member_id"])


def show_reason(item):
    """The 2 sentences (AI or template) and the suggested next step."""
    ai = item["explanation_source"] == "ai" and item["explanation"]
    st.write(item["explanation"] if ai else (item["reason"] or "No reason recorded."))
    step = (item["suggested_step"] if ai else None) or flags.template_step(item["flag_type"])
    if step == "Needs owner":
        step += " (Escalate it)"
    st.caption(f"Next step: {step} | Source: {'AI' if ai else 'Template'}")


def follow_up_form(item, k):
    """Pick what happened, write a note, Save."""
    steps = actions.steps_for(item["status"], item["outcome"], st.session_state["role"])
    if not steps:
        return
    with st.form(f"follow_up_{k}", border=False, clear_on_submit=True):
        step_col, note_col, save_col = st.columns([1.2, 3, 0.8], vertical_alignment="bottom")
        step = step_col.selectbox("What happened", steps, key=f"step_{k}")
        note = note_col.text_input("Note", key=f"note_{k}")
        if save_col.form_submit_button("Save", type="primary", width="stretch"):
            try:
                with closing(get_connection()) as conn:
                    st.session_state["action_message"] = actions.record(conn, item["flag_id"],
                                                                        st.session_state["username"], step, note)
            except (ValueError, PermissionError) as error:
                st.error(str(error))
                return
            st.rerun()


def save_assignment(flag_id, k):
    """Runs when the owner picks someone in a card's Assigned to box."""
    with closing(get_connection()) as conn:
        message = actions.assign(conn, flag_id, st.session_state["username"], st.session_state[f"assign_{k}"])
    st.session_state["action_message"] = message or "Nothing changed"


def assign_box(item, k, where):
    staff = [""] + auth.list_staff()
    current = item["assigned_to"] if item["assigned_to"] in staff else ""
    where.selectbox("Assigned to", staff, index=staff.index(current), key=f"assign_{k}",
                    format_func=lambda name: name or "Not assigned", on_change=save_assignment,
                    args=(item["flag_id"], k))
