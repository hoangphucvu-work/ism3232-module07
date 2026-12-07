# tests/test_handoffs.py
# Tests for handoffs: a question passed to a human is saved for staff, staff
# can reply or close it, and only the customer who asked can read the reply.

import app_helpers
import database
from agent import SupportChatbot
from fake_model import FakeModel
from keyword_model import KeywordModel
from settings import HANDOFF_REPLY, INSTRUCTIONS, TOO_MANY_ROUNDS_REPLY


def keyword_bot(db_file, tools):
    rules = KeywordModel(database.team_names(db_file), db_file)
    return SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, rules)


class LoopingModel:
    """A model that keeps asking for tools forever."""

    def decide(self, instructions, history, tools):
        return {"tool": "list_teams", "arguments": {}}


# ---------------------------------------------------------------- database


def test_a_handoff_starts_open(db_file):
    number = database.add_handoff(db_file, "Should I bet?", "handoff_word", "bet")
    handoff = database.find_handoff(db_file, number)
    assert handoff["status"] == "open"
    assert handoff["trigger_word"] == "bet"
    assert database.open_handoffs(db_file) == [handoff]


def test_staff_can_answer_a_handoff_once(db_file):
    number = database.add_handoff(db_file, "Should I bet?", "handoff_word", "bet")
    assert database.answer_handoff(db_file, number, "  ") == "Write a reply first."
    assert database.answer_handoff(db_file, number, "We don't give tips.") == (
        "Reply sent for handoff 1."
    )
    handoff = database.find_handoff(db_file, number)
    assert handoff["status"] == "answered"
    assert handoff["staff_reply"] == "We don't give tips."
    assert handoff["decided_at"] is not None
    assert database.answer_handoff(db_file, number, "again") == (
        "Handoff 1 is already answered."
    )
    assert database.close_handoff(db_file, number) == "Handoff 1 is already answered."


def test_staff_can_close_a_handoff(db_file):
    number = database.add_handoff(db_file, "spam", "handoff_word", "odds")
    assert database.close_handoff(db_file, number) == "Handoff 1 closed."
    assert database.open_handoffs(db_file) == []
    assert database.decided_handoffs(db_file)[0]["status"] == "closed"


def test_missing_handoffs(db_file):
    assert database.answer_handoff(db_file, 9, "hi") == "There is no handoff 9."
    assert database.close_handoff(db_file, 9) == "There is no handoff 9."


def test_reset_database_forgets_handoffs(db_file):
    database.add_handoff(db_file, "Should I bet?", "handoff_word", "bet")
    database.reset_database(db_file)
    assert database.open_handoffs(db_file) == []


def test_handoff_counts(db_file):
    for _ in range(3):
        database.add_handoff(db_file, "Should I bet?", "handoff_word", "bet")
    database.answer_handoff(db_file, 1, "No tips.")
    database.close_handoff(db_file, 2)
    assert app_helpers.handoff_counts(db_file) == {
        "open": 1,
        "answered": 1,
        "closed": 1,
    }


# ---------------------------------------------------------------- the chatbot


def test_a_handoff_word_saves_the_question_for_staff(db_file, tools):
    model = FakeModel([{"text": "Should not run"}])
    bot = SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model)
    reply = bot.respond("Should I bet on Arsenal this weekend?")
    assert reply == HANDOFF_REPLY + (
        " Your handoff number is 1. A staff member will reply; type "
        "'check handoff 1' to see it."
    )
    assert model.calls == 0
    handoff = database.find_handoff(db_file, 1)
    assert handoff["message"] == "Should I bet on Arsenal this weekend?"
    assert handoff["reason"] == "handoff_word"
    assert handoff["trigger_word"] == "bet"


def test_a_question_the_bot_cannot_finish_is_saved_too(db_file, tools):
    bot = SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, LoopingModel())
    reply = bot.respond("Tell me everything")
    assert reply.startswith(TOO_MANY_ROUNDS_REPLY)
    assert "Your handoff number is 1." in reply
    assert database.find_handoff(db_file, 1)["reason"] == "too_many_rounds"


def test_the_customer_reads_the_staff_reply(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("What are the odds for Arsenal?")
    assert bot.respond("check handoff 1") == (
        "Handoff 1 is still waiting for a staff member."
    )
    database.answer_handoff(db_file, 1, "We don't give betting odds, sorry.")
    assert bot.respond("any reply to handoff #1?") == (
        "Staff reply to handoff 1: We don't give betting odds, sorry."
    )


def test_a_closed_handoff_says_so(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("Should I bet?")
    database.close_handoff(db_file, 1)
    assert bot.respond("check handoff 1") == (
        "Handoff 1 was closed by staff without a reply."
    )


def test_another_customers_handoff_stays_private(db_file, tools):
    first = keyword_bot(db_file, tools)
    first.respond("Should I bet on Arsenal?")
    database.answer_handoff(db_file, 1, "Private answer for customer one.")
    second = keyword_bot(db_file, tools)
    reply = second.respond("check handoff 1")
    assert reply == "There is no handoff 1 in this chat."
    assert "Private" not in reply


def test_the_model_cannot_check_a_number_the_user_never_typed(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("Should I bet?")
    reply = tools.run("check_handoff", {"number": "1"}, bot.history)
    assert reply == "The user has not given that handoff number. Ask them for it."


def test_the_model_cannot_file_a_handoff(tools):
    names = [tool.__name__ for tool in tools.tool_list()]
    assert "file_handoff" not in names


# ---------------------------------------------------------------- Streamlit chat


def test_staff_replies_appear_in_the_chat_once(db_file, tools):
    bot = keyword_bot(db_file, tools)
    bot.respond("Should I bet on Arsenal?")
    assert app_helpers.deliver_staff_replies(bot, db_file) == 0  # not answered yet
    database.answer_handoff(db_file, 1, "No betting tips, sorry.")
    assert app_helpers.deliver_staff_replies(bot, db_file) == 1
    assert app_helpers.deliver_staff_replies(bot, db_file) == 0  # only once
    assert bot.history[-1] == {
        "role": "assistant",
        "content": "Staff reply to handoff 1: No betting tips, sorry.",
    }


def test_staff_tab_describes_why_it_was_handed_off(db_file):
    database.add_handoff(db_file, "Should I bet?", "handoff_word", "bet")
    database.add_handoff(db_file, "Tell me everything", "too_many_rounds")
    lines = [app_helpers.describe_handoff(h) for h in database.open_handoffs(db_file)]
    assert lines == [
        "Handoff word: 'bet'",
        "The chatbot could not finish the answer",
    ]
