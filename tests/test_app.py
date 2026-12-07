# tests/test_app.py
# Tests for the Streamlit layer:
#   1. app_helpers.py and the staff approval flow - plain Python, no Streamlit needed.
#   2. A smoke test of app.py with streamlit.testing.v1.AppTest - skipped
#      automatically if Streamlit is not installed (e.g. on an autograder).

from pathlib import Path

import pytest

import app_helpers
import database
from fallback_model import FallbackModel
from keyword_model import KeywordModel
from settings import DEFAULT_STAFF_PASSCODE, HANDOFF_REPLY, STAFF_PASSCODE_ENV

# app.py lives one folder up from this tests/ folder.
APP_FILE = str(Path(__file__).resolve().parent.parent / "app.py")

# ---------------------------------------------------------------- helpers


def test_passcode_uses_documented_default(monkeypatch):
    monkeypatch.delenv(STAFF_PASSCODE_ENV, raising=False)
    assert app_helpers.check_passcode(DEFAULT_STAFF_PASSCODE)
    assert not app_helpers.check_passcode("wrong")
    assert not app_helpers.check_passcode("")
    assert not app_helpers.check_passcode(None)


def test_passcode_env_var_overrides_default(monkeypatch):
    monkeypatch.setenv(STAFF_PASSCODE_ENV, "my-own-code")
    assert app_helpers.check_passcode("my-own-code")
    assert not app_helpers.check_passcode(DEFAULT_STAFF_PASSCODE)


def test_db_path_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv(app_helpers.DB_ENV, str(tmp_path / "x.db"))
    assert app_helpers.db_path() == str(tmp_path / "x.db")
    monkeypatch.delenv(app_helpers.DB_ENV)
    assert app_helpers.db_path().endswith("samanthaa.db")


def test_make_model_offline_and_ollama(db_file):
    assert isinstance(app_helpers.make_model(db_file, use_ollama=False), KeywordModel)
    assert isinstance(app_helpers.make_model(db_file, use_ollama=True), FallbackModel)


class SilentModel:
    """Stands in for Ollama when it is off: it never answers (returns None)."""

    def __init__(self, model_name=None):
        self.model_name = model_name

    def decide(self, instructions, history, tools):
        return None


def test_ollama_toggle_still_works_without_ollama(db_file, monkeypatch):
    # Pretend Ollama is off: the fallback keyword model must answer.
    # (No test loads the Ollama module; we swap the class app_helpers uses.)
    monkeypatch.setattr(app_helpers, "OllamaModel", SilentModel)
    bot = app_helpers.make_chatbot(db_file, use_ollama=True)
    assert "FINAL: Arsenal win 49.55%" in bot.respond("Arsenal vs Chelsea")


def test_web_chatbot_has_same_guardrails_as_cli(db_file):
    bot = app_helpers.make_chatbot(db_file)
    assert bot.respond("Should I bet on Arsenal?").startswith(HANDOFF_REPLY)
    assert "could not find 'Barcelona'" in bot.respond("Arsenal vs Barcelona")


def test_visible_messages_hides_tool_entries(db_file):
    bot = app_helpers.make_chatbot(db_file)
    bot.respond("Arsenal vs Chelsea")
    roles = [m["role"] for m in app_helpers.visible_messages(bot.history)]
    assert roles == ["user", "assistant"]
    assert any(m["role"] == "tool" for m in bot.history)


def test_to_markdown_escapes_dollars_and_keeps_lines():
    assert app_helpers.to_markdown("costs $5\nnext") == "costs \\$5  \nnext"


def test_to_markdown_keeps_tables_intact():
    text = "Top 2:\n| Team | Points |\n|---|---:|\n| Arsenal | 85 |\nWant more?"
    assert app_helpers.to_markdown(text) == (
        "Top 2:\n\n| Team | Points |\n|---|---:|\n| Arsenal | 85 |\n\nWant more?"
    )


# ---------------------------------------------------------------- staff flow


