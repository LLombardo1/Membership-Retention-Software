import streamlit as st

from page_helpers import page_header, require_login

require_login()

STAFF = {
    "Your daily routine": [
        "Open **My Follow-ups**: the most urgent members are at the top.",
        "Read the 2 sentences on the card and the **Next step** under them.",
        "Talk to the member, then pick **What happened**, write a short note and click **Save**.",
    ],
    "What happened: the choices": [
        "**Contacted**: you talked to them. **Note only**: add a note, nothing else changes.",
        "**Escalate**: it needs the owner, like a freeze, a discount or cancelling.",
        "**Dismiss**: not a concern, so they stay off your list for 28 days. **Re-engaged** / **Canceled** close it.",
    ],
    "Severity": [
        "**High**: hasn't been in for a while, or several warning signs at once. Call first.",
        "**Medium**: clearly coming less, or a new member who hasn't settled in.",
        "**Low**: one small change. Say hello when you see them.",
    ],
    "Rules": [
        "Never promise discounts, freezes or refunds: **Escalate** them.",
        "Use the gym's phone, not your own, and write short, factual notes.",
        "Questions? Ask the owner.",
    ],
}

OWNER = {
    "Your weekly routine": [
        "Drop this week's CSV exports on **Upload CSVs** and click **Import files** (or use a sample gym button).",
        "Click **Run report**, choose AI on or off, then look over **At-Risk Members**.",
        "On **Follow-ups**, assign the new ones to staff, and **Approve** or **Decline** the Escalated tab.",
    ],
    "Which CSV files to upload": [
        "**Check-ins** are required. **Members**, **Class bookings** and **Purchases** add more checks.",
        "If a file isn't recognized, match its columns once and the app remembers.",
        "Uploading the same file twice doesn't add anything twice.",
    ],
    "Plan prices and the activity log": [
        "Revenue at risk is the monthly price x 12, from **Gym Setup > Plan prices** if a member has none.",
        "Every login, upload, change and AI run is in **Gym Setup > Activity log**.",
        "**Reset everything** on that tab deletes all gym data and accounts, clears the caches, and restores the default logins.",
    ],
}

page_header("Help")
for number, (title, bullets) in enumerate((OWNER if st.session_state["role"] == "Owner" else STAFF).items(), 1):
    with st.expander(f"{number}. {title}", expanded=number == 1):
        st.markdown("\n".join(f"- {bullet}" for bullet in bullets))
