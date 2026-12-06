import io

import pandas as pd
import streamlit as st

from backend import csv_reader, flags, prices
from backend.csv_columns import TYPE_LABELS
from page_helpers import require_login

require_login()
username = st.session_state["username"]
is_owner = st.session_state["role"] == "Owner"

st.title("Settings")

with st.form("settings_form"):
    st.text_input("Gym name", value="Iron Oak Fitness")
    if st.form_submit_button("Save settings"):
        st.info("Coming soon")

st.subheader("Flagging rules")
st.write("Each member is compared with their own normal: the 8 weeks before the last 3 weeks. "
         "Only active members on a plan that renews are flagged.")
st.dataframe(pd.DataFrame(flags.RULE_TABLE, columns=["Rule", "Flags a member when"]),
             hide_index=True, width="stretch")
st.dataframe(pd.DataFrame(flags.SEVERITY_TABLE, columns=["Severity", "When"]), hide_index=True, width="stretch")
st.caption("These thresholds are read-only. Changing a rule means re-running the flagging tests and the "
           "answer-key check first (NFR-07).")
if is_owner and st.button("Re-run flagging"):
    with st.spinner("Checking members..."):
        result = flags.run_all(username)
    counts = result["counts"]
    st.success(f"{result['message']} Open flags: {counts['High']} high, {counts['Medium']} medium, "
               f"{counts['Low']} low.")

st.subheader("Plan Prices")
st.write("The monthly price of each plan. Members without a price of their own use their plan's price. "
         "Revenue at risk = monthly price x 12. Use 0 for plans that don't renew, like class packs.")

if not is_owner:
    st.info("Only the owner can set plan prices.")
else:
    plans = prices.get_plan_prices()
    if plans.empty:
        st.write("No plans yet. They show up here after you upload a member list.")
    else:
        edited = st.data_editor(
            plans,
            hide_index=True,
            disabled=["plan", "members"],
            column_config={
                "plan": "Plan",
                "monthly_price": st.column_config.NumberColumn("Monthly price", min_value=0, format="$%.2f"),
                "members": "Members on this plan",
            },
            key="plan_price_editor",
        )
        if st.button("Save prices"):
            changed = prices.save_plan_prices(edited, username)
            st.success(f"Saved {changed} price change(s).")

    price_file = st.file_uploader("Or upload a plan price CSV (columns: Plan, Monthly Price)", type=["csv"])
    if price_file and st.button("Import plan prices"):
        result = prices.import_plan_price_file(io.BytesIO(price_file.getvalue()), username)
        st.success(f"Saved prices for {result['saved']} plan(s).")
        for problem in result["problems"]:
            st.warning(problem)

st.subheader("Saved column mappings")
mappings = csv_reader.list_mappings()

if not is_owner:
    st.info("Only the owner can manage saved column mappings.")
elif mappings.empty:
    st.write("No saved mappings yet. They're created when you match columns on the Upload CSVs page.")
else:
    mappings["record_type"] = mappings["record_type"].map(TYPE_LABELS)
    mappings.columns = ["ID", "Type", "File headers", "Saved by", "Saved at"]
    st.dataframe(mappings, hide_index=True, width="stretch")

    mapping_id = st.selectbox("Mapping to delete", mappings["ID"])
    if st.button("Delete mapping"):
        csv_reader.delete_mapping(int(mapping_id), username)
        st.rerun()

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
