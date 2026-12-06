"""
Checking the rows of uploaded CSV files and saving the good ones.

import_files() runs these steps:
  1. Read the rows of every file, skipping bad ones with a reason.
  2. Remove rows that appear in more than one file.
  3. Save members (always first, whatever the upload order).
  4. Save check-ins, class bookings and purchases.
"""

import re
from datetime import datetime

import pandas as pd

from backend import queries
from backend.csv_columns import ACTIVITY_TYPES, TYPE_LABELS
from backend.csv_reader import find_column
from backend.database import fetch_value, get_connection, run_query

DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
OLDEST_YEAR = 2000
MAX_CELL_LENGTH = 1000

NUMERIC_DATE = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}")
ISO_DATE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}")
SCIENTIFIC_NUMBER = re.compile(r"^\d+(\.\d+)?[eE][+-]?\d+$")
# "Peña, José": starts with a letter, then only letters, spaces, ' - and . around one comma
LAST_COMMA_FIRST = re.compile(r"^[^\W\d][\w '.\-]*,[\w '.\-]+$")

# What the owner should do about each reason a row is skipped. None = nothing to do.
HOW_TO_FIX = {
    "Missing member ID": "Fill in the member ID for these rows in your gym software, then upload the file again.",
    "Member ID is in scientific notation": "Excel turned long IDs into numbers like 4.82E+09. Export straight "
                                           "from your gym software, or format the ID column as Text in Excel "
                                           "before saving.",
    "Member ID not found in members": "Upload an up-to-date member list first, then upload this file again. "
                                      "If Excel dropped the leading zeros (004512 became 4512), export the file "
                                      "straight from your gym software instead.",
    "Missing or unreadable check-in date": "Give these rows a real date (like 11/30/2026), then upload again.",
    "Missing or unreadable class date": "Give these rows a real date (like 11/30/2026), then upload again.",
    "Missing or unreadable purchase date": "Give these rows a real date (like 11/30/2026), then upload again.",
    "Missing class name": "Fill in which class these rows were for, then upload again.",
    "Date is in the future": "Visits can't happen in the future. Check the dates in your gym software.",
    "Date is before 2000": "This is usually a placeholder date. Fix these rows in your gym software.",
    "Monthly price is not a number": "Write prices as numbers, like 49.00 or $49, then upload again.",
    "Monthly price is negative": "Prices can't be below zero. Fix these rows, then upload again.",
    "Amount is not a number": "Write amounts as numbers, like 49.00 or $49, then upload again.",
    "Amount is negative": "Refunds aren't imported. Remove these rows or fix the amount.",
    "Amount is missing": "Fill in the amount for these rows, then upload again.",
    "Value too long (over 1,000 characters)": "A cell in these rows is far too long to be real data. "
                                              "Check the export isn't damaged.",
    "Exact duplicate": None,
    "Denied check-in (not a visit)": None,
    "Declined payment": None,
}

# Which column each reason is about (the first of these the file has)
REASON_FIELDS = {
    "Missing member ID": ["member_id", "barcode"],
    "Member ID is in scientific notation": ["member_id"],
    "Member ID not found in members": ["member_id", "barcode"],
    "Missing or unreadable check-in date": ["checkin_date", "checkin_time"],
    "Missing or unreadable class date": ["class_date", "class_time"],
    "Missing or unreadable purchase date": ["purchase_date"],
    "Missing class name": ["class_name"],
    "Date is in the future": ["checkin_date", "checkin_time", "class_date", "class_time", "purchase_date"],
    "Date is before 2000": ["checkin_date", "checkin_time", "class_date", "class_time", "purchase_date"],
    "Monthly price is not a number": ["monthly_price"],
    "Monthly price is negative": ["monthly_price"],
    "Amount is not a number": ["amount"],
    "Amount is negative": ["amount"],
    "Amount is missing": ["amount"],
    "Denied check-in (not a visit)": ["denied"],
    "Declined payment": ["payment_status"],
}

# The date column of each kind of data: (date column, or the date-and-time column)
DATE_FIELDS = {
    "members": ["join_date"],
    "checkins": ["checkin_date", "checkin_time"],
    "class_bookings": ["class_date", "class_time"],
    "purchases": ["purchase_date"],
}

