# test_importer.py
# Tests for importer.py. Every CSV is a small string built right here (no data files in the repo).

import io

import db
import importer


def prepare(name, text):
    return importer.prepare_file(name, io.StringIO(text))


def upload(*files, user="staff"):
    """Prepare and import (name, csv_text) pairs, like the Upload page does."""
    return importer.import_files([prepare(name, text) for name, text in files], user)


def rows(sql, params=()):
    conn = db.get_connection()
    result = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return result


def count(table):
    return rows(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]


def reasons(result):
    return list(result["skipped"]["Reason"])


MEMBERS = "member_id,name,plan,monthly_price\nM1,Ana Ruiz,Basic,40\nM2,Ben Ode,Premium,80\n"
CHECKINS = "member_id,checkin_time\nM1,2026-11-01 08:00\nM1,2026-11-03 08:00\nM2,2026-11-02 18:00\n"


# ---------- detection ----------

def test_detects_aliases_and_messy_headers(empty_db):
    item = prepare("export.csv", " Member ID ,Visit-Date\nM1,2026-11-01\n")
    assert item["how"] == "Detected from headers"
    assert item["types"] == {"checkins": {"member_id": "member_id", "checkin_time": "visit_date"}}

    item = prepare("x.csv", "CLIENT_ID,First Name,Last Name,Membership,Monthly Fee,Start-Date\nC1,A,B,Gold,50,2025-01-01\n")
    mapping = item["types"]["members"]
    assert mapping["member_id"] == "client_id"
    assert mapping["plan"] == "membership"
    assert mapping["monthly_price"] == "monthly_fee"
    assert mapping["join_date"] == "start_date"


def test_date_column_goes_to_purchases_not_checkins(empty_db):
    item = prepare("p.csv", "member_id,product,price,date\nM1,Water,2.50,2026-11-01\n")
    assert list(item["types"]) == ["purchases"]


def test_unknown_file_needs_mapping(empty_db):
    item = prepare("weird.csv", "cust,when\nM1,2026-11-01\n")
    assert item["types"] == {}
    assert item["how"] == "Needs column mapping"


def test_saved_mapping_is_reused_for_same_headers(empty_db):
    item = prepare("weird.csv", "cust,when\nM1,2026-11-01\n")
    importer.save_mapping(item["signature"], "checkins",
                          {"member_id": "cust", "checkin_time": "when"}, "owner")

    # Same headers, different order and capitals
    again = prepare("next_week.csv", "WHEN,Cust\n2026-11-08,M1\n")
    assert again["how"] == "Used saved mapping"
    assert again["types"] == {"checkins": {"member_id": "cust", "checkin_time": "when"}}

    importer.import_files([again], "staff")
    assert count("checkins") == 1

    importer.delete_mapping(int(importer.list_mappings()["id"][0]), "owner")
    assert importer.list_mappings().empty


# ---------- importing ----------

def test_combined_file_splits_into_two_tables(empty_db):
    text = ("member_id,name,plan,price,checkin_time\n"
            "M1,Ana Ruiz,Basic,$40,2026-11-01 08:00\n"
            "M1,Ana Ruiz,Basic,$40,2026-11-03 08:00\n"
            "M2,Ben Ode,Premium,$80,2026-11-02 18:00\n")
    item = prepare("all_in_one.csv", text)
    assert list(item["types"]) == ["members", "checkins"]
    upload(("all_in_one.csv", text))
    assert count("members") == 2  # de-duplicated by member_id
    assert count("checkins") == 3
    assert rows("SELECT monthly_price FROM members WHERE member_id = 'M2'")[0]["monthly_price"] == 80


def test_two_checkin_files_merge_without_duplicates(empty_db):
    week1 = "member_id,checkin_time\nM1,2026-11-01 08:00\nM1,2026-11-02 08:00\n"
    week2 = "Member ID,Check-In\nM1,11/02/2026 8:00 AM\nM1,2026-11-09 08:00\n"  # one overlap
    result = upload(("a.csv", week1), ("b.csv", week2))
    assert count("checkins") == 3
    assert reasons(result) == ["Exact duplicate"]


def test_checkins_only_creates_members_with_unknown_price(empty_db):
    result = upload(("visits.csv", CHECKINS))
    members = rows("SELECT * FROM members ORDER BY member_id")
    assert [m["member_id"] for m in members] == ["M1", "M2"]
    assert all(m["monthly_price"] is None for m in members)
    assert all(m["plan"] is None for m in members)
    assert count("checkins") == 3
    assert "created from check-ins" in result["summary"]["How"][0]


def test_members_imported_first_whatever_the_order(empty_db):
    result = upload(("visits.csv", CHECKINS), ("members.csv", MEMBERS))
    assert count("checkins") == 3
    assert result["skipped"].empty
    # Real names from the members file, not IDs
    assert rows("SELECT name FROM members WHERE member_id = 'M1'")[0]["name"] == "Ana Ruiz"


