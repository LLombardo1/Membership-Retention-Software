import io

import pandas as pd
import streamlit as st

from backend import auth, csv_reader, database, explain, flags, prices, queries
from backend.csv_reader import TYPE_LABELS
from page_helpers import empty_state, page_header, require_login, show_message

require_login(owner_only=True)
username = st.session_state["username"]

page_header("Gym Setup", "Admin > Gym Setup")
show_message()

plans_tab, rules_tab, staff_tab, gym_tab, mappings_tab, log_tab = st.tabs(
    ["Plan prices", "Flagging rules", "Staff accounts", "Gym", "Column mappings", "Activity log"])

with plans_tab:
    st.caption("Revenue at risk = monthly price x 12. Use 0 for plans that don't renew, like class packs.")
    plans = prices.get_plan_prices()
    # A new key after each save, so the table starts fresh from the database
    version = st.session_state.get("plan_table_version", 0)
    edited = st.data_editor(
        plans,
        hide_index=True,
        num_rows="dynamic",
        disabled=["members"],
        column_config={
            "plan": st.column_config.TextColumn("Plan", required=True, width="medium"),
            "monthly_price": st.column_config.NumberColumn("Monthly price", min_value=0, format="$%.2f"),
            "members": "Members on this plan",
        },
        key=f"plan_table_{version}",
    )
    with st.expander("Upload a plan price list instead"):
        price_file = st.file_uploader("CSV with Plan and Monthly Price columns", type=["csv"])
        if price_file and st.button("Import plan prices"):
            result = prices.import_plan_price_file(io.BytesIO(price_file.getvalue()), username)
            st.write(f"Saved prices for {result['saved']} plan(s).")
            for problem in result["problems"]:
                st.warning(problem)
    if st.button("Save prices", type="primary"):
        result = prices.save_plan_prices(edited, username, plans)
        for problem in result["problems"]:
            st.warning(problem)
        if not result["problems"]:
            st.session_state["plan_table_version"] = version + 1
            st.session_state["action_message"] = (f"Saved: {result['changed']} price(s) changed, "
                                                  f"{result['removed']} removed. Open flags were updated.")
            st.rerun()

with rules_tab:
    st.caption("Each member is compared with their own last 8 weeks. The rules are read-only.")
    st.dataframe(pd.DataFrame(flags.RULE_TABLE, columns=["Rule", "Flags a member when"]),
                 hide_index=True, width="stretch")
    st.dataframe(pd.DataFrame(flags.SEVERITY_TABLE, columns=["Severity", "When"]), hide_index=True,
                 width="stretch")
    key, _ = explain.get_ai_settings()
    st.caption("AI explanations: on" if key else "AI explanations: off (no key set)")

with staff_tab:
    st.dataframe(auth.list_users(), hide_index=True)
    with st.form("add_staff_form", clear_on_submit=True):
        new_user = st.text_input("New staff username")
        new_password = st.text_input("Password (at least 8 characters)", type="password")
        if st.form_submit_button("Add staff account", type="primary"):
            error = auth.add_staff(new_user, new_password)
            if error:
                st.error(error)
            else:
                queries.log_action(username, "added staff account", new_user.strip().lower())
                st.session_state["action_message"] = f"Added staff account {new_user.strip().lower()}."
                st.rerun()

with gym_tab:
    with st.form("gym_form"):
        new_name = st.text_input("Gym name", value=queries.get_setting("gym_name"), placeholder="Your gym's name")
        if st.form_submit_button("Save", type="primary"):
            queries.set_setting("gym_name", new_name.strip(), username)
            st.session_state["action_message"] = "Gym details saved."
            st.rerun()

with mappings_tab:
    mappings = csv_reader.list_mappings()
    if mappings.empty:
        empty_state("No saved mappings yet.")
    else:
        mappings["record_type"] = mappings["record_type"].map(TYPE_LABELS)
        mappings.columns = ["ID", "Type", "File headers", "Saved by", "Saved at"]
        st.dataframe(mappings, hide_index=True, width="stretch")
        mapping_id = st.selectbox("Mapping to delete", mappings["ID"])
        if st.button("Delete mapping"):
            csv_reader.delete_mapping(int(mapping_id), username)
            st.rerun()

with log_tab:
    log = queries.get_recent_activity(200)
    if log.empty:
        empty_state("No activity yet.")
    else:
        log.columns = ["Date", "User", "Action", "Details"]
        st.dataframe(log, hide_index=True, width="stretch", height=400)

    st.subheader("Clear data")
    confirmed = st.checkbox("Delete all members, check-ins, flags and imports (logins and this log are kept)")
    if st.button("Clear data", disabled=not confirmed):
        database.delete_all_data()
        queries.log_action(username, "cleared all data")
        for name in ["member_id", "import_result"]:
            st.session_state.pop(name, None)
        st.session_state["action_message"] = "All member data was deleted."
        st.rerun()
