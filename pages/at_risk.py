from contextlib import closing
from datetime import date

import streamlit as st

from backend import actions, auth, flags, queries
from backend.database import get_connection
from page_helpers import empty_state, money, open_member, page_header, require_login, run_report_button, show_report, stat_row

PER_PAGE = 15

require_login(owner_only=True)
st.session_state["back_to"] = ("pages/at_risk.py", "At-Risk Members")  # the member page's Back button

_, right = page_header("At-Risk Members")
run_report_button(right)
show_report()  # runs before the list is read, so the list is up to date

with closing(get_connection()) as conn:
    items = actions.get_open_flags(conn)

severities = [item["severity"] for item in items]
stat_row([("Open Flags", len(items))] + [(level, severities.count(level)) for level in actions.SEVERITIES])

if queries.count_members() == 0:
    empty_state("No members yet. Upload CSVs to get started.")
    st.stop()


def flag_label(item):
    return flags.LABELS.get(item["flag_type"], item["flag_type"])


# ---------- filters ----------

col1, col2, col3, col4 = st.columns(4)
search = col1.text_input("Search name")
severity = col2.selectbox("Severity", ["All"] + actions.SEVERITIES)
flag_type = col3.selectbox("Flag type", ["All"] + sorted({flag_label(item) for item in items}))
staff = col4.selectbox("Assigned staff", ["All", "Not assigned"] + auth.list_staff())

shown = [item for item in items
         if (not search or search.strip().lower() in item["name"].lower())  # plain text, not a pattern
         and severity in ("All", item["severity"])
         and flag_type in ("All", flag_label(item))
         and staff in ("All", item["assigned_to"] or "Not assigned")]

if not shown:
    empty_state("No open flags match these filters." if items else "No open flags. Nobody is at risk right now.")
    st.stop()


# ---------- one row per member ----------

def visits(item):
    before, now = item["baseline_visits_per_week"], item["recent_visits_per_week"]
    if before is None:
        return "-", "no visit history"
    change = "down" if now < before else "up" if now > before else "no change"
    return f"{flags.num(before)} → {flags.num(now)}", f"a week ({change})"


def last_visit(item):
    if not item["last_visit"]:
        return "-", "no visits on file"
    day = date.fromisoformat(item["last_visit"][:10])
    days = item["days_since_last_visit"]
    return day.strftime("%b %-d, %Y"), ("" if days is None else f"{days} day{'s' if days != 1 else ''} without a visit")


def number(column, label, value, note=""):
    """A small grey label, the number in bold, and an optional grey note under it."""
    column.caption(label)
    column.markdown(f"**{value}**" + (f"  \n:gray[{note}]" if note else ""))


def member_row(item):
    with st.container(border=True):
        top, button = st.columns([5, 1], vertical_alignment="center")
        top.markdown(f"**{item['name']}** &nbsp; :gray-badge[{item['severity']}] &nbsp; :gray[{flag_label(item)}]")
        if button.button("Open", key=f"open_{item['flag_id']}", width="stretch"):
            open_member(item["member_id"])

        a, b, c, d = st.columns(4)
        number(a, "Visits", *visits(item))
        number(b, "Last visit", *last_visit(item))
        number(c, "Revenue at risk", "Unknown" if item["revenue_at_risk"] is None
               else f"{money(item['revenue_at_risk'])}/yr")
        number(d, "Assigned to", item["assigned_to"] or "Not assigned", item["status"])

        ai = item["explanation_source"] == "ai" and item["explanation"]
        st.caption(item["explanation"] if ai else (item["reason"] or "No reason recorded."))


pages = (len(shown) - 1) // PER_PAGE + 1
page = 1
if pages > 1:
    left, _ = st.columns([1, 3])
    page = left.selectbox("Page", range(1, pages + 1),
                          format_func=lambda n: f"Page {n} of {pages} ({len(shown)} members)")
else:
    st.caption(f"{len(shown)} member{'s' if len(shown) != 1 else ''}")

for item in shown[(page - 1) * PER_PAGE: page * PER_PAGE]:
    member_row(item)
