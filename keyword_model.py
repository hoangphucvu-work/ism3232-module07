# keyword_model.py
# Author: Hoang Phuc Vu
# Offline rule-based model for laptops without Ollama (no AI needed).
#
# It has the same decide(instructions, history, tools) method as OllamaModel and
# FakeModel, so the chatbot cannot tell them apart. It returns either
#   {"text": "..."}                     -> a final answer, or
#   {"tool": name, "arguments": {...}}  -> a tool request (checked by tools.run)

import re

from settings import (
    DEFAULT_TABLE_LIMIT,
    SEASON,
    SUPPORTED_STATS_TEXT,
    UNSUPPORTED_STAT_WORDS,
)
from team_names import find_teams_in_text
from team_stats import find_stats_in_text

HELP_TEXT = (
    "Hi, I'm SAMANTHAA, your Premier League match-prediction assistant. "
    "Type two teams like 'Arsenal vs Chelsea' for a prediction, one team like "
    "'Liverpool' for its stats, 'top 5 most goals conceded', 'Arsenal goals "
    "conceded vs xGA', 'teams that scored more goals than their xG', 'who is "
    "the best team?', 'list teams', 'note Arsenal: Saka is fit' to ask staff "
    "to add a note, or 'check request 1'."
)

# Questions about which season or year the data is from.
SEASON_TEXT = (
    f"My data covers only the {SEASON} Premier League season (20 clubs and "
    "380 matches). I have no data for any other season."
)
YEAR = re.compile(r"\b(19|20)\d\d\b")

# Greetings and help questions, answered with HELP_TEXT.
GREETING_WORDS = {"hi", "hello", "hey", "hiya", "howdy", "help"}
HELP_PHRASES = (
    "what can you do",
    "what do you do",
    "how do i use",
    "how does this work",
)

# Word groups used to read stats questions.
BEST_WORDS = {"best", "strongest", "better", "stronger"}
WORST_WORDS = {"worst", "weakest", "worse", "weaker"}
FEWEST_WORDS = {"fewest", "least", "lowest", "bottom", "fewer", "less", "lower"}
MORE_WORDS = {
    "more",
    "higher",
    "greater",
    "over",
    "above",
    "outperformed",
    "outscored",
    "exceeded",
}
TOTAL_WORDS = {"total", "totals", "overall total"}
RATINGS = {"attack_rating", "defence_rating", "net_rating"}
NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "fifteen": 15,
    "twenty": 20,
}
# "top 10", "best three", "5 teams", "five clubs" (but never the 90 in "per 90")
LIMIT = re.compile(
    r"\b(?:top|bottom|best|worst|first|last)\s+(\d+|[a-z]+)\b"
    r"|\b(\d+|[a-z]+)\s+(?:teams|clubs|sides)\b",
    re.IGNORECASE,
)

# "Arsenal vs Chelsea", "Arsenal v Chelsea", "Arsenal versus Chelsea", ...
VERSUS = re.compile(r"\s+(?:vs\.?|v\.?|versus|against)\s+", re.IGNORECASE)
# "note Arsenal: Saka is fit"
NOTE = re.compile(
    r"^\s*(?:add\s+)?note\s+(?:for\s+|on\s+)?(.+?)\s*:\s*(.+?)\s*$", re.IGNORECASE
)
# "check request 1", "status of request #2"
REQUEST = re.compile(r"\brequest\s*#?\s*(\d+)\b", re.IGNORECASE)


