"""Plan prices (used when a member has no price of their own), data coverage (which kinds of data are missing),
and loading a sample gym from tests/test_files for demos."""

import os

import pandas as pd

from backend import csv_import, queries
from backend.csv_import import clean, parse_money
from backend.csv_reader import find_column, prepare_file, read_file
from backend.database import PROJECT_DIR, delete_all_data, execute, fetch_one, fetch_value, run_query

SAMPLE_DIR = os.path.join(PROJECT_DIR, "tests", "test_files")

MONTHS_AT_RISK = 12  # revenue at risk = monthly price x 12


def get_plan_prices():
    """Every plan members are on (plus any priced plan), with its price and how many members use it."""
    return run_query("""
        SELECT plans.plan, p.monthly_price, COUNT(m.member_id) AS members
        FROM (SELECT plan FROM members WHERE plan IS NOT NULL UNION SELECT plan FROM plan_prices) plans
        LEFT JOIN plan_prices p ON p.plan = plans.plan
        LEFT JOIN members m ON m.plan = plans.plan
        GROUP BY plans.plan
        ORDER BY plans.plan
    """)


def set_plan_price(plan, monthly_price, username):
    """Save one plan's price. Returns True if it changed."""
    old = fetch_one("SELECT monthly_price FROM plan_prices WHERE plan = ?", (plan,))
    if old and old["monthly_price"] == monthly_price:
        return False
    execute("""
        INSERT INTO plan_prices (plan, monthly_price, updated_by) VALUES (?, ?, ?)
        ON CONFLICT (plan) DO UPDATE SET monthly_price = excluded.monthly_price,
            updated_by = excluded.updated_by, updated_at = datetime('now', 'localtime')
    """, (plan, monthly_price, username))
    old_text = f"${old['monthly_price']:,.2f}" if old else "no price"
    queries.log_action(username, "changed plan price", f"{plan}: {old_text} -> ${monthly_price:,.2f}")
    refresh_revenue_at_risk()
    return True


def remove_plan_price(plan, username):
    """Delete a plan's price. Members on it then have no price unless they have their own."""
    if not fetch_one("SELECT plan FROM plan_prices WHERE plan = ?", (plan,)):
        return False
    execute("DELETE FROM plan_prices WHERE plan = ?", (plan,))
    queries.log_action(username, "removed plan price", plan)
    refresh_revenue_at_risk()
    return True


def save_plan_prices(edited, username, original=None):
    """
    Save the Plan prices table from Gym Setup: changed prices, new plans, and (when original is given)
    rows that were deleted. Blank prices are left alone. Returns {"changed", "removed", "problems"}.
    """
    changed, removed, problems, seen = 0, 0, [], set()
    for plan, price in zip(edited["plan"], edited["monthly_price"]):
        plan = "" if pd.isna(plan) else str(plan).strip()
        if not plan:
            if pd.notna(price):
                problems.append("A row has a price but no plan name, so it was skipped.")
            continue
        if plan.lower() in seen:
            problems.append(f"{plan} is in the table twice. Only the first one was saved.")
            continue
        seen.add(plan.lower())
        if pd.isna(price):
            continue
        if float(price) < 0:
            problems.append(f"{plan}: the price can't be negative.")
            continue
        changed += set_plan_price(plan, float(price), username)
    if original is not None:
        for plan in original["plan"]:
            if plan.lower() not in seen:
                removed += remove_plan_price(plan, username)
    return {"changed": changed, "removed": removed, "problems": problems}


def refresh_revenue_at_risk():
    """After a price changes, open flags get the new revenue at risk (price x 12, NULL if unknown)."""
    execute(f"""
        UPDATE flags SET revenue_at_risk = (
            SELECT COALESCE(m.monthly_price, p.monthly_price) * {MONTHS_AT_RISK}
            FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
            WHERE m.member_id = flags.member_id)
        WHERE outcome = 'Open' AND status != 'Dismissed'
    """)


def import_plan_price_file(file, username):
    """
    Fill plan prices from a CSV with Plan and Monthly Price columns.
    Returns {"saved": number, "problems": [text, ...]}.
    """
    df, messages = read_file(file)
    if df is None:
        return {"saved": 0, "problems": [message["text"] for message in messages]}
    return save_price_table(df, username)


