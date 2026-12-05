# keyword_model.py
# Author: Hoang Phuc Vu
# Offline rule-based model for laptops without Ollama (no AI needed).
#
# It has the same decide(instructions, history, tools) method as OllamaModel and
# FakeModel, so the chatbot cannot tell them apart. It returns either
#   {"text": "..."}                     -> a final answer, or
#   {"tool": name, "arguments": {...}}  -> a tool request (checked by tools.run)

import re

from team_names import find_teams_in_text

HELP_TEXT = (
    "Hi, I'm SAMANTHAA, your Premier League match-prediction assistant. "
    "Type two teams like 'Arsenal vs Chelsea' for a prediction, one team like "
    "'Liverpool' for its stats, 'list teams', 'note Arsenal: Saka is fit' to "
    "ask staff to add a note, or 'check request 1'."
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

        if "list" in words and ("teams" in words or "clubs" in words):
            return self.tool("list_teams")

        pair = self.find_pair(text)
        if pair:
            return self.tool("predict_match", team_a=pair[0], team_b=pair[1])

        teams = find_teams_in_text(text, self.team_names)
        if len(teams) == 1:
            return self.tool("get_team_stats", team_name=teams[0])

        # Greetings ("hello") and anything else get the same friendly help text.
        return {"text": HELP_TEXT}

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
