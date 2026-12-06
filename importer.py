# importer.py
# CSV import ("Batch Ingestion", component C1).
#
# How it works:
#   1. prepare_file() reads one CSV and works out what is in it from the column headers
#      (members, check-ins, class bookings, purchases - or several of them in one file).
#   2. import_files() checks every row, skips bad ones with a reason, and saves the rest.
#      Members are always saved first, then check-ins, class bookings and purchases.
#   3. get_coverage() reports what data the app has and what is still missing.
# Nothing here invents data: missing values stay empty (NULL).

import json
import re

import pandas as pd

import db

# Friendly names for each kind of data
TYPE_LABELS = {
    "members": "Members",
    "checkins": "Check-ins",
    "class_bookings": "Class bookings",
    "purchases": "Purchases",
}

# Every field we know about, per kind of data
FIELDS = {
    "members": ["member_id", "name", "first_name", "last_name", "email",
                "join_date", "plan", "monthly_price", "status"],
    "checkins": ["member_id", "checkin_time"],
    "class_bookings": ["member_id", "class_name", "class_time", "attended"],
    "purchases": ["member_id", "item", "amount", "purchase_date"],
}

# Fields a file must have to count as that kind of data.
# For members, "name" can also be first_name + last_name.
REQUIRED = {
    "members": ["member_id", "name"],
    "checkins": ["member_id", "checkin_time"],
    "class_bookings": ["member_id", "class_name", "class_time"],
    "purchases": ["member_id", "item", "amount", "purchase_date"],
}

# Header names we accept for each field (after normalizing), best match first
ALIASES = {
    "member_id": ["member_id", "id", "member", "member_number", "client_id"],
    "name": ["name", "full_name", "member_name"],
    "first_name": ["first_name", "first"],
    "last_name": ["last_name", "last", "surname"],
    "email": ["email", "email_address"],
    "join_date": ["join_date", "joined", "start_date"],
    "plan": ["plan", "membership", "plan_name"],
    "monthly_price": ["monthly_price", "price", "monthly_fee", "fee", "dues"],
    "status": ["status"],
    "checkin_time": ["checkin_time", "check_in_time", "checkin", "check_in",
                     "timestamp", "visit_time", "visit_date", "date"],
    "class_name": ["class_name", "class"],
    "class_time": ["class_time", "class_date", "date"],
    "attended": ["attended"],
    "item": ["item", "product", "description"],
    "amount": ["amount", "price", "total"],
    "purchase_date": ["purchase_date", "date"],
}

# Class bookings and purchases are checked first so they "claim" shared names like
# "date" and "price" before check-ins and members look at them.
DETECT_ORDER = ["class_bookings", "purchases", "checkins", "members"]
ACTIVITY_TYPES = ["checkins", "class_bookings", "purchases"]

NOT_IN_FILE = "Not in this file"
DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
WEEKS_NEEDED = 11  # 8-week baseline + last 3 weeks


# ---------- reading files and detecting what's in them ----------

def normalize_header(header):
    """'  Visit-Date ' -> 'visit_date'"""
    h = str(header).replace("﻿", "").strip().lower()
    h = re.sub(r"[\s\-]+", "_", h)       # spaces and dashes -> underscores
    h = re.sub(r"[^a-z0-9_]", "", h)     # drop symbols like # or .
    h = re.sub(r"_+", "_", h).strip("_")
    return h


def clean_headers(headers):
    """Normalize every header and make sure no two end up with the same name."""
    result = []
    for i, header in enumerate(headers):
        h = normalize_header(header) or f"column_{i + 1}"
        base, n = h, 2
        while h in result:
            h = f"{base}_{n}"
            n += 1
        result.append(h)
    return result


def header_signature(columns):
    """Sorted, normalized headers joined together - the same headers give the same signature."""
    return ",".join(sorted(columns))


