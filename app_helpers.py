# app_helpers.py
# Author: Hoang Phuc Vu
# Small helper functions used by the Streamlit app (app.py).
#
# Why a separate file? Module 15 keeps app.py "thin": it only DRAWS things and
# calls functions. Every decision lives in plain Python functions like these,
# which do NOT import streamlit, so pytest can test them on any laptop, even
# when Streamlit or Ollama is not installed.

import hmac
import os

import database
from agent import SupportChatbot
from fallback_model import FallbackModel
from keyword_model import KeywordModel
from ollama_model import OllamaModel
from settings import DB_FILE, INSTRUCTIONS, MODEL_NAME, STATS, staff_passcode
from tools import SamanthaaTools

# Lets tests (or a second copy of the app) use a different database file
# without editing settings.py:   SAMANTHAA_DB=/tmp/test.db streamlit run app.py
DB_ENV = "SAMANTHAA_DB"


def db_path():
    """Return the database file the app should use (env override, else settings)."""
    return os.environ.get(DB_ENV, "").strip() or str(DB_FILE)


def make_model(db_file, use_ollama):
    """Return the model for the chatbot.

    use_ollama=False -> KeywordModel only (offline, the default)
    use_ollama=True  -> FallbackModel(Ollama, KeywordModel): Ollama answers if it
                        is running; if not, the keyword rules answer instead,
                        so the app keeps working with no Ollama at all.
    """
    keyword_model = KeywordModel(database.team_names(db_file), db_file)
    if use_ollama:
        return FallbackModel(OllamaModel(MODEL_NAME), keyword_model)
    return keyword_model


def make_chatbot(db_file, use_ollama=False):
    """Build the same SupportChatbot the CLI uses (same tools, rules and guardrails)."""
    tools = SamanthaaTools(db_file)
    model = make_model(db_file, use_ollama)
    # With Ollama on, the keyword rules plan the lookups they understand.
    rules = KeywordModel(database.team_names(db_file), db_file) if use_ollama else None
    return SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model, rules=rules)


def visible_messages(history):
    """Return the chat messages a user should see (tool entries are hidden).

    Tool results stay in the bot's history so the model can read them, but the
    user only sees the assistant's final reply, exactly like the CLI.
    """
    return [m for m in history if m["role"] in ("user", "assistant")]


def to_markdown(text):
    """Make chatbot text display correctly in st.markdown.

    - "$" is escaped, because Streamlit treats $...$ as a math formula.
    - Single newlines become Markdown line breaks ("two spaces + newline"),
      so the per-metric breakdown keeps one line per metric.
    - Table lines (starting with "|") are left alone and get a blank line
      around them, so stats tables render as real tables.
    """
    lines = str(text).replace("$", "\\$").split("\n")
    out = []
    for i, line in enumerate(lines):
        is_table = line.lstrip().startswith("|")
        was_table = i > 0 and lines[i - 1].lstrip().startswith("|")
        if is_table != was_table and i > 0:
            out.append("\n\n")  # a table needs a blank line before and after it
        elif i > 0:
            # Inside a table rows are joined with a plain newline; elsewhere
            # "two spaces + newline" keeps each line on its own row.
            out.append("\n" if is_table else "  \n")
        out.append(line)
    return "".join(out)


def check_passcode(typed):
    """Return True if typed matches the staff passcode.

    hmac.compare_digest compares in constant time, a good habit for anything
    password-like (it does not leak how many characters were right).
    """
    if not isinstance(typed, str) or typed == "":
        return False
    return hmac.compare_digest(typed.encode("utf-8"), staff_passcode().encode("utf-8"))


def request_counts(db_file):
    """Return {"waiting": n, "approved": n, "rejected": n} for the Staff tab metrics."""
    counts = {"waiting": 0, "approved": 0, "rejected": 0}
    for row in database.status_report(db_file):
        counts[row["status"]] = row["request_count"]
    return counts


def staff_decision(db_file, number, approve):
    """Approve or reject one request with the existing database functions.

    Returns the message from database.py, e.g. "Request 1 approved."
    """
    if approve:
        return database.approve_request(db_file, number)
    return database.reject_request(db_file, number)


def describe_request(request):
    """Return one line for the Staff tab saying what a request asks for.

    note        -> "Note for Arsenal: Saka is fit"
    team_alias  -> "New nickname for Arsenal: 'the arteta boys'"
    stat_alias  -> "New word for attack rating: 'firepower'"
    """
    kind = request.get("kind") or "note"
    word = request["new_note"]
    if kind == "team_alias":
        return f"New nickname for {request['team_name']}: '{word}'"
    if kind == "stat_alias":
        return f"New word for {STATS[request['stat']]['phrase']}: '{word}'"
    return f"Note for {request['team_name']}: {word}"


def describe_alias(alias):
    """Return one line for an approved alias, e.g. "'firepower' means attack rating"."""
    if alias["kind"] == "stat":
        return f"'{alias['alias']}' means {STATS[alias['target']]['phrase']}"
    return f"'{alias['alias']}' means {alias['target']}"


def handoff_counts(db_file):
    """Return {"open": n, "answered": n, "closed": n} for the Staff tab metrics."""
    counts = {"open": 0, "answered": 0, "closed": 0}
    for row in database.handoff_report(db_file):
        counts[row["status"]] = row["handoff_count"]
    return counts


def describe_handoff(handoff):
    """Return one line saying why a question was passed to a human."""
    if handoff["reason"] == "handoff_word":
        return f"Handoff word: '{handoff['trigger_word']}'"
    return "The chatbot could not finish the answer"


def deliver_staff_replies(bot, db_file):
    """Add staff replies to this chat's handoffs to the conversation, once each.

    Called on every Streamlit rerun, so the customer sees the reply in the chat
    without typing "check handoff N". Returns how many replies were added.
    """
    added = 0
    for number in bot.tools.chat_handoffs(bot.history):
        handoff = database.find_handoff(db_file, number)
        if handoff is None or handoff["status"] != "answered":
            continue
        text = f"Staff reply to handoff {number}: {handoff['staff_reply']}"
        already = any(
            m["role"] == "assistant" and m["content"] == text for m in bot.history
        )
        if not already:
            bot.history.append({"role": "assistant", "content": text})
            added += 1
    return added
