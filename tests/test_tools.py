# tests/test_tools.py
import database
from tools import SamanthaaTools


def make_tools(tmp_path):
    db_file = tmp_path / "test.db"
    database.create_tables(db_file)
    return db_file, SamanthaaTools(db_file)


def test_predict_match_succeeds_when_user_gave_exact_teams(tmp_path):
    _, tools = make_tools(tmp_path)
    history = [{"role": "user", "content": "Predict Chelsea vs Liverpool"}]
    reply = tools.run(
        "predict_match",
        {"home_team": "Chelsea", "away_team": "Liverpool"},
        history,
    )
    assert "Home Win 28.0%" in reply
    assert "Draw 26.0%" in reply
    assert "Away Win 46.0%" in reply
    assert "estimates, not guarantees" in reply


def test_predict_match_blocks_nickname_guessing(tmp_path):
    _, tools = make_tools(tmp_path)
    history = [{"role": "user", "content": "Who wins for the Gunners tonight?"}]
    reply = tools.run(
        "predict_match",
        {"home_team": "Tottenham Hotspur", "away_team": "Arsenal"},
        history,
    )
    assert "has not given that home team name" in reply


def test_non_epl_team_explains_epl_only_scope(tmp_path):
    _, tools = make_tools(tmp_path)
    history = [{"role": "user", "content": "Predict Real Madrid vs Barcelona"}]
    reply = tools.run(
        "predict_match",
        {"home_team": "Real Madrid", "away_team": "Barcelona"},
        history,
    )
    assert "only covers the English Premier League" in reply


def test_all_three_change_tools_file_without_editing_tables(tmp_path):
    db_file, tools = make_tools(tmp_path)

    h1 = [{"role": "user", "content": "Update Arsenal squad note to Saka doubtful"}]
    r1 = tools.run(
        "request_squad_update",
        {"team_name": "Arsenal", "new_status": "Saka doubtful"},
        h1,
    )
    assert "Request 1" in r1
    assert (
        database.find_team(db_file, "Arsenal")["injury_note"] == "Full squad available"
    )

    h2 = [{"role": "user", "content": "Fix Chelsea form to WWWWW"}]
    r2 = tools.run(
        "request_form_correction",
        {"team_name": "Chelsea", "new_form": "WWWWW"},
        h2,
    )
    assert "Request 2" in r2
    assert database.find_team(db_file, "Chelsea")["recent_form"] == "WLWLW"

    h3 = [{"role": "user", "content": "Mark EPL102 as postponed"}]
    r3 = tools.run(
        "request_fixture_update",
        {"match_id": "EPL102", "new_status": "postponed"},
        h3,
    )
    assert "Request 3" in r3
    assert database.find_match(db_file, "EPL102")["status"] == "scheduled"


def test_check_request_uses_whole_word_matching(tmp_path):
    db_file, tools = make_tools(tmp_path)
    database.add_change_request(db_file, "fixture_update", "EPL101", "postponed")
    history = [{"role": "user", "content": "Check match EPL101 please"}]
    reply = tools.run("check_request", {"number": "1"}, history)
    assert "has not given that request number" in reply


def test_unknown_tool_is_blocked(tmp_path):
    _, tools = make_tools(tmp_path)
    reply = tools.run("place_bet", {}, [])
    assert reply == "There is no tool named place_bet."
