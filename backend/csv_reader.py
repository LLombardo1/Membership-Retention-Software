"""Reading an uploaded CSV, the column names the app understands, and working out what kind of data is in it."""

import io
import json
import re

import pandas as pd

from backend import queries
from backend.database import execute, run_query

# ---------- the kinds of data, and the column names understood for each ----------

TYPE_LABELS = {
    "members": "Members",
    "checkins": "Check-ins",
    "class_bookings": "Class bookings",
    "purchases": "Purchases",
}

FIELDS = {
    "members": ["member_id", "barcode", "name", "first_name", "last_name",
                "join_date", "plan", "monthly_price", "status"],
    "checkins": ["member_id", "barcode", "checkin_date", "checkin_time", "denied"],
    "class_bookings": ["member_id", "barcode", "class_name", "class_date", "class_time", "attended"],
    "purchases": ["member_id", "barcode", "item", "amount", "purchase_date", "payment_status"],
}

# A file must have these to count as that kind of data
REQUIRED = {
    "members": ["member_id", "name"],
    "checkins": ["member_id", "checkin_time"],
    "class_bookings": ["member_id", "class_name", "class_time"],
    "purchases": ["member_id", "item", "amount", "purchase_date"],
}

# Other columns that can stand in for a required field
ALTERNATIVES = {
    "member_id": ["barcode"],
    "name": ["first_name", "last_name"],
    "checkin_time": ["checkin_date"],
    "class_time": ["class_date"],
}

# Header names accepted for each field, best match first
ALIASES = {
    "member_id": ["member_id", "id", "member", "member_number", "member_no", "client_id",
                  "user_id", "clubready_member_id"],
    "barcode": ["barcode"],
    "name": ["name", "full_name", "member_name", "client_name"],
    "first_name": ["first_name", "first", "member_first_name"],
    "last_name": ["last_name", "last", "surname", "member_last_name"],
    "join_date": ["join_date", "joined", "start_date", "member_since"],
    "plan": ["plan", "membership", "plan_name", "plan_type", "package", "membership_type"],
    "monthly_price": ["monthly_price", "price", "monthly_fee", "fee", "dues"],
    "status": ["status", "active"],
    "checkin_date": ["checkin_date", "check_in_date", "visit_date"],
    "checkin_time": ["checkin_time", "check_in_time", "checkin", "check_in",
                     "timestamp", "visit_time", "date"],
    "denied": ["denied_checkin", "denied"],
    "class_name": ["class_name", "class"],
    "class_date": ["class_date"],
    "class_time": ["class_time", "date"],
    "attended": ["attended", "status"],
    "item": ["item", "product", "description"],
    "amount": ["amount", "price", "total"],
    "purchase_date": ["purchase_date", "transaction_date", "date"],
    "payment_status": ["payment_status", "status"],
}

# Looser guesses, only used to pre-fill the column-matching form (never to import on their own)
WEAK_ALIASES = {
    "member_id": ["ref", "reference", "no", "number", "card", "card_no", "customer", "client", "account"],
    "name": ["who", "person", "customer_name", "full_name"],
    "plan": ["tier", "level", "type", "plan_level"],
    "checkin_time": ["when", "time", "visited", "dt", "visit_dt", "datetime", "day"],
}

def format_help_table():
    """The table in the "CSV format" box on the Upload page."""
    rows = []
    for record_type, label in TYPE_LABELS.items():
        required = REQUIRED[record_type]
        stand_ins = [other for field in required for other in ALTERNATIVES.get(field, [])]
        rows.append({
            "Data": label + (" (required)" if record_type == "checkins" else " (optional)"),
            "Required columns": ", ".join(f"{f} (or {' + '.join(ALTERNATIVES[f])})" if f in ALTERNATIVES else f
                                          for f in required),
            "Optional columns": ", ".join(f for f in FIELDS[record_type] if f not in required + stand_ins) or "-",
            "Other accepted names": "; ".join(f"{f}: {', '.join(a for a in ALIASES[f] if a != f)}"
                                              for f in FIELDS[record_type] if ALIASES[f] != [f]),
        })
    return pd.DataFrame(rows)

# ---------- reading a file ----------

NOT_IN_FILE = "Not in this file"
MAX_FILE_MB = 50
MAX_ROWS = 250_000
# Class bookings and purchases go first so they claim shared headers like "date" and "price"
DETECT_ORDER = ["class_bookings", "purchases", "checkins", "members"]
SHARED_FIELDS = ["member_id", "barcode"]  # every kind of data can use these columns


def message(level, text, fix=""):
    """One message for the Upload page. level is "error", "warning" or "info"."""
    return {"level": level, "text": text, "fix": fix}


