# Sample exports for testing

Fake CSV exports for trying out and testing the importer. **They are never loaded into the app
automatically**: you upload them by hand, or the tests load them into a temporary database. Every
name, ID and price is made up, and every date is around the "as of" date **2026-11-30**.

| Folder | Purpose | What the owner sees | How to demo |
|--------|---------|---------------------|-------------|
| [01_clubready](01_clubready/README.md) | Clean ClubReady-style exports: members, check-ins, classes, payments (350 members, 14 weeks), plus an answer key of planted at-risk members | Everything imports. A few rows are skipped with reasons (denied check-ins, duplicates, declined payments). | Upload `plan_prices.csv` in Settings, then the 4 files together on Upload CSVs. |
| [02_needs_owner_review](02_needs_owner_review/README.md) | Realistic problems: unclear headers, barcode-only check-ins, unpriced plans, only 4 weeks, mixed date formats, unknown members | A message for each problem saying what's wrong, where, and how to fix it. A pre-filled column-matching form. | Upload the files and read the messages; fix the form and the missing plan prices. |
| [03_format_mindbody_style](03_format_mindbody_style/README.md) | A different product's layout (Client List + Visits) | Imports automatically, no form needed. | Upload both files together. |
| [04_format_spreadsheet_export](04_format_spreadsheet_export/README.md) | One wide spreadsheet: semicolons, BOM, day/month/year dates, "29,00 EUR" prices | One file becomes members + check-ins. A note that dates were read day-first. | Upload `gym_export.csv`. |
| [05_break_the_system](05_break_the_system/README.md) | Files meant to break the importer: empty, binary, Excel, bad encodings, injection, huge values, bad dates and IDs, 60,000 rows | No crashes. Unreadable files are rejected with "How to fix" tips. Bad rows are skipped with reasons. | Upload `members.csv` first, then any of the others. |

Each folder has:
- `make_files.py`, which rebuilds the files (fixed random seed, so the output is the same every time),
- the CSV files, plus `plan_prices.csv` where there are members,
- a `README.md`,
- `expected.csv`, with one row per upload: `file, expected_result, expected_rows_loaded,
  expected_rows_skipped, expected_message_contains`. `expected_result` is `imported`, `mapped`
  (the column-matching form was needed), `plan_prices` (uploaded under Settings) or `rejected`.

To start over between demos, use **Clear data** on the Owner Summary page.

## Tests
```bash
python -m pytest tests/test_folders.py
```
The test imports each folder into a temporary database, in the order of its `expected.csv`, and
checks every row. Missing files (like the git-ignored `giant_file.csv`) are rebuilt first by
running the folder's `make_files.py`.
