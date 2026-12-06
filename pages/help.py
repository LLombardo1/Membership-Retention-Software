import streamlit as st

from page_helpers import page_header, require_login

require_login()
role = st.session_state["role"]


def staff_help():
    with st.expander("1. What this app does", expanded=True):
        st.write("It shows members who are coming in less than usual, so you can check in with them "
                 "before they quit. The app never contacts anyone: you do the talking.")

    with st.expander("2. Your daily routine"):
        st.write("1. Open **My Follow-ups**.")
        st.write("2. Start with the members marked **HIGH**.")
        st.write("3. Read the 2 sentences on their card: what changed, and why to check in now.")
        st.write("4. Look at **Suggested next step** under them (call, say hello, or send a text).")
        st.write("5. Talk to the member, then click **Update status** and write down what happened.")

    with st.expander("3. What each button does"):
        st.write("- **Confirm**: you agree the member is drifting away.")
        st.write("- **Contacted**: you reached them. Add a short note about what they said.")
        st.write("- **Escalate**: it needs the owner, for example they ask about a freeze, a discount or "
                 "cancelling.")
        st.write("- **Dismiss**: not a real concern (vacation, injury...). They won't come back on your list "
                 "for 28 days unless things get much worse.")
        st.write("- **Re-engaged** / **Canceled**: after you've talked to them, the member came back or left.")
        st.write("- **View**: opens the member's page with their visits and notes.")

    with st.expander("4. What each status means"):
        st.write("- **New**: just flagged, nobody has looked yet.")
        st.write("- **Confirmed**: someone agreed the member is drifting.")
        st.write("- **Contacted**: someone talked to the member.")
        st.write("- **Escalated**: waiting for the owner to decide.")
        st.write("- **Dismissed**: not a concern.")

    with st.expander("5. Severity"):
        st.write("- **High**: hasn't been in for a while, or several warning signs at once. Call first.")
        st.write("- **Medium**: clearly coming less, or a new member who hasn't settled in.")
        st.write("- **Low**: one small change. Say hello when you see them.")

    with st.expander("6. Rules"):
        st.write("- Never promise discounts, freezes or refunds. Send those to the owner with **Escalate**.")
        st.write("- Use the gym's phone, not your own.")
        st.write("- Write short, factual notes.")

    with st.expander("7. Who to ask"):
        st.write("Questions? Ask the owner.")


def owner_help():
    with st.expander("1. Your weekly routine", expanded=True):
        st.write("1. Export this week's CSV files from your gym software.")
        st.write("2. Drop them on **Upload CSVs** and click **Import files**. This only saves the rows.")
        st.write("3. Click **Run report**, choose AI on or off in the pop-up, and click **Run**. The app checks "
                 "every member and ranks them by risk.")
        st.write("4. Look over **At-Risk Members**, most urgent first. To run the report again without uploading, "
                 "use **Run report** at the top of that page.")
        st.write("5. On **Owner Review**, assign each follow-up to a staff member.")
        st.write("6. Check **Owner Review** for escalations (discounts, freezes) and approve or decline them.")

    with st.expander("2. Which CSV files to upload"):
        st.write("- **Check-ins** (required): member ID and the date/time of each visit.")
        st.write("- **Members** (recommended): member ID, name, join date, plan and monthly price.")
        st.write("- **Class bookings** (optional): unlocks the class drop-off check.")
        st.write("- **Purchases** (optional): unlocks the spending check and declined payments.")
        st.write("Column names don't have to match exactly. If a file isn't recognized, you match its columns "
                 "once and the app remembers. Uploading the same file twice doesn't add anything twice.")

    with st.expander("3. Plan prices"):
        st.write("Revenue at risk is the monthly price x 12. Members without their own price use their plan's "
                 "price from **Settings > Plan prices**. Use 0 for plans that don't renew, like class packs.")

    with st.expander("4. Flagging rules and AI"):
        st.write("Each member is compared with their own normal: the 8 weeks before the last 3 weeks. The rules "
                 "are listed under **Settings > Flagging rules** and need 11 weeks of check-ins.")
        st.write("**How the AI works.** You choose AI on or off each time you click **Run report** (it can only "
                 "be on when a key is set). With AI off, template sentences are used.")
        st.write("1. Rules in Python find members whose visits dropped.")
        st.write("2. Only numbers and signal names are sent to Gemini; never names, IDs or contact details.")
        st.write("3. Gemini writes 2 sentences: what changed and why to check in.")
        st.write("4. A checker confirms the numbers match, the length is right and there's no personal info, "
                 "promises or discount/freeze ideas (those are your call: the step becomes \"Needs owner\").")
        st.write("5. If anything fails, a template sentence is used instead.")
        st.write("6. Answers are saved so the same member isn't sent again unless their numbers change, so "
                 "re-running the report doesn't use up the daily AI limit. If the limit is reached, the rest get "
                 "template sentences and are AI-written next time.")
        st.write("The key lives in `.streamlit/secrets.toml` on your computer (never uploaded to GitHub), and in "
                 "**Settings > Secrets** on Streamlit Cloud when the app is deployed. Each card says "
                 "**Source: AI** or **Source: Template**.")

    with st.expander("5. Data that is never stored"):
        st.write("Email, phone and date of birth columns are ignored when you upload. The app never contacts "
                 "members.")

    with st.expander("6. Activity log"):
        st.write("Every login, upload, status change, note, setting change and AI run is written to the "
                 "activity log under **Settings > Activity log**. **Clear data** on that tab deletes member data "
                 "but keeps the logins and the log.")


page_header("Help", "Help > " + ("Owner guide" if role == "Owner" else "Staff guide"))
if role == "Owner":
    owner_help()
else:
    staff_help()
