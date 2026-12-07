# tests/test_tools.py
# Tests for tools.py: the tools themselves and the guardrails in run(),
# the single checked door that every model request must pass through.

import database


def said(text):
    """Build a one-message history in which the user typed text."""
    return [{"role": "user", "content": text}]


def test_tool_list_has_twelve_tools(tools):
    names = [tool.__name__ for tool in tools.tool_list()]
    assert names == [
        "predict_match",
        "get_team_stats",
        "list_teams",
        "request_team_note",
        "check_request",
        "rank_teams",
        "compare_stats",
        "compare_teams",
        "best_team",
        "suggest_team_nickname",
        "suggest_stat_synonym",
        "check_handoff",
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
    assert "only covers the 2025-26 English Premier League season's 20 clubs" in reply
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
    # Per 90 by default: rates are 2-decimal %, other numbers 3 decimals.
    assert "Arsenal in the 2025-26 season (per 90): 38 played." in reply
    assert "Points per game 2.237, Win rate 68.42%" in reply
    assert "Goals conceded per 90 0.711" in reply


def test_get_team_stats_totals_only_when_asked(tools):
    reply = tools.run(
        "get_team_stats",
        {"team_name": "Arsenal", "total": True},
        said("Arsenal totals"),
    )
    assert "Points 85, Wins 26, Draws 7, Losses 5" in reply
    assert "xGA 33.134" in reply
    assert "per 90" not in reply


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


# ---------------------------------------------------------------- stats tools


def test_rank_teams_defaults_to_top_five_per_90(tools):
    reply = tools.run(
        "rank_teams",
        {"stat": "goals conceded", "order": "most"},
        said("teams with the most goals conceded"),
    )
    assert "| 1 | Burnley | 1.974 |" in reply
    assert "| 5 | Leeds | 1.474 |" in reply
    assert "Want more? Try 'top 10 most goals conceded'." in reply


def test_rank_teams_rejects_bad_arguments(tools):
    history = said("top teams")
    assert "I don't have 'shots'" in tools.run("rank_teams", {"stat": "shots"}, history)
    assert "limit must be" in tools.run(
        "rank_teams", {"stat": "points", "limit": 0}, history
    )
    assert "order must be" in tools.run(
        "rank_teams", {"stat": "points", "order": "sideways"}, history
    )


def test_compare_stats_one_team(tools):
    reply = tools.run(
        "compare_stats",
        {"stat": "goals_against", "other_stat": "xga", "team_name": "Arsenal"},
        said("Arsenal goals conceded vs xGA"),
    )
    assert "Goals conceded per 90 0.711 vs xGA/90 0.872" in reply
    assert "-0.161" in reply


def test_compare_stats_guardrails(tools):
    history = said("Arsenal goals vs xG")
    # The model may not add a team the user never named.
    assert "has not named Chelsea" in tools.run(
        "compare_stats",
        {"stat": "goals_for", "other_stat": "xg", "team_name": "Chelsea"},
        history,
    )
    assert "same stat" in tools.run(
        "compare_stats", {"stat": "xg", "other_stat": "xG"}, history
    )
    assert "measured differently" in tools.run(
        "compare_stats", {"stat": "won", "other_stat": "goals_for"}, history
    )


def test_compare_teams_requires_named_teams(tools):
    reply = tools.run(
        "compare_teams",
        {"teams": "Arsenal, Chelsea", "stat": "goals_against"},
        said("Arsenal vs Chelsea goals conceded"),
    )
    assert "Better goals conceded per 90: Arsenal (lower is better)." in reply
    assert "has not named Liverpool" in tools.run(
        "compare_teams", {"teams": "Arsenal, Liverpool"}, said("Arsenal stats")
    )


def test_best_team_of_two_uses_the_prediction(tools):
    reply = tools.run(
        "best_team",
        {"teams": "Chelsea, Arsenal"},
        said("Is Chelsea better than Arsenal?"),
    )
    assert reply.startswith("Arsenal are the better team")
    assert "FINAL: Chelsea win 23.98% | Draw 26.46% | Arsenal win 49.55%" in reply


def test_best_team_overall_shows_top_three_tables(tools):
    reply = tools.run("best_team", {}, said("who is the best team?"))
    assert reply.count("| 3 |") == 3  # attack, defence and net rating tables
    assert "Best team overall (highest net rating): Arsenal." in reply


def test_sql_in_a_note_and_a_request_number_is_just_text(db_file, tools):
    note = "'); DROP TABLE teams;--"
    reply = tools.run(
        "request_team_note",
        {"team_name": "Arsenal", "note": note},
        said(f"note Arsenal: {note}"),
    )
    assert "Request 1 was sent to staff" in reply
    assert database.find_request(db_file, 1)["new_note"] == note  # stored as text
    assert len(database.all_teams(db_file)) == 20  # nothing was dropped
    reply = tools.run(
        "check_request",
        {"number": "1; DROP TABLE teams;--"},
        said("check request 1; DROP TABLE teams;--"),
    )
    assert "Request numbers look like 1." in reply
    assert len(database.all_teams(db_file)) == 20


def test_route_turns_a_two_stat_question_into_compare_stats(tools):
    history = said("How many goals did Arsenal concede compared to their xGA?")
    name, arguments = tools.route("get_team_stats", {"team_name": "Arsenal"}, history)
    assert name == "compare_stats"
    assert arguments["stat"] == "goals_against" and arguments["other_stat"] == "xga"
    assert "-0.161" in tools.run(name, arguments, history)
    # Ordinary requests are left alone.
    assert tools.route("get_team_stats", {"team_name": "Arsenal"}, said("Arsenal")) == (
        "get_team_stats",
        {"team_name": "Arsenal"},
    )
    assert tools.route("list_teams", {}, history) == ("list_teams", {})


def test_route_uses_totals_for_how_many_points(tools):
    history = said("How many points did Arsenal get?")
    name, arguments = tools.route("get_team_stats", {"team_name": "Arsenal"}, history)
    assert (name, arguments) == (
        "get_team_stats",
        {"team_name": "Arsenal", "total": True},
    )
    assert "Points 85" in tools.run(name, arguments, history)
