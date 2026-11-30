# tests/test_agent.py
import database
from agent import SupportChatbot
from fake_model import FakeModel
from tools import SamanthaaTools


class BrokenModel:
    def decide(self, messages, tool_list):
        raise RuntimeError("Ollama offline")


def make_tools(tmp_path):
    db_file = tmp_path / "test.db"
    database.create_tables(db_file)
    return SamanthaaTools(db_file)


def test_handoff_runs_before_model(tmp_path):
    model = FakeModel([{"type": "reply", "text": "Should not run"}])
    bot = SupportChatbot(model=model, tools=make_tools(tmp_path))
    reply = bot.reply("I want a refund immediately")
    assert "team member" in reply
    assert model.calls == 0


def test_agent_executes_tool_and_logs_tool_history(tmp_path):
    model = FakeModel(
        [
            {
                "type": "tool",
                "name": "look_up_order",
                "arguments": {"order_id": "S100"},
            },
            {"type": "reply", "text": "Order S100 has shipped."},
        ]
    )
    bot = SupportChatbot(model=model, tools=make_tools(tmp_path))
    reply = bot.reply("Where is order S100?")
    assert reply == "Order S100 has shipped."
    tool_entries = [m for m in bot.history if m["role"] == "tool"]
    assert len(tool_entries) == 1
    assert tool_entries[0]["content"] == "Order S100 is shipped."


def test_agent_returns_safe_fallback_when_model_fails(tmp_path):
    bot = SupportChatbot(model=BrokenModel(), tools=make_tools(tmp_path))
    reply = bot.reply("Where is S100?")
    assert "temporarily unavailable" in reply
