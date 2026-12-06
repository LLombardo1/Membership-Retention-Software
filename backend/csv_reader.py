"""Reading an uploaded CSV and working out what kind of data is in it."""

import io
import json
import re

import pandas as pd

from backend import queries
from backend.csv_columns import (ALIASES, ALTERNATIVES, FIELDS, REQUIRED, SHARED_FIELDS, TYPE_LABELS,
                                 WEAK_ALIASES)
from backend.database import execute, run_query

NOT_IN_FILE = "Not in this file"
MAX_FILE_MB = 50
MAX_ROWS = 250_000

# Class bookings and purchases are checked first so they claim shared headers like
# "date" and "price" before check-ins and members can use them.
DETECT_ORDER = ["class_bookings", "purchases", "checkins", "members"]

# Member details that only a real member list has (an activity file may also have names)
MEMBER_DETAILS = ["monthly_price", "join_date", "status"]


def message(level, text, fix=""):
    """One message for the Upload page. level is "error", "warning" or "info"."""
    return {"level": level, "text": text, "fix": fix}


# ---------- reading ----------

def normalize_header(header):
    """'  Visit-Date ' -> 'visit_date'"""
    header = str(header).replace("﻿", "").strip().lower()
    header = re.sub(r"[\s\-]+", "_", header)
    header = re.sub(r"[^a-z0-9_]", "", header)
    header = re.sub(r"_+", "_", header)
    return header.strip("_")


def clean_headers(headers):
    """Normalize every header and make sure no two are the same."""
    result = []
    for number, header in enumerate(headers, start=1):
        name = normalize_header(header) or f"column_{number}"
        unique_name = name
        copy = 2
        while unique_name in result:
            unique_name = f"{name}_{copy}"
            copy += 1
        result.append(unique_name)
    return result


def header_signature(columns):
    """Files with the same headers (in any order) get the same signature."""
    return ",".join(sorted(columns))


def guess_delimiter(text):
    """Comma, semicolon or tab: whichever shows up most in the header line."""
    first_line = text.split("\n", 1)[0]
    return max([",", ";", "\t"], key=first_line.count)


def decode(data, messages):
    """Bytes -> text. Returns None (with an error message) for files that aren't text."""
    if data.startswith(b"PK\x03\x04"):
        messages.append(message("error", "This is an Excel file (.xlsx) saved with a .csv name.",
                                "Open it in Excel, choose File > Save As > CSV UTF-8, and upload the new file."))
        return None
    sample = data[:4096]
    control_characters = sum(1 for byte in sample if byte < 9 or 13 < byte < 32)
    if b"\x00" in sample or control_characters > len(sample) * 0.05:
        messages.append(message("error", "This doesn't look like a CSV file (it contains binary data).",
                                "Upload a CSV report exported from your gym software."))
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        messages.append(message("info", "This file isn't UTF-8, so it was read as Latin-1 (Western European).",
                                "Check that accented names look right. Next time, export as CSV UTF-8."))
        return data.decode("latin-1")


