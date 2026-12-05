# app.py
# Author: Hoang Phuc Vu
# Streamlit web page for SAMANTHAA (ISM3232 Module 15).
# Run it with:   streamlit run app.py
#
# How Streamlit works (the one idea to remember): every time someone clicks a
# button or sends a message, Streamlit runs this WHOLE script again from the
# top. Anything that must survive a rerun (the chatbot and its history, the
# staff login) is kept in st.session_state.
#
# This file stays "thin": it only draws the page and calls functions that
# already exist and are tested (app_helpers.py, database.py, agent.py,
# tools.py, predict_match.py). There is no prediction or SQL logic in here.

import streamlit as st

import database
from app_helpers import (
    check_passcode,
    db_path,
    make_chatbot,
    make_model,
    request_counts,
    staff_decision,
    to_markdown,
    visible_messages,
)
from settings import SEASON

DB = db_path()

# Build the tables and load the CSVs at the very top, so it runs on every
# rerun (it is safe to repeat: IF NOT EXISTS + INSERT OR IGNORE).
database.setup_database(DB)

st.set_page_config(page_title="SAMANTHAA", page_icon="⚽")
st.title("⚽ SAMANTHAA")
st.caption(
    "English Premier League match predictor - proof of concept using "
    f"{SEASON} season CSV data only (20 clubs, 380 matches)."
)

# ---------------------------------------------------------------------------
# Sidebar: model choice
# ---------------------------------------------------------------------------
use_ollama = st.sidebar.toggle(
    "Try Ollama (local AI model)",
    value=False,
    help="Off = offline keyword rules. On = ask Ollama first, and fall back to "
    "the keyword rules automatically if Ollama is not running.",
)
if use_ollama:
    st.sidebar.caption("Using Ollama with the offline rules as a backup.")
else:
    st.sidebar.caption("Using the offline keyword model (no AI needed).")

# Create the chatbot ONCE per browser session; reruns reuse it (and its history).
if "bot" not in st.session_state:
    st.session_state.bot = make_chatbot(DB, use_ollama)
bot = st.session_state.bot
bot.model = make_model(DB, use_ollama)  # the toggle can change between reruns

if st.sidebar.button("Clear chat"):
    st.session_state.bot = make_chatbot(DB, use_ollama)
    st.rerun()

chat_tab, staff_tab = st.tabs(["Chat", "Staff"])

# ---------------------------------------------------------------------------
# Chat tab: the same SupportChatbot as the CLI (same rules and guardrails)
# ---------------------------------------------------------------------------
with chat_tab:
    st.write(
        "Type two teams, like **Arsenal vs Chelsea**, for Team A win / Draw / "
        "Team B win probabilities. You can also type one team for its stats, "
        "**list teams**, or **note Arsenal: your note** to send a note to staff."
    )
    # Draw the conversation so far (tool entries are hidden from the user).
    for message in visible_messages(bot.history):
        with st.chat_message(message["role"]):
            st.markdown(to_markdown(message["content"]))

    user_message = st.chat_input("Ask SAMANTHAA, e.g. Arsenal vs Chelsea")
    if user_message:
        bot.respond(user_message)  # handoff rules -> model -> checked tools
        st.rerun()  # redraw so the new messages appear in order

# ---------------------------------------------------------------------------
# Staff tab: approve or reject the note requests filed by the chatbot
# ---------------------------------------------------------------------------
with staff_tab:
    st.subheader("Staff approval queue")
    st.info(
        "**What is the note tool?** `request_team_note` is the capstone's "
        "required human-approval change tool. When a user asks to add an "
        "analyst note to a team, the chatbot can only *file* a request here. "
        "Nothing changes until a staff member approves it. Approved notes are "
        "shown with a team's stats, but they **never affect predictions**, "
        f"which use only {SEASON} season match data."
    )

    if not st.session_state.get("staff_ok", False):
        # Simple passcode gate. A form sends the passcode only when the button
        # is clicked, instead of on every keystroke.
        with st.form("staff_login"):
            typed = st.text_input("Staff passcode", type="password", key="passcode")
            if st.form_submit_button("Unlock"):
                if check_passcode(typed):
                    st.session_state.staff_ok = True
                    st.rerun()
                else:
                    st.error("Wrong passcode.")
        st.caption(
            "Proof-of-concept default passcode: see README.md. Set the "
            "SAMANTHAA_STAFF_PASSCODE environment variable to use your own."
        )
    else:
        # A message saved before the last rerun (e.g. "Request 1 approved.").
        if "notice" in st.session_state:
            st.success(st.session_state.pop("notice"))

        counts = request_counts(DB)
        waiting_col, approved_col, rejected_col = st.columns(3)
        waiting_col.metric("Waiting", counts["waiting"])
        approved_col.metric("Approved", counts["approved"])
        rejected_col.metric("Rejected", counts["rejected"])

        st.markdown("#### Pending requests")
        waiting = database.waiting_requests(DB)
        if not waiting:
            st.write("No requests are waiting.")
        for request in waiting:
            number = request["number"]
            with st.container(border=True):
                st.markdown(
                    f"**Request {number}** · **{request['team_name']}** · "
                    f"status: {request['status']} · created: {request['created_at']}"
                )
                st.markdown(f"Note: {to_markdown(request['new_note'])}")
                approve_col, reject_col = st.columns(2)
                # Each button needs its own key, or Streamlit cannot tell them apart.
                if approve_col.button("Approve", key=f"approve{number}"):
                    st.session_state.notice = staff_decision(DB, number, approve=True)
                    st.rerun()
                if reject_col.button("Reject", key=f"reject{number}"):
                    st.session_state.notice = staff_decision(DB, number, approve=False)
                    st.rerun()

        st.markdown("#### History (approved and rejected)")
        history = database.decided_requests(DB)
        if history:
            st.dataframe(history, hide_index=True, width="stretch")
        else:
            st.write("No decisions yet.")

        if st.button("Lock staff tab"):
            st.session_state.staff_ok = False
            st.rerun()
