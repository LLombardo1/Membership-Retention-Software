"""Checking the rows of uploaded files and saving the good ones, the data coverage report, and the sample gyms.
Members are always saved first."""

import os
import re
from contextlib import closing
from datetime import datetime

import pandas as pd

from backend import auth, patterns, prices, queries
from backend.csv_reader import TYPE_LABELS, find_column, prepare_file
from backend.database import PROJECT_DIR, delete_all_data, fetch_one, fetch_value, get_connection

SAMPLE_DIR = os.path.join(PROJECT_DIR, "tests", "test_files")

MAX_CELL_LENGTH = 1000
NUMERIC_DATE = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}")
SCIENTIFIC_NUMBER = re.compile(r"^\d+(\.\d+)?[eE][+-]?\d+$")
LAST_COMMA_FIRST = re.compile(r"^[^\W\d][\w '.\-]*,[\w '.\-]+$")  # "Peña, José"
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")

# What the owner should do about each reason a row is skipped (None = nothing to do)
HOW_TO_FIX = {
    "Missing member ID": "Fill in the member ID for these rows, then upload the file again.",
    "Member ID is in scientific notation": "Excel turned long IDs into numbers like 4.82E+09. Export straight "
                                           "from your gym software, or format the ID column as Text in Excel.",
    "Member ID not found in members": "Upload an up-to-date member list first, then upload this file again. "
                                      "If Excel dropped the leading zeros (004512 became 4512), export the "
                                      "file straight from your gym software instead.",
    "Missing or unreadable date": "Give these rows a real date (like 11/30/2026), then upload again.",
    "Missing class name": "Fill in which class these rows were for, then upload again.",
    "Date is in the future": "Visits can't happen in the future. Check the dates in your gym software.",
    "Date is before 2000": "This is usually a placeholder date. Fix these rows in your gym software.",
    "Monthly price is not a number (member kept, plan price used)":
        "Write prices as numbers, like 49.00 or $49, then upload again to set the member's own price.",
    "Monthly price is negative (member kept, plan price used)":
        "Prices can't be below zero. Fix these rows, then upload again to set the member's own price.",
    "Amount is not a number": "Write amounts as numbers, like 49.00 or $49, then upload again.",
    "Amount is negative": "Refunds aren't imported. Remove these rows or fix the amount.",
    "Amount is missing": "Fill in the amount for these rows, then upload again.",
    "Value too long (over 1,000 characters)": "A cell is far too long to be real data. Check the export.",
    "Exact duplicate": None,
    "Denied check-in (not a visit)": None,
    "Declined payment": None,
}

# The date (and time) columns of each kind of data
DATE_FIELDS = {"members": ("join_date", None), "checkins": ("checkin_date", "checkin_time"),
               "class_bookings": ("class_date", "class_time"), "purchases": ("purchase_date", None)}
KEPT = "(member kept, plan price used)"  # a note about a row that was still imported

SAVE_SQL = {
    # Later uploads fill in member details, but never wipe out ones we already have
    "members": """INSERT INTO members (member_id, barcode, barcode_hash, name, join_date, plan, monthly_price, status)
                  VALUES (:member_id, encrypt(:barcode), hash_id(:barcode), encrypt(COALESCE(:name, :member_id)),
                          :join_date, :plan, :monthly_price, :status)
                  ON CONFLICT (member_id) DO UPDATE SET barcode = COALESCE(encrypt(:barcode), barcode),
                      barcode_hash = COALESCE(hash_id(:barcode), barcode_hash),
                      name = COALESCE(encrypt(:name), name), join_date = COALESCE(:join_date, join_date),
                      plan = COALESCE(:plan, plan), monthly_price = COALESCE(:monthly_price, monthly_price),
                      status = COALESCE(:status, status)""",
    # "OR IGNORE" + the unique indexes in schema.sql: a re-upload never adds duplicates
    "checkins": "INSERT OR IGNORE INTO checkins (member_id, checkin_time) VALUES (:member_id, :checkin_time)",
    "class_bookings": """INSERT OR IGNORE INTO class_bookings (member_id, class_name, class_time, attended, booking_status)
                         VALUES (:member_id, :class_name, :class_time, :attended, :booking_status)""",
    "purchases": """INSERT OR IGNORE INTO purchases (member_id, item, amount, purchase_date)
                    VALUES (:member_id, :item, :amount, :purchase_date)""",
    # Declined payments aren't income, but the payment_problem flag rule needs them
    "declined": """INSERT OR IGNORE INTO declined_payments (member_id, item, amount, payment_date)
                   VALUES (:member_id, :item, :amount, :purchase_date)""",
}