def save_price_table(df, username):
    """Save the prices in an already-read price list (also used by the Upload page)."""
    plan_column = find_column(df.columns, "plan")
    price_column = find_column(df.columns, "monthly_price")
    if not plan_column or not price_column:
        return {"saved": 0, "problems": ["The file needs a Plan column and a Monthly Price column."]}

    saved, problems = 0, []
    for number, (plan, price) in enumerate(zip(df[plan_column], df[price_column]), start=2):
        amount, problem = parse_money(price)
        if not clean(plan):
            problems.append(f"Row {number}: the plan name is blank.")
        elif problem or amount is None:
            problems.append(f"Row {number}: the price for {plan} is {problem or 'missing'}.")
        else:
            set_plan_price(clean(plan), amount, username)
            saved += 1
    return {"saved": saved, "problems": problems}


def get_effective_price(member_id):
    """The member's own price, or their plan's price, or None if neither is known."""
    return fetch_value("""
        SELECT COALESCE(m.monthly_price, p.monthly_price)
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.member_id = ?
    """, (member_id,))


def revenue_at_risk(member_id):
    """A year of the member's monthly price, or None if the price isn't known."""
    price = get_effective_price(member_id)
    return None if price is None else price * MONTHS_AT_RISK


# ---------- money, for the owner's Dashboard ----------

def money_by_month():
    """Money taken each month from the purchases files: memberships (an item named like a plan) and other sales."""
    return run_query("""
        SELECT substr(purchase_date, 1, 7) AS month,
               SUM(CASE WHEN is_plan THEN amount ELSE 0 END) AS memberships,
               SUM(CASE WHEN is_plan THEN 0 ELSE amount END) AS other,
               SUM(amount) AS total
        FROM (SELECT purchase_date, COALESCE(amount, 0) AS amount,
                     item IN (SELECT plan FROM plan_prices UNION SELECT plan FROM members WHERE plan IS NOT NULL)
                         AS is_plan
              FROM purchases WHERE purchase_date IS NOT NULL)
        GROUP BY month ORDER BY month
    """)


def memberships():
    """One row per plan: active members, monthly price, money a month, and the open flags' revenue at risk."""
    return run_query("""
        SELECT COALESCE(m.plan, 'No plan') AS plan, COUNT(*) AS members, p.monthly_price AS price,
               SUM(COALESCE(m.monthly_price, p.monthly_price)) AS per_month,
               COUNT(r.member_id) AS at_risk, SUM(r.revenue) AS revenue_at_risk
        FROM members m
        LEFT JOIN plan_prices p ON p.plan = m.plan
        LEFT JOIN (SELECT member_id, MAX(revenue_at_risk) AS revenue FROM flags
                   WHERE outcome = 'Open' AND status != 'Dismissed' GROUP BY member_id) r
               ON r.member_id = m.member_id
        WHERE COALESCE(lower(m.status), 'active') != 'inactive'
        GROUP BY m.plan ORDER BY per_month IS NULL, per_month DESC, plan
    """)


def unpriced_plans():
    """Plans that members are on, where neither the member nor the plan has a price."""
    rows = run_query("""
        SELECT DISTINCT m.plan
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.monthly_price IS NULL AND p.monthly_price IS NULL AND m.plan IS NOT NULL
        ORDER BY m.plan
    """)
    return rows["plan"].tolist()


# ---------- data coverage: which kinds of data the app has, and what's missing ----------
WEEKS_NEEDED = 11  # 8-week baseline + the last 3 weeks

DATA_TYPES = [
    # (label, table, date column, what it enables)
    ("Members", "members", "join_date", "Member names, plans and revenue at risk"),
    ("Check-ins", "checkins", "checkin_time", "Visit drop-off checks (required)"),
    ("Class bookings", "class_bookings", "class_time", "Class drop-off checks"),
    ("Purchases", "purchases", "purchase_date", "Purchase-pattern checks"),
]


