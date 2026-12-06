# 03 - Mindbody-style exports

Fake exports laid out like Mindbody's **Client List** and **Visits** reports. The headers are
**approximated** (Mindbody's exact report columns vary by version and settings). Every name and ID
is made up. 310 clients, 14 weeks of visits, as of 2026-11-30.

Rebuild with `python tests/test_files/03_format_mindbody_style/make_files.py` (same files every time).

| File | Rows | Columns |
|------|------|---------|
| `client_list.csv` | 310 | Client ID, First Name, Last Name, Membership, Status (Active / Inactive / Suspended), Member Since (M/D/YYYY) |
| `visits.csv` | 7,410 | Client ID, Client Name, Visit Date (YYYY-MM-DD), Visit Time (24-hour), Visit Type, Service Category, Pricing Option, Remaining |
| `plan_prices.csv` | 6 | The same made-up prices as the other folders |

## What the app should do
- Both files import **without the column-matching form**: Client ID is the member ID, First + Last
  Name make the name, Membership is the plan, Member Since is the join date, and Visit Date + Visit
  Time make the check-in time.
- Status "Active"/"Inactive" is stored as active/inactive. "Suspended" is kept as is.
- Visit Type, Service Category, Pricing Option and Remaining are ignored. Every visit counts as a
  check-in (visits aren't split into class bookings).
- Data coverage notes there are no class bookings or purchases.

## How to demo it
Clear data, upload `plan_prices.csv` under Settings > Plan Prices, then upload `client_list.csv` and
`visits.csv` together on Upload CSVs.

`expected.csv` lists what the automated test (`tests/test_folders.py`) expects from each upload.