def clean(value):
    """Trimmed text, or None if it's empty."""
    value = str(value).strip() if value is not None else ""
    return value or None


def is_day_first(values):
    """True when some date starts with a number over 12 (like 25/11/2026) and none has one second."""
    matches = [m for m in (NUMERIC_DATE.match(clean(v) or "") for v in values) if m]
    return any(int(m[1]) > 12 for m in matches) and not any(int(m[2]) > 12 for m in matches)


def parse_dates(values, with_time=True):
    """Any common format -> 'YYYY-MM-DD HH:MM:SS'. Bad dates become None."""
    dates = pd.to_datetime(pd.Series(values, dtype="object"), errors="coerce", format="mixed",
                           dayfirst=is_day_first(values), utc=True).dt.tz_localize(None)
    date_format = "%Y-%m-%d %H:%M:%S" if with_time else "%Y-%m-%d"
    return [None if pd.isna(d) else d.strftime(date_format) for d in dates]


def date_problem(text):
    if text > datetime.now().strftime("%Y-%m-%d %H:%M:%S"):
        return "Date is in the future"
    if text < "2000-01-01":
        return "Date is before 2000"
    return None


def parse_money(value):
    """'$1,234.50', '49,00 EUR' or '1.234,50' -> (number, None), or (None, problem)."""
    text = clean(value)
    if text is None:
        return None, None
    if re.search(r"[^\w\s$€£,.\-]", text):
        return None, "not a number"  # a formula like =SUM(A1:A9)
    text = re.sub(r"[^\d,.\-]", "", text)
    if "," in text and "." in text:  # whichever comes last is the decimal point
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    elif "," in text:  # 49,00 is a decimal comma, 1,234 is a thousands separator
        whole, _, decimals = text.rpartition(",")
        text = f"{whole}.{decimals}" if len(decimals) != 3 else whole + decimals
    try:
        amount = float(text)
    except ValueError:
        return None, "not a number"
    return (None, "negative") if amount < 0 else (amount, None)


def parse_attended(value):
    """Yes/No, or a class status like "Attended" / "No Show" -> 1 / 0 (None if unknown)."""
    text = (clean(value) or "").lower()
    if text in ("yes", "y", "true", "1", "attended"):
        return 1
    if text in ("no", "n", "false", "0", "no show", "late cancel", "cancelled", "canceled"):
        return 0
    return None


def parse_status(value):
    """Yes/No (an "Active?" column) or Active/Inactive -> active/inactive. Other text is kept."""
    text = clean(value)
    if text and text.lower() in ("yes", "y", "true", "active"):
        return "active"
    if text and text.lower() in ("no", "n", "false", "inactive"):
        return "inactive"
    return text


def full_name(name, first_name=None, last_name=None):
    """"Last, First" (how some exports write names) becomes "First Last"."""
    name = clean(name)
    if name and LAST_COMMA_FIRST.match(name):
        last, first = name.split(",", 1)
        name = f"{first.strip()} {last.strip()}"
    return name or " ".join(p for p in [clean(first_name), clean(last_name)] if p) or None


