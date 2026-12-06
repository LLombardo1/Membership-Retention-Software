"""
Checking the rows of uploaded CSV files and saving the good ones.

import_files() runs these steps:
  1. Read the rows of every file, skipping bad ones with a reason.
  2. Remove rows that appear in more than one file.
  3. Save members (always first, whatever the upload order).
  4. Save check-ins, class bookings and purchases.
"""

import pandas as pd

from backend import queries
from backend.csv_columns import ACTIVITY_TYPES, TYPE_LABELS
from backend.database import get_connection, run_query

DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Later uploads fill in details, but never wipe out ones we already have
SAVE_MEMBER_SQL = """
    INSERT INTO members (member_id, name, email, join_date, plan, monthly_price, status)
    VALUES (:member_id, COALESCE(:name, :member_id), :email, :join_date, :plan, :monthly_price, :status)
    ON CONFLICT (member_id) DO UPDATE SET
        name = COALESCE(:name, name),
        email = COALESCE(:email, email),
        join_date = COALESCE(:join_date, join_date),
        plan = COALESCE(:plan, plan),
        monthly_price = COALESCE(:monthly_price, monthly_price),
        status = COALESCE(:status, status)
"""

# "OR IGNORE" + the unique indexes in schema.sql mean a re-upload never adds duplicates
SAVE_ACTIVITY_SQL = {
    "checkins": """INSERT OR IGNORE INTO checkins (member_id, checkin_time)
                   VALUES (:member_id, :checkin_time)""",
    "class_bookings": """INSERT OR IGNORE INTO class_bookings (member_id, class_name, class_time, attended)
                         VALUES (:member_id, :class_name, :class_time, :attended)""",
    "purchases": """INSERT OR IGNORE INTO purchases (member_id, item, amount, purchase_date)
                    VALUES (:member_id, :item, :amount, :purchase_date)""",
}


# ---------- reading single values ----------

def clean(value):
    """Trimmed text, or None if it's empty."""
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def parse_dates(values, date_format):
    """Dates in any common format -> text in date_format. Bad or missing dates become None."""
    dates = pd.to_datetime(pd.Series(values, dtype="object"), errors="coerce", format="mixed", utc=True)
    dates = dates.dt.tz_localize(None)
    return [None if pd.isna(date) else date.strftime(date_format) for date in dates]


def parse_money(value):
    """'$1,234.50' -> (1234.5, None). Returns (None, problem) if it isn't a valid amount."""
    text = clean(value)
    if text is None:
        return None, None
    try:
        amount = float(text.replace("$", "").replace(",", ""))
    except ValueError:
        return None, "not a number"
    if amount < 0:
        return None, "negative"
    return amount, None


def parse_yes_no(value):
    text = (clean(value) or "").lower()
    if text in ("yes", "y", "true", "1"):
        return 1
    if text in ("no", "n", "false", "0"):
        return 0
    return None


def full_name(name, first_name, last_name):
    if clean(name):
        return clean(name)
    parts = [clean(first_name), clean(last_name)]
    return " ".join(part for part in parts if part) or None


# ---------- reading rows ----------
# Each function returns (rows, problems). problems is a list of (row index, reason).

def get_column(df, mapping, field):
    column = mapping.get(field)
    if column in df.columns:
        return df[column].tolist()
    return [None] * len(df)


def read_members(df, mapping):
    ids = get_column(df, mapping, "member_id")
    names = get_column(df, mapping, "name")
    first_names = get_column(df, mapping, "first_name")
    last_names = get_column(df, mapping, "last_name")
    emails = get_column(df, mapping, "email")
    plans = get_column(df, mapping, "plan")
    prices = get_column(df, mapping, "monthly_price")
    statuses = get_column(df, mapping, "status")
    join_dates = parse_dates(get_column(df, mapping, "join_date"), DATE_FORMAT)

    rows, problems = [], []
    for i in range(len(df)):
        price, price_problem = parse_money(prices[i])
        if not clean(ids[i]):
            problems.append((i, "Missing member ID"))
        elif price_problem:
            problems.append((i, f"Monthly price is {price_problem}"))
        else:
            rows.append({
                "row": i,
                "member_id": clean(ids[i]),
                "name": full_name(names[i], first_names[i], last_names[i]),
                "email": clean(emails[i]),
                "join_date": join_dates[i],
                "plan": clean(plans[i]),
                "monthly_price": price,
                "status": clean(statuses[i]),
            })
    return rows, problems


