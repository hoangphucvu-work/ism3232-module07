# tests/test_database.py
# Tests for database.py: loading the CSVs, lookups, ? placeholders, and the
# change-request "checked door". Each test gets a fresh database (db_file
# fixture in conftest.py) so tests are independent.

from pathlib import Path

import pytest

import database

# The project root folder (one level up from this tests/ folder).
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Every database function the app and tests rely on. all_requests and
# decided_requests were added for the Streamlit Staff tab (Module 15).
REQUIRED_FUNCTIONS = [
    "setup_database",
    "all_teams",
    "all_fixtures",
    "add_change_request",
    "find_request",
    "waiting_requests",
    "all_requests",
    "decided_requests",
    "approve_request",
    "reject_request",
    "status_report",
]


def test_database_module_is_this_projects_current_version():
    """Sanity check: Python imported THIS project's up-to-date database.py.

    If this fails, another file named database.py (an older copy, or one from
    another course module) is being imported instead, and other tests will fail
    with confusing "module 'database' has no attribute ..." errors.
    """
    loaded_from = Path(database.__file__).resolve()
    assert loaded_from.parent == PROJECT_ROOT, (
        f"Imported database from {loaded_from}, expected {PROJECT_ROOT / 'database.py'}"
    )
    missing = [name for name in REQUIRED_FUNCTIONS if not hasattr(database, name)]
    assert not missing, (
        f"{loaded_from} is an older version; missing {missing}. "
        "Replace it with the latest database.py from samanthaa.zip."
    )


def test_csv_load_gives_20_teams_and_380_matches(db_file):
    assert len(database.all_teams(db_file)) == 20
    assert len(database.all_fixtures(db_file)) == 380


def test_setup_twice_adds_no_duplicate_rows(db_file):
    # INSERT OR IGNORE + IF NOT EXISTS make setup safe to repeat.
    database.setup_database(db_file)
    assert len(database.all_teams(db_file)) == 20
    assert len(database.all_fixtures(db_file)) == 380


def test_change_requests_table_starts_empty(db_file):
    assert database.waiting_requests(db_file) == []


def test_every_team_played_38_matches(db_file):
    for name in database.team_names(db_file):
        assert len(database.team_match_rows(db_file, name)) == 38


def test_find_team_returns_a_dictionary(db_file):
    team = database.find_team(db_file, "Arsenal")
    assert team["points"] == 85
    assert team["goals_for"] == 71
    assert team["goals_against"] == 27


def test_find_team_needs_the_exact_name(db_file):
    # Nicknames are handled by team_names.py, not by SQL.
    assert database.find_team(db_file, "arsenal") is None
    assert database.find_team(db_file, "Gunners") is None


def test_all_teams_is_ordered_like_a_league_table(db_file):
    assert database.all_teams(db_file)[0]["name"] == "Arsenal"


def test_match_rows_match_the_standings_totals(db_file):
    # Flipping home/away matches must give the same totals as standings.csv.
    rows = database.team_match_rows(db_file, "Arsenal")
    assert sum(r["goals_for"] for r in rows) == 71
    assert sum(r["goals_against"] for r in rows) == 27


def test_parse_score():
    assert database.parse_score("3-0") == (3, 0)
    assert database.parse_score(" 2 - 1 ") == (2, 1)
    with pytest.raises(ValueError):
        database.parse_score("postponed")


def test_sql_in_a_team_name_is_just_text(db_file):
    assert database.find_team(db_file, "Arsenal'; DROP TABLE teams;--") is None
    assert database.find_team(db_file, "x' OR '1'='1") is None
    assert len(database.all_teams(db_file)) == 20


def test_head_to_head_finds_both_matches(db_file):
    assert len(database.head_to_head(db_file, "Arsenal", "Chelsea")) == 2


def test_change_requests_get_numbers_and_wait(db_file):
    number = database.add_change_request(db_file, "Arsenal", "Saka doubtful")
    assert number == 1
    waiting = database.waiting_requests(db_file)
    assert len(waiting) == 1
    assert waiting[0]["team_name"] == "Arsenal"
    assert waiting[0]["status"] == "waiting"
    # Filing a request must NOT change the team yet.
    assert database.find_team(db_file, "Arsenal")["analyst_note"] == ""


def test_change_request_for_unknown_team_is_refused(db_file):
    with pytest.raises(ValueError):
        database.add_change_request(db_file, "Barcelona", "note")


def test_approve_applies_the_note_once(db_file):
    number = database.add_change_request(db_file, "Arsenal", "Saka doubtful")
    assert database.approve_request(db_file, number) == "Request 1 approved."
    assert database.find_team(db_file, "Arsenal")["analyst_note"] == "Saka doubtful"
    assert database.approve_request(db_file, number) == "Request 1 is already approved."


def test_reject_changes_nothing_and_cannot_be_approved_later(db_file):
    number = database.add_change_request(db_file, "Chelsea", "New manager")
    assert database.reject_request(db_file, number) == "Request 1 rejected."
    assert database.find_team(db_file, "Chelsea")["analyst_note"] == ""
    assert database.approve_request(db_file, number) == "Request 1 is already rejected."


def test_missing_request_numbers(db_file):
    assert database.approve_request(db_file, 99) == "There is no request 99."
    assert database.reject_request(db_file, 99) == "There is no request 99."


def test_status_report_groups_requests_by_status(db_file):
    first = database.add_change_request(db_file, "Arsenal", "a")
    database.add_change_request(db_file, "Chelsea", "b")
    database.approve_request(db_file, first)
    report = {r["status"]: r["request_count"] for r in database.status_report(db_file)}
    assert report == {"approved": 1, "waiting": 1}


def test_reset_database_rebuilds_cleanly(db_file):
    database.add_change_request(db_file, "Arsenal", "a")
    database.reset_database(db_file)
    assert database.waiting_requests(db_file) == []
    assert len(database.all_teams(db_file)) == 20
