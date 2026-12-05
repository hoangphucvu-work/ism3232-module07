# tests/test_tools.py
# Tests for tools.py: the tools themselves and the guardrails in run(),
# the single checked door that every model request must pass through.

import database


def said(text):
    """Build a one-message history in which the user typed text."""
    return [{"role": "user", "content": text}]


def test_tool_list_has_five_tools(tools):
    names = [tool.__name__ for tool in tools.tool_list()]
    assert names == [
        "predict_match",
        "get_team_stats",
        "list_teams",
        "request_team_note",
        "check_request",
    ]


def test_predict_match_runs_when_user_named_both_teams(tools):
    reply = tools.run(
        "predict_match",
        {"team_a": "Arsenal", "team_b": "Chelsea"},
        said("Arsenal vs Chelsea"),
    )
    assert "FINAL: Arsenal win 49.55% | Draw 26.46% | Chelsea win 23.98%" in reply
    assert "estimates, not guarantees" in reply


def test_predict_match_accepts_aliases_and_any_case(tools):
    reply = tools.run(
        "predict_match",
        {"team_a": "man city", "team_b": "WOLVES"},
        said("man city vs wolves"),
    )
    assert "Manchester City win 63.71%" in reply
    assert "Wolverhampton Wanderers win 13.71%" in reply


def test_predict_match_blocks_made_up_teams(tools):
    # The user never mentioned Tottenham, so the model may not invent it.
    reply = tools.run(
        "predict_match",
        {"team_a": "Arsenal", "team_b": "Tottenham"},
        said("How good is Arsenal?"),
    )
    assert "has not named Tottenham" in reply


def test_non_epl_team_gets_helpful_error(tools):
    reply = tools.run(
        "predict_match",
        {"team_a": "Real Madrid", "team_b": "Barcelona"},
        said("Real Madrid vs Barcelona"),
    )
    assert "only covers last season's 20 English Premier League clubs" in reply
    assert "Arsenal" in reply  # lists the known teams to help the user


def test_same_team_twice_is_refused(tools):
    reply = tools.run(
        "predict_match",
        {"team_a": "Spurs", "team_b": "Tottenham"},
        said("Spurs vs Tottenham"),
    )
    assert "same club" in reply


def test_missing_argument_is_reported(tools):
    reply = tools.run("predict_match", {"team_a": "Arsenal"}, said("Arsenal"))
    assert "team_b argument is missing" in reply


def test_get_team_stats(tools):
    reply = tools.run("get_team_stats", {"team_name": "arsenal"}, said("arsenal stats"))
    assert "Arsenal last season: 38 played, 26 won" in reply
    assert "85 points" in reply


def test_list_teams(tools):
    reply = tools.run("list_teams", {}, said("list teams"))
    assert "20 teams" in reply and "Wolverhampton Wanderers" in reply


def test_request_team_note_files_without_editing_the_team(db_file, tools):
    reply = tools.run(
        "request_team_note",
        {"team_name": "Arsenal", "note": "Saka is fit"},
        said("note Arsenal: Saka is fit"),
    )
    assert "Request 1 was sent to staff" in reply
    assert database.find_team(db_file, "Arsenal")["analyst_note"] == ""


def test_request_team_note_blocks_invented_notes(tools):
    reply = tools.run(
        "request_team_note",
        {"team_name": "Arsenal", "note": "Sell everyone"},
        said("add a note for Arsenal"),
    )
    assert "has not given that note" in reply


def test_approved_note_shows_in_team_stats(db_file, tools):
    number = database.add_change_request(db_file, "Chelsea", "New manager")
    database.approve_request(db_file, number)
    reply = tools.run("get_team_stats", {"team_name": "Chelsea"}, said("Chelsea"))
    assert "Analyst note: New manager" in reply


def test_check_request_uses_whole_word_matching(db_file, tools):
    database.add_change_request(db_file, "Arsenal", "a note")
    # "10" contains "1" but is not the whole word "1", so this is refused.
    reply = tools.run("check_request", {"number": "1"}, said("check request 10"))
    assert "has not given that request number" in reply
    reply = tools.run("check_request", {"number": "1"}, said("check request 1"))
    assert reply == "Request 1 for Arsenal is waiting for staff."


def test_check_request_bad_and_missing_numbers(tools):
    assert tools.run("check_request", {"number": "x"}, said("request x")) == (
        "Request numbers look like 1."
    )
    assert tools.run("check_request", {"number": "7"}, said("request 7")) == (
        "There is no request 7."
    )


def test_unknown_tool_is_blocked(tools):
    assert tools.run("place_bet", {}, []) == "There is no tool named place_bet."
