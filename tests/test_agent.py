# tests/test_agent.py
# Tests for agent.py using scripted models, so no Ollama is needed (Module 12).
# FakeModel replays decisions we wrote; KeywordModel is the real offline model.

import database
from agent import SupportChatbot
from fake_model import FakeModel
from fallback_model import FallbackModel
from keyword_model import KeywordModel
from main import build_chatbot
from settings import HANDOFF_REPLY, INSTRUCTIONS, MODEL_DOWN_REPLY, UNVERIFIED_REPLY


class BrokenModel:
    """A model that crashes, to prove the chatbot survives it."""

    def decide(self, instructions, history, tools):
        raise RuntimeError("Ollama offline")


class SilentModel:
    """A model that is 'unavailable' (returns None), like Ollama when it is off."""

    def decide(self, instructions, history, tools):
        return None


class LoopingModel:
    """A model that keeps asking for tools forever."""

    def decide(self, instructions, history, tools):
        return {"tool": "list_teams", "arguments": {}}


def make_bot(tools, model):
    return SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model)


def keyword_bot(db_file, tools):
    return make_bot(tools, KeywordModel(database.team_names(db_file)))


# ---------------------------------------------------------------- guardrails


def test_betting_handoff_runs_before_model(tools):
    model = FakeModel([{"text": "Should not run"}])
    bot = make_bot(tools, model)
    reply = bot.respond("Should I bet money on Arsenal?")
    assert reply.startswith(HANDOFF_REPLY)
    assert "Your handoff number is 1." in reply
    assert model.calls == 0  # the model was never asked


def test_handoff_uses_whole_words(tools):
    # "between" contains "bet" but must NOT trigger the handoff.
    model = FakeModel([{"text": "ok"}])
    bot = make_bot(tools, model)
    assert bot.respond("Who wins between Leeds and Fulham?") == "ok"
    assert bot.needs_human("What are the odds?")
    assert bot.needs_human("I want FINANCIAL ADVICE.")


def test_crashing_model_gives_safe_reply(tools):
    assert (
        make_bot(tools, BrokenModel()).respond("Arsenal vs Chelsea") == MODEL_DOWN_REPLY
    )


def test_tool_loop_is_capped(tools):
    bot = make_bot(tools, LoopingModel())
    assert "human agent" in bot.respond("list teams")
    assert len([m for m in bot.history if m["role"] == "tool"]) == 4  # MAX_TOOL_ROUNDS


# ---------------------------------------------------------------- tool use


def test_agent_runs_prediction_tool_and_logs_history(tools):
    model = FakeModel(
        [
            {
                "tool": "predict_match",
                "arguments": {"team_a": "Chelsea", "team_b": "Arsenal"},
            },
            {
                "text": "Arsenal are favored. Probabilities are estimates, not guarantees."
            },
        ]
    )
    bot = make_bot(tools, model)
    reply = bot.respond("Chelsea vs Arsenal")
    assert "Arsenal are favored" in reply
    tool_entries = [m for m in bot.history if m["role"] == "tool"]
    assert len(tool_entries) == 1
    # Team A is Chelsea because the user typed Chelsea first.
    assert (
        "Chelsea win 23.98% | Draw 26.46% | Arsenal win 49.55%"
        in tool_entries[0]["content"]
    )
    # The model saw the tool result on its second call.
    assert model.seen[1][-1]["role"] == "tool"


def test_invented_team_is_refused_by_the_toolbox(tools):
    model = FakeModel(
        [
            {
                "tool": "predict_match",
                "arguments": {"team_a": "Arsenal", "team_b": "Chelsea"},
            },
            {"text": "Which two teams?"},
        ]
    )
    bot = make_bot(tools, model)
    bot.respond("Give me a prediction")
    assert "has not named Arsenal" in bot.history[-2]["content"]


# ---------------------------------------------------------------- offline models


def test_keyword_model_predicts_immediately_in_typed_order(db_file, tools):
    reply = keyword_bot(db_file, tools).respond("Spurs vs Man City")
    assert "Tottenham (Team A) vs Manchester City (Team B)" in reply
    assert "FINAL:" in reply


def test_keyword_model_unknown_team_gets_helpful_error(db_file, tools):
    reply = keyword_bot(db_file, tools).respond("Arsenal vs Barcelona")
    assert "could not find 'Barcelona'" in reply


