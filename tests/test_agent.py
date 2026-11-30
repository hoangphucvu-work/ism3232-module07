# tests/test_agent.py

import database
from agent import SupportAgent
from fake_model import FakeModel
from keyword_model import KeywordModel
from tools import SamanthaaTools


class BrokenModel:
    def decide(self, messages, tool_list):
        raise RuntimeError("Ollama offline")


def make_tools(tmp_path):
    db_file = tmp_path / "test.db"
    database.create_tables(db_file)
    return SamanthaaTools(db_file)


def test_betting_handoff_runs_before_model(tmp_path):
    model = FakeModel([{"type": "reply", "text": "Should not run"}])
    bot = SupportAgent(model=model, tools=make_tools(tmp_path))
    reply = bot.reply("Should I bet money on Arsenal to win?")
    assert "human agent" in reply
    assert model.calls == 0


def test_agent_executes_prediction_tool_and_logs_history(tmp_path):
    model = FakeModel(
        [
            {
                "type": "tool",
                "name": "predict_match",
                "arguments": {"home_team": "Chelsea", "away_team": "Liverpool"},
            },
            {
                "type": "reply",
                "text": (
                    "Liverpool look favored away at 46.0% Away Win, 26.0% Draw, "
                    "and 28.0% Home Win. Probabilities are estimates, not guarantees."
                ),
            },
        ]
    )
    bot = SupportAgent(model=model, tools=make_tools(tmp_path))
    reply = bot.reply("Can you predict Chelsea vs Liverpool?")
    assert "46.0%" in reply
    tool_entries = [m for m in bot.history if m["role"] == "tool"]
    assert len(tool_entries) == 1
    assert "Away Win 46.0%" in tool_entries[0]["content"]


def test_keyword_model_looks_up_epl_match_id(tmp_path):
    bot = SupportAgent(model=KeywordModel(), tools=make_tools(tmp_path))
    reply = bot.reply("Tell me about EPL100")
    assert "Chelsea (Home) vs Liverpool (Away)" in reply
    assert "Away Win 46.0%" in reply


def test_agent_returns_safe_fallback_when_model_fails(tmp_path):
    bot = SupportAgent(model=BrokenModel(), tools=make_tools(tmp_path))
    reply = bot.reply("Check EPL100")
    assert "temporarily unavailable" in reply
