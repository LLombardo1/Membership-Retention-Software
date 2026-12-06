import io

from backend import csv_import, csv_reader
from backend.database import fetch_value


def prepare(name, text):
    return csv_reader.prepare_file(name, io.StringIO(text))


def test_detects_aliases_and_messy_headers(empty_db):
    file = prepare("export.csv", " Member ID ,Visit-Date\nM1,2026-11-01\n")
    assert file["how"] == "Detected from headers"
    assert file["types"] == {"checkins": {"member_id": "member_id", "checkin_date": "visit_date"}}

    file = prepare("x.csv", "CLIENT_ID,First Name,Last Name,Membership,Monthly Fee,Start-Date\n"
                            "C1,A,B,Gold,50,2025-01-01\n")
    mapping = file["types"]["members"]
    assert mapping["member_id"] == "client_id"
    assert mapping["plan"] == "membership"
    assert mapping["monthly_price"] == "monthly_fee"
    assert mapping["join_date"] == "start_date"


def test_date_column_goes_to_purchases_not_checkins(empty_db):
    file = prepare("p.csv", "member_id,product,price,date\nM1,Water,2.50,2026-11-01\n")
    assert list(file["types"]) == ["purchases"]


def test_combined_file_has_two_types(empty_db):
    file = prepare("all.csv", "member_id,name,plan,price,checkin_time\nM1,Ana,Basic,40,2026-11-01\n")
    assert list(file["types"]) == ["members", "checkins"]


def test_unknown_file_needs_mapping(empty_db):
    file = prepare("weird.csv", "cust,when\nM1,2026-11-01\n")
    assert file["types"] == {}
    assert file["how"] == "Needs column mapping"


def test_unreadable_file(empty_db):
    file = prepare("empty.csv", "")
    assert file["how"] == "Could not read"
    assert file["error"]


def test_saved_mapping_is_reused_for_same_headers(empty_db):
    file = prepare("weird.csv", "cust,when\nM1,2026-11-01\n")
    csv_reader.save_mapping(file["signature"], "checkins", {"member_id": "cust", "checkin_time": "when"}, "owner")

    next_week = prepare("next_week.csv", "WHEN,Cust\n2026-11-08,M1\n")
    assert next_week["how"] == "Used saved mapping"
    assert next_week["types"] == {"checkins": {"member_id": "cust", "checkin_time": "when"}}

    csv_import.import_files([next_week], "staff")
    assert fetch_value("SELECT COUNT(*) FROM checkins") == 1


def test_delete_saved_mapping(empty_db):
    csv_reader.save_mapping("a,b", "checkins", {"member_id": "a", "checkin_time": "b"}, "owner")
    mapping_id = int(csv_reader.list_mappings()["id"][0])
    csv_reader.delete_mapping(mapping_id, "owner")
    assert csv_reader.list_mappings().empty