def read_checkins(df, mapping):
    ids = get_column(df, mapping, "member_id")
    times = parse_dates(get_column(df, mapping, "checkin_time"), DATETIME_FORMAT)

    rows, problems = [], []
    for i in range(len(df)):
        if not clean(ids[i]):
            problems.append((i, "Missing member ID"))
        elif not times[i]:
            problems.append((i, "Missing or unreadable check-in date"))
        else:
            rows.append({"row": i, "member_id": clean(ids[i]), "checkin_time": times[i]})
    return rows, problems


def read_class_bookings(df, mapping):
    ids = get_column(df, mapping, "member_id")
    class_names = get_column(df, mapping, "class_name")
    attended = get_column(df, mapping, "attended")
    times = parse_dates(get_column(df, mapping, "class_time"), DATETIME_FORMAT)

    rows, problems = [], []
    for i in range(len(df)):
        if not clean(ids[i]):
            problems.append((i, "Missing member ID"))
        elif not times[i]:
            problems.append((i, "Missing or unreadable class date"))
        else:
            rows.append({"row": i, "member_id": clean(ids[i]), "class_name": clean(class_names[i]),
                         "class_time": times[i], "attended": parse_yes_no(attended[i])})
    return rows, problems


def read_purchases(df, mapping):
    ids = get_column(df, mapping, "member_id")
    items = get_column(df, mapping, "item")
    amounts = get_column(df, mapping, "amount")
    dates = parse_dates(get_column(df, mapping, "purchase_date"), DATETIME_FORMAT)

    rows, problems = [], []
    for i in range(len(df)):
        amount, amount_problem = parse_money(amounts[i])
        if not clean(ids[i]):
            problems.append((i, "Missing member ID"))
        elif not dates[i]:
            problems.append((i, "Missing or unreadable purchase date"))
        elif amount is None:
            problems.append((i, f"Amount is {amount_problem or 'missing'}"))
        else:
            rows.append({"row": i, "member_id": clean(ids[i]), "item": clean(items[i]),
                         "amount": amount, "purchase_date": dates[i]})
    return rows, problems


ROW_READERS = {
    "members": read_members,
    "checkins": read_checkins,
    "class_bookings": read_class_bookings,
    "purchases": read_purchases,
}


def merge_members(rows):
    """One row per member_id. Later rows fill in details the earlier ones were missing."""
    merged = {}
    for row in rows:
        if row["member_id"] not in merged:
            merged[row["member_id"]] = dict(row)
        else:
            existing = merged[row["member_id"]]
            for field, value in row.items():
                if existing[field] is None:
                    existing[field] = value
    return list(merged.values())


# ---------- skipped rows ----------

def skipped_row(item, row_index, record_type, reason):
    """One line for the "skipped rows" list."""
    df = item["df"]
    values = df.iloc[row_index]
    return {
        "File": item["name"],
        "Row": int(df.index[row_index]) + 2,  # the header is row 1 and pandas counts from 0
        "Type": TYPE_LABELS[record_type],
        "Reason": reason,
        "Row data": ", ".join(f"{column}={value}" for column, value in values.items() if value),
    }


def count_skipped_rows(skipped, filename):
    return len({entry["Row"] for entry in skipped if entry["File"] == filename})


# ---------- the import steps ----------

def read_file_rows(item, skipped):
    """Step 1: turn one file into clean rows for each kind of data it holds."""
    job = {"item": item, "rows": {record_type: [] for record_type in TYPE_LABELS},
           "added": 0, "already": 0, "note": ""}
    for record_type, mapping in item["types"].items():
        rows, problems = ROW_READERS[record_type](item["df"], mapping)
        job["rows"][record_type] = rows
        for row_index, reason in problems:
            skipped.append(skipped_row(item, row_index, record_type, reason))
    job["rows"]["members"] = merge_members(job["rows"]["members"])
    return job