def read_file(file):
    """
    Read an uploaded CSV. Returns (DataFrame of text or None, list of messages).
    Never raises for a bad file: problems come back as messages.
    """
    messages = []
    data = file.read()
    if isinstance(data, bytes):
        if len(data) > MAX_FILE_MB * 1024 * 1024:
            messages.append(message("error", f"This file is bigger than {MAX_FILE_MB} MB.",
                                    "Export a shorter date range and upload it in parts."))
            return None, messages
        text = decode(data, messages)
        if text is None:
            return None, messages
    else:
        text = data

    if not text.strip():
        messages.append(message("error", "This file is empty.",
                                "Export the report again and check that it has data in it."))
        return None, messages

    delimiter = guess_delimiter(text)
    try:
        # header=None so repeated column names reach us as they are (pandas would rename them)
        df = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, keep_default_na=False, header=None)
    except (pd.errors.ParserError, ValueError) as error:
        messages.append(message("error", f"The rows don't line up with the columns ({error}).",
                                "Open the file in a spreadsheet, check for broken rows, and save it as CSV again."))
        return None, messages

    df = df.fillna("")  # short rows get empty cells, not "nan"
    original_headers = df.iloc[0].tolist()
    df = df.iloc[1:].reset_index(drop=True)
    if len(original_headers) < 2:
        messages.append(message("error", f"This file has only one column ('{original_headers[0]}').",
                                "Check it's the right report, and that its columns are separated by commas, "
                                "semicolons or tabs."))
        return None, messages

    headers = clean_headers(original_headers)
    repeated = sorted({str(original) for original, name in zip(original_headers, headers)
                       if normalize_header(original) and normalize_header(original) != name})
    for name in repeated:
        messages.append(message("warning", f"This file has more than one column named '{name}'. "
                                           "Only the first one is used.",
                                "If the other column holds different data, rename it and upload again."))
    df.columns = headers
    df = df.apply(lambda column: column.str.strip())
    df = df[(df != "").any(axis=1)]

    if df.empty:
        messages.append(message("error", "This file has column names but no data rows.",
                                "Export the report again with a date range that includes some data."))
        return None, messages
    if len(df) > MAX_ROWS:
        messages.append(message("error", f"This file has {len(df):,} rows. The limit is {MAX_ROWS:,}.",
                                "Export a shorter date range and upload it in parts."))
        return None, messages
    df.attrs["original_headers"] = dict(zip(headers, original_headers))  # for messages to the owner
    return df, messages


# ---------- detecting ----------

def find_column(columns, field, taken=()):
    for alias in ALIASES[field]:
        if alias in columns and alias not in taken:
            return alias
    return None


def has_required(record_type, mapping):
    for field in REQUIRED[record_type]:
        alternative = ALTERNATIVES.get(field, [])
        has_alternative = alternative and all(mapping.get(other) for other in alternative)
        if not mapping.get(field) and not has_alternative:
            return False
    return True


def detect_types(columns):
    """
    Work out every kind of data in a file from its headers.
    Returns {record_type: {field: column}}, e.g. {"checkins": {"member_id": "id", "checkin_time": "date"}}.
    """
    found = {}
    taken = set()
    for record_type in DETECT_ORDER:
        mapping = {}
        for field in FIELDS[record_type]:
            column = find_column(columns, field, () if field in SHARED_FIELDS else taken)
            if column:
                mapping[field] = column
        if has_required(record_type, mapping):
            found[record_type] = mapping
            taken.update(column for field, column in mapping.items() if field not in SHARED_FIELDS)

    # A members file with a plain "date" column: that date isn't a check-in
    if "members" in found and found.get("checkins", {}).get("checkin_time") == "date":
        del found["checkins"]

    # An activity file with member names (like ClubReady's check-in export) isn't a member list
    activity_found = [record_type for record_type in found if record_type != "members"]
    if "members" in found and activity_found:
        if not any(field in found["members"] for field in MEMBER_DETAILS):
            del found["members"]

    return {record_type: found[record_type] for record_type in TYPE_LABELS if record_type in found}


def looks_like_dates(values):
    """True if most of the first 20 filled-in values look like dates."""
    sample = [value for value in values if value][:20]
    if not sample:
        return False
    dated = [value for value in sample if re.search(r"\d{1,4}[/\-.]\d{1,2}|[A-Za-z]{3}", value)]
    parsed = pd.to_datetime(pd.Series(dated, dtype="object"), errors="coerce", format="mixed")
    return parsed.notna().sum() >= 0.8 * len(sample)


def guess_record_type(df):
    """For the mapping form: a file with a date column is probably check-ins."""
    if any(looks_like_dates(df[column].tolist()) for column in df.columns):
        return "checkins"
    return "members"


