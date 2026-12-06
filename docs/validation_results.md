# Flagging validation results

Written by `tests/test_flagging.py::test_clubready_run` on 2026-12-06 00:05.
Data: `tests/test_files/01_clubready` (350 members, Aug 25 - Nov 30 2026), uploaded month by month.
There is no answer key: these are the members the app found on its own.

## What the app found

| Signal | Members |
|--------|---------|
| Gone silent | 16 |
| Declining regular | 49 |
| New no routine | 20 |
| Steady slide | 0 |
| Routine break | 23 |
| Payment problem | 12 |
| Class dropoff | 13 |
| Spending stop | 17 |

Flagged: **102** of 291 active members on a renewing plan (35%). A member can have more than one signal.

Open flags after the run: 29 high, 44 medium, 29 low.

## Speed

Building profiles and flagging 2,000 members (84,984 check-ins): **0.67 seconds** (570 flags).