# Later uploads fill in details, but never wipe out ones we already have
SAVE_MEMBER_SQL = """
    INSERT INTO members (member_id, barcode, name, join_date, plan, monthly_price, status)
    VALUES (:member_id, :barcode, COALESCE(:name, :member_id), :join_date, :plan, :monthly_price, :status)
    ON CONFLICT (member_id) DO UPDATE SET
        barcode = COALESCE(:barcode, barcode),
        name = COALESCE(:name, name),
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


def is_day_first(values):
    """True when dates like 25/11/2026 show the day must come first (and nothing says otherwise)."""
    matches = [NUMERIC_DATE.match(clean(value) or "") for value in values]
    matches = [match for match in matches if match]
    first_over_12 = any(int(match[1]) > 12 for match in matches)
    second_over_12 = any(int(match[2]) > 12 for match in matches)
    return first_over_12 and not second_over_12


def date_styles(values):
    """{style: example} for the ways dates are written in a column, e.g. 11/04/2026 vs 2026-11-05."""
    styles = {}
    for value in values:
        text = (clean(value) or "").split(" ")[0]
        if ISO_DATE.match(text):
            styles.setdefault("year first", text)
        elif NUMERIC_DATE.match(text):
            styles.setdefault("numbers with slashes", text)
        elif re.search(r"\d", text) and re.search(r"[A-Za-z]{3}", text):
            styles.setdefault("month name", text)
    return styles


def parse_dates(values, date_format):
    """Dates in any common format -> text in date_format. Bad or missing dates become None."""
    dates = pd.to_datetime(pd.Series(values, dtype="object"), errors="coerce", format="mixed",
                           dayfirst=is_day_first(values), utc=True)
    dates = dates.dt.tz_localize(None)
    return [None if pd.isna(date) else date.strftime(date_format) for date in dates]


def date_problem(text):
    """Why an activity date can't be right, or None if it's fine."""
    if text > datetime.now().strftime(DATETIME_FORMAT):
        return "Date is in the future"
    if text < f"{OLDEST_YEAR}-01-01":
        return "Date is before 2000"
    return None


def parse_money(value):
    """'$1,234.50', '49,00 EUR' or '1.234,50' -> a number. Returns (None, problem) if it isn't a valid amount."""
    text = clean(value)
    if text is None:
        return None, None
    if re.search(r"[^\w\s$€£,.\-]", text):
        return None, "not a number"  # a formula like =SUM(A1:A9), not a price
    text = re.sub(r"[^\d,.\-]", "", text)  # drop currency signs, letters and spaces
    if "," in text and "." in text:
        # Whichever comes last is the decimal point: 1,234.50 or 1.234,50
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        # 49,00 is a decimal comma, 1,234 is a thousands separator
        whole, _, decimals = text.rpartition(",")
        text = f"{whole}.{decimals}" if len(decimals) != 3 else whole + decimals
    try:
        amount = float(text)
    except ValueError:
        return None, "not a number"
    if amount < 0:
        return None, "negative"
    return amount, None


def member_id_problem(member_id, barcode):
    """Why a row can't be matched to a member, or None if it's fine."""
    member_id = clean(member_id)
    if not member_id and not clean(barcode):
        return "Missing member ID"
    if member_id and SCIENTIFIC_NUMBER.match(member_id):
        return "Member ID is in scientific notation"
    return None


def is_yes(value):
    return (clean(value) or "").lower() in ("yes", "y", "true", "1")


def parse_attended(value):
    """Yes/No columns, or a class status like ClubReady's "Attended" / "No Show"."""
    text = (clean(value) or "").lower()
    if text in ("yes", "y", "true", "1", "attended"):
        return 1
    if text in ("no", "n", "false", "0", "no show", "late cancel", "cancelled", "canceled"):
        return 0
    return None


def parse_status(value):
    """Yes/No (like ClubReady's "Active?") or Active/Inactive -> active/inactive. Other text is kept as is."""
    text = clean(value)
    if text and text.lower() in ("yes", "y", "true", "active"):
        return "active"
    if text and text.lower() in ("no", "n", "false", "inactive"):
        return "inactive"
    return text


def full_name(name, first_name=None, last_name=None):
    """Builds "First Last". "Last, First" (how ClubReady writes names) is turned around."""
    name = clean(name)
    if name and LAST_COMMA_FIRST.match(name):
        last, first = name.split(",", 1)
        name = f"{first.strip()} {last.strip()}".strip()
    if name:
        return name
    parts = [clean(first_name), clean(last_name)]
    return " ".join(part for part in parts if part) or None


# ---------- reading rows ----------
# Each function returns (rows, problems). problems is a list of (row index, reason).

