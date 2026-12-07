# tests/test_suggestions.py
# Tests for customer suggestions: new team nicknames and new words for stats.
# A customer can only SUGGEST a word; it is understood only after staff approve
# it, and it never changes any numbers.

import sqlite3

import pytest

import app_helpers
import database
import team_stats
from agent import SupportChatbot
from keyword_model import KeywordModel
from settings import INSTRUCTIONS
from team_names import find_teams_in_text, resolve_team_name

TEAMS = ["Arsenal", "Chelsea", "Tottenham"]


def said(text):
    """Build a one-message history in which the user typed text."""
    return [{"role": "user", "content": text}]


def keyword_bot(db_file, tools):
    rules = KeywordModel(database.team_names(db_file), db_file)
    return SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, rules)


def waiting_words(db_file):
    return [r["new_note"] for r in database.waiting_requests(db_file)]


# ---------------------------------------------------------------- pure lookups


def test_approved_nicknames_are_understood_but_built_ins_win():
    extra = {"the arteta boys": "Arsenal", "spurs": "Chelsea"}
    assert resolve_team_name("The Arteta Boys", TEAMS, extra) == "Arsenal"
    assert resolve_team_name("spurs", TEAMS, extra) == "Tottenham"  # built-in wins
    assert find_teams_in_text("the arteta boys vs chelsea", TEAMS, extra) == [
        "Arsenal",
        "Chelsea",
    ]
    assert resolve_team_name("the arteta boys", TEAMS) is None  # not approved


def test_approved_stat_words_are_understood_but_built_ins_win():
    extra = {"firepower": "attack_rating", "xg": "points"}
    assert team_stats.resolve_stat("firepower", extra) == "attack_rating"
    assert team_stats.resolve_stat("xg", extra) == "xg"  # built-in wins
    assert team_stats.find_stats_in_text("top 3 firepower", extra) == ["attack_rating"]
    assert team_stats.resolve_stat("firepower") is None  # not approved


# ---------------------------------------------------------------- database


def test_alias_request_waits_and_changes_nothing(db_file):
    number = database.add_alias_request(
        db_file, "team_alias", "Arsenal", "the arteta boys"
    )
    request = database.find_request(db_file, number)
    assert request["kind"] == "team_alias"
    assert request["status"] == "waiting"
    assert database.approved_aliases(db_file, "team") == {}


def test_alias_request_refuses_unknown_team_stat_or_kind(db_file):
    with pytest.raises(ValueError):
        database.add_alias_request(db_file, "team_alias", "Barcelona", "barca")
    with pytest.raises(ValueError):
        database.add_alias_request(db_file, "stat_alias", "shots", "pops")
    with pytest.raises(ValueError):
        database.add_alias_request(db_file, "points", "Arsenal", "x")


def test_approving_adds_the_alias_once(db_file):
    team = database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    stat = database.add_alias_request(
        db_file, "stat_alias", "attack_rating", "firepower"
    )
    assert database.approve_request(db_file, team) == f"Request {team} approved."
    assert database.approve_request(db_file, stat) == f"Request {stat} approved."
    assert database.approved_aliases(db_file, "team") == {"gooners": "Arsenal"}
    assert database.approved_aliases(db_file, "stat") == {"firepower": "attack_rating"}
    assert database.find_team(db_file, "Arsenal")["analyst_note"] == ""
    assert "already approved" in database.approve_request(db_file, team)


def test_a_word_already_approved_cannot_be_approved_again(db_file):
    first = database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    second = database.add_alias_request(db_file, "team_alias", "Chelsea", "gooners")
    database.approve_request(db_file, first)
    reply = database.approve_request(db_file, second)
    assert "already means Arsenal" in reply
    assert database.find_request(db_file, second)["status"] == "waiting"


def test_rejecting_adds_nothing_and_staff_can_remove(db_file):
    first = database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    database.reject_request(db_file, first)
    assert database.all_aliases(db_file) == []
    second = database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    database.approve_request(db_file, second)
    assert database.remove_alias(db_file, "gooners") == "'gooners' removed."
    assert database.all_aliases(db_file) == []
    assert "not an approved" in database.remove_alias(db_file, "gooners")


