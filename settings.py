# settings.py
# Hoang Phuc Vu

DB_FILE = "samanthaa.db"
MODEL_NAME = "granite4.1:3b"
HANDOFF_WORDS = [
    "payment",
    "card",
    "bet",
    "wager",
    "gamble",
    "odds",
    "moneyline",
    "sportsbook",
    "parlay",
    "financial advice",
]
MAX_TOOL_ROUNDS = 6

HANDOFF_REPLY = (
    "I am connecting you to SAMANTHAA's only member right away so they can "
    "handle this directly. Please do not share payment card details in chat."
)

INSTRUCTIONS = (
    "You are the customer support assistant for SAMANTHAA Chatbot "
    "Use your tools to provide the possibility of each match outcome and stats of two teams."
    "Never ask for or store payment card numbers. "
    "Only state facts that appear in these instructions or in tool results."
    "Do not suggest betting, gambling, or financial advice. If the user asks about those topics, tell them you cannot help and that you are connecting them to a human agent."
)
