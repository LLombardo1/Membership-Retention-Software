"""Reading an uploaded CSV and working out what kind of data is in it."""

import json
import re

import pandas as pd

from backend import queries
from backend.csv_columns import ALIASES, FIELDS, REQUIRED, TYPE_LABELS
from backend.database import execute, run_query

NOT_IN_FILE = "Not in this file"

# Class bookings and purchases are checked first so they claim shared headers like
# "date" and "price" before check-ins and members can use them.
DETECT_ORDER = ["class_bookings", "purchases", "checkins", "members"]


# ---------- reading ----------

def normalize_header(header):
    """'  Visit-Date ' -> 'visit_date'"""
    header = str(header).replace("\ufeff", "").strip().lower()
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


def read_csv(file):
    """Read a CSV as text, with clean headers and no empty rows."""
    try:
        df = pd.read_csv(file, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        file.seek(0)
        df = pd.read_csv(file, dtype=str, keep_default_na=False, encoding="latin-1")
    df.columns = clean_headers(df.columns)
    df = df.apply(lambda column: column.str.strip())
    return df[(df != "").any(axis=1)]


# ---------- detecting ----------

def find_column(columns, field, taken=()):
    for alias in ALIASES[field]:
        if alias in columns and alias not in taken:
            return alias
    return None


def has_required(record_type, mapping):
    for field in REQUIRED[record_type]:
        if field == "name":
            has_full_name = mapping.get("first_name") and mapping.get("last_name")
            if not mapping.get("name") and not has_full_name:
                return False
        elif not mapping.get(field):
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
            # Every kind of data shares member_id, other columns can only be used once
            column = find_column(columns, field, () if field == "member_id" else taken)
            if column:
                mapping[field] = column
        if has_required(record_type, mapping):
            found[record_type] = mapping
            taken.update(column for field, column in mapping.items() if field != "member_id")
    return {record_type: found[record_type] for record_type in TYPE_LABELS if record_type in found}


def guess_mapping(record_type, columns):
    """Best guess for each field, used to pre-fill the mapping form."""
    return {field: find_column(columns, field) for field in FIELDS[record_type]}


def prepare_file(name, file):
    """
    Read one file and decide what's in it. Returns a dict:
    name, df, signature, types ({record_type: mapping}), how (a short status), error.
    """
    item = {"name": name, "df": None, "signature": "", "types": {}, "how": "", "error": None}
    try:
        df = read_csv(file)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, ValueError) as error:
        item["error"] = f"Could not read this file ({error})"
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
