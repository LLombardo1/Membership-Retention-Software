"""
Imports every folder under tests/test_files/ into a temp database, one file at a time in the order
of the folder's expected.csv, and checks each file's result against that file.

expected_result is one of:
  imported     - read and imported straight away
  mapped       - the column-matching form was needed; the test accepts the app's guesses
  plan_prices  - a plan price list, imported the way Settings > Plan Prices does it
  rejected     - the file couldn't be read, nothing was stored
"""

import csv
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from backend import coverage, csv_import, csv_reader, prices
from backend.database import fetch_value, get_connection, run_query

TEST_FILES = Path(__file__).parent / "test_files"
FOLDERS = ["01_clubready", "02_needs_owner_review", "03_format_mindbody_style",
           "04_format_spreadsheet_export", "05_break_the_system"]


def make_files_if_missing(folder):
    """Run the folder's make_files.py if any file listed in expected.csv is missing."""
    names = [row["file"] for row in read_expected(folder)]
    if not all((folder / name).exists() for name in names):
        subprocess.run([sys.executable, str(folder / "make_files.py")], check=True, capture_output=True)


def read_expected(folder):
    with open(folder / "expected.csv", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def message_texts(messages):
    return [f"{entry['text']} How to fix: {entry.get('fix', '')}" for entry in messages]


def prepare(path):
    with open(path, "rb") as file:
        return csv_reader.prepare_file(path.name, file)


def upload(path):
    """Upload one file the way an owner would. Returns (result, rows loaded, rows skipped, messages)."""
    item = prepare(path)
    messages = message_texts(item["messages"])

    if item["error"]:
        return "rejected", 0, 0, messages

    if item["how"] == "Plan price list":
        with open(path, "rb") as file:
            outcome = prices.import_plan_price_file(file, "owner")
        return "plan_prices", outcome["saved"], len(outcome["problems"]), messages + outcome["problems"]

    result = "imported"
    if not item["types"]:
        # The owner checks the pre-filled column-matching form and clicks Save mapping
        record_type = csv_reader.guess_record_type(item["df"])
        guess = csv_reader.guess_mapping(record_type, item["df"])
        csv_reader.save_mapping(item["signature"], record_type, guess, "owner")
        item = prepare(path)
        messages += message_texts(item["messages"])
        result = "mapped"

    outcome = csv_import.import_files([item], "owner")
    skipped = int(outcome["summary"]["Rows skipped"].sum())
    messages += message_texts(outcome["messages"])
    messages += coverage.get_coverage()[1]
    return result, len(item["df"]) - skipped, skipped, messages


def import_folder(name):
    folder = TEST_FILES / name
    make_files_if_missing(folder)
    return [(row, upload(folder / row["file"])) for row in read_expected(folder)]


@pytest.mark.parametrize("name", FOLDERS)
def test_folder_matches_expected(empty_db, name):
    for row, (result, loaded, skipped, messages) in import_folder(name):
        where = f"{name}/{row['file']}"
        assert result == row["expected_result"], where
        assert loaded == int(row["expected_rows_loaded"]), where
        assert skipped == int(row["expected_rows_skipped"]), where
        wanted = row["expected_message_contains"]
        assert any(wanted.lower() in text.lower() for text in messages), f"{where}: no message with '{wanted}'"


# ---------- folder-specific checks ----------

def upload_files(name, *files):
    folder = TEST_FILES / name
    make_files_if_missing(folder)
    return [upload(folder / file) for file in files]


def test_owner_review_dates_and_barcodes_land_in_the_right_place(empty_db):
    upload_files("02_needs_owner_review", "members.csv", "checkins_by_barcode.csv", "mixed_date_formats.csv")
    # All three date styles were read as November 2026 (none became April or May)
    assert fetch_value("SELECT COUNT(*) FROM checkins") == 828 + 776
    assert fetch_value("SELECT MIN(checkin_time) FROM checkins") >= "2026-11-03"
    assert fetch_value("SELECT MAX(checkin_time) FROM checkins") <= "2026-11-30 23:59:59"


def test_mindbody_statuses_and_times(empty_db):
    upload_files("03_format_mindbody_style", "client_list.csv", "visits.csv")
    statuses = set(run_query("SELECT DISTINCT status FROM members")["status"])
    assert statuses == {"active", "inactive", "Suspended"}
    assert fetch_value("SELECT COUNT(*) FROM checkins WHERE checkin_time LIKE '% 00:00:00'") == 0


def test_spreadsheet_export_splits_members_and_visits(empty_db):
    upload_files("04_format_spreadsheet_export", "gym_export.csv")
    assert fetch_value("SELECT COUNT(*) FROM members") == 305
    assert set(run_query("SELECT DISTINCT monthly_price FROM members")["monthly_price"]) <= {29, 24, 59, 99, 45, 0}
    # Day-first dates: 07/09/2026 is 7 September, and nothing lands after the export date
    assert fetch_value("SELECT MIN(checkin_time) FROM checkins") >= "2026-09-01"
    assert fetch_value("SELECT MAX(checkin_time) FROM checkins") <= "2026-11-30 23:59:59"


# ---------- 05: trying to break it ----------

BREAK = "05_break_the_system"
UNREADABLE = ["empty.csv", "header_only.csv", "one_column.csv", "not_really_a_csv.csv",
              "spreadsheet_saved_as_csv.csv"]


def read_csv_rows(name, file):
    with open(TEST_FILES / name / file, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_unreadable_files_store_nothing(empty_db):
    results = upload_files(BREAK, *UNREADABLE)
    assert [result for result, *_ in results] == ["rejected"] * len(UNREADABLE)
    for table in ["members", "checkins", "imports", "column_mappings"]:
        assert fetch_value(f"SELECT COUNT(*) FROM {table}") == 0


def test_no_table_is_dropped_and_code_is_stored_as_text(empty_db):
    tables_before = set(run_query("SELECT name FROM sqlite_master WHERE type = 'table'")["name"])
    import_folder(BREAK)
    tables_after = set(run_query("SELECT name FROM sqlite_master WHERE type = 'table'")["name"])
    assert tables_before == tables_after

    for row in read_csv_rows(BREAK, "injection.csv"):
        if row["Member ID"] and row["Monthly Price"].replace(".", "").isdigit():
            stored = fetch_value("SELECT name FROM members WHERE member_id = ?", (row["Member ID"],))
            assert stored == row["Name"]
    assert fetch_value("SELECT plan FROM members WHERE member_id = 'I006'") == "' OR 1=1 --"


def test_odd_text_is_stored_exactly(empty_db):
    upload_files(BREAK, "latin1_encoded.csv", "emoji_and_unicode.csv", "quotes_commas_newlines.csv")
    names = set(run_query("SELECT name FROM members")["name"])
    assert {"José Peña", "Zoë Müller", "Søren Ångström", "李小龙", "محمد علي", "Ñandú 🏋️‍♀️",
            'Dwayne "The Rock" Jones', "Mary-Kate O'Neil"} <= names
    assert fetch_value("SELECT plan FROM members WHERE member_id = 'Q002'") == "Family Monthly, 2 adults"


def test_bad_values_are_not_stored(empty_db):
    import_folder(BREAK)
    assert fetch_value("SELECT MAX(LENGTH(name)) FROM members") < 1000
    assert fetch_value("SELECT COUNT(*) FROM members WHERE monthly_price < 0") == 0
    assert fetch_value("SELECT monthly_price FROM members WHERE member_id = 'P002'") == 0
    assert fetch_value("SELECT COUNT(*) FROM checkins WHERE checkin_time > '2026-12-31'") == 0
    assert fetch_value("SELECT COUNT(*) FROM checkins WHERE checkin_time < '2000-01-01'") == 0
    assert fetch_value("SELECT COUNT(*) FROM checkins WHERE member_id = '004512' AND checkin_time "
                       "IN ('2026-11-28 06:00:00', '2026-11-28 07:00:00')") == 2  # " 004512 " was trimmed


def test_downloaded_skipped_rows_cant_run_formulas(empty_db):
    folder = TEST_FILES / BREAK
    make_files_if_missing(folder)
    result = csv_import.import_files([prepare(folder / "injection.csv")], "owner")
    safe = csv_import.spreadsheet_safe(result["skipped"])
    for value in safe.astype(str).to_numpy().ravel():
        assert not value.startswith(csv_import.FORMULA_START)

    members = csv_import.spreadsheet_safe(run_query("SELECT member_id, name, plan FROM members"))
    assert "'" + '=HYPERLINK("http://example.com/steal","Click me")' in set(members["name"])
    for value in members.astype(str).to_numpy().ravel():
        assert not value.startswith(csv_import.FORMULA_START)


def test_giant_file_imports_quickly(empty_db):
    folder = TEST_FILES / BREAK
    make_files_if_missing(folder)
    upload(folder / "members.csv")
    start = time.time()
    result, loaded, skipped, _ = upload(folder / "giant_file.csv")
    seconds = time.time() - start
    assert (result, loaded, skipped) == ("imported", 60_000, 0)
    assert seconds < 15, f"took {seconds:.1f} seconds"


def test_upload_limits(empty_db, monkeypatch):
    folder = TEST_FILES / BREAK
    make_files_if_missing(folder)
    monkeypatch.setattr(csv_reader, "MAX_ROWS", 100)
    result, _, _, messages = upload(folder / "members.csv")
    assert result == "rejected" and "The limit is 100" in messages[-1]

    monkeypatch.setattr(csv_reader, "MAX_FILE_MB", 0.001)
    result, _, _, messages = upload(folder / "members.csv")
    assert result == "rejected" and "bigger than" in messages[-1]
    assert fetch_value("SELECT COUNT(*) FROM members") == 0


# ---------- privacy ----------

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.IGNORECASE)


def test_no_private_details_stored_from_any_folder(empty_db):
    for name in FOLDERS:
        import_folder(name)

    conn = get_connection()
    tables = [row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in tables:
        columns = [row[1].lower() for row in conn.execute(f"PRAGMA table_info({table})")]
        assert not any(word in column for column in columns for word in ("email", "phone", "dob", "birth"))
        for row in conn.execute(f"SELECT * FROM {table}"):
            for value in row:
                text = str(value)
                assert not EMAIL.search(text), f"{table}: {text[:60]}"
                assert "555-" not in text, f"{table}: {text[:60]}"
    conn.close()
