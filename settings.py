# settings.py
# Author: Hoang Phuc Vu
# Course: ISM3232 Business Application Development (Modules 12-16 capstone)
#
# All of SAMANTHAA's configuration lives in this one file, so a student can
# change behavior (model name, cutoffs, weights, handoff words, instructions)
# without digging through the logic files. Every other module imports from here.

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# File locations
# ---------------------------------------------------------------------------
# PROJECT_DIR is the folder this file lives in. Building paths from it means the
# program works no matter which folder you launch it from (a common Module 2 bug).
PROJECT_DIR = Path(__file__).resolve().parent

DB_FILE = PROJECT_DIR / "samanthaa.db"  # SQLite database built from the CSVs
SCHEMA_FILE = PROJECT_DIR / "schema.sql"  # CREATE TABLE statements
STANDINGS_CSV = PROJECT_DIR / "data" / "standings.csv"  # final league table
FIXTURES_CSV = PROJECT_DIR / "data" / "fixtures.csv"  # all 380 match results

# ---------------------------------------------------------------------------
# Model settings
# ---------------------------------------------------------------------------
# The local Ollama model (Module 11). It is OPTIONAL: if Ollama is not installed
# or not running, main.py falls back to the offline KeywordModel.
MODEL_NAME = "granite4.1:3b"

# How many tool calls the agent may make for one user message before giving up.
# This stops a confused model from looping forever (a Module 12 guardrail).
MAX_TOOL_ROUNDS = 4

# ---------------------------------------------------------------------------
# Prediction method (agreed project settings - do not change casually)
# ---------------------------------------------------------------------------
# A per-match difference between -0.5 and +0.5 counts as a draw. ±0.5 was chosen
# after back-testing on all 380 matches (best log loss and accuracy, and a
# predicted draw rate close to the real 27.37%).
DRAW_CUTOFF = 0.5

# Weight of each metric in the final probability. They must add up to 1.0.
#   goals_for      = goals scored per match      (higher is better)
#   goals_against  = goals conceded per match    (LOWER is better)
#   xg             = expected goals per match    (higher is better)
#   xga            = expected goals against      (LOWER is better)
METRIC_WEIGHTS = {
    "goals_for": 0.30,
    "goals_against": 0.30,
    "xg": 0.20,
    "xga": 0.20,
}

# Metrics where a smaller number means a better team (defensive metrics).
# For these, the direction of the comparison is reversed.
LOWER_IS_BETTER = {"goals_against", "xga"}

# Friendly labels used when printing the per-metric breakdown.
METRIC_LABELS = {
    "goals_for": "Goals scored",
    "goals_against": "Goals conceded",
    "xg": "Expected goals (xG)",
    "xga": "Expected goals against (xGA)",
}

# ---------------------------------------------------------------------------
# Team name aliases
# ---------------------------------------------------------------------------
# Fans rarely type "Wolverhampton Wanderers". Each key is a nickname or short
# form (lower case); each value is the exact club name used in the CSV files.
# Only add aliases that point to ONE club (e.g. never "united" on its own).
TEAM_ALIASES = {
    "man city": "Manchester City",
    "city": "Manchester City",
    "man utd": "Manchester United",
    "man united": "Manchester United",
    "manchester utd": "Manchester United",
    "spurs": "Tottenham",
    "tottenham hotspur": "Tottenham",
    "wolves": "Wolverhampton Wanderers",
    "newcastle": "Newcastle United",
    "west ham united": "West Ham",
    "leeds united": "Leeds",
    "villa": "Aston Villa",
    "forest": "Nottingham Forest",
    "nottm forest": "Nottingham Forest",
    "palace": "Crystal Palace",
    "brighton and hove albion": "Brighton",
    "brighton & hove albion": "Brighton",
    "gunners": "Arsenal",
    "reds": "Liverpool",
    "blues": "Chelsea",
    "toffees": "Everton",
    "cherries": "Bournemouth",
    "afc bournemouth": "Bournemouth",
    "bees": "Brentford",
    "seagulls": "Brighton",
    "hammers": "West Ham",
    "magpies": "Newcastle United",
    "black cats": "Sunderland",
    "clarets": "Burnley",
    "cottagers": "Fulham",
    "eagles": "Crystal Palace",
}

# ---------------------------------------------------------------------------
# Streamlit Staff tab passcode (Module 15)
# ---------------------------------------------------------------------------
# The Staff tab can approve changes, so it sits behind a simple passcode.
# For a real deployment, set your own passcode in an environment variable
# BEFORE starting the app (it is read from there first):
#     export SAMANTHAA_STAFF_PASSCODE="choose-your-own"
# If the variable is not set, the documented proof-of-concept default below is
# used. It is NOT a secret - it is printed in the README on purpose. Never
# commit a real password to this file.
STAFF_PASSCODE_ENV = "SAMANTHAA_STAFF_PASSCODE"
DEFAULT_STAFF_PASSCODE = "staff-demo"


def staff_passcode():
    """Return the staff passcode: the environment variable if set, else the demo default."""
    return os.environ.get(STAFF_PASSCODE_ENV, "").strip() or DEFAULT_STAFF_PASSCODE


# ---------------------------------------------------------------------------
# Guardrails: words that must go to a human (Module 12 handoff rule)
# ---------------------------------------------------------------------------
# SAMANTHAA is a statistics tool, NOT a betting service. If any of these words
# or phrases appears (as whole words) the agent hands off BEFORE the model runs.
HANDOFF_WORDS = [
    "bet",
    "bets",
    "betting",
    "gamble",
    "gambling",
    "wager",
    "odds",
    "moneyline",
    "parlay",
    "sportsbook",
    "financial advice",
]

HANDOFF_REPLY = (
    "I can't help with betting, gambling, or financial advice, so I'm passing "
    "you to a human agent. Please don't share any personal, account, or "
    "payment information here."
)

# Shown when the model is unavailable or gives up.
MODEL_DOWN_REPLY = (
    "Sorry, my model is temporarily unavailable. Please try again in a moment."
)
TOO_MANY_ROUNDS_REPLY = (
    "Sorry, I couldn't finish that. I'm passing you to a human agent."
)

# ---------------------------------------------------------------------------
# Instructions (the "system prompt" sent to the model on every turn)
# ---------------------------------------------------------------------------
INSTRUCTIONS = (
    "You are SAMANTHAA, a friendly English Premier League match-prediction "
    "assistant. Your data covers only last season's 20 Premier League clubs "
    "and their 380 matches. "
    "When the user names two teams, call the predict_match tool right away "
    "with team_a as the first team they typed and team_b as the second. Do "
    "not ask follow-up questions and do not ask which team is home or away: "
    "home advantage is ignored. "
    "Report the result as Team A win, Draw, and Team B win in the order the "
    "user typed the teams, include the per-metric breakdown from the tool, and "
    "add that probabilities are estimates, not guarantees. "
    "Use get_team_stats for one team's numbers and list_teams to show the "
    "available clubs. If a team is not in the data, say the data only covers "
    "last season's Premier League clubs. "
    "If the user asks to add an analyst note to a team, use request_team_note "
    "and explain that nothing changes until staff approve it. "
    "Never give betting, gambling, or financial advice, and never ask for "
    "personal, account, or payment information. "
    "Only state facts that appear in these instructions or in tool results."
)
