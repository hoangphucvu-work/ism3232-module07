# evaluation.py
# Author: Hoang Phuc Vu
# Runs every case in cases.py RUNS times on the REAL model (Ollama) and prints
# a table of passes. Needs Ollama running:   python3 evaluation.py
# Tests never import this file (the autograder blocks ollama).

from agent import SupportChatbot
from cases import CASES, passed
from database import reset_database, team_names, waiting_requests
from keyword_model import KeywordModel
from ollama_model import OllamaModel
from settings import INSTRUCTIONS, MODEL_NAME
from tools import SamanthaaTools

EVAL_DB = "evaluation.db"
RUNS = 3


def model_is_running():
    """Return True if the course model answers a one-word question.

    SAMANTHAA's OllamaModel has decide() instead of reply(); decide() returns
    None when Ollama is not running or the model is not downloaded.
    """
    model = OllamaModel(MODEL_NAME)
    hello = [{"role": "user", "content": "hello"}]
    return model.decide("Answer in one word.", hello, []) is not None


def run_case(case):
    """Run one case RUNS times, each with a fresh database. Return how many passed."""
    passes = 0
    run = 0
    while run < RUNS:
        reset_database(EVAL_DB)
        tools = SamanthaaTools(EVAL_DB)
        # The same set-up as main.py and the app with Ollama on: the real model
        # answers, and the keyword rules plan the lookups they understand.
        rules = KeywordModel(team_names(EVAL_DB), EVAL_DB)
        bot = SupportChatbot(
            "SAMANTHAA", INSTRUCTIONS, tools, OllamaModel(MODEL_NAME), rules=rules
        )
        for message in case["messages"]:
            bot.respond(message)
        if passed(case, bot.history, len(waiting_requests(EVAL_DB))):
            passes += 1
        run += 1
    return passes


if model_is_running():
    print(f"{'case':<20}passes")
    total = 0
    for case in CASES:
        passes = run_case(case)
        total += passes
        print(f"{case['name']:<20}{passes}/{RUNS}")
    print(f"{'total':<20}{total}/{RUNS * len(CASES)}")
else:
    print("The course model did not answer. Is Ollama running?")
    print(
        f"Start it with: ollama serve    Download the model with: ollama pull {MODEL_NAME}"
    )