def normalize_header(header):
    """'  Visit-Date ' -> 'visit_date'"""
    header = re.sub(r"[\s\-]+", "_", str(header).replace("﻿", "").strip().lower())
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9_]", "", header)).strip("_")


def read_file(file):
    """Read an uploaded CSV. Returns (DataFrame of text, or None, and a list of messages). Never raises."""
    data = file.read()
    if isinstance(data, bytes):
        if len(data) > MAX_FILE_MB * 1024 * 1024:
            return None, [message("error", f"This file is bigger than {MAX_FILE_MB} MB.",
                                  "Export a shorter date range and upload it in parts.")]
        if data.startswith(b"PK\x03\x04"):
            return None, [message("error", "This is an Excel file (.xlsx) saved with a .csv name.",
                                  "Open it in Excel, choose File > Save As > CSV UTF-8, and upload the new file.")]
        sample = data[:4096]
        if b"\x00" in sample or sum(b < 9 or 13 < b < 32 for b in sample) > len(sample) * 0.05:
            return None, [message("error", "This doesn't look like a CSV file (it contains binary data).",
                                  "Upload a CSV report exported from your gym software.")]
        try:
            text, messages = data.decode("utf-8-sig"), []
        except UnicodeDecodeError:
            text = data.decode("latin-1")
            messages = [message("info", "This file isn't UTF-8, so it was read as Latin-1 (Western European).",
                                "Check that accented names look right. Next time, export as CSV UTF-8.")]
    else:
        text, messages = data, []

    if not text.strip():
        return None, messages + [message("error", "This file is empty.", "Export the report again.")]
    first_line = text.split("\n", 1)[0]
    delimiter = max([",", ";", "\t"], key=first_line.count)
    try:
        df = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, keep_default_na=False, header=None).fillna("")
    except (pd.errors.ParserError, ValueError) as error:
        return None, messages + [message("error", f"The rows don't line up with the columns ({error}).",
                                         "Open the file in a spreadsheet, check for broken rows, and save it again.")]

    original = df.iloc[0].tolist()
    if len(original) < 2:
        return None, messages + [message("error", f"This file has only one column ('{original[0]}').",
                                         "Check its columns are separated by commas, semicolons or tabs.")]
    headers = []
    for number, header in enumerate(original, start=1):
        name = normalize_header(header) or f"column_{number}"
        if name in headers:  # the same name twice: only the first one is used
            messages.append(message("warning", f"This file has more than one column named '{header}'. "
                                               "Only the first one is used."))
            name = f"{name}_{number}"
        headers.append(name)
    df = df.iloc[1:].reset_index(drop=True)
    df.columns = headers
    df = df.apply(lambda column: column.str.strip())
    df = df[(df != "").any(axis=1)]

    if df.empty:
        return None, messages + [message("error", "This file has column names but no data rows.",
                                         "Export the report again with a date range that has data.")]
    if len(df) > MAX_ROWS:
        return None, messages + [message("error", f"This file has {len(df):,} rows. The limit is {MAX_ROWS:,}.",
                                         "Export a shorter date range and upload it in parts.")]
    df.attrs["original_headers"] = dict(zip(headers, original))  # for messages to the owner
    return df, messages


# ---------- working out what's in a file ----------

def find_column(columns, field, taken=()):
    return next((alias for alias in ALIASES[field] if alias in columns and alias not in taken), None)


def has_required(record_type, mapping):
    """True if every required field has a column (or all the columns that can stand in for it)."""
    for field in REQUIRED[record_type]:
        others = ALTERNATIVES.get(field, [])
        if not mapping.get(field) and not (others and all(mapping.get(o) for o in others)):
            return False
    return True


def detect_types(columns):
    """Every kind of data in a file, from its headers: {record_type: {field: column}}."""
    found, taken = {}, set()
    for record_type in DETECT_ORDER:
        mapping = {}
        for field in FIELDS[record_type]:
            column = find_column(columns, field, () if field in SHARED_FIELDS else taken)
            if column:
                mapping[field] = column
        if has_required(record_type, mapping):
            found[record_type] = mapping
            taken.update(column for field, column in mapping.items() if field not in SHARED_FIELDS)

    # A members file's plain "date" column isn't a check-in
    if "members" in found and found.get("checkins", {}).get("checkin_time") == "date":
        del found["checkins"]
    # An activity file with names (some check-in exports list names) is only a member list if it has member details
    if "members" in found and len(found) > 1 and not {"monthly_price", "join_date", "status"} & set(found["members"]):
        del found["members"]
    return {record_type: found[record_type] for record_type in TYPE_LABELS if record_type in found}


