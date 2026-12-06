# 6_Members.py
# Every member in the gym (not just flagged ones), with a simple search.

import streamlit as st

import db
from common import require_login, show_empty_state

st.set_page_config(page_title="Members", page_icon="👥")
require_login()

st.title("All Members")

if db.count_members() == 0:
    show_empty_state()
else:
    # Simple name search (done in SQL with LIKE, so any text is safe to type)
    search = st.text_input("Search by name")
    df = db.get_all_members(search)

    if df.empty:
        st.info("No members match your search.")
    else:
        table = df.rename(columns={"name": "Name", "plan": "Plan", "monthly_price": "Monthly Fee",
                                   "join_date": "Joined", "last_visit": "Last Visit", "status": "Status"})
        st.dataframe(
            table[["Name", "Plan", "Monthly Fee", "Joined", "Last Visit", "Status"]],
            hide_index=True,
            width="stretch",
        )

        # Pick a member by id, but show their name
        names = dict(zip(df["member_id"], df["name"]))
        member_id = st.selectbox("Choose a member", list(names), format_func=lambda i: names[i])
        if st.button("Open member"):
            st.session_state["selected_member"] = member_id
            st.switch_page("pages/4_Member_Detail.py")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("Add member"):
    st.info("Coming soon")
