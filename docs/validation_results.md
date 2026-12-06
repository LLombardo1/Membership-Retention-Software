# Flagging validation results

Written by `tests/test_flagging.py::test_answer_key` on 2026-12-05 22:25.
Data: `tests/test_files/01_clubready` (350 members, Aug 25 - Nov 30 2026), uploaded month by month,
compared with the answer key `tests/answer_key/planted_cases.csv`.

## Recall per planted case type

| Case type | Planted | Flagged with that signal | Recall |
|-----------|---------|--------------------------|--------|
| gone_silent | 4 | 4 | 100% |
| declining_regular | 45 | 45 | 100% |
| new_no_routine | 20 | 20 | 100% |
| routine_break | 4 | 4 | 100% |
| payment_problem | 4 | 4 | 100% |
| class_dropoff | 4 | 4 | 100% |
| spending_stop | 4 | 4 | 100% |

## False flags

Members checked: 206 active members on a renewing plan that weren't planted (ordinary members plus the 20 decoys).

- Flagged as declining regular or new with no routine: **0.0%** (target: 15% or less)
- Flagged for any reason: **8.3%** (17 members). Signals among them: payment_problem 8, routine_break 2, spending_stop 8.
  Most are real but small things in the generated data: random declined cards (3% of payments)
  and occasional shoppers who stopped buying.

Open flags after the run: 29 high, 44 medium, 29 low.

## Speed

Building profiles and flagging 2,000 members (84,984 check-ins): **0.58 seconds** (570 flags).
