import io

from backend import csv_import, csv_reader
from backend.database import fetch_one, fetch_value, run_query

MEMBERS = "member_id,name,plan,monthly_price\nM1,Ana Ruiz,Basic,40\nM2,Ben Ode,Premium,80\n"
CHECKINS = "member_id,checkin_time\nM1,2026-11-01 08:00\nM1,2026-11-03 08:00\nM2,2026-11-02 18:00\n"


def upload(*files, user="staff"):
    """Import (filename, csv text) pairs the same way the Upload page does."""
    prepared = [csv_reader.prepare_file(name, io.StringIO(text)) for name, text in files]
    return csv_import.import_files(prepared, user)


def count(table):
    return fetch_value(f"SELECT COUNT(*) FROM {table}")


def reasons(result):
    return list(result["skipped"]["Reason"])


def test_combined_file_splits_into_two_tables(empty_db):
    text = ("member_id,name,plan,price,checkin_time\n"
            "M1,Ana Ruiz,Basic,$40,2026-11-01 08:00\n"
            "M1,Ana Ruiz,Basic,$40,2026-11-03 08:00\n"
            "M2,Ben Ode,Premium,$80,2026-11-02 18:00\n")
    upload(("all_in_one.csv", text))
    assert count("members") == 2
    assert count("checkins") == 3
    assert fetch_value("SELECT monthly_price FROM members WHERE member_id = 'M2'") == 80


def test_two_checkin_files_merge_without_duplicates(empty_db):
    week1 = "member_id,checkin_time\nM1,2026-11-01 08:00\nM1,2026-11-02 08:00\n"
    week2 = "Member ID,Check-In\nM1,11/02/2026 8:00 AM\nM1,2026-11-09 08:00\n"
    result = upload(("a.csv", week1), ("b.csv", week2))
    assert count("checkins") == 3
    assert reasons(result) == ["Exact duplicate"]


def test_checkins_only_creates_members_with_unknown_price(empty_db):
    result = upload(("visits.csv", CHECKINS))
    members = run_query("SELECT member_id, decrypt(name) AS name, decrypt(barcode) AS barcode, join_date, plan, monthly_price, status FROM members ORDER BY member_id")
    assert list(members["member_id"]) == ["M1", "M2"]
    assert members["monthly_price"].isna().all()
    assert count("checkins") == 3
    assert "created from check-ins" in result["summary"]["How"][0]


def test_members_are_imported_first_whatever_the_order(empty_db):
    result = upload(("visits.csv", CHECKINS), ("members.csv", MEMBERS))
    assert count("checkins") == 3
    assert result["skipped"].empty
    assert fetch_value("SELECT decrypt(name) FROM members WHERE member_id = 'M1'") == "Ana Ruiz"


def test_bad_rows_are_skipped_with_reasons(empty_db):
    members = ("member_id,name,monthly_price\n"
               "M1,Ana,40\n"
               ",No Id,40\n"
               "M3,Bad Price,abc\n"
               "M4,Neg Price,-5\n")
    checkins = ("member_id,checkin_time\n"
                "M1,2026-11-01 08:00\n"
                "M1,not a date\n"
                "M1,\n"
                "M9,2026-11-01 08:00\n"
                "M1,2026-11-01 08:00\n")
    purchases = ("member_id,item,amount,purchase_date\n"
                 "M1,Water,-2,2026-11-01\n"
                 "M1,Shake,lots,2026-11-01\n")
    result = upload(("m.csv", members), ("c.csv", checkins), ("p.csv", purchases))

    found = reasons(result)
    assert "Missing member ID" in found
    assert "Monthly price is not a number (member kept, plan price used)" in found
    assert "Monthly price is negative (member kept, plan price used)" in found
    assert found.count("Missing or unreadable check-in date") == 2
    assert "Member ID not found in members" in found
    assert "Exact duplicate" in found
    assert "Amount is negative" in found
    assert "Amount is not a number" in found
    assert (count("members"), count("checkins"), count("purchases")) == (3, 1, 0)  # bad prices keep the member

    unknown_member = result["skipped"][result["skipped"]["Reason"] == "Member ID not found in members"]
    assert list(unknown_member["Row"]) == [5]  # row 1 is the header


