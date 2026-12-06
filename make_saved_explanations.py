"""
Writes data/saved_explanations.csv: AI sentences for every member flagged in tests/test_files/01_clubready,
so a demo on those files needs no Gemini calls at all.

Run:  python make_saved_explanations.py
Needs GEMINI_API_KEY and DB_KEY in .streamlit/secrets.toml. It uses its own temporary database, never retention.db.
If it stops early (the daily limit), run it again: rows already in the CSV are reused, only the rest are asked.
"""

import csv
import os
import tempfile
from contextlib import closing

os.environ["RETENTION_DB"] = os.path.join(tempfile.mkdtemp(), "saved_explanations.db")

from backend import auth, database, explain, flags, prices  # noqa: E402 (after RETENTION_DB is set)

COLUMNS = ["member_id", "rule", "numbers", "text"]  # no names


def main():
    if auth.get_db_key() is None or explain.get_ai_settings()[0] is None:
        print("Add DB_KEY and GEMINI_API_KEY to .streamlit/secrets.toml first.")
        return
    database.create_tables()
    auth.create_default_users()
    print("Importing tests/test_files/01_clubready...")
    prices.load_sample_gym("01_clubready", "owner")
    print("Running the report (saved rows first, then Gemini)...")
    result = flags.run_all("owner", True, lambda step, text: print(f"  {step}. {text}"))
    print(" ", explain.summary(result["ai"]))

    # Every row already saved, plus every sentence the AI wrote this time
    rows = {}
    if os.path.exists(explain.SAVED_FILE):
        with open(explain.SAVED_FILE, newline="", encoding="utf-8") as file:
            rows = {(row["rule"], row["numbers"]): row for row in csv.DictReader(file)}
    with closing(database.get_connection()) as conn:
        flagged = explain.open_flags(conn)
    for flag in flagged:
        if flag["explanation_source"] == "ai" and flag["explanation"]:
            numbers = explain.numbers_line(flag["facts"])
            rows[(flag["facts"]["rule"], numbers)] = {"member_id": flag["member_id"], "rule": flag["facts"]["rule"],
                                                      "numbers": numbers, "text": flag["explanation"]}

    os.makedirs(os.path.dirname(explain.SAVED_FILE), exist_ok=True)
    with open(explain.SAVED_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(sorted(rows.values(), key=lambda row: row["member_id"]))
    missing = len(flagged) - sum(1 for flag in flagged if (flag["facts"]["rule"], explain.numbers_line(flag["facts"]))
                                 in rows)
    print(f"Wrote {len(rows)} rows to {explain.SAVED_FILE}. {missing} flagged members still have no saved sentences"
          + (": run this again later." if missing else "."))


if __name__ == "__main__":
    main()
