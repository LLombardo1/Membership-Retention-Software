# 02 - Needs owner review

Fake exports with the kinds of problems a real gym's files have. Nothing here crashes the app or
gets stored wrong: each problem shows a plain-English message saying what's wrong, where (file,
column, rows) and **How to fix** it. Every name and ID is made up. 320 members, as of 2026-11-30.

Rebuild with `python tests/test_files/02_needs_owner_review/make_files.py` (same files every time).

## The files and their problems

| File | Rows | Problem | What the app shows |
|------|------|---------|--------------------|
| `plan_prices.csv` | 6 | None. Note it has no price for **Corporate Plan** or **Senior Monthly**. | Upload it under Settings > Plan Prices. |
| `members.csv` | 320 | Some members are on Corporate Plan or Senior Monthly, which have no price. | Data coverage: "Plans with no price: Corporate Plan, Senior Monthly ... How to fix: Add prices under Settings > Plan Prices." |
| `visits_unclear_headers.csv` | 884 | Headers are `Ref`, `When`, `Tier`, which the app can't recognize. | "We couldn't tell what's in this file from its column names." The column-matching form opens with good guesses already filled in: Check-ins, member_id = Ref, checkin_time = When. |
| `checkins_by_barcode.csv` | 828 | Check-ins are keyed by `Barcode`, but the member list uses `User ID`. | "Which column identifies the member? ... matched to members by the 'Barcode' column." The member list has barcodes, so every row is matched. |
| `mixed_date_formats.csv` | 776 | One column mixes `11/04/2026`, `2026-11-05` and `5-Nov-26`. | "The dates in column 'Visit Date' are written in more than one way ..." All rows are read as November 2026. |
| `checkins_unknown_members.csv` | 60 | 25 rows are for User IDs that aren't in the member list. | "25 row(s) skipped: Member ID not found in members (column 'User ID', row ...). How to fix: Upload an up-to-date member list first ..." |

All check-ins cover only **4 weeks** (Nov 3 to Nov 30), so Data coverage also says:
"Check-ins cover only 4 weeks - at least 11 weeks are needed ... How to fix: upload 7 more weeks of
check-in history."

## How to demo it
1. Clear data on the Owner Summary page.
2. Settings > Plan Prices: upload `plan_prices.csv`. Corporate Plan and Senior Monthly stay blank.
3. Upload CSVs: upload `members.csv`, then the four check-in files (together or one at a time).
4. For `visits_unclear_headers.csv`, check the pre-filled form and click **Save mapping**.
5. Read the messages, then type prices for the two missing plans in Settings and watch the warning go away.

`expected.csv` lists what the automated test (`tests/test_folders.py`) expects from each upload.