class KeywordModel:
    """Pick a tool (or a friendly reply) with simple keyword rules."""

    def __init__(self, team_names):
        """Store the exact club names the database knows about."""
        self.team_names = list(team_names)

    def decide(self, instructions, history, tools):
        """Return the next decision for the chatbot based on the conversation."""
        # After a tool has run, show its result to the user as the answer.
        if history and history[-1]["role"] == "tool":
            return {"text": history[-1]["content"]}

        text = self.last_user_message(history)
        words = {word.strip("?.!,;:'\"").lower() for word in text.split()}

        note = NOTE.match(text)
        if note:
            return self.tool(
                "request_team_note", team_name=note.group(1), note=note.group(2)
            )

        request = REQUEST.search(text)
        if request and ("check" in words or "status" in words):
            return self.tool("check_request", number=request.group(1))

        teams = find_teams_in_text(text, self.team_names)
        stats = find_stats_in_text(text)
        total = bool(words & TOTAL_WORDS)
        # "How many points did Arsenal get?" asks for the season total.
        if "how many" in text.lower() and stats == ["points"]:
            total = True

        # "predict ..." always means a match prediction.
        if "predict" in words or "prediction" in words:
            pair = self.find_pair(text)
            if pair:
                return self.tool("predict_match", team_a=pair[0], team_b=pair[1])

        # Stats that are not in the data (shots, possession, home/away...).
        if words & set(UNSUPPORTED_STAT_WORDS) and (stats or len(teams) < 2):
            return {"text": SUPPORTED_STATS_TEXT, "certain": True}

        if stats:
            return self.stats_decision(text, words, stats, teams, total)

        if "list" in words and ("teams" in words or "clubs" in words):
            return self.tool("list_teams")

        # "Who is the best team?", "Is Arsenal better than Chelsea?"
        if words & BEST_WORDS and (len(teams) != 1):
            return self.tool("best_team", teams=", ".join(teams))

        pair = self.find_pair(text)
        if pair:
            return self.tool("predict_match", team_a=pair[0], team_b=pair[1])

        if len(teams) == 1:
            return self.tool("get_team_stats", team_name=teams[0], total=total)

        # Greetings and "what can you do?" get the help text for sure; anything
        # else gets it too, but marked unsure so a real model may try instead.
        if "season" in words or "seasons" in words or YEAR.search(text):
            return {"text": SEASON_TEXT, "certain": True}
        if words & GREETING_WORDS or any(p in text.lower() for p in HELP_PHRASES):
            return {"text": HELP_TEXT, "certain": True}
        return {"text": HELP_TEXT}

    def stats_decision(self, text, words, stats, teams, total):
        """Pick a stats tool for a message that names at least one stat."""
        if len(teams) >= 2:  # "Arsenal vs Chelsea goals conceded"
            return self.tool(
                "compare_teams", teams=", ".join(teams), stat=stats[0], total=total
            )
        if len(teams) == 1:
            if len(stats) >= 2:  # "Arsenal goals conceded vs xGA"
                return self.tool(
                    "compare_stats",
                    stat=stats[0],
                    other_stat=stats[1],
                    team_name=teams[0],
                    total=total,
                )
            return self.tool(
                "compare_teams", teams=teams[0], stat=stats[0], total=total
            )

        order = self.order_word(words)
        if len(stats) >= 2:
            if set(stats) <= RATINGS and order in ("best", "worst"):
                return self.tool("best_team", teams="")  # "best attack and defence"
            direction = ""
            if words & MORE_WORDS:
                direction = "more"
            elif words & FEWEST_WORDS:
                direction = "fewer"
            return self.tool(
                "compare_stats",
                stat=stats[0],
                other_stat=stats[1],
                direction=direction,
                total=total,
            )
        return self.tool(
            "rank_teams",
            stat=stats[0],
            order=order,
            limit=self.find_limit(text),
            total=total,
        )

    def order_word(self, words):
        """most / fewest / best / worst, from the words the user typed."""
        if words & BEST_WORDS:
            return "best"
        if words & WORST_WORDS:
            return "worst"
        if words & FEWEST_WORDS:
            return "fewest"
        return "most"

    def find_limit(self, text):
        """The number of teams asked for ("top 10", "five teams"), else the default."""
        cleaned = re.sub(r"(per\s*90|/\s*90)", " ", text, flags=re.IGNORECASE)
        for match in LIMIT.finditer(cleaned):
            word = (match.group(1) or match.group(2)).lower()
            number = int(word) if word.isdigit() else NUMBER_WORDS.get(word)
            if number:
                return min(number, len(self.team_names))
        return DEFAULT_TABLE_LIMIT

    def find_pair(self, text):
        """Return (team_a, team_b) in typed order, or None if there are not two.

        "Spurs vs Man City"   -> ("Tottenham", "Manchester City")
        "Arsenal vs Barcelona" -> ("Arsenal", "Barcelona") so the toolbox can
        explain that Barcelona is not in the data.
        """
        sides = VERSUS.split(text.strip(), maxsplit=1)
        if len(sides) == 2:
            return (self.pick_team(sides[0], last=True), self.pick_team(sides[1]))
        teams = find_teams_in_text(text, self.team_names)
        if len(teams) >= 2:
            return (teams[0], teams[1])
        return None

    def pick_team(self, side, last=False):
        """Return the known club in one side of 'A vs B', or the raw text if none.

        For the left side we take the LAST club named ("Predict Spurs" -> Spurs);
        for the right side the FIRST one.
        """
        teams = find_teams_in_text(side, self.team_names)
        if teams:
            return teams[-1] if last else teams[0]
        return side.strip(" ?.!,")

    def last_user_message(self, history):
        """Return the most recent thing the user typed ('' if nothing yet)."""
        for message in reversed(history):
            if message["role"] == "user":
                return message["content"]
        return ""

    def tool(self, name, **arguments):
        """Build a tool request decision."""
        return {"tool": name, "arguments": arguments}
