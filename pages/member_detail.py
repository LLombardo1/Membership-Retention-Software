import json
from contextlib import closing

import pandas as pd
import streamlit as st

from backend import actions, auth, flags, patterns, queries
from backend.database import get_connection
from flag_cards import show_reason, status_form
from page_helpers import (empty_state, money, open_member, page_header, require_login, show_message, stat_card,
                          stat_row)

require_login()
username, role = st.session_state["username"], st.session_state["role"]
section = "Members" if role == "Owner" else "My Work"


def show(value, suffix="", empty="-"):
    """None -> '-', so missing data never looks like a zero."""
    return empty if value is None else f"{value}{suffix}"


def percent(value):
    return "-" if value is None else f"{value:.0%}"


def dollars(value):
    return "-" if value is None else money(value)


# ---------- no member picked yet: a search box ----------

def member_search():
    page_header("Member Detail", f"{section} > Member Detail")
    members = queries.get_all_members(assigned_to=None if role == "Owner" else username)
    stat_row([("Members", len(members), "everyone you can open" if role == "Owner" else "assigned to you"),
              ("At Risk", int(members["at_risk"].notna().sum()), "with an open flag"),
              ("Plans", members["plan"].nunique(), "different plans")])
    with st.container(border=True):
        st.subheader("Find a member")
        search = st.text_input("Search name")
        if search:
            members = members[members["name"].str.contains(search.strip(), case=False, regex=False)]
        members = members.reset_index(drop=True)
        if members.empty:
            empty_state("No members yet. Upload CSVs to get started." if not search else "No members match.")
            return
        st.caption("Click a row to open the member.")
        table = members.assign(last_visit=members["last_visit"].str[:10]).rename(columns={
            "name": "Name", "plan": "Plan", "status": "Status", "last_visit": "Last visit", "at_risk": "At risk"})
        picked = st.dataframe(table[["Name", "Plan", "Status", "Last visit", "At risk"]], hide_index=True,
                              width="stretch", height=min(500, 38 + 35 * len(table)), on_select="rerun",
                              selection_mode="single-row", key="member_search_table")
        if picked.selection.rows:
            open_member(members.iloc[picked.selection.rows[0]]["member_id"])


member_id = st.session_state.get("member_id")
member = queries.get_member(member_id) if member_id else None
if member is None:
    member_search()
    st.stop()

with closing(get_connection()) as conn:
    allowed = actions.can_open_member(conn, username, role, member_id)
if not allowed:
    queries.log_action(username, "blocked from member", member_id)
    st.session_state.pop("member_id")
    st.error("You can only open members with a follow-up assigned to you.")
    st.stop()

flag = member["flag"]
with closing(get_connection()) as conn:
    profile = patterns.get_profile(conn, member_id)
    item = actions.get_flag(conn, flag["id"]) if flag else None
    history = actions.get_member_history(conn, member_id)
    notes = actions.get_notes(conn, member_id)

# ---------- header ----------

middle, right = page_header(member["name"], f"{section} > {member['name']}")
show_message()
if member["monthly_price"] is not None:
    price = f"{money(member['monthly_price'])}/month"
elif member["plan_price"] is not None:
    price = f"{money(member['plan_price'])}/month (plan price)"
else:
    price = "price unknown"
# Without a join date in the members file, the first check-in is the earliest date we know
joined = "First seen" if profile and profile["join_date_source"] == "first check-in" else "Joined"
join_date = (profile["join_date"] if profile else None) or member["join_date"]
active = (member["status"] or "active").lower() == "active"
st.caption(" | ".join([f"Plan: {member['plan'] or '-'} ({price})", f"Barcode: {member['barcode'] or '-'}",
                       f"Member ID: {member['member_id']}", f"{joined}: {show(join_date)}",
                       "Active" if active else (member["status"] or "Inactive").capitalize()]))

if item and actions.next_steps(item["status"], item["outcome"], role):
    with middle.popover("Update status", width="stretch"):
        status_form(item, "detail_")
with right.popover("More actions", width="stretch"):
    back_page, back_title = st.session_state.get("back_to", ("pages/dashboard.py", "Dashboard"))
    if st.button(f"Back to {back_title}", width="stretch"):
        st.switch_page(back_page)
    if st.button("Find another member", width="stretch"):
        st.session_state.pop("member_id")
        st.rerun()
    # Only the owner assigns follow-ups
    if role == "Owner" and item and actions.tab_of(item["status"], item["outcome"]) != "Done":
        staff = [""] + auth.list_staff()
        with st.form("assign_form"):
            person = st.selectbox("Assign follow-up to", staff, index=staff.index(item["assigned_to"] or ""))
            if st.form_submit_button("Save"):
                with closing(get_connection()) as conn:
                    message = actions.assign(conn, item["flag_id"], username, role, person)
                st.session_state["action_message"] = message or "Nothing changed"
                st.rerun()

# ---------- left: tabs, right: notes, signals, assigned to ----------

left, side = st.columns([3, 1])

with left:
    overview, visits_tab, classes_tab, purchases_tab, history_tab = st.tabs(
        ["Overview", "Visits", "Classes", "Purchases", "History"])
    visits = queries.get_visits(member_id)

