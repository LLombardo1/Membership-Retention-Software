-- Database tables for the Member Retention Advisor
-- Based on the data model in my A2 design report

DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS flags;
DROP TABLE IF EXISTS checkins;
DROP TABLE IF EXISTS members;
DROP TABLE IF EXISTS users;

-- people who can log in (role is staff or owner)
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL
);

-- gym members (fake data only)
CREATE TABLE members (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    join_date TEXT NOT NULL,
    plan TEXT NOT NULL,
    monthly_price REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
);

-- one row every time a member checks in
CREATE TABLE checkins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id TEXT NOT NULL,
    checkin_time TEXT NOT NULL
);

-- members the system thinks are at risk of leaving
-- status: New, Confirmed, Contacted, Escalated, Dismissed
-- outcome: Open, Re-engaged, Canceled
CREATE TABLE flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id TEXT NOT NULL,
    flag_type TEXT NOT NULL,
    reason TEXT NOT NULL,
    revenue_at_risk REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'New',
    outcome TEXT NOT NULL DEFAULT 'Open',
    request_type TEXT,
    created_at TEXT NOT NULL
);

-- record of who did what and when
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    action TEXT NOT NULL,
    created_at TEXT NOT NULL
);
