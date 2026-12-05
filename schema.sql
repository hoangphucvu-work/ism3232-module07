-- schema.sql
-- Author: Hoang Phuc Vu
-- Database schema for SAMANTHAA (English Premier League match predictor).
--
-- The tables are filled from two CSV files by database.py (load_csv_data):
--   data/standings.csv -> teams     (one row per club, final league table)
--   data/fixtures.csv  -> fixtures  (one row per match, 380 matches)
--
-- Every statement uses IF NOT EXISTS so create_tables() can run again and
-- again (for example on every Streamlit rerun) without errors or duplicates.
-- Try it yourself in the shell:   sqlite3 samanthaa.db < schema.sql

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- teams: last season's final standings (from standings.csv)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS teams (
    team_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL UNIQUE,         -- exact club name, e.g. 'Arsenal'
    season       TEXT    NOT NULL,                -- e.g. '2025'
    played       INTEGER NOT NULL CHECK (played >= 0),
    won          INTEGER NOT NULL CHECK (won >= 0),
    drawn        INTEGER NOT NULL CHECK (drawn >= 0),
    lost         INTEGER NOT NULL CHECK (lost >= 0),
    goals_for    INTEGER NOT NULL CHECK (goals_for >= 0),
    goals_against INTEGER NOT NULL CHECK (goals_against >= 0),
    points       INTEGER NOT NULL,
    xg           REAL    NOT NULL,                -- season total expected goals
    xga          REAL    NOT NULL,                -- season total xG against
    analyst_note TEXT    NOT NULL DEFAULT ''      -- only changed by staff approval
);

-- ---------------------------------------------------------------------------
-- fixtures: every match of last season (from fixtures.csv)
-- "home" / "away" are kept only because that is how the source data is
-- recorded. The prediction ignores home advantage and treats every match the
-- same; it only needs each team's goals and xG for and against.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fixtures (
    fixture_id INTEGER PRIMARY KEY,               -- id from the CSV
    match_date TEXT    NOT NULL,                  -- 'YYYY-MM-DD'
    home_team  TEXT    NOT NULL REFERENCES teams (name),
    away_team  TEXT    NOT NULL REFERENCES teams (name),
    home_goals INTEGER NOT NULL CHECK (home_goals >= 0),
    away_goals INTEGER NOT NULL CHECK (away_goals >= 0),
    home_xg    REAL    NOT NULL,
    away_xg    REAL    NOT NULL
);

-- ---------------------------------------------------------------------------
-- change_requests: the "single checked door" (Module 12 / 15)
-- The agent may only FILE a request here. Nothing in teams changes until a
-- staff member approves it with database.approve_request().
-- Starts empty.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS change_requests (
    number     INTEGER PRIMARY KEY AUTOINCREMENT,
    team_name  TEXT    NOT NULL REFERENCES teams (name),
    new_note   TEXT    NOT NULL,
    status     TEXT    NOT NULL DEFAULT 'waiting'
               CHECK (status IN ('waiting', 'approved', 'rejected')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