def read_rows(record_type, df, mapping):
    """Returns (good rows, problems). Each problem is (row index, reason, the field it's about)."""
    def column(field):
        return df[mapping[field]].tolist() if mapping.get(field) in df.columns else [None] * len(df)

    ids, barcodes = column("member_id"), column("barcode")
    if record_type == "members" and not mapping.get("member_id"):
        ids = barcodes  # no ID column, so the barcode is the member's ID
    date_field, time_field = DATE_FIELDS[record_type]
    if record_type == "members":
        dates = parse_dates(column(date_field), with_time=False)
    elif mapping.get(date_field) and time_field:  # separate date and time columns are joined
        dates = parse_dates([f"{d} {t or ''}" if clean(d) else None for d, t in zip(column(date_field), column(time_field))])
    else:
        dates = parse_dates(column(date_field if mapping.get(date_field) else time_field))
    values = {field: column(field) for field in mapping}

    good, problems = [], []
    for i in range(len(df)):
        value = {field: values[field][i] for field in values}
        row = {"row": i, "member_id": clean(ids[i]), "barcode": clean(barcodes[i])}
        problem = note = None
        if not row["member_id"] and (record_type == "members" or not row["barcode"]):
            problem = ("Missing member ID", "member_id")
        elif row["member_id"] and SCIENTIFIC_NUMBER.match(row["member_id"]):
            problem = ("Member ID is in scientific notation", "member_id")
        elif record_type == "members":
            price, price_problem = parse_money(value.get("monthly_price"))
            join_date = dates[i] if dates[i] and not date_problem(dates[i] + " 00:00:00") else None
            row.update(name=full_name(value.get("name"), value.get("first_name"), value.get("last_name")),
                       join_date=join_date, plan=clean(value.get("plan")), monthly_price=price,
                       status=parse_status(value.get("status")))
            if price_problem:  # a bad price doesn't drop the member: their plan's price is used instead
                note = (f"Monthly price is {price_problem} {KEPT}", "monthly_price")
        elif record_type == "class_bookings" and not clean(value.get("class_name")):
            problem = ("Missing class name", "class_name")
        elif not dates[i]:
            problem = ("Missing or unreadable date", date_field if mapping.get(date_field) else time_field)
        elif date_problem(dates[i]):
            problem = (date_problem(dates[i]), date_field if mapping.get(date_field) else time_field)
        elif record_type == "checkins":
            row["checkin_time"] = dates[i]
            if (clean(value.get("denied")) or "").lower() in ("yes", "y", "true", "1"):
                problem = ("Denied check-in (not a visit)", "denied")
        elif record_type == "class_bookings":
            row.update(class_name=clean(value["class_name"]), class_time=dates[i],
                       attended=parse_attended(value.get("attended")), booking_status=clean(value.get("attended")))
        else:  # purchases
            amount, amount_problem = parse_money(value.get("amount"))
            row.update(item=clean(value.get("item")), amount=amount, purchase_date=dates[i],
                       declined=(clean(value.get("payment_status")) or "").lower() == "declined")
            if amount is None:
                problem = (f"Amount is {amount_problem or 'missing'}", "amount")

        too_long = any(len(str(v or "")) > MAX_CELL_LENGTH for v in value.values())
        if not problem and too_long:
            problem = ("Value too long (over 1,000 characters)", None)
        if problem:
            problems.append((i, *problem))
        else:
            good.append(row)
            if note:
                problems.append((i, *note))
    return good, problems


def spreadsheet_safe(df):
    """A copy for downloading where cells that start like a formula get a ' in front (Excel shows them as text)."""
    return df.map(lambda value: "'" + str(value) if str(value).startswith(FORMULA_START) else value)


def skipped_row(item, record_type, index, reason, field):
    """One line for the "skipped rows" list. Only the columns we use are shown (no emails or phones)."""
    df, mapping = item["df"], item["types"][record_type]
    headers = df.attrs.get("original_headers", {})
    values = df.iloc[index]
    column = mapping.get(field) or (mapping.get("barcode") if field == "member_id" else None)
    return {"File": item["name"], "Row": int(df.index[index]) + 2,  # row 1 is the header
            "Type": TYPE_LABELS[record_type], "Column": headers.get(column, column or ""), "Reason": reason,
            "Row data": ", ".join(f"{headers.get(c, c)}={values[c][:100]}" for c in mapping.values() if values[c])}


