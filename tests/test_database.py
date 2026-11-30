# tests/test_database.py
import database


def make_db(tmp_path):
    """Create an isolated test database populated from schema.sql."""
    db_file = tmp_path / "test.db"
    database.create_tables(db_file)
    return db_file


def test_create_tables_twice_adds_no_duplicate_rows(tmp_path):
    db_file = make_db(tmp_path)
    database.create_tables(db_file)
    assert len(database.all_teams(db_file)) == 6
    assert len(database.all_matches(db_file)) == 6


def test_find_match_returns_a_dictionary(tmp_path):
    db_file = make_db(tmp_path)
    match = database.find_match(db_file, "EPL100")
    assert match["home_team"] == "Chelsea"
    assert match["away_team"] == "Liverpool"
    assert match["away_win_prob"] == 46.0


def test_find_match_needs_the_exact_id(tmp_path):
    db_file = make_db(tmp_path)
    assert database.find_match(db_file, "EPL1000") is None
    assert database.find_match(db_file, "epl100") is None


def test_sql_in_a_match_id_is_just_text(tmp_path):
    db_file = make_db(tmp_path)
    assert database.find_match(db_file, "EPL100'; DROP TABLE matches;--") is None
    assert database.find_match(db_file, "EPL100' OR '1'='1") is None
    assert len(database.all_matches(db_file)) == 6


def test_change_requests_get_numbers_and_wait(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(
        db_file, "squad_update", "Arsenal", "Saka doubtful"
    )
    assert num == 1
    waiting = database.waiting_requests(db_file)
    assert len(waiting) == 1
    assert waiting[0]["target_id"] == "Arsenal"
    assert waiting[0]["status"] == "waiting"


def test_approve_squad_update_changes_injury_note_once(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(
        db_file, "squad_update", "Arsenal", "Saka doubtful"
    )
    assert database.approve_request(db_file, num) == "Request 1 approved."
    assert database.find_team(db_file, "Arsenal")["injury_note"] == "Saka doubtful"
    assert database.approve_request(db_file, num) == "Request 1 is already approved."


def test_approve_form_correction_updates_recent_form(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(db_file, "form_correction", "Chelsea", "WWWWW")
    assert database.approve_request(db_file, num) == "Request 1 approved."
    assert database.find_team(db_file, "Chelsea")["recent_form"] == "WWWWW"


def test_approve_fixture_update_updates_match_status(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(db_file, "fixture_update", "EPL102", "postponed")
    assert database.approve_request(db_file, num) == "Request 1 approved."
    assert database.find_match(db_file, "EPL102")["status"] == "postponed"


def test_reject_changes_nothing_and_cannot_be_approved_later(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(db_file, "fixture_update", "EPL100", "cancelled")
    assert database.reject_request(db_file, num) == "Request 1 rejected."
    assert database.find_match(db_file, "EPL100")["status"] == "scheduled"
    assert database.approve_request(db_file, num) == "Request 1 is already rejected."


def test_status_report_groups_matches_by_status(tmp_path):
    db_file = make_db(tmp_path)
    report = {
        row["status"]: row["match_count"] for row in database.status_report(db_file)
    }
    assert report == {"completed": 1, "postponed": 1, "scheduled": 4}
