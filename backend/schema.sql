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
    barcode TEXT,  -- encrypted
    barcode_hash TEXT,  -- HMAC of the barcode, so imports can match it
    name TEXT NOT NULL,  -- encrypted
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
    attended INTEGER,
    booking_status TEXT  -- the status as written in the file, like "No Show" or "Late Cancel"
);

CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    item TEXT,
    amount REAL,
    purchase_date TEXT
);

-- Declined payments are not income, but they feed the payment_problem rule
CREATE TABLE IF NOT EXISTS declined_payments (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    item TEXT,
    amount REAL,
    payment_date TEXT
);

-- Each member's usual behavior, filled in by the pattern builder (backend/patterns.py).
-- NULL means the data needed wasn't uploaded, or the member is too new.
CREATE TABLE IF NOT EXISTS member_profiles (
    member_id TEXT PRIMARY KEY REFERENCES members(member_id),
    updated_at TEXT,
    as_of TEXT,
    -- visits
    total_checkins INTEGER,
    first_checkin TEXT,
    last_visit TEXT,
    days_since_last_visit INTEGER,
    tenure_days INTEGER,
    baseline_weeks INTEGER,
    baseline_visits_per_week REAL,
    recent_visits_per_week REAL,
    visits_last_week INTEGER,
    weekly_counts TEXT,
    visits_first_14_days INTEGER,
    usual_days TEXT,
    days_per_week_pattern REAL,
    usual_hour REAL,
    usual_time_window TEXT,
    time_consistency REAL,
    recent_usual_day_hits INTEGER,
    usual_day_hits_before REAL,
    recent_off_hours_share REAL,
    longest_gap_days INTEGER,
    current_gap_days INTEGER,
    trend TEXT,
    -- classes
    classes_attended_baseline INTEGER,
    classes_attended_recent INTEGER,
    favorite_class TEXT,
    regular_class TEXT,
    attended_regular_class_recent INTEGER,
    no_shows_recent INTEGER,
    late_cancels_recent INTEGER,
    attendance_rate REAL,
    -- purchases (not membership dues)
    purchases_baseline INTEGER,
    purchases_recent INTEGER,
    spend_baseline_per_month REAL,
    spend_recent_per_month REAL,
    top_purchase_category TEXT,
    recurring_purchase TEXT,
    last_purchase_date TEXT,
    -- membership
    plan TEXT,
    monthly_price REAL,
    is_recurring INTEGER,
    join_date TEXT,
    join_date_source TEXT,
    status TEXT,
    declined_payments_30d INTEGER
);

CREATE TABLE IF NOT EXISTS profile_history (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    recorded_at TEXT DEFAULT (datetime('now', 'localtime')),
    as_of TEXT,
    baseline_visits_per_week REAL,
    recent_visits_per_week REAL,
    days_since_last_visit INTEGER
);

-- One open flag per member. flag_type is the main signal; signals lists all of them.
CREATE TABLE IF NOT EXISTS flags (
    id INTEGER PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(member_id),
    flag_type TEXT NOT NULL,
    signals TEXT,
    severity TEXT CHECK (severity IN ('High', 'Medium', 'Low')),
    flag_evidence TEXT,
    visit_drop REAL,
    reason TEXT,
    explanation_source TEXT CHECK (explanation_source IN ('ai', 'template')),
    revenue_at_risk REAL,  -- NULL = price unknown
    status TEXT NOT NULL DEFAULT 'New'
        CHECK (status IN ('New', 'Confirmed', 'Contacted', 'Escalated', 'Dismissed')),
    outcome TEXT NOT NULL DEFAULT 'Open'
        CHECK (outcome IN ('Open', 'Re-engaged', 'Canceled')),
    request_type TEXT,
    assigned_to TEXT,  -- the staff username the owner gave this follow-up to (NULL = not assigned yet)
    -- Written by backend/explain.py (Gemini) after the checker passes it. NULL = use the template reason.
    explanation TEXT,
    suggested_step TEXT,
    explained_evidence TEXT,  -- hash of the flag_evidence that was explained, so it isn't asked twice
    explained_at TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
);

-- Every change to a flag: staff follow-ups, the owner's decisions, and outcomes (backend/actions.py)
CREATE TABLE IF NOT EXISTS flag_history (
    id INTEGER PRIMARY KEY,
    flag_id INTEGER NOT NULL REFERENCES flags(id),
    username TEXT,
    old_status TEXT,
    new_status TEXT,
    reason TEXT,        -- why it's not a concern (Vacation, Injury, ...)
    how TEXT,           -- how staff reached the member (Phone call, In person, ...)
    request_type TEXT,  -- what staff asked the owner for (Discount, Freeze, Other)
    decision TEXT,      -- the owner's answer (Approved, Declined)
    outcome TEXT,       -- Re-engaged or Canceled, when the change closed the flag
    assigned_to TEXT,   -- who the owner assigned it to
    note TEXT,  -- encrypted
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

-- Monthly price per plan, entered by the owner under Gym Setup > Plan prices.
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

-- Simple settings saved from the Gym Setup page, like the gym's name
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_by TEXT,
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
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
CREATE UNIQUE INDEX IF NOT EXISTS unique_declined ON declined_payments (member_id, payment_date, item, amount);
