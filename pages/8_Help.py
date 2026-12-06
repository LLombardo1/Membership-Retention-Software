# 8_Help.py
# Short how-to guide for gym staff and owners, split into tabs.

import streamlit as st

from common import require_login

st.set_page_config(page_title="Help", page_icon="❓")
require_login()

st.title("Help")
st.write("Pick a topic below.")

start_tab, review_tab, status_tab, csv_tab, roles_tab, faq_tab = st.tabs(
    ["Getting started", "Reviewing members", "Statuses", "CSV files", "Staff vs Owner", "FAQ"]
)

# ---------- Getting started ----------
with start_tab:
    st.subheader("How it works")
    st.write("1. **Upload** your check-in and membership CSV files each week.")
    st.write("2. The app **flags** members whose visits are dropping off.")
    st.write("3. **Staff** review each flagged member and follow up.")
    st.write("4. The **owner** approves or declines anything that gets escalated.")

    st.subheader("Where to find things")
    st.write("- **Dashboard**: quick numbers and shortcuts to every page")
    st.write("- **At-Risk Members**: the list of flagged members, biggest revenue at risk first")
    st.write("- **All Members**: everyone in the gym, with a name search")
    st.write("- **Owner Summary**: escalations, outcomes and the activity log (owner only)")
    st.info("Tip: you can always use the sidebar on the left to jump to any page.")

# ---------- Reviewing members ----------
with review_tab:
    st.subheader("Reviewing a flagged member")
    st.write("1. Open **At-Risk Members**.")
    st.write("2. Use **Filter by status** to show only the members you want to see.")
    st.write("3. Pick a name in **Choose a member** and click **Open member**.")
    st.write("4. Check the visits chart and the reason they were flagged.")
    st.write("5. Choose an action:")
    st.write("   - **Confirm** if they really look at risk")
    st.write("   - **Mark Contacted** after you call, text or email them")
    st.write("   - **Escalate** if the owner needs to decide something (like a discount or freeze)")
    st.write("   - **Dismiss** if it's a false alarm (vacation, injury, etc.)")
    st.info("The action buttons are coming soon. For now they show a message only.")

# ---------- Statuses ----------
with status_tab:
    st.subheader("What each status means")
    st.write("- **New**: just flagged, nobody has looked yet")
    st.write("- **Confirmed**: staff agree this member is at risk")
    st.write("- **Contacted**: staff reached out to the member")
    st.write("- **Escalated**: waiting for an owner decision")
    st.write("- **Dismissed**: false alarm, no action needed")

    st.subheader("Outcomes")
    st.write("When a case is closed it gets an outcome:")
    st.write("- **Re-engaged**: the member started coming back")
    st.write("- **Canceled**: the member left the gym")

# ---------- CSV files ----------
with csv_tab:
    st.subheader("Which files do I need?")
    st.write("Export these from your gym software as **.csv** files:")
    st.write("- **Check-ins** (required): member ID and the date/time of each visit")
    st.write("- **Members** (recommended): member ID, name, email, join date, plan, monthly price")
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

# ---------- Staff vs Owner ----------
with roles_tab:
    st.subheader("What each role can do")
    col1, col2 = st.columns(2)
    with col1:
        st.write("**Staff**")
        st.write("- Upload CSVs")
        st.write("- View and review at-risk members")
        st.write("- Search all members")
    with col2:
        st.write("**Owner**")
        st.write("- Everything staff can do")
        st.write("- Approve or decline escalations")
        st.write("- See outcomes and the activity log")
        st.write("- Clear all member data")

# ---------- FAQ ----------
with faq_tab:
    with st.expander("Why are all my numbers 0?"):
        st.write("No member data has been uploaded yet, or no members have been flagged yet. "
                 "Flagging rules are coming soon.")
    with st.expander("Can I upload the same file twice?"):
        st.write("Yes. Rows that are already in the app are not added again.")
    with st.expander("Why can't I open Owner Summary?"):
        st.write("That page is for the owner account only. Log in as the owner to see it.")
    with st.expander("How do I log out?"):
        st.write("Click **Logout** in the sidebar on the left.")
    with st.expander("Does deleting data remove the login accounts?"):
        st.write("No. **Clear data** on Owner Summary removes member data but keeps the login accounts.")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("Upload CSVs"):
    st.switch_page("pages/2_Upload_CSVs.py")