def make_messages(jobs, skipped):
    """A note for each day/month/year date column, then one message per file and skip reason."""
    messages = []
    for job in jobs:
        item = job["item"]
        for record_type, mapping in item["types"].items():
            for field in DATE_FIELDS[record_type]:
                if mapping.get(field) and is_day_first(item["df"][mapping[field]].tolist()):
                    name = item["df"].attrs["original_headers"].get(mapping[field], mapping[field])
                    messages.append({"File": item["name"], "level": "info", "fix": "Nothing to do if that's right.",
                                     "text": f"Dates in column '{name}' were read as day/month/year, because "
                                             "some start with a number over 12."})
    groups = {}
    for entry in skipped:
        groups.setdefault((entry["File"], entry["Reason"], entry["Column"]), []).append(entry["Row"])
    for (filename, reason, column), rows in groups.items():
        examples = ", ".join(str(row) for row in rows[:5]) + (", ..." if len(rows) > 5 else "")
        where = f"column '{column}', " if column else ""
        what = "" if KEPT in reason else " skipped"
        messages.append({"File": filename, "level": "warning" if HOW_TO_FIX[reason] else "info",
                         "text": f"{len(rows)} row(s){what}: {reason} ({where}row {examples}).",
                         "fix": HOW_TO_FIX[reason] or "Nothing to do."})
    return messages


def remove_duplicates(jobs, skipped):
    """Keep the first copy of a row seen in any file. Members are then merged into one row per ID."""
    for record_type in TYPE_LABELS:
        seen = {}  # row -> the file it was first seen in
        for number, job in enumerate(jobs):
            rows = job["rows"].get(record_type, [])
            combined = record_type == "members" and len(job["item"]["types"]) > 1  # details repeat on every row
            unique = []
            for row in rows:
                key = tuple(v for k, v in row.items() if k != "row")
                if key not in seen:
                    seen[key] = number
                    unique.append(row)
                elif record_type == "members" and seen[key] != number:
                    job["already"] += 1  # the same member in a later month's member list
                elif not combined:
                    skipped.append(skipped_row(job["item"], record_type, row["row"], "Exact duplicate", None))
            if record_type == "members":
                merged = {}
                for row in unique:  # later rows fill in details the earlier ones were missing
                    existing = merged.setdefault(row["member_id"], dict(row))
                    existing.update({k: v for k, v in row.items() if existing[k] is None})
                unique = list(merged.values())
            job["rows"][record_type] = unique


def save_members(conn, jobs):
    # Members are only created from check-ins until a member list has been uploaded
    has_member_list = (any(job["rows"].get("members") for job in jobs) or
                       conn.execute("SELECT 1 FROM imports WHERE record_type LIKE '%members%'").fetchone())
    for job in jobs:
        for row in job["rows"].get("members", []):
            exists = conn.execute("SELECT 1 FROM members WHERE member_id = ?", (row["member_id"],)).fetchone()
            conn.execute(SAVE_SQL["members"], row)
            job["already" if exists else "added"] += 1
            job["members"] += 0 if exists else 1
        if not has_member_list and job["rows"].get("checkins"):
            names = names_in_file(job["item"])
            created = 0
            for member_id in sorted({r["member_id"] for r in job["rows"]["checkins"] if r["member_id"]}):
                created += conn.execute("INSERT OR IGNORE INTO members (member_id, name) VALUES (?, encrypt(?))",
                                        (member_id, names.get(member_id, member_id))).rowcount
            job["added"] += created
            job["members"] += created
            job["note"] = f"{created} member(s) created from check-ins (price unknown)" if created else ""


