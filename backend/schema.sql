-- Every table the app uses. Running this file twice is safe.

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('Staff', 'Owner')),
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS members (
    member_id TEXT PRIMARY KEY,
    barcode TEXT,
    name TEXT NOT NULL,
    join_date TEXT,
    plan TEXT,
    monthly_price REAL,
    status TEXT
);

CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    checkin_time TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS class_bookings (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    class_name TEXT,
    class_time TEXT,
    attended INTEGER
);

CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    item TEXT,
    amount REAL,
    purchase_date TEXT
);

-- Each member's usual behavior, filled in later by the pattern builder
CREATE TABLE IF NOT EXISTS member_profiles (
    member_id TEXT PRIMARY KEY REFERENCES members(member_id),
    avg_weekly_visits REAL,
    usual_checkin_times TEXT,
    regular_classes TEXT,
    typical_purchases TEXT,
    is_new_member INTEGER,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS profile_history (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    avg_weekly_visits REAL,
    regular_classes TEXT,
    recorded_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS flags (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    flag_type TEXT NOT NULL CHECK (flag_type IN ('declining_regular', 'new_no_routine')),
    reason TEXT,
    explanation_source TEXT CHECK (explanation_source IN ('ai', 'template')),
    revenue_at_risk REAL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'New'
        CHECK (status IN ('New', 'Confirmed', 'Contacted', 'Escalated', 'Dismissed')),
    outcome TEXT NOT NULL DEFAULT 'Open'
        CHECK (outcome IN ('Open', 'Re-engaged', 'Canceled')),
    request_type TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS flag_history (
    id INTEGER PRIMARY KEY,
    flag_id INTEGER NOT NULL REFERENCES flags(id),
    username TEXT,
    old_status TEXT,
    new_status TEXT,
    reason TEXT,
    changed_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY,
    filename TEXT,
    record_type TEXT,
    rows_loaded INTEGER,
    rows_rejected INTEGER,
    imported_by TEXT,
    imported_at TEXT DEFAULT (datetime('now', 'localtime'))
);

-- Monthly price per plan, entered by the owner under Settings > Plan Prices.
-- Members without their own price use their plan's price.
CREATE TABLE IF NOT EXISTS plan_prices (
    plan TEXT PRIMARY KEY COLLATE NOCASE,
    monthly_price REAL NOT NULL CHECK (monthly_price >= 0),
    updated_by TEXT,
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
);

-- Column choices saved from the Upload page, reused for files with the same headers
CREATE TABLE IF NOT EXISTS column_mappings (
    id INTEGER PRIMARY KEY,
    header_signature TEXT NOT NULL,
    record_type TEXT NOT NULL,
    mapping_json TEXT NOT NULL,
    created_by TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    username TEXT,
    action TEXT NOT NULL,
    details TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);

-- These stop the same row from being imported twice
CREATE UNIQUE INDEX IF NOT EXISTS unique_checkin ON checkins (member_id, checkin_time);
CREATE UNIQUE INDEX IF NOT EXISTS unique_booking ON class_bookings (member_id, class_name, class_time);
CREATE UNIQUE INDEX IF NOT EXISTS unique_purchase ON purchases (member_id, purchase_date, item, amount);