def get_column(df, mapping, field):
    column = mapping.get(field)
    if column in df.columns:
        return df[column].tolist()
    return [None] * len(df)


def get_datetimes(df, mapping, date_field, time_field):
    """Dates and times, joined first when a file keeps them in separate columns."""
    times = get_column(df, mapping, time_field)
    if mapping.get(date_field):
        dates = get_column(df, mapping, date_field)
        times = [f"{date} {time or ''}" if clean(date) else None for date, time in zip(dates, times)]
    return parse_dates(times, DATETIME_FORMAT)


def read_members(df, mapping):
    barcodes = get_column(df, mapping, "barcode")
    ids = get_column(df, mapping, "member_id")
    if not mapping.get("member_id"):
        ids = barcodes  # no ID column, so the barcode is the member's ID
    names = get_column(df, mapping, "name")
    first_names = get_column(df, mapping, "first_name")
    last_names = get_column(df, mapping, "last_name")
    plans = get_column(df, mapping, "plan")
    prices = get_column(df, mapping, "monthly_price")
    statuses = get_column(df, mapping, "status")
    join_dates = parse_dates(get_column(df, mapping, "join_date"), DATE_FORMAT)

    rows, problems = [], []
    for i in range(len(df)):
        price, price_problem = parse_money(prices[i])
        id_problem = member_id_problem(ids[i], None)
        join_date = join_dates[i]
        if join_date and (join_date < f"{OLDEST_YEAR - 50}-01-01" or date_problem(join_date + " 00:00:00")):
            join_date = None  # a join date that can't be real is left empty
        if id_problem:
            problems.append((i, id_problem))
        elif price_problem:
            problems.append((i, f"Monthly price is {price_problem}"))
        else:
            rows.append({
                "row": i,
                "member_id": clean(ids[i]),
                "barcode": clean(barcodes[i]),
                "name": full_name(names[i], first_names[i], last_names[i]),
                "join_date": join_date,
                "plan": clean(plans[i]),
                "monthly_price": price,
                "status": parse_status(statuses[i]),
            })
    return rows, problems


def read_checkins(df, mapping):
    ids = get_column(df, mapping, "member_id")
    barcodes = get_column(df, mapping, "barcode")
    denied = get_column(df, mapping, "denied")
    times = get_datetimes(df, mapping, "checkin_date", "checkin_time")

    rows, problems = [], []
    for i in range(len(df)):
        if member_id_problem(ids[i], barcodes[i]):
            problems.append((i, member_id_problem(ids[i], barcodes[i])))
        elif not times[i]:
            problems.append((i, "Missing or unreadable check-in date"))
        elif date_problem(times[i]):
            problems.append((i, date_problem(times[i])))
        elif is_yes(denied[i]):
            problems.append((i, "Denied check-in (not a visit)"))
        else:
            rows.append({"row": i, "member_id": clean(ids[i]), "barcode": clean(barcodes[i]),
                         "checkin_time": times[i]})
    return rows, problems


def read_class_bookings(df, mapping):
    ids = get_column(df, mapping, "member_id")
    barcodes = get_column(df, mapping, "barcode")
    class_names = get_column(df, mapping, "class_name")
    attended = get_column(df, mapping, "attended")
    times = get_datetimes(df, mapping, "class_date", "class_time")

    rows, problems = [], []
    for i in range(len(df)):
        if member_id_problem(ids[i], barcodes[i]):
            problems.append((i, member_id_problem(ids[i], barcodes[i])))
        elif not clean(class_names[i]):
            problems.append((i, "Missing class name"))
        elif not times[i]:
            problems.append((i, "Missing or unreadable class date"))
        elif date_problem(times[i]):
            problems.append((i, date_problem(times[i])))
        else:
            rows.append({"row": i, "member_id": clean(ids[i]), "barcode": clean(barcodes[i]),
                         "class_name": clean(class_names[i]), "class_time": times[i],
                         "attended": parse_attended(attended[i])})
    return rows, problems