def test_bad_rows_are_skipped_with_reasons(empty_db):
    members = ("member_id,name,monthly_price\n"
               "M1,Ana,40\n"
               ",No Id,40\n"            # missing member ID
               "M3,Bad Price,abc\n"     # non-numeric price
               "M4,Neg Price,-5\n")     # negative price
    checkins = ("member_id,checkin_time\n"
                "M1,2026-11-01 08:00\n"
                "M1,not a date\n"       # unparseable date
                "M1,\n"                 # missing date
                "M9,2026-11-01 08:00\n" # unknown member
                "M1,2026-11-01 08:00\n")# exact duplicate
    purchases = ("member_id,item,amount,purchase_date\n"
                 "M1,Water,-2,2026-11-01\n"   # negative amount
                 "M1,Shake,lots,2026-11-01\n")  # non-numeric amount
    result = upload(("m.csv", members), ("c.csv", checkins), ("p.csv", purchases))
    found = reasons(result)
    assert "Missing member ID" in found
    assert "Monthly price is not a number" in found
    assert "Monthly price is negative" in found
    assert found.count("Missing or unreadable check-in date") == 2
    assert "Member ID not found in members" in found
    assert "Exact duplicate" in found
    assert "Amount is negative" in found
    assert "Amount is not a number" in found
    assert count("members") == 1
    assert count("checkins") == 1
    assert count("purchases") == 0
    # Row numbers match the spreadsheet (header is row 1)
    row = result["skipped"][result["skipped"]["Reason"] == "Member ID not found in members"]
    assert list(row["Row"]) == [5]


def test_messy_dates_and_prices_parse(empty_db):
    members = 'member_id,name,price,joined\nM1,Ana,"$1,234.50",3/5/26\n'
    checkins = ("member_id,checkin_time\n"
                "M1,2026-11-30\n"
                "M1,11/29/2026 6:30 PM\n"
                "M1,11/28/26 07:15\n"
                "M1,2026-11-27T09:05:00\n")
    upload(("m.csv", members), ("c.csv", checkins))
    member = rows("SELECT * FROM members")[0]
    assert member["monthly_price"] == 1234.5
    assert member["join_date"] == "2026-03-05"
    times = [r["checkin_time"] for r in rows("SELECT checkin_time FROM checkins ORDER BY checkin_time")]
    assert times == ["2026-11-27 09:05:00", "2026-11-28 07:15:00",
                     "2026-11-29 18:30:00", "2026-11-30 00:00:00"]


def test_class_bookings_attended_values(empty_db):
    text = ("member_id,class,class_date,attended\n"
            "M1,Yoga,2026-11-01 09:00,Yes\nM1,Spin,2026-11-02 09:00,0\nM1,HIIT,2026-11-03 09:00,maybe\n")
    upload(("m.csv", MEMBERS), ("classes.csv", text))
    attended = [r["attended"] for r in rows("SELECT attended FROM class_bookings ORDER BY class_time")]
    assert attended == [1, 0, None]


def test_reimporting_adds_zero_rows(empty_db):
    upload(("m.csv", MEMBERS), ("c.csv", CHECKINS))
    before = (count("members"), count("checkins"))
    result = upload(("m.csv", MEMBERS), ("c.csv", CHECKINS))
    assert (count("members"), count("checkins")) == before
    assert list(result["summary"]["Records added"]) == [0, 0]
    assert list(result["summary"]["Already imported"]) == [2, 3]


def test_reimport_does_not_erase_known_details(empty_db):
    upload(("m.csv", MEMBERS))
    upload(("c.csv", CHECKINS))  # check-ins only, no names or prices
    member = rows("SELECT * FROM members WHERE member_id = 'M1'")[0]
    assert member["name"] == "Ana Ruiz"
    assert member["monthly_price"] == 40


def test_unreadable_and_unmapped_files_are_not_imported(empty_db):
    result = upload(("empty.csv", ""), ("weird.csv", "cust,when\nM1,2026-11-01\n"))
    assert count("members") == 0
    assert list(result["summary"]["How"]) == ["Could not read", "Needs column mapping"]


# ---------- coverage advisory and logging ----------

def test_coverage_reports_missing_data(empty_db):
    upload(("c.csv", CHECKINS))
    table, warnings = importer.get_coverage()
    found = dict(zip(table["Data"], table["Found"]))
    assert found == {"Members": "Yes", "Check-ins": "Yes", "Class bookings": "No", "Purchases": "No"}
    text = " | ".join(warnings)
    assert "No class bookings found" in text
    assert "No purchases found" in text
    assert "revenue at risk can't be calculated for 2 members" in text
    assert "Check-ins cover only 0 weeks" in text


def test_coverage_on_empty_database(empty_db):
    table, warnings = importer.get_coverage()
    assert list(table["Rows"]) == [0, 0, 0, 0]
    assert any("No check-ins found" in w for w in warnings)


def test_imports_and_audit_log_get_rows(empty_db):
    upload(("m.csv", MEMBERS), ("c.csv", CHECKINS), user="owner")
    imports = rows("SELECT * FROM imports ORDER BY id")
    assert [i["filename"] for i in imports] == ["m.csv", "c.csv"]
    assert imports[0]["record_type"] == "members"
    assert imports[1]["rows_loaded"] == 3
    assert all(i["imported_by"] == "owner" for i in imports)
    log = rows("SELECT * FROM audit_log WHERE action = 'imported CSV'")
    assert len(log) == 2