def read_csv(buffer):
    """Read a CSV into a DataFrame of text, with normalized headers and trimmed cells."""
    try:
        df = pd.read_csv(buffer, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        # Files saved from Excel on Windows are often not UTF-8
        buffer.seek(0)
        df = pd.read_csv(buffer, dtype=str, keep_default_na=False, encoding="latin-1")
    df.columns = clean_headers(df.columns)
    df = df.apply(lambda column: column.str.strip())
    # Drop rows that are completely empty (e.g. ",,,," at the end of a file)
    df = df[(df != "").any(axis=1)]
    return df


def find_column(columns, field, taken=()):
    """First header that matches one of the field's aliases (and isn't taken)."""
    for alias in ALIASES[field]:
        if alias in columns and alias not in taken:
            return alias
    return None


def has_required(record_type, mapping):
    """True if the mapping has every required field for this record type."""
    for field in REQUIRED[record_type]:
        if field == "name":
            if not mapping.get("name") and not (mapping.get("first_name") and mapping.get("last_name")):
                return False
        elif not mapping.get(field):
            return False
    return True


def detect_types(columns):
    """
    Work out which kinds of data are in a file from its (normalized) headers.
    Returns {record_type: {field: column}}. One file can hold several kinds.
    """
    found = {}
    taken = set()
    for record_type in DETECT_ORDER:
        mapping = {}
        for field in FIELDS[record_type]:
            # member_id is shared by every type, everything else can only be used once
            col = find_column(columns, field, () if field == "member_id" else taken)
            if col:
                mapping[field] = col
        if has_required(record_type, mapping):
            found[record_type] = mapping
            taken.update(col for field, col in mapping.items() if field != "member_id")
    # Return them in the usual order: members, check-ins, class bookings, purchases
    return {t: found[t] for t in TYPE_LABELS if t in found}


def guess_mapping(record_type, columns):
    """Best guess for each field (used to pre-fill the mapping form)."""
    return {field: find_column(columns, field) for field in FIELDS[record_type]}


def prepare_file(name, buffer):
    """
    Read one uploaded file and decide what's in it.
    Returns a dict with: name, df, signature, types ({record_type: mapping}), how, error.
    """
    item = {"name": name, "df": None, "signature": "", "types": {}, "how": "", "error": None}
    try:
        df = read_csv(buffer)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, ValueError) as e:
        item["error"] = f"Could not read this file ({e})"
        item["how"] = "Could not read"
        return item

    item["df"] = df
    item["signature"] = header_signature(df.columns)

    saved = get_saved_mapping(item["signature"])
    if saved:
        record_type, mapping = saved
        item["types"] = {record_type: mapping}
        item["how"] = "Used saved mapping"
    else:
        item["types"] = detect_types(list(df.columns))
        item["how"] = "Detected from headers" if item["types"] else "Needs column mapping"
    return item


# ---------- saved column mappings ----------

def get_saved_mapping(signature):
    """(record_type, mapping) saved for these headers, or None."""
    conn = db.get_connection()
    row = conn.execute(
        "SELECT record_type, mapping_json FROM column_mappings "
        "WHERE header_signature = ? ORDER BY id DESC LIMIT 1",
        (signature,),
    ).fetchone()
    conn.close()
    if row is None:
        return None
    return row["record_type"], json.loads(row["mapping_json"])


def save_mapping(signature, record_type, mapping, username):
    """Save (or replace) the mapping for files with these headers."""
    # Only keep the fields that were actually picked
    mapping = {field: col for field, col in mapping.items() if col and col != NOT_IN_FILE}
    conn = db.get_connection()
    with conn:
        conn.execute("DELETE FROM column_mappings WHERE header_signature = ?", (signature,))
        conn.execute(
            "INSERT INTO column_mappings (header_signature, record_type, mapping_json, created_by) "
            "VALUES (?, ?, ?, ?)",
            (signature, record_type, json.dumps(mapping), username),
        )
    conn.close()
    db.log_action(username, "saved column mapping", f"{TYPE_LABELS[record_type]}: {signature}")


def list_mappings():
    """All saved mappings, newest first."""
    return db.run_query(
        "SELECT id, record_type, header_signature, created_by, created_at "
        "FROM column_mappings ORDER BY id DESC"
    )


def delete_mapping(mapping_id, username):
    conn = db.get_connection()
    with conn:
        conn.execute("DELETE FROM column_mappings WHERE id = ?", (mapping_id,))
    conn.close()
    db.log_action(username, "deleted column mapping", f"id {mapping_id}")


# ---------- parsing values ----------

def clean(value):
    """Trimmed text, or None if empty."""
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def parse_dates(values, fmt):
    """
    Turn a list of date strings in any common format into fmt strings (None if bad).
    Handles 2026-11-30, 11/30/2026, 11/30/26, with or without a time, AM/PM.
    """
    series = pd.Series(values, dtype="object").map(clean)
    try:
        parsed = pd.to_datetime(series, errors="coerce", format="mixed")
        if getattr(parsed.dt, "tz", None) is not None:
            parsed = parsed.dt.tz_localize(None)
    except (ValueError, TypeError):
        # Rare: a mix of time zones. Fall back to one value at a time.
        parsed = series.map(_parse_one_date)
    return [None if pd.isna(d) else d.strftime(fmt) for d in parsed]


