# Validation results

I ran `tests/test_flagging.py::test_answer_key` on 2026-12-06.

The input was the synthetic ClubReady-style data in `tests/test_files/01_clubready/`. It has 350 members and covers August 25 to November 30, 2026. The answer key is `tests/answer_key/planted_cases.csv`.

The generator created the sample data and answer key. These results check the rules against those generated cases. They do not measure results on real gym data. The app does not load the answer key.

## Planted cases

Each planted case was flagged with its matching signal:

- `declining_regular`: 45 of 45.
- `new_no_routine`: 20 of 20.
- `gone_silent`: 4 of 4.
- `routine_break`: 4 of 4.
- `class_dropoff`: 4 of 4.
- `spending_stop`: 4 of 4.
- `payment_problem`: 4 of 4.

## Other members

I checked 206 active members on a renewing plan that were not planted cases. One received a High or Medium flag (0.5%). Seventeen received any flag, including Low (8.3%). These flags included generated declined payments and occasional shoppers who stopped buying.

The sample run produced 102 open flags: 29 High, 44 Medium, and 29 Low.

## Speed

In the separate load test, the At-Risk Members list took 0.005 seconds to load for 2,000 members and 570 open flags. Building profiles and flags for 2,000 members with 84,984 check-ins took 0.63 seconds.