def save_activity(conn, jobs, skipped):
    known = {row[0] for row in conn.execute("SELECT member_id FROM members")}
    by_barcode = dict(conn.execute("SELECT barcode_hash, member_id FROM members WHERE barcode_hash IS NOT NULL"))
    for job in jobs:
        for record_type in ["checkins", "class_bookings", "purchases"]:
            for row in job["rows"].get(record_type, []):
                row["member_id"] = row["member_id"] or by_barcode.get(auth.hash_id(row["barcode"]))
                reason = None
                if row["member_id"] not in known:
                    reason = "Member ID not found in members"
                elif row.get("declined"):
                    conn.execute(SAVE_SQL["declined"], row)
                    reason = "Declined payment"
                elif conn.execute(SAVE_SQL[record_type], row).rowcount == 1:
                    job["added"] += 1
                    job[record_type] += 1
                else:
                    job["already"] += 1
                if reason:
                    field = "member_id" if reason.startswith("Member") else "payment_status"
                    skipped.append(skipped_row(job["item"], record_type, row["row"], reason, field))
        job["skipped"] = len({e["Row"] for e in skipped if e["File"] == job["item"]["name"] and KEPT not in e["Reason"]})


def import_files(prepared_files, username, progress=None):
    """Files from csv_reader.prepare_file(). Returns {"summary", "skipped", "messages", "added"}.
    progress(step, text) is called for steps 1-2 of the Upload page's progress box."""
    skipped, jobs = [], []
    for number, item in enumerate(prepared_files, start=1):
        if progress:
            progress(1, f"Reading files (file {number} of {len(prepared_files)})")
        job = {"item": item, "rows": {}, "added": 0, "already": 0, "note": "",
               "members": 0, "checkins": 0, "class_bookings": 0, "purchases": 0}
        for record_type, mapping in item["types"].items():
            job["rows"][record_type], problems = read_rows(record_type, item["df"], mapping)
            skipped += [skipped_row(item, record_type, *problem) for problem in problems]
        jobs.append(job)
    remove_duplicates(jobs, skipped)
    if progress:
        progress(2, "Importing rows")

    # One transaction: if anything goes wrong nothing from these files is saved
    with closing(get_connection()) as conn, conn:
        save_members(conn, jobs)
        save_activity(conn, jobs, skipped)
        for job in [j for j in jobs if j["item"]["types"]]:
            conn.execute("INSERT INTO imports (filename, record_type, rows_loaded, rows_rejected, imported_by) "
                         "VALUES (?, ?, ?, ?, ?)", (job["item"]["name"], ", ".join(job["item"]["types"]),
                                                    job["added"], job["skipped"], username))
    added = {kind: sum(job[kind] for job in jobs) for kind in ["members", "checkins", "class_bookings", "purchases"]}
    if progress:
        progress(2, f"Importing rows ({added['members']:,} members / {added['checkins']:,} check-ins / "
                    f"{added['class_bookings']:,} classes / {added['purchases']:,} purchases)")

    summary = []
    for job in jobs:
        item = job["item"]
        if item["types"]:
            queries.log_action(username, "imported CSV", f"{item['name']}: {job['added']} added, "
                               f"{job['already']} already imported, {job['skipped']} rows skipped")
        summary.append({"File": item["name"], "Types detected": ", ".join(TYPE_LABELS[t] for t in item["types"]) or "-",
                        "How": item["how"] + (f" - {job['note']}" if job["note"] else ""),
                        "Records added": job["added"], "Already imported": job["already"],
                        "Rows skipped": job["skipped"]})

    # A row that's bad for two kinds of data (in a combined file) is listed once
    skipped_df = pd.DataFrame(skipped, columns=["File", "Row", "Type", "Column", "Reason", "Row data"])
    skipped_df = skipped_df.drop_duplicates(subset=["File", "Row", "Reason"]).reset_index(drop=True)
    return {"summary": pd.DataFrame(summary), "skipped": skipped_df,
            "messages": make_messages([j for j in jobs if j["item"]["types"]], skipped_df.to_dict("records")),
            "added": added}


def names_in_file(item):
    """{member_id: name} from a check-in file that also lists names, like some gym software exports."""
    df, id_column = item["df"], item["types"]["checkins"].get("member_id")
    name_column = find_column(df.columns, "name")
    if not id_column or not name_column:
        return {}
    return {clean(i): full_name(n) for i, n in zip(df[id_column], df[name_column]) if clean(i)}