def _parse_one_date(value):
    d = pd.to_datetime(value, errors="coerce")
    if not pd.isna(d) and d.tzinfo is not None:
        d = d.tz_localize(None)
    return d


def parse_money(value):
    """'$1,234.50' -> (1234.5, None). Returns (None, problem) if it isn't a valid amount."""
    text = clean(value)
    if text is None:
        return None, None
    text = text.replace("$", "").replace(",", "").replace(" ", "")
    try:
        amount = float(text)
    except ValueError:
        return None, "not a number"
    if amount < 0:
        return None, "negative"
    return amount, None


def parse_attended(value):
    text = (clean(value) or "").lower()
    if text in ("yes", "y", "true", "1"):
        return 1
    if text in ("no", "n", "false", "0"):
        return 0
    return None


# ---------- turning a file into clean rows ----------

def skip_entry(df, filename, i, record_type, reason):
    """One line for the "skipped rows" list."""
    raw = df.iloc[i]
    return {
        "File": filename,
        "Row": int(df.index[i]) + 2,  # +2: row 1 is the header, pandas counts from 0
        "Type": TYPE_LABELS[record_type],
        "Reason": reason,
        "Row data": ", ".join(f"{c}={v}" for c, v in raw.items() if v),
    }


def extract_rows(record_type, df, mapping, filename, skipped):
    """
    Pull one kind of data out of a file. Returns a list of clean row dicts.
    Bad rows are added to `skipped` with a reason instead.
    """
    def column(field):
        col = mapping.get(field)
        if col and col in df.columns:
            return df[col].tolist()
        return [None] * len(df)

    def skip(i, reason):
        skipped.append(skip_entry(df, filename, i, record_type, reason))

    ids = column("member_id")
    rows = []

    if record_type == "members":
        names, firsts, lasts = column("name"), column("first_name"), column("last_name")
        emails, plans, statuses = column("email"), column("plan"), column("status")
        prices = column("monthly_price")
        joins = parse_dates(column("join_date"), DATE_FORMAT)
        for i in range(len(df)):
            member_id = clean(ids[i])
            if not member_id:
                skip(i, "Missing member ID")
                continue
            price, problem = parse_money(prices[i])
            if problem:
                skip(i, f"Monthly price is {problem}")
                continue
            name = clean(names[i])
            if not name:
                name = clean(" ".join(p for p in [clean(firsts[i]), clean(lasts[i])] if p))
            rows.append({"_row": i, "member_id": member_id, "name": name,
                         "email": clean(emails[i]), "join_date": joins[i], "plan": clean(plans[i]),
                         "monthly_price": price, "status": clean(statuses[i])})

    elif record_type == "checkins":
        times = parse_dates(column("checkin_time"), DATETIME_FORMAT)
        for i in range(len(df)):
            member_id = clean(ids[i])
            if not member_id:
                skip(i, "Missing member ID")
            elif not times[i]:
                skip(i, "Missing or unreadable check-in date")
            else:
                rows.append({"_row": i, "member_id": member_id, "checkin_time": times[i]})

    elif record_type == "class_bookings":
        names, attended = column("class_name"), column("attended")
        times = parse_dates(column("class_time"), DATETIME_FORMAT)
        for i in range(len(df)):
            member_id = clean(ids[i])
            if not member_id:
                skip(i, "Missing member ID")
            elif not times[i]:
                skip(i, "Missing or unreadable class date")
            else:
                rows.append({"_row": i, "member_id": member_id, "class_name": clean(names[i]),
                             "class_time": times[i], "attended": parse_attended(attended[i])})

    elif record_type == "purchases":
        items, amounts = column("item"), column("amount")
        dates = parse_dates(column("purchase_date"), DATETIME_FORMAT)
        for i in range(len(df)):
            member_id = clean(ids[i])
            amount, problem = parse_money(amounts[i])
            if not member_id:
                skip(i, "Missing member ID")
            elif not dates[i]:
                skip(i, "Missing or unreadable purchase date")
            elif problem or amount is None:
                skip(i, f"Amount is {problem or 'missing'}")
            else:
                rows.append({"_row": i, "member_id": member_id, "item": clean(items[i]),
                             "amount": amount, "purchase_date": dates[i]})
    return rows


