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
    deliver_staff_replies,
    describe_alias,
    describe_handoff,
    describe_request,
    handoff_counts,
    make_chatbot,
    make_model,
    request_counts,
    staff_decision,
    to_markdown,
    visible_messages,
)
from settings import SEASON

DB = db_path()
STAFF_REPLY_POLL_SECONDS = 5  # how often the chat checks for staff replies

# Build the tables and load the CSVs at the very top, so it runs on every
# rerun (it is safe to repeat: IF NOT EXISTS + INSERT OR IGNORE).
database.setup_database(DB)

st.set_page_config(page_title="SAMANTHAA", page_icon="⚽👨‍💻")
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
        "**list teams**, or **note Arsenal: your note** to send a note to staff. "
        "To suggest a new team nickname or stat word, type **suggestion: type "
        "the suggestion**. Staff must approve it before it works. For now, the chatbot does not "
        "account for forms, injuries, H2H records, or other factors apart from "
        "Goals For, Goals Against, and Points. We do not encourage betting nor guarantee any predictions. "
    )
    # Staff may have answered one of this chat's handoffs since the last rerun.
    deliver_staff_replies(bot, DB)

    # Staff usually answer from ANOTHER browser session, and this session only
    # reruns when the customer clicks or types. So this small fragment reruns
    # by itself every few seconds; if a staff reply has arrived, it reruns the
    # whole page so the reply appears in the chat without the customer typing.
    @st.fragment(run_every=STAFF_REPLY_POLL_SECONDS)
    def watch_for_staff_replies():
        if deliver_staff_replies(bot, DB) > 0:
            st.rerun(scope="app")

    watch_for_staff_replies()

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
        f"which use only {SEASON} season match data.\n\n"
        "Customers can also suggest a **new nickname** for a team or a **new "
        "word for a stat**. Once approved, SAMANTHAA understands that word in "
        "questions. It never changes any numbers."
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
        st.caption("Staff only. Ask the project owner for the passcode.")
    else:
        # A message saved before the last rerun (e.g. "Request 1 approved.").
        if "notice" in st.session_state:
            st.success(st.session_state.pop("notice"))

        st.markdown("#### Handoffs to a human")
        st.caption(
            "Questions the chatbot passed to staff: betting or financial "
            "questions, or questions it could not finish. Your reply appears in "
            "the customer's chat, and they can also type 'check handoff N'."
        )
        h_counts = handoff_counts(DB)
        open_col, answered_col, closed_col = st.columns(3)
        open_col.metric("Open", h_counts["open"])
        answered_col.metric("Answered", h_counts["answered"])
        closed_col.metric("Closed", h_counts["closed"])
        handoffs = database.open_handoffs(DB)
        if not handoffs:
            st.write("No open handoffs.")
        for handoff in handoffs:
            number = handoff["number"]
            with st.container(border=True):
                st.markdown(
                    f"**Handoff {number}** · {describe_handoff(handoff)} · "
                    f"created: {handoff['created_at']}"
                )
                st.markdown(f"Customer: {to_markdown(handoff['message'])}")
                reply = st.text_area(
                    "Your reply to the customer", key=f"handoff_reply{number}"
                )
                reply_col, close_col = st.columns(2)
                if reply_col.button("Send reply", key=f"handoff_send{number}"):
                    if reply.strip() == "":
                        st.error("Write a reply first.")
                    else:
                        st.session_state.notice = database.answer_handoff(
                            DB, number, reply
                        )
                        st.rerun()
                if close_col.button(
                    "Close without reply", key=f"handoff_close{number}"
                ):
                    st.session_state.notice = database.close_handoff(DB, number)
                    st.rerun()
        answered = database.decided_handoffs(DB)
        if answered:
            with st.expander("Handoff history (answered and closed)"):
                st.dataframe(answered, hide_index=True, width="stretch")

        st.markdown("#### Change requests")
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
                    f"**Request {number}** · status: {request['status']} · "
                    f"created: {request['created_at']}"
                )
                st.markdown(to_markdown(describe_request(request)))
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

        st.markdown("#### Approved nicknames and stat words")
        aliases = database.all_aliases(DB)
        if not aliases:
            st.write("None approved yet.")
        for alias in aliases:
            text_col, remove_col = st.columns([4, 1])
            text_col.write(describe_alias(alias))
            if remove_col.button("Remove", key=f"remove_{alias['alias']}"):
                st.session_state.notice = database.remove_alias(DB, alias["alias"])
                st.rerun()

        if st.button("Lock staff tab"):
            st.session_state.staff_ok = False
            st.rerun()