# (label, table, date column, what it enables)
DATA_TYPES = [
    ("Members", "members", "join_date", "Member names, plans and revenue at risk"),
    ("Check-ins", "checkins", "checkin_time", "Visit drop-off checks (required)"),
    ("Class bookings", "class_bookings", "class_time", "Class drop-off checks"),
    ("Purchases", "purchases", "purchase_date", "Purchase-pattern checks"),
]


def get_coverage():
    """(a table with one row per kind of data, a list of warnings)"""
    table, stats = [], {}
    for label, table_name, date_column, enables in DATA_TYPES:
        row = fetch_one(f"SELECT COUNT(*) AS total, MIN({date_column}) AS first, MAX({date_column}) AS last "
                        f"FROM {table_name}")
        stats[label] = row
        table.append({"Data": label, "Found": "Yes" if row["total"] else "No", "Rows": row["total"],
                      "Date range": f"{row['first'][:10]} to {row['last'][:10]}" if row["first"] else "-",
                      "Enables": enables})
    return pd.DataFrame(table), get_warnings(stats)


def get_warnings(stats):
    warnings = []
    if stats["Members"]["total"] == 0:
        warnings.append("No members found. How to fix: upload a member list or check-ins.")
    else:
        plans = prices.unpriced_plans()
        if plans:
            warnings.append(f"Plans with no price: {', '.join(plans)}. How to fix: add prices under Gym Setup > "
                            "Plan prices.")
        no_plan = fetch_value("SELECT COUNT(*) FROM members WHERE monthly_price IS NULL AND plan IS NULL")
        if no_plan:
            warnings.append(f"Revenue at risk can't be calculated for {no_plan} members with no price or plan. "
                            "How to fix: upload a member list with a plan or price column.")
    checkins = stats["Check-ins"]
    if checkins["total"] == 0:
        warnings.append("No check-ins found, so visit checks can't run. How to fix: upload a check-in export.")
    else:
        weeks = ((pd.Timestamp(checkins["last"]) - pd.Timestamp(checkins["first"])).days + 1) // 7
        if weeks < patterns.WEEKS_NEEDED:
            warnings.append(f"Check-ins cover only {weeks} weeks of the {patterns.WEEKS_NEEDED} needed. "
                            f"How to fix: upload {patterns.WEEKS_NEEDED - weeks} more weeks of check-ins.")
    if stats["Class bookings"]["total"] == 0:
        warnings.append("No class bookings found, so class checks are off. How to fix: upload a class "
                        "attendance report.")
    if stats["Purchases"]["total"] == 0:
        warnings.append("No purchases found, so purchase checks are off. How to fix: upload a sales report.")
    return warnings


def load_sample_gym(folder, username, progress=None):
    """Clear the member data, then import plan prices and one month at a time, like an owner would."""
    gym = os.path.join(SAMPLE_DIR, folder)
    months = sorted(name for name in os.listdir(gym) if os.path.isdir(os.path.join(gym, name)))
    delete_all_data()
    with open(os.path.join(gym, "plan_prices.csv"), "rb") as file:
        price_result = prices.save_price_table(file, username)
    results, needs_matching = [], []
    for number, month in enumerate(months, start=1):
        if progress:
            progress(number, f"Importing {month}")
        files = []
        for name in sorted(os.listdir(os.path.join(gym, month))):
            if name.endswith(".csv"):
                with open(os.path.join(gym, month, name), "rb") as file:
                    files.append(prepare_file(f"{month}/{name}", file))
        needs_matching += [file["name"] for file in files if not file["types"] and not file["error"]]
        results.append(import_files(files, username))
    queries.log_action(username, "loaded sample gym", folder)
    return {"summary": pd.concat([r["summary"] for r in results], ignore_index=True),
            "skipped": pd.concat([r["skipped"] for r in results], ignore_index=True),
            "messages": [m for r in results for m in r["messages"]],
            "prices": price_result, "needs_matching": needs_matching}
