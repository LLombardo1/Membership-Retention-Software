# 04 - One wide spreadsheet export

What a gym that tracks members in a spreadsheet might send: **one file** with the member's details
repeated on every visit row. It's written the European way. Every name and ID is made up.
305 members, 13 weeks of visits, as of 2026-11-30.

Rebuild with `python tests/test_files/04_format_spreadsheet_export/make_files.py` (same files every time).

| File | Rows | Notes |
|------|------|-------|
| `gym_export.csv` | 7,882 | One row per visit. Columns: Member No., Full Name, Plan Type, Monthly Fee, Join Date, Last Visit, Visit Date, Notes |
| `plan_prices.csv` | 6 | The same made-up prices as the other folders |

What makes `gym_export.csv` hard:
- **Semicolons** instead of commas between columns.
- Starts with a **UTF-8 BOM** (the invisible mark Excel adds to "CSV UTF-8" files).
- Dates are **day/month/year** (`07/09/2026` is 7 September).
- Prices are written two ways: `29,00 EUR` (decimal comma) and `$29`.
- Members and visits are in the same file.

## What the app should do
- Spot the semicolons and the BOM by itself.
- Read the dates as day/month/year, and say so: "Dates in column 'Visit Date' were read as
  day/month/year, because some start with a number over 12."
- Split the file into **305 members** (with their prices) and **7,882 check-ins**. Member details
  repeated on each row are not treated as duplicates.
- Ignore Last Visit and Notes.

## How to demo it
Clear data, then upload `gym_export.csv` on Upload CSVs. `plan_prices.csv` is optional here, since
the file already has prices.

`expected.csv` lists what the automated test (`tests/test_folders.py`) expects from each upload.