def read_purchases(df, mapping):
    ids = get_column(df, mapping, "member_id")
    barcodes = get_column(df, mapping, "barcode")
    items = get_column(df, mapping, "item")
    amounts = get_column(df, mapping, "amount")
    statuses = get_column(df, mapping, "payment_status")
    dates = parse_dates(get_column(df, mapping, "purchase_date"), DATETIME_FORMAT)

    rows, problems = [], []
    for i in range(len(df)):
        amount, amount_problem = parse_money(amounts[i])
        if member_id_problem(ids[i], barcodes[i]):
            problems.append((i, member_id_problem(ids[i], barcodes[i])))
        elif not dates[i]:
            problems.append((i, "Missing or unreadable purchase date"))
        elif date_problem(dates[i]):
            problems.append((i, date_problem(dates[i])))
        elif amount is None:
            problems.append((i, f"Amount is {amount_problem or 'missing'}"))
        elif (clean(statuses[i]) or "").lower() == "declined":
            problems.append((i, "Declined payment"))
        else:
            rows.append({"row": i, "member_id": clean(ids[i]), "barcode": clean(barcodes[i]),
                         "item": clean(items[i]), "amount": amount, "purchase_date": dates[i]})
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

FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def spreadsheet_safe(df):
    """A copy for downloading where cells that start like a formula get a ' in front,
    so Excel shows them as text instead of running them."""
    def safe(value):
        text = str(value)
        return "'" + text if text.startswith(FORMULA_START) else value
    return df.map(safe)


def original_header(item, column):
    """The column name as the owner wrote it, e.g. 'ClubReady Member ID' for clubready_member_id."""
    return item["df"].attrs.get("original_headers", {}).get(column, column)


def skipped_row(item, row_index, record_type, reason):
    """One line for the "skipped rows" list. Only the columns we use are shown (no emails or phones)."""
    df = item["df"]
    mapping = item["types"][record_type]
    values = df.iloc[row_index]
    fields = [field for field in REASON_FIELDS.get(reason, []) if mapping.get(field)]
    return {
        "File": item["name"],
        "Row": int(df.index[row_index]) + 2,  # the header is row 1 and pandas counts from 0
        "Type": TYPE_LABELS[record_type],
        "Column": original_header(item, mapping[fields[0]]) if fields else "",
        "Reason": reason,
        "Row data": ", ".join(f"{original_header(item, column)}={values[column][:100]}"
                              for column in mapping.values() if values[column]),
    }


def skip_messages(skipped):
    """One message per file and reason: what's wrong, where, and how to fix it."""
    messages = []
    groups = {}
    for entry in skipped:
        groups.setdefault((entry["File"], entry["Reason"], entry["Column"]), []).append(entry["Row"])
    for (filename, reason, column), rows in groups.items():
        rows = sorted(set(rows))
        examples = ", ".join(str(row) for row in rows[:5]) + (", ..." if len(rows) > 5 else "")
        where = f"column '{column}', " if column else ""
        fix = HOW_TO_FIX.get(reason)
        messages.append({
            "File": filename,
            "level": "warning" if fix else "info",
            "text": f"{len(rows)} row(s) skipped: {reason} ({where}row {examples}).",
            "fix": fix or "Nothing to do.",
        })
    return messages


def date_messages(item):
    """Notes about how the dates in a file were read."""
    messages = []
    for record_type, mapping in item["types"].items():
        column = next((mapping[f] for f in DATE_FIELDS[record_type] if mapping.get(f)), None)
        if not column:
            continue
        values = item["df"][column].tolist()
        name = original_header(item, column)
        styles = date_styles(values)
        if len(styles) > 1:
            examples = ", ".join(styles.values())
            text = f"The dates in column '{name}' are written in more than one way ({examples}). All of them were read"
            if "numbers with slashes" in styles:
                order = "day/month/year" if is_day_first(values) else "month/day/year"
                text += f", with dates like {styles['numbers with slashes']} read as {order}"
            messages.append({
                "File": item["name"], "level": "warning",
                "text": text + ".",
                "fix": "Check a few of these dates on a member's page. To be safe, export the file again "
                       "with one date format.",
            })
        elif is_day_first(values):
            messages.append({
                "File": item["name"], "level": "info",
                "text": f"Dates in column '{name}' were read as day/month/year, because some start "
                        "with a number over 12.",
                "fix": "Nothing to do if that's right.",
            })
    return messages


def rows_with_long_values(df, mapping):
    """Positions of rows where a column we use holds an impossibly long value."""
    columns = list(set(mapping.values()))
    lengths = df[columns].apply(lambda column: column.str.len()).max(axis=1)
    return {i for i, length in enumerate(lengths) if length > MAX_CELL_LENGTH}


def count_skipped_rows(skipped, filename):
    return len({entry["Row"] for entry in skipped if entry["File"] == filename})


# ---------- the import steps ----------