def get_coverage():
    """Returns (a table with one row per kind of data, a list of warnings)."""
    table = []
    stats = {}
    for label, table_name, date_column, enables in DATA_TYPES:
        row = fetch_one(f"SELECT COUNT(*) AS total, MIN({date_column}) AS first, "
                        f"MAX({date_column}) AS last FROM {table_name}")
        stats[label] = row
        date_range = f"{row['first'][:10]} to {row['last'][:10]}" if row["first"] else "-"
        table.append({"Data": label, "Found": "Yes" if row["total"] else "No", "Rows": row["total"],
                      "Date range": date_range, "Enables": enables})
    return pd.DataFrame(table), get_warnings(stats)


def get_warnings(stats):
    """Plain-English gaps in the data, each with a "How to fix" line."""
    warnings = []

    if stats["Members"]["total"] == 0:
        warnings.append("No members found.\n\nHow to fix: upload a member list or check-ins to get started.")
    else:
        plans = unpriced_plans()
        if plans:
            warnings.append(f"Plans with no price: {', '.join(plans)}. Revenue at risk can't be calculated "
                            "for members on these plans.\n\nHow to fix: Add prices under Gym Setup > Plan prices.")
        no_plan = fetch_value("SELECT COUNT(*) FROM members WHERE monthly_price IS NULL AND plan IS NULL")
        if no_plan:
            warnings.append(f"No membership prices - revenue at risk can't be calculated for {no_plan} members "
                            "(they have no price and no plan).\n\nHow to fix: upload a member list with a "
                            "plan or price column.")

    checkins = stats["Check-ins"]
    if checkins["total"] == 0:
        warnings.append("No check-ins found - visit drop-off checks can't run (check-ins are required)."
                        "\n\nHow to fix: upload a check-in export from your gym software.")
    else:
        days = (pd.Timestamp(checkins["last"]) - pd.Timestamp(checkins["first"])).days + 1
        if days < WEEKS_NEEDED * 7:
            weeks = days // 7
            warnings.append(f"Check-ins cover only {weeks} week{'s' if weeks != 1 else ''} - at least {WEEKS_NEEDED} weeks are needed "
                            f"(8-week baseline + last 3 weeks).\n\nHow to fix: upload {WEEKS_NEEDED - weeks} "
                            "more weeks of check-in history (export a longer date range).")

    if stats["Class bookings"]["total"] == 0:
        warnings.append("No class bookings found - class drop-off checks are off."
                        "\n\nHow to fix: upload a class attendance report if your gym runs classes.")
    if stats["Purchases"]["total"] == 0:
        warnings.append("No purchases found - purchase-pattern checks are off."
                        "\n\nHow to fix: upload a payment or sales report if you want these checks.")
    return warnings


# ---------- sample gyms for demos ----------

def load_sample_gym(folder, username, progress=None):
    """Clear the member data, then import a sample gym like an owner would: plan prices, then one month at a time.
    progress(text, fraction) is called for each month, if given. Returns the combined import result, plus
    "needs_matching": files whose columns have to be matched by hand."""
    gym = os.path.join(SAMPLE_DIR, folder)
    months = sorted(name for name in os.listdir(gym) if os.path.isdir(os.path.join(gym, name)))
    delete_all_data()
    with open(os.path.join(gym, "plan_prices.csv"), "rb") as file:
        price_result = import_plan_price_file(file, username)
    results, needs_matching = [], []
    for number, month in enumerate(months, start=1):
        if progress:
            progress(f"Importing {month} ({number} of {len(months)})", number / len(months))
        files = []
        for name in sorted(os.listdir(os.path.join(gym, month))):
            if name.endswith(".csv"):
                with open(os.path.join(gym, month, name), "rb") as file:
                    files.append(prepare_file(f"{month}/{name}", file))
        needs_matching += [file["name"] for file in files if not file["types"] and not file["error"]]
        results.append(csv_import.import_files(files, username))
    queries.log_action(username, "loaded sample gym", folder)
    return {"summary": pd.concat([r["summary"] for r in results], ignore_index=True),
            "skipped": pd.concat([r["skipped"] for r in results], ignore_index=True),
            "messages": [m for r in results for m in r["messages"]],
            "prices": price_result, "needs_matching": needs_matching}