def guess_mapping(record_type, df):
    """Best guess for each field, used to pre-fill the column-matching form."""
    columns = list(df.columns)
    guess = {}
    for field in FIELDS[record_type]:
        column = find_column(columns, field)
        if not column:
            column = next((c for c in WEAK_ALIASES.get(field, []) if c in columns), None)
        if not column and field in ("checkin_time", "class_time", "purchase_date", "join_date"):
            used = guess.values()
            column = next((c for c in columns if c not in used and looks_like_dates(df[c].tolist())), None)
        guess[field] = column
    return guess


def prepare_file(name, file):
    """
    Read one file and decide what's in it. Returns a dict:
    name, df, signature, types ({record_type: mapping}), how (a short status), error, messages.
    """
    try:
        df, messages = read_file(file)
    except Exception as error:  # anything unexpected becomes a message, never a crash
        df, messages = None, [message("error", f"Something unexpected went wrong ({error}).",
                                      "Check it's a CSV exported from your gym software and try again.")]
    item = {"name": name, "df": df, "signature": "", "types": {}, "how": "", "error": None,
            "messages": messages}
    if df is None:
        item["how"] = "Could not read"
        item["error"] = messages[-1]["text"]
        return item

    item["signature"] = header_signature(df.columns)
    saved = get_saved_mapping(item["signature"])
    if saved:
        record_type, mapping = saved
        item["types"] = {record_type: mapping}
        item["how"] = "Used saved mapping"
    else:
        item["types"] = detect_types(list(df.columns))
        item["how"] = "Detected from headers"

    columns = list(df.columns)
    is_price_list = (find_column(columns, "plan") and find_column(columns, "monthly_price")
                     and not find_column(columns, "member_id"))
    if is_price_list and not item["types"]:
        item["how"] = "Plan price list"
        messages.append(message("info", "This looks like a list of plan prices. They're saved when you click "
                                "Import, and you can change them later under Settings > Plan Prices."))
    elif not item["types"]:
        item["how"] = "Needs column mapping"
        messages.append(message("warning", "We couldn't tell what's in this file from its column names.",
                                "Check the guesses in the form below, fix any that are wrong, and click "
                                "Save mapping. The app remembers your choice for next time."))

    for record_type, mapping in item["types"].items():
        if record_type != "members" and mapping.get("barcode") and not mapping.get("member_id"):
            barcode_header = df.attrs["original_headers"].get(mapping["barcode"], mapping["barcode"])
            messages.append(message(
                "info",
                f"Which column identifies the member? This file has no member ID column, so its "
                f"{TYPE_LABELS[record_type].lower()} are matched to members by the '{barcode_header}' column.",
                "Nothing to do if that's right. Upload your member list (with barcodes) first so they can "
                "be matched. If another column holds the member ID, match the columns yourself."))
    return item


# ---------- saved column mappings ----------

def get_saved_mapping(signature):
    """(record_type, mapping) saved for these headers, or None."""
    rows = run_query("SELECT record_type, mapping_json FROM column_mappings "
                     "WHERE header_signature = ? ORDER BY id DESC LIMIT 1", (signature,))
    if rows.empty:
        return None
    return rows["record_type"][0], json.loads(rows["mapping_json"][0])


def save_mapping(signature, record_type, mapping, username):
    mapping = {field: column for field, column in mapping.items() if column and column != NOT_IN_FILE}
    execute("DELETE FROM column_mappings WHERE header_signature = ?", (signature,))
    execute("INSERT INTO column_mappings (header_signature, record_type, mapping_json, created_by) "
            "VALUES (?, ?, ?, ?)", (signature, record_type, json.dumps(mapping), username))
    queries.log_action(username, "saved column mapping", f"{TYPE_LABELS[record_type]}: {signature}")


def list_mappings():
    return run_query("SELECT id, record_type, header_signature, created_by, created_at "
                     "FROM column_mappings ORDER BY id DESC")


def delete_mapping(mapping_id, username):
    execute("DELETE FROM column_mappings WHERE id = ?", (mapping_id,))
    queries.log_action(username, "deleted column mapping", f"id {mapping_id}")