def merge_members(rows):
    """One row per member_id. Later rows fill in fields the earlier ones left empty."""
    merged = {}
    for row in rows:
        old = merged.get(row["member_id"])
        if old is None:
            merged[row["member_id"]] = dict(row)
        else:
            for key, value in row.items():
                if old.get(key) is None:
                    old[key] = value
    return list(merged.values())


# ---------- saving to the database ----------

UPSERT_MEMBER = """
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

# INSERT OR IGNORE + the unique indexes in db.py = re-imports never create duplicates
INSERT_SQL = {
    "checkins": "INSERT OR IGNORE INTO checkins (member_id, checkin_time) "
                "VALUES (:member_id, :checkin_time)",
    "class_bookings": "INSERT OR IGNORE INTO class_bookings (member_id, class_name, class_time, attended) "
                      "VALUES (:member_id, :class_name, :class_time, :attended)",
    "purchases": "INSERT OR IGNORE INTO purchases (member_id, item, amount, purchase_date) "
                 "VALUES (:member_id, :item, :amount, :purchase_date)",
}


def import_files(prepared, username):
    """
    Import a list of files from prepare_file().
    Returns {"summary": DataFrame (one row per file), "skipped": DataFrame (one row per skipped row)}.
    """
    skipped = []
    files = []  # one entry per file we can import
    summary = []

    # Step 1: read every file into clean rows (no database yet)
    for item in prepared:
        if item["error"] or not item["types"]:
            summary.append({"File": item["name"], "Types detected": "-", "How": item["how"],
                            "Records added": 0, "Already imported": 0, "Rows skipped": 0})
            continue
        rows = {}
        for record_type, mapping in item["types"].items():
            rows[record_type] = extract_rows(record_type, item["df"], mapping, item["name"], skipped)
        rows["members"] = merge_members(rows.get("members", []))
        files.append({"item": item, "rows": rows, "added": 0, "already": 0, "note": ""})

    # Step 2: drop exact duplicates across all files of the same type (first one wins)
    for record_type in ACTIVITY_TYPES:
        seen = set()
        for f in files:
            keep = []
            for row in f["rows"].get(record_type, []):
                key = tuple(v for k, v in row.items() if k != "_row")
                if key in seen:
                    skipped.append(skip_entry(f["item"]["df"], f["item"]["name"], row["_row"],
                                              record_type, "Exact duplicate"))
                else:
                    seen.add(key)
                    keep.append(row)
            f["rows"][record_type] = keep

    # If nobody uploaded member details, members are created from the check-ins instead
    upload_has_members = any(f["rows"]["members"] for f in files)

    # Step 3: members first (one transaction per file)
    for f in files:
        conn = db.get_connection()
        with conn:
            for row in f["rows"]["members"]:
                exists = conn.execute("SELECT 1 FROM members WHERE member_id = ?",
                                      (row["member_id"],)).fetchone()
                conn.execute(UPSERT_MEMBER, {k: v for k, v in row.items() if k != "_row"})
                if exists:
                    f["already"] += 1
                else:
                    f["added"] += 1
            if not upload_has_members:
                created = 0
                for member_id in sorted({r["member_id"] for r in f["rows"].get("checkins", [])}):
                    # Name is unknown, so the member ID is shown as the name for now.
                    # Price stays NULL (unknown) - we never guess it.
                    cur = conn.execute("INSERT OR IGNORE INTO members (member_id, name) VALUES (?, ?)",
                                       (member_id, member_id))
                    created += cur.rowcount
                f["added"] += created
                if created:
                    f["note"] = f"{created} member(s) created from check-ins (price unknown)"
        conn.close()

    # Step 4: check-ins, class bookings, purchases (one transaction per file)
    known = set(db.run_query("SELECT member_id FROM members")["member_id"])
    for f in files:
        item = f["item"]
        conn = db.get_connection()
        with conn:
            for record_type in ACTIVITY_TYPES:
                for row in f["rows"].get(record_type, []):
                    if row["member_id"] not in known:
                        skipped.append(skip_entry(item["df"], item["name"], row["_row"], record_type,
                                                  "Member ID not found in members"))
                        continue
                    cur = conn.execute(INSERT_SQL[record_type],
                                       {k: v for k, v in row.items() if k != "_row"})
                    if cur.rowcount == 1:
                        f["added"] += 1
                    else:
                        f["already"] += 1
            rows_skipped = len({s["Row"] for s in skipped if s["File"] == item["name"]})
            conn.execute(
                "INSERT INTO imports (filename, record_type, rows_loaded, rows_rejected, imported_by) "
                "VALUES (?, ?, ?, ?, ?)",
                (item["name"], ", ".join(item["types"]), f["added"], rows_skipped, username),
            )
        conn.close()
        db.log_action(username, "imported CSV",
                      f"{item['name']}: {f['added']} added, {f['already']} already imported, "
                      f"{rows_skipped} rows skipped")
        how = item["how"] + (f" - {f['note']}" if f["note"] else "")
        summary.append({"File": item["name"],
                        "Types detected": ", ".join(TYPE_LABELS[t] for t in item["types"]),
                        "How": how, "Records added": f["added"], "Already imported": f["already"],
                        "Rows skipped": rows_skipped})

    # A row that is bad for two types (e.g. in a combined file) is only listed once
    skipped_df = pd.DataFrame(skipped, columns=["File", "Row", "Type", "Reason", "Row data"])
    skipped_df = skipped_df.drop_duplicates(subset=["File", "Row", "Reason"])
    return {"summary": pd.DataFrame(summary), "skipped": skipped_df.reset_index(drop=True)}


# ---------- data coverage advisory ----------

def get_coverage():
    """
    What data the app has and what's missing.
    Returns (DataFrame with one row per data type, list of warning messages).
    """
    conn = db.get_connection()

    def stats(table, date_col):
        row = conn.execute(f"SELECT COUNT(*), MIN({date_col}), MAX({date_col}) FROM {table}").fetchone()
        return row[0], row[1], row[2]

    info = [
        ("Members", "members", "join_date", "Member names, plans and revenue at risk"),
        ("Check-ins", "checkins", "checkin_time", "Visit drop-off checks (required)"),
        ("Class bookings", "class_bookings", "class_time", "Class drop-off checks"),
        ("Purchases", "purchases", "purchase_date", "Purchase-pattern checks"),
    ]
    table = []
    counts = {}
    for label, name, date_col, enables in info:
        n, first, last = stats(name, date_col)
        counts[label] = (n, first, last)
        date_range = f"{first[:10]} to {last[:10]}" if first else "-"
        table.append({"Data": label, "Found": "Yes" if n else "No", "Rows": n,
                      "Date range": date_range, "Enables": enables})
    no_price = conn.execute("SELECT COUNT(*) FROM members WHERE monthly_price IS NULL").fetchone()[0]
    conn.close()

    warnings = []
    if counts["Members"][0] == 0:
        warnings.append("No members found - upload a members file or check-ins to get started")
    elif no_price:
        warnings.append(f"No membership prices - revenue at risk can't be calculated for {no_price} members")

    n, first, last = counts["Check-ins"]
    if n == 0:
        warnings.append("No check-ins found - visit drop-off checks can't run (check-ins are required)")
    else:
        days = (pd.Timestamp(last) - pd.Timestamp(first)).days + 1
        if days < WEEKS_NEEDED * 7:
            warnings.append(f"Check-ins cover only {days // 7} weeks - at least {WEEKS_NEEDED} weeks "
                            "are needed (8-week baseline + last 3 weeks)")

    if counts["Class bookings"][0] == 0:
        warnings.append("No class bookings found - class drop-off checks are off")
    if counts["Purchases"][0] == 0:
        warnings.append("No purchases found - purchase-pattern checks are off")

    return pd.DataFrame(table), warnings


def format_help_table():
    """Table of required/optional columns for the 'CSV format' help."""
    rows = []
    for record_type, label in TYPE_LABELS.items():
        required = [f for f in REQUIRED[record_type]]
        optional = [f for f in FIELDS[record_type] if f not in required]
        if record_type == "members":
            optional = [f for f in optional if f not in ("first_name", "last_name")]
            required = ["member_id", "name (or first_name + last_name)"]
        aliases = []
        for field in FIELDS[record_type]:
            others = [a for a in ALIASES[field] if a != field]
            if others:
                aliases.append(f"{field}: {', '.join(others)}")
        rows.append({"Data": label + (" (required)" if record_type == "checkins" else " (optional)"),
                     "Required columns": ", ".join(required),
                     "Optional columns": ", ".join(optional) or "-",
                     "Other accepted names": "; ".join(aliases)})
    return pd.DataFrame(rows)
