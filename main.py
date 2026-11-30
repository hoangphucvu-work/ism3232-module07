# main.py
# Hoang Phuc Vu

import database
from agent import SupportAgent
from keyword_model import KeywordModel
from ollama_model import OllamaModel
from settings import DB_FILE, MODEL_NAME
from tools import SamanthaaTools


def main():
    """Initialize the SQLite database and start a terminal chat session."""
    database.create_tables(DB_FILE)
    tools = SamanthaaTools(DB_FILE)

    # Swap OllamaModel(MODEL_NAME) to KeywordModel() if Ollama is not running locally.
    model = OllamaModel(MODEL_NAME)
    _ = KeywordModel  # Keep import ready for offline fallback

    bot = SupportAgent(model=model, tools=tools)
    print("SAMANTHAA Coffee Support — type 'quit' to exit.")
    print(f"Loaded {len(database.all_orders(DB_FILE))} orders from {DB_FILE}.")

    while True:
        user_text = input("You: ").strip()
        if user_text.lower() in {"quit", "exit"}:
            break
        if user_text == "":
            continue
        print("SAMANTHAA:", bot.reply(user_text))


if __name__ == "__main__":
    main()
