"""Helpers shared by every page: database setup, login check, and the pieces every page is built from."""

import os

import streamlit as st

from backend import auth, database, explain, flags, queries


@st.cache_resource
def _create_database(db_path):
    database.create_tables()
    auth.create_default_users()


def setup_database():
    """Create the tables once per server start, or again if the file was deleted."""
    path = database.get_db_path()
    if not os.path.exists(path):
        _create_database.clear()
    _create_database(path)


def require_login(owner_only=False):
    """Stop the page unless someone is logged in (and is the owner, for owner-only pages)."""
    setup_database()
    if "username" not in st.session_state:
        st.warning("Please log in")
        st.stop()
    show_sidebar()
    if owner_only and st.session_state["role"] != "Owner":
        st.error("Only the owner can view this page.")
        queries.log_action(st.session_state["username"], "blocked from owner page")
        if st.button("Go to my Dashboard"):
            st.switch_page("pages/dashboard.py")
        st.stop()


def show_sidebar():
    """Who is logged in, under the menu. Log out clears the session and goes back to the login screen."""
    with st.sidebar:
        st.divider()
        st.caption(f"Logged in as {st.session_state['username']} ({st.session_state['role']})")
        if st.button("Log out", width="stretch"):
            queries.log_action(st.session_state["username"], "logged out")
            st.session_state.clear()
            st.switch_page("pages/login.py")


# ---------- the pieces every page is built from ----------

def page_header(title, breadcrumb="", button=None):
    """Title and grey breadcrumb on the left, at most one main button on the right.
    button is (label, page). Returns the two right-hand columns for a filter or a popover."""
    left, middle, right = st.columns([3, 1.2, 1], vertical_alignment="bottom")
    left.title(title)
    if breadcrumb:
        left.caption(breadcrumb)
    if button and right.button(button[0], type="primary", width="stretch"):
        st.switch_page(button[1])
    return middle, right


def stat_row(cards):
    """Numbers side by side. cards is a list of (label, value)."""
    for column, (label, value) in zip(st.columns(len(cards)), cards):
        column.metric(label, value)


def empty_state(text):
    st.info(text)


def show_message():
    """The message saved before the page reloaded, like "Moved Ana to Contacted"."""
    if "action_message" in st.session_state:
        st.toast(st.session_state.pop("action_message"))


def open_member(member_id):
    st.session_state["member_id"] = member_id
    st.switch_page("pages/member_detail.py")


def money(amount):
    """948 -> '$948', 79.5 -> '$79.50'"""
    amount = amount or 0
    if amount == int(amount):
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"


# ---------- the Run report button and pop-up (Upload CSVs and At-Risk Members, owner only) ----------

STEPS = 3  # building profiles, finding at-risk members, explanations


@st.dialog("Run report")
def report_dialog():
    """Run saves the choice and reloads the page, which closes the pop-up and starts the report."""
    key, _ = explain.get_ai_settings()
    use_ai = st.toggle("Write explanations with AI", value=bool(key), disabled=not key)
    st.caption("Only numbers are sent to the AI, never names." if key else "No AI key set, so template sentences are used.")
    if st.button("Run", type="primary"):
        st.session_state["report_ai"] = use_ai and bool(key)  # this run only
        st.rerun()


def run_report_button(where=st):
    if where.button("Run report", type="primary", width="stretch", key="run_report"):
        report_dialog()


def show_report():
    """If Run was just clicked, run the report with a progress box and show what it found."""
    if "report_ai" not in st.session_state:
        return
    use_ai = st.session_state.pop("report_ai")
    with st.status("Running the report...", expanded=True) as box:
        bar = st.progress(0.0)
        lines = {}

        def progress(step, text):
            # one line per step, updated in place (like "request 2 of 5")
            if step not in lines:
                lines[step] = st.empty()
            lines[step].write(f"{step}. {text}")
            bar.progress((step - 1) / STEPS)

        try:
            result = flags.run_all(st.session_state["username"], use_ai, progress)
        except Exception as error:  # never show a traceback
            box.update(label="The report stopped", state="error")
            st.error(f"The report stopped: {error}. Your imported data is safe, so you can run it again.")
            return
        counts, ai = result["counts"], result["ai"]
        box.update(label=f"Done: {sum(counts.values())} members flagged", state="complete", expanded=False)

    stat_row([("Flagged", sum(counts.values())), ("High", counts["High"]), ("Medium", counts["Medium"]),
              ("Low", counts["Low"]), ("AI Explanations", ai["written"] if ai else 0)])
    if ai and (ai["error"] or "").startswith("HTTP 429"):
        st.info("Daily AI limit reached, so template sentences were used for the rest. "
                "They'll be AI-written next time you run the report.")
    elif ai and ai["stopped"]:
        st.caption(explain.summary(ai))
