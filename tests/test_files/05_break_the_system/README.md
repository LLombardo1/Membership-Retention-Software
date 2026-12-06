# 05 - Break the system

Files made to break the importer. The rules: the app must **never crash**, **never store bad data**,
and always say what's wrong in plain English. A file that can't be read at all shows
"This file couldn't be read: <reason>. How to fix: <tip>." Every name and ID is made up.

Rebuild with `python tests/test_files/05_break_the_system/make_files.py` (same files every time).
`giant_file.csv` isn't committed to git (it's in `.gitignore`).

Upload `plan_prices.csv` (Settings) and `members.csv` (300 members) first, so the check-in files
have members to match.

| File | What's wrong with it | What the app does |
|------|----------------------|-------------------|
| `empty.csv` | 0 bytes | Rejected: "This file is empty." |
| `header_only.csv` | Column names, no rows | Rejected: "column names but no data rows" |
| `one_column.csv` | Only one column | Rejected: "only one column", with a tip about separators |
| `not_really_a_csv.csv` | Binary data (a broken image) | Rejected: "doesn't look like a CSV file" |
| `spreadsheet_saved_as_csv.csv` | A real .xlsx renamed to .csv | Rejected: "This is an Excel file (.xlsx) saved with a .csv name", with Save As > CSV UTF-8 steps |
| `duplicate_headers.csv` | Two columns called "User ID" | Imported using the first one, with a warning |
| `latin1_encoded.csv` | Not UTF-8 (old Windows encoding) | Imported. Accents come out right (José Peña). Info message says it was read as Latin-1. |
| `emoji_and_unicode.csv` | Emoji, Chinese, Arabic, Greek names | Imported exactly as written |
| `quotes_commas_newlines.csv` | Quotes, commas and line breaks inside cells | Imported. "Family Monthly, 2 adults" stays one plan (and is reported as unpriced). |
| `injection.csv` | SQL like `'); DROP TABLE members;--` and spreadsheet formulas like `=HYPERLINK(...)`, `+cmd`, `-1+1`, `@SUM` | Stored as plain text. Nothing runs. Downloaded CSVs put a `'` in front of formula-like cells so Excel shows them as text. 1 row with no ID is skipped. |
| `huge_values.csv` | A 100,000-character name, and a 100,000-character note | The row with the huge name is skipped ("Value too long"). The huge note is in a column the app ignores, so that row loads. |
| `negative_and_zero_prices.csv` | Prices of -29, -5,00 EUR, "free", 0 and blank | Negative and "free" rows are skipped with reasons. 0 is a valid price. Blank uses the plan price. |
| `future_dates.csv` | Visits in 2099 | Those 6 rows are skipped: "Date is in the future" |
| `year_1900_dates.csv` | 1900-01-01, 01/01/1900, 1899-12-30, 1999-12-31 | Those 4 rows are skipped: "Date is before 2000" |
| `wrong_ids.csv` | `  004512  ` (spaces), `4512` (lost leading zeros), `4.82E+09` (Excel), blank, `00 4512` | Spaces are trimmed and the row loads. Scientific notation, blank and unknown IDs are skipped, each with a How to fix. |
| `giant_file.csv` | 60,000 check-ins | Imports in about 1-2 seconds (the test allows 15) |

Limits: a file over **50 MB** or **250,000 rows** is rejected with a message (see `MAX_FILE_MB` and
`MAX_ROWS` in `backend/csv_reader.py`).

`expected.csv` lists what the automated test (`tests/test_folders.py`) expects from each upload.
