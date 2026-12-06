import streamlit as st
from page_helpers import page_header, require_login

require_login()

STAFF = {
    "Work your follow-ups": [
        "Open **My Follow-ups** and start in **To do**. The most urgent cards are first.",
        "Read the explanation and **Next step**. Speak with the member outside the app.",
    ],
    "Record an update": [
        "Choose **Contacted**, enter a **Note**, and click **Save**.",
        "Choose **Note only** to add information without changing the follow-up status.",
        "Choose **Escalate**, add a note, and click **Save** when the owner needs to decide.",
    ],
    "Finish a follow-up": [
        "Choose **Re-engaged** or **Canceled** when that is the outcome. The card moves to **Done**.",
        "Choose **Dismiss** if the flag is not a concern. It stays off your list for 28 days.",
    ],
}

OWNER = {
    "Import data and run a report": [
        "Open **Upload CSVs**. For a demo, click **ClubReady (Main build)**. For your own data, add CSVs and click **Import files**.",
        "Click **Run report**. Choose **Write explanations with AI** if available, then click **Run**.",
    ],
    "Review at-risk members": [
        "Check **Dashboard** for **Open Flags**, **High**, **Follow-ups Due**, and **Revenue at Risk / Year**.",
        "Open **At-Risk Members** to see the ranked list. Click **Open** on a member to read the explanation and **Next step**.",
    ],
    "Assign follow-ups": [
        "In **Follow-ups > To do**, choose a staff member under **Give all unassigned to** and click **Assign** to assign them in bulk.",
        "For one member, open **Assign staff**, choose a **Staff member**, then click **Save assignment**.",
        "Assigned follow-ups leave **To do** and appear in **Assigned**. Staff see their work in **My Follow-ups**.",
    ],
    "Review escalations": [
        "Open **Follow-ups > Escalated**. Choose **Approve** or **Decline** in **What happened**, then click **Save**.",
        "Open **Gym Setup > Activity log** to review imports, report runs, and follow-up actions.",
    ],
}

page_header("Help")
for number, (title, bullets) in enumerate((OWNER if st.session_state["role"] == "Owner" else STAFF).items(), 1):
    with st.expander(f"{number}. {title}", expanded=number == 1):
        st.markdown("\n".join(f"- {bullet}" for bullet in bullets))