def test_messy_dates_and_prices(empty_db):
    members = 'member_id,name,price,joined\nM1,Ana,"$1,234.50",3/5/26\n'
    checkins = ("member_id,checkin_time\n"
                "M1,2026-11-30\n"
                "M1,11/29/2026 6:30 PM\n"
                "M1,11/28/26 07:15\n"
                "M1,2026-11-27T09:05:00\n")
    upload(("m.csv", members), ("c.csv", checkins))

    member = fetch_one("SELECT member_id, decrypt(name) AS name, decrypt(barcode) AS barcode, join_date, plan, monthly_price, status FROM members")
    assert member["monthly_price"] == 1234.5
    assert member["join_date"] == "2026-03-05"
    times = run_query("SELECT checkin_time FROM checkins ORDER BY checkin_time")["checkin_time"].tolist()
    assert times == ["2026-11-27 09:05:00", "2026-11-28 07:15:00", "2026-11-29 18:30:00", "2026-11-30 00:00:00"]


def test_class_bookings_attended_values(empty_db):
    classes = ("member_id,class,class_date,attended\n"
               "M1,Yoga,2026-11-01 09:00,Yes\n"
               "M1,Spin,2026-11-02 09:00,0\n"
               "M1,HIIT,2026-11-03 09:00,maybe\n")
    upload(("m.csv", MEMBERS), ("classes.csv", classes))
    assert fetch_value("SELECT attended FROM class_bookings WHERE class_name = 'Yoga'") == 1
    assert fetch_value("SELECT attended FROM class_bookings WHERE class_name = 'Spin'") == 0
    assert fetch_value("SELECT attended FROM class_bookings WHERE class_name = 'HIIT'") is None


def test_class_without_a_name_is_skipped(empty_db):
    classes = "member_id,class,class_date\nM1,Yoga,2026-11-01 09:00\nM1,,2026-11-02 09:00\n"
    result = upload(("m.csv", MEMBERS), ("classes.csv", classes))
    assert count("class_bookings") == 1
    assert reasons(result) == ["Missing class name"]


def test_formula_is_not_a_price():
    assert csv_import.parse_money("=SUM(A1:A9)") == (None, "not a number")
    assert csv_import.parse_money("49,00 EUR") == (49.0, None)
    assert csv_import.parse_money("$1,234.50") == (1234.5, None)


def test_reimporting_adds_zero_rows(empty_db):
    upload(("m.csv", MEMBERS), ("c.csv", CHECKINS))
    result = upload(("m.csv", MEMBERS), ("c.csv", CHECKINS))
    assert (count("members"), count("checkins")) == (2, 3)
    assert list(result["summary"]["Records added"]) == [0, 0]
    assert list(result["summary"]["Already imported"]) == [2, 3]


def test_reimport_keeps_known_details(empty_db):
    upload(("m.csv", MEMBERS))
    upload(("c.csv", CHECKINS))
    member = fetch_one("SELECT member_id, decrypt(name) AS name, decrypt(barcode) AS barcode, join_date, plan, monthly_price, status FROM members WHERE member_id = 'M1'")
    assert member["name"] == "Ana Ruiz"
    assert member["monthly_price"] == 40


def test_unreadable_and_unmapped_files_are_not_imported(empty_db):
    result = upload(("empty.csv", ""), ("weird.csv", "cust,when\nM1,2026-11-01\n"))
    assert count("members") == 0
    assert list(result["summary"]["How"]) == ["Could not read", "Needs column mapping"]


def test_imports_and_audit_log_get_rows(empty_db):
    upload(("m.csv", MEMBERS), ("c.csv", CHECKINS), user="owner")
    imports = run_query("SELECT * FROM imports ORDER BY id")
    assert list(imports["filename"]) == ["m.csv", "c.csv"]
    assert imports["record_type"][0] == "members"
    assert imports["rows_loaded"][1] == 3
    assert (imports["imported_by"] == "owner").all()
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'imported CSV'") == 2


