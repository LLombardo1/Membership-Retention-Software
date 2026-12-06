"""Data coverage advisory: which kinds of data the app has, and what's missing."""

import pandas as pd

from backend import prices
from backend.database import fetch_one, fetch_value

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
        plans = prices.unpriced_plans()
        if plans:
            warnings.append(f"Plans with no price: {', '.join(plans)}. Revenue at risk can't be calculated "
                            "for members on these plans.\n\nHow to fix: Add prices under Settings > Plans and prices.")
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
