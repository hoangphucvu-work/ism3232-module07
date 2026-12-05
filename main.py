# main.py
# Author: Hoang Phuc Vu
# Terminal chat for SAMANTHAA. Run it with:   python main.py
#
# What happens at start-up:
#   1. Build the SQLite database from data/standings.csv and data/fixtures.csv.
#   2. Create the toolbox and the model.
#        default:     FallbackModel(Ollama, KeywordModel) - Ollama if it is
#                     running, otherwise the offline keyword rules
#        --offline:   KeywordModel only (never contacts Ollama)
#   3. Loop: read a message, let the chatbot respond, print the reply.
# Type 'quit' or 'exit' (or press Ctrl+D) to stop.

import sys

import database
from agent import SupportChatbot
from fallback_model import FallbackModel
from keyword_model import KeywordModel
from ollama_model import OllamaModel
from settings import DB_FILE, INSTRUCTIONS, MODEL_NAME
from tools import SamanthaaTools


def build_chatbot(db_file=DB_FILE, offline=False):
    """Create the database, tools and model, and return a ready chatbot."""
    database.setup_database(db_file)
    tools = SamanthaaTools(db_file)
    keyword_model = KeywordModel(database.team_names(db_file))

    ollama = OllamaModel(MODEL_NAME)
    if offline or not ollama.is_available():
        model = keyword_model
    else:
        model = FallbackModel(ollama, keyword_model)

    return SupportChatbot("SAMANTHAA", INSTRUCTIONS, tools, model)


def main(argv=None):
    """Start the terminal chat loop."""
    argv = sys.argv[1:] if argv is None else argv
    bot = build_chatbot(offline="--offline" in argv)

    print("SAMANTHAA - English Premier League match predictor (last season's data).")
    print(
        f"Loaded {len(database.all_teams(DB_FILE))} teams and "
        f"{len(database.all_fixtures(DB_FILE))} matches."
    )
    print(
        "Try: 'Arsenal vs Chelsea', 'Liverpool', or 'list teams'. Type 'quit' to exit."
    )

    while True:
        try:
            user_text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):  # Ctrl+D / Ctrl+C ends the chat cleanly
            print()
            break
        if user_text.lower() in {"quit", "exit"}:
            break
        if user_text == "":
            continue
        print(f"{bot.name}: {bot.respond(user_text)}")
    print("Goodbye!")


if __name__ == "__main__":
    main()