def test_unknown_ids_rejected_once_a_member_list_exists(empty_db):
    upload(("m.csv", MEMBERS))
    result = upload(("c.csv", "member_id,checkin_time\nM1,2026-11-01 08:00\nM9,2026-11-01 08:00\n"))
    assert count("members") == 2
    assert reasons(result) == ["Member ID not found in members"]


def test_clubready_style_names_and_dates(empty_db):
    members = 'User ID,Name,Barcode,Active?,Package\n101,"Peña, José",0004821937,Yes,Basic Monthly\n'
    checkins = ("Checkin Date,Checkin Time,ClubReady Member ID,Denied Checkin,Member Name,Barcode\n"
                '11/30/2026,6:30 PM,101,No,"Peña, José",0004821937\n'
                '11/29/2026,7:15 AM,,No,"Peña, José",0004821937\n'
                '11/28/2026,7:15 AM,101,Yes,"Peña, José",0004821937\n')
    result = upload(("m.csv", members), ("c.csv", checkins))
    member = fetch_one("SELECT member_id, decrypt(name) AS name, decrypt(barcode) AS barcode, join_date, plan, monthly_price, status FROM members")
    assert (member["name"], member["barcode"], member["status"]) == ("José Peña", "0004821937", "active")
    times = run_query("SELECT checkin_time FROM checkins ORDER BY checkin_time")["checkin_time"].tolist()
    assert times == ["2026-11-29 07:15:00", "2026-11-30 18:30:00"]  # 2nd row found by barcode
    assert reasons(result) == ["Denied check-in (not a visit)"]


def test_declined_payments_are_kept_apart_for_payment_checks(empty_db):
    payments = ("member_id,item,amount,purchase_date,status\n"
                "M1,Basic,40,2026-11-01,Approved\n"
                "M1,Basic,40,2026-11-02,Declined\n")
    result = upload(("m.csv", MEMBERS), ("payments.csv", payments))
    assert count("purchases") == 1
    assert count("declined_payments") == 1
    assert reasons(result) == ["Declined payment"]


def test_class_status_text_is_kept(empty_db):
    classes = "member_id,class,class_date,status\nM1,Yoga,2026-11-01 09:00,Late Cancel\n"
    upload(("m.csv", MEMBERS), ("classes.csv", classes))
    assert fetch_value("SELECT booking_status FROM class_bookings") == "Late Cancel"
    assert fetch_value("SELECT attended FROM class_bookings") == 0


def test_bad_monthly_price_keeps_the_member_and_uses_the_plan_price(empty_db):
    from backend import prices

    prices.set_plan_price("Basic", 29, "owner")
    result = upload(("members.csv", "member_id,name,plan,monthly_price\nM1,Ana Ruiz,Basic,abc\nM2,Ben Ode,Basic,35\n"))
    assert count("members") == 2
    assert fetch_value("SELECT monthly_price FROM members WHERE member_id = 'M1'") is None
    assert prices.get_effective_price("M1") == 29
    assert result["summary"]["Rows skipped"][0] == 0
    assert result["summary"]["Records added"][0] == 2
    assert any("1 row(s): Monthly price is not a number (member kept, plan price used)" in message["text"]
               for message in result["messages"])


def test_same_member_list_in_two_months_counts_as_already_imported(empty_db):
    result = upload(("2026-10/members.csv", MEMBERS), ("2026-11/members.csv", MEMBERS))
    assert count("members") == 2
    assert "Exact duplicate" not in reasons(result)
    assert list(result["summary"]["Already imported"]) == [0, 2]
    assert list(result["summary"]["Rows skipped"]) == [0, 0]
    # Repeated check-ins are still exact duplicates
    result = upload(("a.csv", CHECKINS), ("b.csv", CHECKINS))
    assert reasons(result).count("Exact duplicate") == 3