def remove_duplicates(jobs, skipped):
    """Step 2: keep only the first copy of a row that appears more than once."""
    for record_type in ACTIVITY_TYPES:
        seen = set()
        for job in jobs:
            unique_rows = []
            for row in job["rows"][record_type]:
                key = tuple(value for field, value in row.items() if field != "row")
                if key in seen:
                    skipped.append(skipped_row(job["item"], row["row"], record_type, "Exact duplicate"))
                else:
                    seen.add(key)
                    unique_rows.append(row)
            job["rows"][record_type] = unique_rows


def save_members(job, create_from_checkins):
    """Step 3: save one file's members (one transaction)."""
    conn = get_connection()
    with conn:
        for row in job["rows"]["members"]:
            exists = conn.execute("SELECT 1 FROM members WHERE member_id = ?", (row["member_id"],)).fetchone()
            conn.execute(SAVE_MEMBER_SQL, row)
            if exists:
                job["already"] += 1
            else:
                job["added"] += 1

        if create_from_checkins:
            # We only know their ID, so it's used as the name and the price stays unknown
            created = 0
            for member_id in sorted({row["member_id"] for row in job["rows"]["checkins"]}):
                cursor = conn.execute("INSERT OR IGNORE INTO members (member_id, name) VALUES (?, ?)",
                                      (member_id, member_id))
                created += cursor.rowcount
            job["added"] += created
            if created:
                job["note"] = f"{created} member(s) created from check-ins (price unknown)"
    conn.close()


def save_activity(job, known_member_ids, skipped, username):
    """Step 4: save one file's check-ins, class bookings and purchases (one transaction)."""
    item = job["item"]
    conn = get_connection()
    with conn:
        for record_type in ACTIVITY_TYPES:
            for row in job["rows"][record_type]:
                if row["member_id"] not in known_member_ids:
                    skipped.append(skipped_row(item, row["row"], record_type, "Member ID not found in members"))
                    continue
                cursor = conn.execute(SAVE_ACTIVITY_SQL[record_type], row)
                if cursor.rowcount == 1:
                    job["added"] += 1
                else:
                    job["already"] += 1

        conn.execute(
            "INSERT INTO imports (filename, record_type, rows_loaded, rows_rejected, imported_by) "
            "VALUES (?, ?, ?, ?, ?)",
            (item["name"], ", ".join(item["types"]), job["added"],
             count_skipped_rows(skipped, item["name"]), username))
    conn.close()


def summary_row(item, added=0, already=0, skipped=0, note=""):
    types = ", ".join(TYPE_LABELS[record_type] for record_type in item["types"]) or "-"
    how = item["how"] + (f" - {note}" if note else "")
    return {"File": item["name"], "Types detected": types, "How": how,
            "Records added": added, "Already imported": already, "Rows skipped": skipped}


def import_files(prepared_files, username):
    """
    Import files from csv_reader.prepare_file().
    Returns {"summary": one row per file, "skipped": one row per skipped row}, both DataFrames.
    """
    skipped = []
    summary = []
    jobs = []
    for item in prepared_files:
        if item["types"]:
            jobs.append(read_file_rows(item, skipped))
        else:
            summary.append(summary_row(item))

    remove_duplicates(jobs, skipped)

    # Members are only created from check-ins when no member details were uploaded
    upload_has_members = any(job["rows"]["members"] for job in jobs)
    for job in jobs:
        save_members(job, create_from_checkins=not upload_has_members)

    known_member_ids = set(run_query("SELECT member_id FROM members")["member_id"])
    for job in jobs:
        name = job["item"]["name"]
        save_activity(job, known_member_ids, skipped, username)
        rows_skipped = count_skipped_rows(skipped, name)
        queries.log_action(username, "imported CSV",
                           f"{name}: {job['added']} added, {job['already']} already imported, "
                           f"{rows_skipped} rows skipped")
        summary.append(summary_row(job["item"], job["added"], job["already"], rows_skipped, job["note"]))

    skipped_df = pd.DataFrame(skipped, columns=["File", "Row", "Type", "Reason", "Row data"])
    # A row that's bad for two kinds of data (in a combined file) is listed once
    skipped_df = skipped_df.drop_duplicates(subset=["File", "Row", "Reason"]).reset_index(drop=True)
    return {"summary": pd.DataFrame(summary), "skipped": skipped_df}
