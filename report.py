"""The "Run report" button, its pop-up (AI on or off for this run) and its progress screen.
Used on Upload CSVs (after importing) and at the top of At-Risk Members (to re-run without uploading).
Both pages are owner only."""

import streamlit as st

from backend import explain, flags
from backend.database import fetch_value
from page_helpers import stat_row

STEPS = 3  # building profiles, finding at-risk members, AI explanations (or templates)
LIMIT_MESSAGE = ("Daily AI limit reached; template sentences used for the rest. They'll be AI-written next time "
                 "you run the report.")


@st.dialog("Run report")
def report_dialog():
    """The pop-up. Run saves the choice and reloads the page, which closes the pop-up and starts the report."""
    st.write("This finds members whose visits dropped and ranks them by risk.")
    key, _ = explain.get_ai_settings()
    use_ai = st.toggle("Use AI to write explanations (Gemini)", value=bool(key), disabled=not key)
    if key:
        st.caption("AI writes 2 short sentences per High/Medium member. Only numbers are sent, never names. "
                   "If off, or if the daily AI limit is reached, template sentences are used.")
    else:
        st.caption("No AI key set: template sentences will be used.")
    run, cancel = st.columns(2)
    if run.button("Run", type="primary", width="stretch"):
        st.session_state["report_ai"] = use_ai and bool(key)  # this run only, never saved as a setting
        st.rerun()
    if cancel.button("Cancel", width="stretch"):
        st.rerun()


def run_report_button(where=st, label="Run report"):
    """The button that opens the pop-up. where: the column (or the page) to put it in."""
    if where.button(label, type="primary", width="stretch", key="run_report"):
        report_dialog()


def show_report():
    """If Run was just clicked, run the report with a progress screen and show what it found."""
    if "report_ai" not in st.session_state:
        return
    use_ai = st.session_state.pop("report_ai")
    with st.status("Running the report...", expanded=True) as box:
        bar = st.progress(0.0)
        lines = {}

        def progress(step, text):
            """Called by the backend at each step. A step's line is updated in place (like "batch 2 of 5")."""
            if step not in lines:
                lines[step] = st.empty()
            lines[step].write(f"{step}. {text}")
            bar.progress((step - 1) / STEPS)

        try:
            result = flags.run_all(st.session_state["username"], use_ai, progress)
        except Exception as error:  # never show a traceback to the owner
            box.update(label="The report stopped", state="error")
            st.error(f"The report stopped: {error}.\n\nYour imported data is safe. How to fix: run the report again.")
            return
        bar.progress(1.0)
        counts, ai = result["counts"], result["ai"]
        box.update(label=f"Done: {sum(counts.values())} members flagged", state="complete")

    # Open flags still showing a template sentence (Low ones, AI off, or AI didn't write them)
    templates = fetch_value("SELECT COUNT(*) FROM flags WHERE outcome = 'Open' AND status != 'Dismissed' "
                            "AND NOT (explanation_source = 'ai' AND explanation IS NOT NULL)")
    stat_row([("Members Flagged", sum(counts.values()), "open flags"),
              ("High", counts["High"], "most urgent"),
              ("Medium", counts["Medium"], "check in this week"),
              ("Low", counts["Low"], "keep an eye on")])
    stat_row([("AI Explanations Written", ai["written"] if ai else 0, "this run" if use_ai else "AI was off"),
              ("Templates Used", templates, "open flags with a template sentence"),
              ("Left for Next Run", ai["left"] if ai else 0, "AI-written next time you run the report")])
    if ai and (ai["error"] or "").startswith("HTTP 429"):
        st.info(LIMIT_MESSAGE)
    if ai and ai["stopped"]:
        st.caption(explain.summary(ai))
    st.caption(result["message"])
