-- Member Retention Advisor database schema (SQLite).
-- Tables follow the "Information Structures" section of the A2 design report.

DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS flag_events;
DROP TABLE IF EXISTS flags;
DROP TABLE IF EXISTS patterns;
DROP TABLE IF EXISTS purchases;
DROP TABLE IF EXISTS class_bookings;
DROP TABLE IF EXISTS checkins;
DROP TABLE IF EXISTS imports;
DROP TABLE IF EXISTS members;
DROP TABLE IF EXISTS users;

-- C9: people who can log in. Role is either 'staff' or 'owner'.
CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    display_name  TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('staff', 'owner'))
);

-- C2: gym membership records (synthetic data only).
CREATE TABLE members (
    id            TEXT    PRIMARY KEY,           -- member ID from the gym export, e.g. M0001
    name          TEXT    NOT NULL,
    join_date     TEXT    NOT NULL,              -- ISO date YYYY-MM-DD
    plan          TEXT    NOT NULL,
    monthly_price REAL    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen', 'canceled'))
);

CREATE TABLE checkins (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id   TEXT NOT NULL REFERENCES members (id),
    checked_in  TEXT NOT NULL                    -- ISO date-time
);

CREATE TABLE class_bookings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id   TEXT    NOT NULL REFERENCES members (id),
    class_name  TEXT    NOT NULL,
    class_time  TEXT    NOT NULL,                -- ISO date-time
    attended    INTEGER NOT NULL DEFAULT 0       -- 0 = no, 1 = yes
);

CREATE TABLE purchases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id   TEXT NOT NULL REFERENCES members (id),
    item        TEXT NOT NULL,
    amount      REAL NOT NULL,
    purchased   TEXT NOT NULL                    -- ISO date
);

-- C1: one row per CSV upload, with the import report counts.
CREATE TABLE imports (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    record_type   TEXT    NOT NULL,              -- members, checkins, class_bookings, purchases
    filename      TEXT    NOT NULL,
    rows_loaded   INTEGER NOT NULL DEFAULT 0,
    rows_rejected INTEGER NOT NULL DEFAULT 0,
    imported_at   TEXT    NOT NULL,
    imported_by   INTEGER REFERENCES users (id)
);

-- C3: each member's normal routine.
CREATE TABLE patterns (
    member_id            TEXT PRIMARY KEY REFERENCES members (id),
    avg_weekly_visits    REAL,
    usual_checkin_times  TEXT,
    regular_classes      TEXT,
    typical_purchases    TEXT,
    is_new_member        INTEGER NOT NULL DEFAULT 0
);

-- C4-C6: flags shown to staff. Status and outcome are kept in separate fields.
CREATE TABLE flags (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id           TEXT NOT NULL REFERENCES members (id),
    flag_type           TEXT NOT NULL CHECK (flag_type IN ('declining_regular', 'new_no_routine')),
    created_at          TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'New'
                        CHECK (status IN ('New', 'Confirmed', 'Contacted', 'Escalated', 'Dismissed')),
    explanation         TEXT NOT NULL,
    explanation_source  TEXT NOT NULL DEFAULT 'template' CHECK (explanation_source IN ('ai', 'template')),
    source_records      TEXT,                    -- references to the check-ins behind the flag
    revenue_at_risk     REAL NOT NULL,
    outcome             TEXT NOT NULL DEFAULT 'Open' CHECK (outcome IN ('Open', 'Re-engaged', 'Canceled')),
    request_type        TEXT                     -- discount or freeze, set when escalated
);

-- C7/C8: every status change on a flag.
CREATE TABLE flag_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    flag_id     INTEGER NOT NULL REFERENCES flags (id),
    user_id     INTEGER NOT NULL REFERENCES users (id),
    old_status  TEXT,
    new_status  TEXT NOT NULL,
    reason      TEXT,
    happened_at TEXT NOT NULL
);

-- C9: every login, logout, refused access, and action.
CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER REFERENCES users (id),
    action      TEXT NOT NULL,
    detail      TEXT,
    happened_at TEXT NOT NULL
);
