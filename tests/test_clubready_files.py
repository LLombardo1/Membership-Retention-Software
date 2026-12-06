"""Imports the generated ClubReady test files (tests/test_files/01_clubready) into a temp database."""

import csv
import time
from pathlib import Path

import pytest

from backend import csv_import, csv_reader
from backend.database import fetch_value, get_connection, run_query

FOLDER = Path(__file__).parent / "test_files" / "01_clubready"
FILES = ["members_by_package.csv", "checkin_export.csv", "class_attendance.csv", "payment_transactions.csv"]

if not (FOLDER / "checkin_export.csv").exists():
    pytest.skip("run make_files.py first", allow_module_level=True)


def upload(*paths):
    prepared = []
    for path in paths:
        with open(path, "rb") as file:
            prepared.append(csv_reader.prepare_file(path.name, file))
    return csv_import.import_files(prepared, "owner")


def upload_all(folder=FOLDER):
    return upload(*[folder / name for name in FILES])


def read_rows(name):
    with open(FOLDER / name, encoding="utf-8") as file:
        return list(csv.DictReader(file))


def count(table):
    return fetch_value(f"SELECT COUNT(*) FROM {table}")


def skipped_reasons(result, filename):
    skipped = result["skipped"]
    return list(skipped[skipped["File"] == filename]["Reason"])


def test_members_file(empty_db):
    result = upload(FOLDER / "members_by_package.csv")
    assert count("members") == 350

    reasons = skipped_reasons(result, "members_by_package.csv")
    assert sorted(reasons) == ["Exact duplicate", "Exact duplicate", "Missing member ID"]

    assert fetch_value("SELECT COUNT(*) FROM members WHERE name = 'José Peña'") == 1
    assert set(run_query("SELECT DISTINCT status FROM members")["status"]) == {"active", "inactive"}
    assert fetch_value("SELECT COUNT(*) FROM members WHERE barcode LIKE '0%'") > 0
    assert count("members") == fetch_value("SELECT COUNT(*) FROM members WHERE monthly_price IS NULL")


def test_all_four_files(empty_db):
    result = upload_all()
    assert count("members") == 350

    # Every dated, not-denied, not-duplicate check-in becomes a visit
    visits = {(r["ClubReady Member ID"], r["Checkin Date"], r["Checkin Time"])
              for r in read_rows("checkin_export.csv") if r["Checkin Date"] and r["Denied Checkin"] == "No"}
    assert count("checkins") == len(visits)

    denied = [r for r in read_rows("checkin_export.csv") if r["Denied Checkin"] == "Yes" and r["Checkin Date"]]
    reasons = skipped_reasons(result, "checkin_export.csv")
    assert reasons.count("Denied check-in (not a visit)") == len(denied)
    assert reasons.count("Missing or unreadable check-in date") == 5
    assert reasons.count("Exact duplicate") == 8

    assert count("class_bookings") == len(read_rows("class_attendance.csv"))
    attended = sum(1 for r in read_rows("class_attendance.csv") if r["Status"] == "Attended")
    assert fetch_value("SELECT COUNT(*) FROM class_bookings WHERE attended = 1") == attended
    assert fetch_value("SELECT COUNT(*) FROM class_bookings WHERE attended = 0") == count("class_bookings") - attended

    approved = [r for r in read_rows("payment_transactions.csv") if r["Status"] == "Approved"]
    declined = [r for r in read_rows("payment_transactions.csv") if r["Status"] == "Declined"]
    assert count("purchases") == len(approved)
    assert skipped_reasons(result, "payment_transactions.csv").count("Declined payment") == len(declined)
    assert fetch_value("SELECT MAX(amount) FROM purchases") == 1400.0


def test_private_details_are_never_stored(empty_db):
    upload_all()
    members = read_rows("members_by_package.csv")
    private = {r["Email"] for r in members} | {r["Cell Phone"] for r in members} | {r["Phone"] for r in members}
    private |= {r["DOB"] for r in read_rows("checkin_export.csv")}
    private.discard("")

    conn = get_connection()
    tables = [row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in tables:
        for row in conn.execute(f"SELECT * FROM {table}"):
            for value in row:
                text = str(value)
                assert "@" not in text, table
                assert "555-" not in text, table
                assert text not in private, table
    conn.close()


def test_reimporting_adds_zero_rows(empty_db):
    upload_all()
    before = [count(table) for table in ["members", "checkins", "class_bookings", "purchases"]]
    result = upload_all()
    after = [count(table) for table in ["members", "checkins", "class_bookings", "purchases"]]
    assert before == after
    assert list(result["summary"]["Records added"]) == [0, 0, 0, 0]


def test_bad_rows_file(empty_db):
    upload(FOLDER / "members_by_package.csv")
    result = upload(FOLDER / "bad_rows_checkins.csv")

    skipped = result["skipped"]
    got = dict(zip(skipped["Row"], skipped["Reason"]))
    for row in read_rows("bad_rows_checkins_expected.csv"):
        expected = row["Expected"]
        assert got.get(int(row["Row"]), "Loaded") == expected, f"row {row['Row']}"

    loaded = sum(1 for row in read_rows("bad_rows_checkins_expected.csv") if row["Expected"] == "Loaded")
    assert count("checkins") == loaded


def test_every_planted_member_exists(empty_db):
    upload_all()
    member_ids = set(run_query("SELECT member_id FROM members")["member_id"])
    planted = read_rows("planted_cases.csv")
    assert len(planted) == 85
    for row in planted:
        assert row["User ID"] in member_ids


def test_load_test_files_import_quickly(empty_db):
    if not (FOLDER / "load_test" / "checkin_export.csv").exists():
        pytest.skip("run make_files.py first")
    start = time.time()
    result = upload_all(FOLDER / "load_test")
    seconds = time.time() - start
    assert count("members") == 2000
    assert count("checkins") > 50_000
    assert result["skipped"]["Reason"].eq("Member ID not found in members").sum() == 0
    assert seconds < 10, f"took {seconds:.1f} seconds"