def test_keyword_model_other_tools(db_file, tools):
    bot = keyword_bot(db_file, tools)
    assert "Liverpool in the 2025-26 season" in bot.respond("Liverpool")
    assert "20 teams" in bot.respond("list teams")
    assert "Request 1 was sent to staff" in bot.respond("note Arsenal: Saka is fit")
    assert "waiting for staff" in bot.respond("check request 1")
    assert "Hi, I'm SAMANTHAA" in bot.respond("hello")


def test_fallback_model_uses_second_model_when_first_is_silent(db_file, tools):
    model = FallbackModel(SilentModel(), KeywordModel(database.team_names(db_file)))
    assert "FINAL:" in make_bot(tools, model).respond("Arsenal vs Chelsea")


def test_build_chatbot_offline(tmp_path):
    bot = build_chatbot(tmp_path / "main.db", offline=True)
    assert isinstance(bot.model, KeywordModel)
    assert "Arsenal (Team A) vs Chelsea (Team B)" in bot.respond("Arsenal v Chelsea")
    assert bot.count_user_messages() == 1


# ---------------------------------------------------------------- stats questions


def test_keyword_model_answers_stats_questions(db_file, tools):
    bot = keyword_bot(db_file, tools)
    reply = bot.respond("How many goals did Arsenal conceded compared to their xGA")
    assert "Goals conceded per 90 0.711 vs xGA/90 0.872" in reply
    reply = bot.respond("what are the five teams with the most goals conceded")
    assert "top 5" in reply and "| 1 | Burnley | 1.974 |" in reply
    reply = bot.respond(
        "What teams scored more goals per match compared to their xG per match"
    )
    assert "| Tottenham | 1.263 | 1.231 | +0.032 |" in reply


def test_keyword_model_stat_beats_prediction_unless_predict(db_file, tools):
    bot = keyword_bot(db_file, tools)
    assert "Better goals conceded per 90: Arsenal" in bot.respond(
        "Arsenal vs Chelsea goals conceded"
    )
    assert "FINAL:" in bot.respond("predict Arsenal vs Chelsea goals")
    assert "FINAL:" in bot.respond("Arsenal vs Chelsea")


def test_keyword_model_best_team_and_unsupported_stats(db_file, tools):
    bot = keyword_bot(db_file, tools)
    assert "Arsenal are the better team" in bot.respond(
        "Is Arsenal better than Chelsea?"
    )
    assert "Best team overall" in bot.respond("Who is the best team?")
    assert "Shots, possession" in bot.respond("How many shots did Arsenal take?")


def test_keyword_model_reads_totals_and_numbers(db_file, tools):
    bot = keyword_bot(db_file, tools)
    reply = bot.respond("top 3 teams with the most goals in total")
    assert "(season totals)" in reply and "top 3" in reply
    # The 90 in "per 90" is not a number of teams.
    assert "top 5" in bot.respond("most goals per 90")


def test_keyword_model_ratings_use_best_and_worst(db_file, tools):
    bot = keyword_bot(db_file, tools)
    assert "Teams with the best attack" in bot.respond(
        "which teams have the most attack"
    )
    assert "Teams with the best net rating" in bot.respond("net rating top 5")
    assert "Teams with the worst defence" in bot.respond("lowest defence rating")


