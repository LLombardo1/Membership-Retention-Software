import io

from backend import coverage, csv_import, csv_reader

CHECKINS = "member_id,checkin_time\nM1,2026-11-01 08:00\nM2,2026-11-02 18:00\n"


def test_reports_missing_data(empty_db):
    file = csv_reader.prepare_file("c.csv", io.StringIO(CHECKINS))
    csv_import.import_files([file], "staff")

    table, warnings = coverage.get_coverage()
    assert dict(zip(table["Data"], table["Found"])) == {
        "Members": "Yes", "Check-ins": "Yes", "Class bookings": "No", "Purchases": "No",
    }
    text = " | ".join(warnings)
    assert "No class bookings found" in text
    assert "No purchases found" in text
    assert "revenue at risk can't be calculated for 2 members" in text
    assert "Check-ins cover only 0 weeks" in text


def test_empty_database(empty_db):
    table, warnings = coverage.get_coverage()
    assert list(table["Rows"]) == [0, 0, 0, 0]
    assert any("No check-ins found" in warning for warning in warnings)