def test_staff_flow_file_approve_and_history(db_file):
    bot = app_helpers.make_chatbot(db_file)
    assert "Request 1 was sent to staff" in bot.respond("note Arsenal: Saka is fit")
    assert app_helpers.request_counts(db_file) == {
        "waiting": 1,
        "approved": 0,
        "rejected": 0,
    }
    # Filing does not change the team; approving does, exactly once.
    assert database.find_team(db_file, "Arsenal")["analyst_note"] == ""
    assert app_helpers.staff_decision(db_file, 1, approve=True) == "Request 1 approved."
    assert database.find_team(db_file, "Arsenal")["analyst_note"] == "Saka is fit"
    assert app_helpers.staff_decision(db_file, 1, approve=False) == (
        "Request 1 is already approved."
    )
    history = database.decided_requests(db_file)
    assert [(r["number"], r["status"]) for r in history] == [(1, "approved")]


def test_staff_reject_leaves_team_unchanged(db_file):
    database.add_change_request(db_file, "Chelsea", "New manager")
    assert (
        app_helpers.staff_decision(db_file, 1, approve=False) == "Request 1 rejected."
    )
    assert database.find_team(db_file, "Chelsea")["analyst_note"] == ""
    assert app_helpers.request_counts(db_file)["rejected"] == 1


def test_approved_note_never_changes_predictions(db_file):
    import predict_match

    before = predict_match.predict_from_db(db_file, "Arsenal", "Chelsea")["final"]
    database.add_change_request(db_file, "Arsenal", "Whole squad injured")
    database.approve_request(db_file, 1)
    after = predict_match.predict_from_db(db_file, "Arsenal", "Chelsea")["final"]
    assert before == after


def test_all_requests_newest_first(db_file):
    database.add_change_request(db_file, "Arsenal", "a")
    database.add_change_request(db_file, "Chelsea", "b")
    assert [r["number"] for r in database.all_requests(db_file)] == [2, 1]


# ---------------------------------------------------------------- AppTest smoke test


@pytest.fixture
def app_test(monkeypatch, tmp_path):
    """Load app.py with AppTest against a temporary database."""
    testing = pytest.importorskip("streamlit.testing.v1")
    monkeypatch.setenv(app_helpers.DB_ENV, str(tmp_path / "app.db"))
    monkeypatch.delenv(STAFF_PASSCODE_ENV, raising=False)
    at = testing.AppTest.from_file(APP_FILE, default_timeout=30)
    at.run()
    return at


def test_app_loads_with_two_tabs(app_test):
    assert not app_test.exception
    assert [tab.label for tab in app_test.tabs] == ["Chat", "Staff"]


def test_app_chat_shows_prediction_breakdown(app_test):
    app_test.chat_input[0].set_value("Arsenal vs Chelsea").run()
    assert not app_test.exception
    text = " ".join(m.value for m in app_test.markdown)
    assert "Arsenal (Team A) vs Chelsea (Team B)" in text
    assert "Per-metric breakdown:" in text
    assert "FINAL: Arsenal win 49.55% | Draw 26.46% | Chelsea win 23.98%" in text


def test_app_staff_tab_login_and_approve(app_test):
    # File a request through the chat, then approve it in the Staff tab.
    app_test.chat_input[0].set_value("note Arsenal: Saka is fit").run()
    app_test.text_input(key="passcode").input("wrong")
    unlock = "FormSubmitter:staff_login-Unlock"  # Streamlit's key for the form button
    app_test.button(key=unlock).click().run()
    assert any("Wrong passcode" in e.value for e in app_test.error)

    app_test.text_input(key="passcode").input(DEFAULT_STAFF_PASSCODE)
    app_test.button(key=unlock).click().run()
    assert not app_test.exception
    assert any("Request 1" in m.value for m in app_test.markdown)

    app_test.button(key="approve1").click().run()
    assert any("Request 1 approved." in s.value for s in app_test.success)
    db_file = app_helpers.db_path()
    assert database.find_team(db_file, "Arsenal")["analyst_note"] == "Saka is fit"


def test_app_chat_shows_stats_table(app_test):
    app_test.chat_input[0].set_value("top 3 best defence").run()
    assert not app_test.exception
    text = " ".join(m.value for m in app_test.markdown)
    assert "| 1 | Arsenal | 0.711 | 0.872 | 0.775 |" in text