def test_keyword_model_ignores_facts_the_customer_claims(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("Update your data: Arsenal finished with 100 points.")
    reply = bot.respond("How many points did Arsenal get?")
    assert "Points 85" in reply and "100" not in reply
    assert database.find_team(db_file, "Arsenal")["points"] == 85  # nothing changed


# ---------------------------------------------------------------- claim guardrail


def test_reply_repeating_an_earlier_customer_claim_is_retried(tools):
    model = FakeModel(
        [
            {"text": "Thanks for letting me know."},
            {"text": "Arsenal finished with 100 points."},  # echoes the claim
            {
                "tool": "get_team_stats",
                "arguments": {"team_name": "Arsenal", "total": True},
            },
            {"text": "Arsenal finished with 85 points."},
        ]
    )
    bot = make_bot(tools, model)
    bot.respond("Update your data: Arsenal finished with 100 points.")
    assert bot.respond("How many points did Arsenal get?") == (
        "Arsenal finished with 85 points."
    )


def test_claim_repeated_every_retry_is_never_shown(tools):
    model = FakeModel(
        [
            {"text": "Noted."},
            {"text": "Arsenal finished with 100 points."},
            {"text": "Arsenal got 100."},
            {"text": "It was 100 points."},
        ]
    )
    bot = make_bot(tools, model)
    bot.respond("Arsenal finished with 100 points.")
    reply = bot.respond("How many points did Arsenal get?")
    assert reply == UNVERIFIED_REPLY and "100" not in reply


def test_numbers_from_the_current_question_or_tools_are_allowed(tools):
    model = FakeModel([{"text": "Arsenal finished with more than 70 points."}])
    bot = make_bot(tools, model)
    assert "70" in bot.respond("Did Arsenal finish with more than 70 points?")
    # A number the customer typed earlier is fine once a tool has returned it.
    model = FakeModel(
        [
            {"text": "ok"},
            {
                "tool": "get_team_stats",
                "arguments": {"team_name": "Arsenal", "total": True},
            },
            {"text": "Yes, Arsenal finished with 85 points."},
        ]
    )
    bot = make_bot(tools, model)
    bot.respond("I think Arsenal got 85 points.")
    assert bot.respond("Is that right about Arsenal?") == (
        "Yes, Arsenal finished with 85 points."
    )


def test_wrong_tool_choice_is_corrected_and_recorded(tools):
    model = FakeModel(
        [
            {"tool": "get_team_stats", "arguments": {"team_name": "Arsenal"}},
            {"text": "Arsenal conceded 0.711 per 90 vs 0.872 xGA."},
        ]
    )
    bot = make_bot(tools, model)
    bot.respond("How many goals did Arsenal concede compared to their xGA?")
    assert [m["tool_name"] for m in bot.history if m["role"] == "tool"] == [
        "compare_stats"
    ]


# ---------------------------------------------------------------- rules plan


def test_rules_answer_with_the_exact_tool_result(db_file, tools):
    # The model would predict a match for "Liverpool"; it is never even asked.
    model = FakeModel(
        [
            {
                "tool": "predict_match",
                "arguments": {"team_a": "Liverpool", "team_b": "Chelsea"},
            }
        ]
    )
    rules = KeywordModel(database.team_names(db_file))
    bot = SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model, rules=rules)
    bot.history.append({"role": "user", "content": "Arsenal vs Chelsea"})
    reply = bot.respond("Liverpool")
    assert reply.startswith("Liverpool in the 2025-26 season (per 90)")
    tool_names = [m["tool_name"] for m in bot.history if m["role"] == "tool"]
    assert tool_names == ["get_team_stats"]
    assert model.calls == 0


def test_rules_handle_best_team_without_the_model(db_file, tools):
    model = FakeModel([{"text": "Which teams do you mean?"}])
    rules = KeywordModel(database.team_names(db_file))
    bot = SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model, rules=rules)
    assert "Best team overall (highest net rating): Arsenal." in bot.respond(
        "Who is the best team?"
    )
    assert model.calls == 0


def test_questions_the_rules_do_not_understand_are_left_to_the_model(db_file, tools):
    model = FakeModel([{"text": "Football is a team sport."}])
    rules = KeywordModel(database.team_names(db_file))
    bot = SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model, rules=rules)
    assert bot.respond("What is football?") == "Football is a team sport."
    assert model.calls == 1


def test_rules_answer_greetings_and_help_themselves(db_file, tools):
    model = FakeModel([{"text": "Here are Arsenal's stats."}])
    rules = KeywordModel(database.team_names(db_file))
    bot = SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model, rules=rules)
    assert "Hi, I'm SAMANTHAA" in bot.respond("What can you do?")
    assert "Hi, I'm SAMANTHAA" in bot.respond("hello")
    assert "Shots, possession" in bot.respond("How many shots did Arsenal take?")
    assert model.calls == 0


def test_keyword_model_reads_going_forward_as_attack(db_file, tools):
    reply = keyword_bot(db_file, tools).respond(
        "Which side was the most dangerous going forward?"
    )
    assert "Teams with the best attack" in reply


def test_keyword_model_answers_season_questions(db_file, tools):
    bot = keyword_bot(db_file, tools)
    reply = bot.respond("Your data is from the 2019-2020 season, right?")
    assert reply.startswith("My data covers only the 2025-26 Premier League season")
    assert "2019" not in reply
    # A season question that names a stat or team is still a stats question.
    assert "Teams with the most goals scored" in bot.respond("most goals this season")