with overview:
    p = profile or {}
    before, now = p.get("baseline_visits_per_week"), p.get("recent_visits_per_week")
    revenue = flag["revenue_at_risk"] if flag else None
    usual = " ".join(x for x in [p.get("usual_days"), p.get("usual_time_window")] if x)
    cards = [("Member For", show(p.get("tenure_days"), " days"), f"{joined.lower()} {show(join_date)}"),
             ("Visits/wk", "-" if before is None else f"{flags.num(before)} -> {flags.num(now)}",
              "before -> last 3 weeks"),
             ("Last Visit", (member["last_visit"] or "No visits")[:10],
              f"{show(p.get('days_since_last_visit'))} days ago"),
             ("Revenue at Risk", ("Unknown" if revenue is None else money(revenue)) if flag else "$0",
              "monthly price x 12"),
             ("Usual Time", usual or "-", f"{percent(p.get('time_consistency'))} of visits on time"),
             ("Severity", flag["severity"] if flag and flag["severity"] else "Not flagged",
              f"Status: {flag['status']}" if flag else "no open flag")]
    for row in [cards[:3], cards[3:]]:
        for column, card in zip(st.columns(3), row):
            with column:
                stat_card(*card)

    with st.container(border=True):
        st.subheader("Why this member was flagged")
        if item:
            show_reason(item)
        else:
            st.caption("This member has not been flagged.")

    with st.container(border=True):
        st.subheader("Last 10 visits")
        if visits.empty:
            empty_state("No visits yet.")
        else:
            st.dataframe(visits.head(10), hide_index=True)

with visits_tab:
    if profile is None:
        empty_state("No profile yet. Profiles are built after each upload.")
    else:
        with st.container(border=True):
            st.subheader("Visits per week")
            counts = profile["weekly_counts"]
            chart = pd.DataFrame({"Weeks ago": [i - len(counts) + 1 for i in range(len(counts))], "Visits": counts})
            if profile["baseline_visits_per_week"] is not None:
                chart["Baseline"] = profile["baseline_visits_per_week"]
            st.line_chart(chart.set_index("Weeks ago"), x_label="Weeks before the latest check-in (0 = last week)",
                          y_label="Visits", height=260)
            st.caption(f"Trend (last 6 weeks): {show(profile['trend'])} | Longest gap before: "
                       f"{show(profile['longest_gap_days'], ' days')} | Usual days: {show(profile['usual_days'])}. "
                       f"The first 8 weeks are the baseline, the last 3 are compared with it. "
                       f"Based on data up to {profile['as_of']}.")
    with st.container(border=True):
        st.subheader(f"All visits ({len(visits)})")
        if visits.empty:
            empty_state("No visits yet.")
        else:
            st.dataframe(visits, hide_index=True, height=min(400, 38 + 35 * len(visits)))

with classes_tab, st.container(border=True):
    classes = queries.get_classes(member_id)
    if profile:
        st.caption(f"Favorite class: {show(profile['favorite_class'])} | Regular class: "
                   f"{show(profile['regular_class'])} | Attendance rate: {percent(profile['attendance_rate'])}")
    if classes.empty:
        empty_state("No class bookings. Upload a class bookings CSV to see them.")
    else:
        st.dataframe(classes, hide_index=True, height=min(400, 38 + 35 * len(classes)))

with purchases_tab, st.container(border=True):
    purchases = queries.get_purchases(member_id)
    if profile:
        st.caption(f"Top purchase: {show(profile['top_purchase_category'])} | Spend/month: "
                   f"{dollars(profile['spend_baseline_per_month'])} before, "
                   f"{dollars(profile['spend_recent_per_month'])} recently | Declined payments (30 days): "
                   f"{show(profile['declined_payments_30d'])}")
    if purchases.empty:
        empty_state("No purchases. Upload a purchases CSV to see them.")
    else:
        st.dataframe(purchases, hide_index=True, height=min(400, 38 + 35 * len(purchases)),
                     column_config={"Amount": st.column_config.NumberColumn(format="$%.2f")})

with history_tab, st.container(border=True):
    st.subheader("Flag and status changes")
    if history.empty:
        empty_state("Nothing recorded yet.")
    else:
        st.dataframe(history, hide_index=True, width="stretch")
    if flag and flag["flag_evidence"]:
        st.caption("Flag evidence (the numbers each rule used):")
        for rule, numbers in json.loads(flag["flag_evidence"]).items():
            st.caption(f"{flags.LABELS.get(rule, rule)}: " +
                       ", ".join(f"{key} = {value}" for key, value in numbers.items() if key != "text"))

with side, st.container(border=True):
    st.subheader("Notes")
    if not notes:
        st.caption("No notes yet.")
    for note in notes:
        st.write(note["note"])
        st.caption(f"{note['username']}, {note['changed_at'][:16]}")
    if item:
        with st.popover("Add note", width="stretch"):
            with st.form("note_form", clear_on_submit=True):
                text = st.text_area("Note")
                if st.form_submit_button("Save", type="primary"):
                    try:
                        with closing(get_connection()) as conn:
                            st.session_state["action_message"] = actions.add_note(conn, item["flag_id"], username,
                                                                                  text)
                    except (ValueError, actions.NotAllowed) as error:
                        st.error(str(error))
                    else:
                        st.rerun()

    st.divider()
    st.subheader("Signals")
    signals = json.loads(flag["signals"] or "[]") if flag else []
    st.markdown(" ".join(f":gray-badge[{flags.LABELS.get(s, s)}]" for s in signals) or "None")
    st.divider()
    st.subheader("Assigned to")
    st.write((flag["assigned_to"] if flag else None) or "Not assigned")
