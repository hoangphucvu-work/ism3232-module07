# tests/test_agent.py
# Tests for agent.py using scripted models, so no Ollama is needed (Module 12).
# FakeModel replays decisions we wrote; KeywordModel is the real offline model.

import database
from agent import SupportChatbot
from fake_model import FakeModel
from fallback_model import FallbackModel
from keyword_model import KeywordModel
from main import build_chatbot
from ollama_model import OllamaModel
from settings import HANDOFF_REPLY, INSTRUCTIONS, MODEL_DOWN_REPLY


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
    assert bot.respond("Should I bet money on Arsenal?") == HANDOFF_REPLY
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


def test_ollama_model_returns_none_when_unreachable(monkeypatch):
    # Pretend the ollama package is missing: decide() must return None, not crash.
    import ollama_model

    monkeypatch.setattr(ollama_model, "chat", None)
    assert OllamaModel("any").decide(INSTRUCTIONS, [], []) is None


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
