import streamlit as st

from page_helpers import require_login

require_login()

st.title("Help")
st.write("Pick a topic below.")

start, review, statuses, csv_files, roles, faq = st.tabs(
    ["Getting started", "Reviewing members", "Tabs and outcomes", "CSV files", "Staff vs Owner", "FAQ"]
)

with start:
    st.subheader("How it works")
    st.write("1. **Upload** your check-in and membership CSV files each week.")
    st.write("2. The app **flags** members whose visits are dropping off.")
    st.write("3. **Staff** review each flagged member and follow up.")
    st.write("4. The **owner** approves or declines anything that gets escalated.")

    st.subheader("Where to find things")
    st.write("- **Dashboard**: quick numbers and shortcuts to every page")
    st.write("- **At-Risk Members**: flagged members, biggest revenue at risk first")
    st.write("- **All Members**: everyone in the gym, with a name search")
    st.write("- **Owner Summary**: escalations, outcomes and the activity log (owner only)")
    st.info("Tip: use the menu on the left to jump to any page.")

with review:
    st.subheader("Reviewing a flagged member")
    st.write("1. Open **At-Risk Members**. The **To do** tab is your list, most urgent first.")
    st.write("2. Call or talk to the member yourself. The app never contacts members.")
    st.write("3. Record what happened on their item:")
    st.write("   - **Followed up**: how you reached them and a note. It moves to **Followed up**.")
    st.write("   - **Not a concern**: vacation, injury, moved, etc. It moves to **Done**.")
    st.write("   - **Needs owner**: ask for a discount or a freeze. It waits in **Waiting on owner**.")
    st.write("4. Later, mark followed-up members **Re-engaged** or **Canceled**.")
    st.write("5. The owner approves or declines requests, and they come back to **Followed up**.")

with statuses:
    st.subheader("The four tabs")
    st.write("- **To do**: just flagged, nobody has followed up yet")
    st.write("- **Followed up**: staff talked to the member")
    st.write("- **Waiting on owner**: staff asked the owner to decide something")
    st.write("- **Done**: not a concern, or closed as Re-engaged or Canceled")

    st.subheader("Outcomes")
    st.write("- **Re-engaged**: the member started coming back")
    st.write("- **Canceled**: the member left the gym")
    st.write("Flagging also closes flags by itself when a member's visits recover or their status becomes canceled.")

with csv_files:
    st.subheader("Which files do I need?")
    st.write("Export these from your gym software as **.csv** files:")
    st.write("- **Check-ins** (required): member ID and the date/time of each visit")
    st.write("- **Members** (recommended): member ID, name, join date, plan, monthly price")
    st.write("- Optional: **class bookings** and **purchases**")
    st.write("Column names don't have to match exactly. The **CSV format** box on the "
             "Upload CSVs page lists every name the app understands.")

    st.subheader("How to upload")
    st.write("1. Go to **Upload CSVs**.")
    st.write("2. Drag your files into the box (you can add several at once).")
    st.write("3. Check **What we found**. If a file isn't recognized, match its columns once.")
    st.write("4. Click **Import**, then read the results and the **Data coverage** warnings.")
    st.info("Rows with problems (like a missing member ID or a bad date) are skipped, "
            "and you can download a list of them.")

with roles:
    st.subheader("What each role can do")
    staff, owner = st.columns(2)
    with staff:
        st.write("**Staff**")
        st.write("- Upload CSVs")
        st.write("- View and review at-risk members")
        st.write("- Search all members")
    with owner:
        st.write("**Owner**")
        st.write("- Everything staff can do")
        st.write("- Approve or decline escalations")
        st.write("- See outcomes and the activity log")
        st.write("- Manage saved column mappings")
        st.write("- Clear all member data")

with faq:
    with st.expander("Why are all my numbers 0?"):
        st.write("No member data has been uploaded yet, or no members have been flagged yet. "
                 "Flagging rules are coming soon.")
    with st.expander("Can I upload the same file twice?"):
        st.write("Yes. Rows that are already in the app are not added again.")
    with st.expander("Why can't I open Owner Summary?"):
        st.write("That page is for the owner account only. Log in as the owner to see it.")
    with st.expander("How do I log out?"):
        st.write("Click **Logout** in the menu on the left.")
    with st.expander("Does Clear data remove the login accounts?"):
        st.write("No. **Clear data** on Owner Summary removes member data but keeps the login accounts.")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
if col2.button("Upload CSVs"):
    st.switch_page("pages/upload.py")
