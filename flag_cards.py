"""The card for one flag and its "Update status" form. Every flag card in the app comes from show_card():
Dashboard, My Follow-ups / All Follow-ups and Owner Review. Member Detail reuses status_form() and show_reason()."""

import json

import streamlit as st

from backend import actions, flags
from backend.database import get_connection
from page_helpers import money, open_member


def save(step, item, **fields):
    """Run one status change. On success, reload the page so the card moves to its new tab."""
    conn = get_connection()
    try:
        message = actions.update_status(conn, item["flag_id"], st.session_state["username"],
                                        st.session_state["role"], step, **fields)
    except (ValueError, actions.NotAllowed) as error:
        st.error(str(error))
        return
    finally:
        conn.close()
    st.session_state["action_message"] = message
    st.rerun()


def show_card(item, key="", compact=False):
    """One flag in a bordered box: name and SEVERITY, a grey details line, why, then the buttons.
    compact: just the top lines and a View button (for the Dashboard)."""
    with st.container(border=True):
        revenue = "price unknown" if item["revenue_at_risk"] is None else f"{money(item['revenue_at_risk'])}/yr"
        st.markdown(f"**{item['name']}** &nbsp; :gray-badge[{item['severity'].upper()}] &nbsp; {revenue}")
        usual = " ".join(x for x in [item["usual_days"], item["usual_time_window"]] if x)
        details = [flags.LABELS.get(item["flag_type"], item["flag_type"] or "Flag"),
                   f"Usually {usual}" if usual else "No usual time yet",
                   f"Assigned to {item['assigned_to']}" if item["assigned_to"] else "Not assigned"]
        if not compact:
            details.append(f"Flagged {(item['created_at'] or '')[:10]}")
        st.caption(" | ".join(details))

        if not compact:
            show_reason(item)
            show_last_update(item)

        k = f"{key}{item['flag_id']}"
        _, middle, right = st.columns([3, 1.2, 0.8])
        if not compact and actions.next_steps(item["status"], item["outcome"], st.session_state["role"]):
            with middle.popover("Update status", width="stretch"):
                status_form(item, k)
        if right.button("View", key=f"view_{k}", width="stretch"):
            open_member(item["member_id"])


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
                step += " (use Escalate: discounts and freezes are the owner's call)"
            st.write(f"Suggested next step: {step}")


def last_change(item):
    """'Phone call by staff on 2026-12-05 14:02: Left a voicemail' from the flag's newest history row."""
    if not item["last_by"]:
        return "Nothing recorded yet."
    what = " / ".join(x for x in [item["last_how"], item["last_reason"], item["last_decision"]] if x) or "Changed"
    text = f"{what} by {item['last_by']} on {item['last_at'][:16]}"
    return text + (f": {item['last_note']}" if item["last_note"] else "")


def show_last_update(item):
    """One grey line about what happened last, for flags that are past To do."""
    tab = actions.tab_of(item["status"], item["outcome"])
    if tab == "Escalated":
        st.caption(f"Request: {item['request_type'] or 'Other'} - {item['last_note'] or 'no note'} "
                   f"(asked by {item['last_by'] or 'unknown'})")
        if st.session_state["role"] != "Owner":
            st.caption("Waiting for the owner")
    elif tab == "Done":
        final = item["outcome"] if item["outcome"] != "Open" else "Dismissed"
        st.caption(f"{final.upper()}. {last_change(item)}")
    elif item["last_by"]:
        st.caption(f"Last update: {last_change(item)}")


def status_form(item, k):
    """Pick the new status, fill in what it needs, Save. Only shows the steps this role may take."""
    steps = actions.next_steps(item["status"], item["outcome"], st.session_state["role"])
    if not steps:
        st.caption("Nothing to update: waiting for the owner." if item["status"] == "Escalated" else "Closed.")
        return
    step = st.radio("New status", steps, key=f"step_{k}", horizontal=True)  # outside the form so the fields change
    with st.form(f"status_{k}"):
        fields = {}
        if step == "Contacted":
            fields["how"] = st.selectbox("How you reached them", actions.HOW_OPTIONS, key=f"how_{k}")
        elif step == "Dismiss":
            fields["reason"] = st.selectbox("Why it's not a concern", actions.DISMISS_REASONS, key=f"reason_{k}")
        elif step == "Escalate":
            fields["request_type"] = st.selectbox("What they're asking for", actions.REQUEST_TYPES, key=f"request_{k}")
        if step in ("Contacted", "Escalate"):
            label = "Note (required)"
        else:
            label = "Note (required for Other)" if step == "Dismiss" else "Note (optional)"
        if step not in actions.OUTCOMES:
            fields["note"] = st.text_area(label, key=f"note_{k}")
        if st.form_submit_button("Save", type="primary"):
            save(step, item, **fields)