def looks_like_dates(values):
    """True if most of the first 20 filled-in values look like dates."""
    sample = [value for value in values if value][:20]
    dated = [value for value in sample if re.search(r"\d{1,4}[/\-.]\d{1,2}|[A-Za-z]{3}", value)]
    parsed = pd.to_datetime(pd.Series(dated, dtype="object"), errors="coerce", format="mixed")
    return bool(sample) and parsed.notna().sum() >= 0.8 * len(sample)


def guess_record_type(df):
    """For the column-matching form: a file with a date column is probably check-ins."""
    return "checkins" if any(looks_like_dates(df[column].tolist()) for column in df.columns) else "members"


def guess_mapping(record_type, df):
    """Best guess for each field, to pre-fill the column-matching form."""
    columns, guess = list(df.columns), {}
    for field in FIELDS[record_type]:
        column = find_column(columns, field) or next((c for c in WEAK_ALIASES.get(field, []) if c in columns), None)
        if not column and field in ("checkin_time", "class_time", "purchase_date", "join_date"):
            column = next((c for c in columns if c not in guess.values() and looks_like_dates(df[c].tolist())), None)
        guess[field] = column
    return guess


def prepare_file(name, file):
    """
    Read one file and decide what's in it. Returns a dict with: name, df, signature,
    types ({record_type: mapping}), how (a short status), error and messages.
    """
    try:
        df, messages = read_file(file)
    except Exception as error:  # anything unexpected becomes a message, never a crash
        df, messages = None, [message("error", f"Something unexpected went wrong ({error}).",
                                      "Check it's a CSV exported from your gym software and try again.")]
    item = {"name": name, "df": df, "signature": "", "types": {}, "how": "Could not read", "error": None,
            "messages": messages}
    if df is None:
        item["error"] = messages[-1]["text"]
        return item

    columns = list(df.columns)
    item["signature"] = ",".join(sorted(columns))  # same headers in any order = same signature
    saved = get_saved_mapping(item["signature"])
    if saved:
        item["types"], item["how"] = {saved[0]: saved[1]}, "Used saved mapping"
    else:
        item["types"], item["how"] = detect_types(columns), "Detected from headers"

    if not item["types"]:
        if find_column(columns, "plan") and find_column(columns, "monthly_price") and not find_column(columns, "member_id"):
            item["how"] = "Plan price list"
            messages.append(message("info", "This looks like a list of plan prices. They're saved when you click "
                                    "Import, and you can change them later under Gym Setup > Plan prices."))
        else:
            item["how"] = "Needs column mapping"
            messages.append(message("warning", "We couldn't tell what's in this file from its column names.",
                                    "Check the guesses in the form below and click Save mapping. "
                                    "The app remembers your choice for next time."))

    for record_type, mapping in item["types"].items():
        if record_type != "members" and mapping.get("barcode") and not mapping.get("member_id"):
            header = df.attrs["original_headers"][mapping["barcode"]]
            messages.append(message(
                "info", f"Which column identifies the member? This file has no member ID column, so its "
                        f"{TYPE_LABELS[record_type].lower()} are matched to members by the '{header}' column.",
                "Nothing to do if that's right. Upload your member list (with barcodes) first. "
                "If another column holds the member ID, match the columns yourself."))
    return item


# ---------- saved column mappings ----------

def get_saved_mapping(signature):
    """(record_type, mapping) saved for these headers, or None."""
    rows = run_query("SELECT record_type, mapping_json FROM column_mappings WHERE header_signature = ? "
                     "ORDER BY id DESC LIMIT 1", (signature,))
    return None if rows.empty else (rows["record_type"][0], json.loads(rows["mapping_json"][0]))


def save_mapping(signature, record_type, mapping, username):
    mapping = {field: column for field, column in mapping.items() if column and column != NOT_IN_FILE}
    execute("DELETE FROM column_mappings WHERE header_signature = ?", (signature,))
    execute("INSERT INTO column_mappings (header_signature, record_type, mapping_json, created_by) VALUES (?, ?, ?, ?)",
            (signature, record_type, json.dumps(mapping), username))
    queries.log_action(username, "saved column mapping", f"{TYPE_LABELS[record_type]}: {signature}")


def list_mappings():
    return run_query("SELECT id, record_type, header_signature, created_by, created_at FROM column_mappings "
                     "ORDER BY id DESC")


def delete_mapping(mapping_id, username):
    execute("DELETE FROM column_mappings WHERE id = ?", (mapping_id,))
    queries.log_action(username, "deleted column mapping", f"id {mapping_id}")
