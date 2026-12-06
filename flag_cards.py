"""The to-do item for one flag and its buttons. Used by My Follow-ups, At-Risk Members,
Member Detail and Owner Review."""

import json

import streamlit as st

from backend import actions
from backend.database import get_connection
from page_helpers import money, open_member

COLORS = {"High": "red", "Medium": "orange", "Low": "blue"}


def show_message():
    """The "Moved ... to ..." message saved before the page reloaded."""
    if "action_message" in st.session_state:
        st.success(st.session_state.pop("action_message"))


def save(action, *args):
    """Run one backend action. On success, reload the page so the item moves to its new tab."""
    conn = get_connection()
    try:
        message = action(conn, *args)
    except (ValueError, actions.NotAllowed) as error:
        st.error(str(error))
        return
    finally:
        conn.close()
    st.session_state["action_message"] = message
    st.rerun()


def show_card(item, key="", profile_button=True):
    """One flag in a box: name, severity and revenue, why, details, then the buttons for its tab."""
    with st.container(border=True):
        revenue = "Unknown" if item["revenue_at_risk"] is None else f"{money(item['revenue_at_risk'])}/yr"
        st.markdown(f"**{item['name']}** &nbsp; :{COLORS[item['severity']]}-badge[{item['severity']}] "
                    f"&nbsp; {revenue}")
        show_reason(item)

        days = item["days_since_last_visit"]
        usual = " ".join(x for x in [item["usual_days"], item["usual_time_window"]] if x)
        details = [item["plan"] or "No plan",
                   "No visits yet" if days is None else f"{days} days since last visit",
                   f"Usually {usual}" if usual else "No usual routine yet",
                   f"Flagged {(item['created_at'] or '')[:10]}",
                   f"Assigned to {item['assigned_to']}" if item["assigned_to"] else "Not assigned"]
        st.caption(" | ".join(details))
        show_buttons(item, key, profile_button)


def show_reason(item):
    """The AI sentence if the checker passed it, otherwise the template reason, plus the follow-up helper."""
    ai = item["explanation_source"] == "ai" and item["explanation"]
    st.write(item["explanation"] if ai else (item["reason"] or "No reason recorded."))
    st.caption("Source: AI (checked)" if ai else "Source: Template")
    points = json.loads(item["talking_points"] or "[]") if ai else []
    if points:
        with st.expander("Follow-up helper"):
            for point in points:
                st.markdown(f"- {point}")
            step = item["suggested_step"] or "Call this week"
            if step == "Needs owner":
                step += " (discount/freeze requests go to the owner)"
            st.write(f"Suggested next step: {step}")


def last_change(item):
    """'Phone call by staff on 2026-12-05 14:02: Left a voicemail' from the flag's newest history row."""
    if not item["last_by"]:
        return "Nothing recorded yet."
    what = " / ".join(x for x in [item["last_how"], item["last_reason"], item["last_decision"]] if x) or "Changed"
    text = f"{what} by {item['last_by']} on {item['last_at'][:16]}"
    return text + (f": {item['last_note']}" if item["last_note"] else "")


def show_buttons(item, key="", profile_button=True):
    """The buttons for the item's tab. key keeps widget names unique when a flag shows twice on a page."""
    flag_id, user = item["flag_id"], st.session_state["username"]
    k = f"{key}{flag_id}"
    tab = actions.tab_of(item["status"], item["outcome"])

    if tab == "To do":
        col1, col2, col3, col4 = st.columns(4)
        with col1.popover("Followed up"):
            follow_up_form(flag_id, user, k)
        with col2.popover("Not a concern"):
            with st.form(f"dismiss_{k}"):
                reason = st.selectbox("Reason", actions.DISMISS_REASONS, key=f"reason_{k}")
                note = st.text_input("Note (required for Other)", key=f"dismiss_note_{k}")
                if st.form_submit_button("Save"):
                    save(actions.dismiss, flag_id, user, reason, note)
        with col3.popover("Needs owner"):
            escalate_form(flag_id, user, k)
        if profile_button and col4.button("Open profile", key=f"profile_{k}"):
            open_member(item["member_id"])

    elif tab == "Followed up":
        st.write(f"**Last update:** {last_change(item)}")
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1.popover("Follow up again"):
            follow_up_form(flag_id, user, k)
        with col2.popover("Needs owner"):
            escalate_form(flag_id, user, k)
        if col3.button("Mark re-engaged", key=f"reengaged_{k}"):
            save(actions.set_outcome, flag_id, user, "Re-engaged")
        if col4.button("Mark canceled", key=f"canceled_{k}"):
            save(actions.set_outcome, flag_id, user, "Canceled")
        if profile_button and col5.button("Open profile", key=f"profile_{k}"):
            open_member(item["member_id"])

    elif tab == "Waiting on owner":
        st.write(f"**Request:** {item['request_type'] or 'Other'} - {item['last_note'] or 'no note'} "
                 f"(asked by {item['last_by'] or 'unknown'})")
        if st.session_state["role"] == "Owner":
            with st.form(f"decide_{k}"):
                note = st.text_input("Note for staff", key=f"decide_note_{k}")
                col1, col2 = st.columns(2)
                if col1.form_submit_button("Approve"):
                    save(actions.owner_decide, flag_id, user, "Owner", "Approved", note)
                if col2.form_submit_button("Decline"):
                    save(actions.owner_decide, flag_id, user, "Owner", "Declined", note)
        else:
            st.caption("Waiting for the owner")
        if profile_button and st.button("Open profile", key=f"profile_{k}"):
            open_member(item["member_id"])

    else:  # Done: read-only
        final = item["outcome"] if item["outcome"] != "Open" else "Dismissed"
        st.write(f"**{final}.** {last_change(item)}")


def follow_up_form(flag_id, user, k):
    with st.form(f"follow_{k}"):
        how = st.selectbox("How", actions.HOW_OPTIONS, key=f"how_{k}")
        note = st.text_area("Note", key=f"follow_note_{k}", placeholder="What did they say?")
        if st.form_submit_button("Save"):
            save(actions.follow_up, flag_id, user, how, note)


def escalate_form(flag_id, user, k):
    with st.form(f"escalate_{k}"):
        request_type = st.selectbox("Request", actions.REQUEST_TYPES, key=f"request_{k}")
        note = st.text_area("Note", key=f"escalate_note_{k}", placeholder="What are you asking the owner for?")
        if st.form_submit_button("Save"):
            save(actions.escalate, flag_id, user, request_type, note)