def test_reset_database_forgets_approved_aliases(db_file):
    number = database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    database.approve_request(db_file, number)
    database.reset_database(db_file)
    assert database.all_aliases(db_file) == []
    assert database.all_requests(db_file) == []


def test_an_older_database_keeps_its_requests(tmp_path):
    # Build a full database, then swap in the old notes-only table.
    path = tmp_path / "old.db"
    database.setup_database(path)
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE aliases")
    conn.execute("DROP TABLE change_requests")
    conn.execute(
        "CREATE TABLE change_requests (number INTEGER PRIMARY KEY AUTOINCREMENT, "
        "team_name TEXT NOT NULL, new_note TEXT NOT NULL, "
        "status TEXT NOT NULL DEFAULT 'waiting', created_at TIMESTAMP)"
    )
    conn.execute(
        "INSERT INTO change_requests (team_name, new_note) VALUES ('Arsenal', 'hi')"
    )
    conn.commit()
    conn.close()
    database.setup_database(path)
    request = database.find_request(path, 1)
    assert request["kind"] == "note"
    assert request["new_note"] == "hi"
    assert database.add_alias_request(path, "team_alias", "Arsenal", "gooners") == 2


# ---------------------------------------------------------------- the checked door


def test_suggest_nickname_files_a_waiting_request(tools, db_file):
    history = said("nickname Arsenal: the Arteta boys")
    reply = tools.run(
        "suggest_team_nickname",
        {"team_name": "Arsenal", "nickname": "the Arteta boys"},
        history,
    )
    assert reply == (
        "Request 1 was sent to staff. I will only understand 'the arteta boys' "
        "as Arsenal after staff approve it."
    )
    assert waiting_words(db_file) == ["the arteta boys"]


def test_suggest_stat_synonym_files_a_waiting_request(tools, db_file):
    reply = tools.run(
        "suggest_stat_synonym",
        {"stat": "attack", "synonym": "firepower"},
        said("synonym attack: firepower"),
    )
    assert "Request 1 was sent to staff" in reply
    assert database.find_request(db_file, 1)["stat"] == "attack_rating"


@pytest.mark.parametrize(
    "typed, nickname, error",
    [
        ("nickname Chelsea: gunners", "gunners", "'gunners' already means Arsenal."),
        ("nickname Arsenal: Chelsea", "Chelsea", "'chelsea' already means Chelsea."),
        ("nickname Arsenal: xg", "xg", "'xg' already means xG."),
        ("nickname Arsenal: the best", "the best", "too common"),
        ("nickname Arsenal: shots", "shots", "a stat I don't have"),
        ("nickname Arsenal: team 1", "team 1", "letters only"),
        ("nickname Arsenal: a b c d e", "a b c d e", "at most 4 words"),
        ("nickname Arsenal", "the Arteta boys", "has not given that nickname"),
        ("nickname Arsenal:", "", "nickname is missing"),
    ],
)
def test_bad_nicknames_are_refused(tools, db_file, typed, nickname, error):
    reply = tools.run(
        "suggest_team_nickname",
        {"team_name": "Arsenal" if "Chelsea:" not in typed else "Chelsea",
         "nickname": nickname},
        said(typed),
    )  # fmt: skip
    assert error in reply
    assert database.all_requests(db_file) == []


def test_a_word_waiting_for_staff_is_not_filed_twice(tools, db_file):
    history = said("nickname Arsenal: gooners")
    arguments = {"team_name": "Arsenal", "nickname": "gooners"}
    tools.run("suggest_team_nickname", arguments, history)
    reply = tools.run("suggest_team_nickname", arguments, history)
    assert reply == "'gooners' is already waiting for staff as request 1."
    assert len(database.all_requests(db_file)) == 1


def test_suggestion_for_a_team_or_stat_not_in_the_data(tools, db_file):
    team = tools.run(
        "suggest_team_nickname",
        {"team_name": "Real Madrid", "nickname": "los blancos"},
        said("nickname Real Madrid: los blancos"),
    )
    stat = tools.run(
        "suggest_stat_synonym",
        {"stat": "passing", "synonym": "tiki taka"},
        said("synonym passing: tiki taka"),
    )
    assert "Premier League" in team
    assert "I don't have 'passing'" in stat
    assert database.all_requests(db_file) == []