def read_file_rows(item, skipped):
    """Step 1: turn one file into clean rows for each kind of data it holds."""
    job = {"item": item, "rows": {record_type: [] for record_type in TYPE_LABELS},
           "added": 0, "already": 0, "note": ""}
    for record_type, mapping in item["types"].items():
        rows, problems = ROW_READERS[record_type](item["df"], mapping)
        too_long = rows_with_long_values(item["df"], mapping)
        problems += [(row["row"], "Value too long (over 1,000 characters)") for row in rows if row["row"] in too_long]
        job["rows"][record_type] = [row for row in rows if row["row"] not in too_long]
        for row_index, reason in problems:
            skipped.append(skipped_row(item, row_index, record_type, reason))
    return job


def remove_duplicates(jobs, skipped):
    """Step 2: keep only the first copy of a row that appears more than once."""
    for record_type in TYPE_LABELS:
        seen = set()
        for job in jobs:
            # In a combined file the member details repeat on every row, which is expected
            if record_type == "members" and len(job["item"]["types"]) > 1:
                continue
            unique_rows = []
            for row in job["rows"][record_type]:
                key = tuple(value for field, value in row.items() if field != "row")
                if key in seen:
                    skipped.append(skipped_row(job["item"], row["row"], record_type, "Exact duplicate"))
                else:
                    seen.add(key)
                    unique_rows.append(row)
            job["rows"][record_type] = unique_rows


def member_list_was_imported():
    return fetch_value("SELECT COUNT(*) FROM imports WHERE record_type LIKE '%members%'") > 0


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
            # Name comes from the file if it has one (otherwise the ID). The price stays unknown.
            names = names_in_file(job["item"])
            created = 0
            for member_id in sorted({row["member_id"] for row in job["rows"]["checkins"] if row["member_id"]}):
                cursor = conn.execute("INSERT OR IGNORE INTO members (member_id, name) VALUES (?, ?)",
                                      (member_id, names.get(member_id, member_id)))
                created += cursor.rowcount
            job["added"] += created
            if created:
                job["note"] = f"{created} member(s) created from check-ins (price unknown)"
    conn.close()


def names_in_file(item):
    """{member_id: name} from a check-in file that also lists names, like ClubReady's export."""
    df = item["df"]
    id_column = item["types"]["checkins"].get("member_id")
    name_column = find_column(df.columns, "name")
    if not id_column or not name_column:
        return {}
    return {clean(member_id): full_name(name) for member_id, name in zip(df[id_column], df[name_column])
            if clean(member_id)}


def save_activity(job, known_member_ids, member_ids_by_barcode, skipped, username):
    """Step 4: save one file's check-ins, class bookings and purchases (one transaction)."""
    item = job["item"]
    conn = get_connection()
    with conn:
        for record_type in ACTIVITY_TYPES:
            for row in job["rows"][record_type]:
                if not row["member_id"]:
                    row["member_id"] = member_ids_by_barcode.get(row["barcode"])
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
    for job in jobs:
        job["rows"]["members"] = merge_members(job["rows"]["members"])

    # Members are only created from check-ins if no member list was ever uploaded
    has_member_list = any(job["rows"]["members"] for job in jobs) or member_list_was_imported()
    for job in jobs:
        save_members(job, create_from_checkins=not has_member_list)

    known_member_ids = set(run_query("SELECT member_id FROM members")["member_id"])
    barcodes = run_query("SELECT barcode, member_id FROM members WHERE barcode IS NOT NULL")
    member_ids_by_barcode = dict(zip(barcodes["barcode"], barcodes["member_id"]))
    for job in jobs:
        name = job["item"]["name"]
        save_activity(job, known_member_ids, member_ids_by_barcode, skipped, username)
        rows_skipped = count_skipped_rows(skipped, name)
        queries.log_action(username, "imported CSV",
                           f"{name}: {job['added']} added, {job['already']} already imported, "
                           f"{rows_skipped} rows skipped")
        summary.append(summary_row(job["item"], job["added"], job["already"], rows_skipped, job["note"]))

    skipped_df = pd.DataFrame(skipped, columns=["File", "Row", "Type", "Column", "Reason", "Row data"])
    # A row that's bad for two kinds of data (in a combined file) is listed once
    skipped_df = skipped_df.drop_duplicates(subset=["File", "Row", "Reason"]).reset_index(drop=True)

    messages = []
    for job in jobs:
        messages += date_messages(job["item"])
    messages += skip_messages(skipped_df.to_dict("records"))
    return {"summary": pd.DataFrame(summary), "skipped": skipped_df, "messages": messages}