def test_check_request_describes_suggestions(tools, db_file):
    database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    database.add_alias_request(db_file, "stat_alias", "attack_rating", "firepower")
    one = tools.run("check_request", {"number": "1"}, said("check request 1"))
    two = tools.run("check_request", {"number": "2"}, said("check request 2"))
    assert one == "Request 1 (nickname 'gooners' for Arsenal) is waiting for staff."
    assert two == "Request 2 (the word 'firepower' for attack) is waiting for staff."


def test_approved_words_work_in_the_checked_door(tools, db_file):
    database.approve_request(
        db_file, database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    )
    database.approve_request(
        db_file,
        database.add_alias_request(db_file, "stat_alias", "attack_rating", "firepower"),
    )
    reply = tools.run(
        "predict_match",
        {"team_a": "gooners", "team_b": "Chelsea"},
        said("gooners vs Chelsea"),
    )
    assert "Arsenal win 49.55%" in reply
    ranking = tools.run("rank_teams", {"stat": "firepower"}, said("top firepower"))
    assert "best attack" in ranking


# ---------------------------------------------------------------- whole chatbot


def test_keyword_rules_file_both_kinds_of_suggestion(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("nickname Arsenal: the Arteta boys")
    bot.respond("Can you add 'firepower' as a synonym for attack?")
    bot.respond("'the north londoners' should be a nickname for Tottenham")
    assert waiting_words(db_file) == [
        "the arteta boys",
        "firepower",
        "the north londoners",
    ]


def test_the_general_suggestion_command(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("suggestion: the Arteta boys for Arsenal")
    bot.respond("Suggestion: firepower means attack")
    bot.respond("suggestion: 'toffees' = Everton")  # built-in already
    assert waiting_words(db_file) == ["the arteta boys", "firepower"]
    assert "already means Everton" in bot.history[-1]["content"]


def test_a_suggestion_that_cannot_be_read_explains_the_command(db_file, tools):
    bot = keyword_bot(db_file, tools)
    unread = bot.respond("suggestion: please add more stats")
    unknown = bot.respond("suggestion: los blancos for Real Madrid")
    assert "suggestion: the Arteta boys for Arsenal" in unread
    assert "couldn't find a Premier League club or a stat called 'Real Madrid'" in (
        unknown
    )
    assert database.all_requests(db_file) == []


def test_help_shows_the_general_suggestion_command(db_file, tools):
    reply = keyword_bot(db_file, tools).respond("hi")
    assert "'suggestion: type the suggestion'" in reply
    assert "nickname Arsenal" not in reply


def test_rules_step_aside_for_suggestions_they_cannot_read(db_file):
    rules = KeywordModel(database.team_names(db_file), db_file)
    decision = rules.decide("", said("People call Arsenal the Arteta boys"), [])
    assert "tool" in decision  # still a stats lookup: no suggestion words
    decision = rules.decide("", said("Please understand that nickname too"), [])
    assert "tool" not in decision
    assert not decision.get("certain")  # so the real model gets to decide


def test_a_suggestion_only_works_after_staff_approve_it(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("nickname Arsenal: the Arteta boys")
    before = bot.respond("the Arteta boys vs Chelsea")
    assert "could not find 'the Arteta boys'" in before

    database.approve_request(db_file, 1)
    after = bot.respond("the Arteta boys vs Chelsea")  # same chat, no restart
    assert "FINAL: Arsenal win 49.55%" in after


def test_staff_tab_descriptions(db_file):
    database.add_change_request(db_file, "Arsenal", "Saka is fit")
    database.add_alias_request(db_file, "team_alias", "Arsenal", "gooners")
    database.add_alias_request(db_file, "stat_alias", "attack_rating", "firepower")
    lines = [
        app_helpers.describe_request(r) for r in database.waiting_requests(db_file)
    ]
    assert lines == [
        "Note for Arsenal: Saka is fit",
        "New nickname for Arsenal: 'gooners'",
        "New word for attack: 'firepower'",
    ]
    database.approve_request(db_file, 3)
    alias = database.all_aliases(db_file)[0]
    assert app_helpers.describe_alias(alias) == "'firepower' means attack"
