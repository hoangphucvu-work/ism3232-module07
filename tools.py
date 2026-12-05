# tools.py
# Author: Hoang Phuc Vu
# The agent's tools (Module 12 + Module 14).
#
# The MODEL decides which tool it wants and with which arguments, but it never
# calls a tool directly. Every request goes through ONE checked door: run().
# run() validates the arguments against what the user actually typed, so a
# model that invents a team name, a note or a request number is refused.
#
# Tool docstrings use the "Args:" format on purpose: the Ollama Python library
# reads each method's name, docstring and arguments to describe the tool to the
# model, so these docstrings are part of the program, not just comments.

import database
import predict_match
from team_names import find_teams_in_text, resolve_team_name

# Reply used whenever a team is not in last season's data.
EPL_ONLY = (
    "Sorry, my data only covers last season's 20 English Premier League clubs, "
    "and I could not find '{name}'. Known teams: {known}."
)


class SamanthaaTools:
    """The toolbox handed to the agent. Holds the database path and the tools."""

    def __init__(self, db_file):
        """Store the path to the SQLite database the tools read from."""
        self.db_file = db_file

    def tool_list(self):
        """Return the tool methods the model is allowed to choose from."""
        return [
            self.predict_match,
            self.get_team_stats,
            self.list_teams,
            self.request_team_note,
            self.check_request,
        ]

    # ------------------------------------------------------------------
    # The tools themselves (they assume run() already checked the inputs)
    # ------------------------------------------------------------------

    def predict_match(self, team_a, team_b):
        """Predict Team A win, Draw and Team B win probabilities for two EPL teams.

        Args:
            team_a: The first team the user typed, like Arsenal.
            team_b: The second team the user typed, like Chelsea.
        """
        result = predict_match.predict_from_db(self.db_file, team_a, team_b)
        return predict_match.format_prediction(result)

    def get_team_stats(self, team_name):
        """Show one EPL team's final standings and per-match stats from last season.

        Args:
            team_name: The team name, like Liverpool.
        """
        team = database.find_team(self.db_file, team_name)
        played = team["played"]
        text = (
            f"{team['name']} last season: {played} played, {team['won']} won, "
            f"{team['drawn']} drawn, {team['lost']} lost, {team['points']} points. "
            f"Goals {team['goals_for']} scored and {team['goals_against']} conceded "
            f"({team['goals_for'] / played:.2f} and "
            f"{team['goals_against'] / played:.2f} per match). "
            f"xG {team['xg']:.2f} and xGA {team['xga']:.2f} "
            f"({team['xg'] / played:.2f} and {team['xga'] / played:.2f} per match)."
        )
        if team["analyst_note"]:
            text += f" Analyst note: {team['analyst_note']}"
        return text

    def list_teams(self):
        """List the 20 English Premier League teams in last season's data."""
        names = database.team_names(self.db_file)
        return f"I have data for {len(names)} teams: {', '.join(names)}."

    def request_team_note(self, team_name, note):
        """Ask staff to add an analyst note to a team. Nothing changes until approved.

        Args:
            team_name: The team name, like Arsenal.
            note: The note text the user wants added.
        """
        number = database.add_change_request(self.db_file, team_name, note)
        return (
            f"Request {number} was sent to staff. The note for {team_name} has "
            "not changed yet; it only changes after staff approve it."
        )

    def check_request(self, number):
        """Check whether staff approved, rejected, or are still reviewing a request.

        Args:
            number: The request number, like 1.
        """
        try:
            request = database.find_request(self.db_file, int(number))
        except ValueError:
            return "Request numbers look like 1."
        except OverflowError:  # a number too big for SQLite
            return f"There is no request {number}."
        if request is None:
            return f"There is no request {number}."
        team = request["team_name"]
        if request["status"] == "waiting":
            return f"Request {number} for {team} is waiting for staff."
        return f"Request {number} for {team} was {request['status']}."

    # ------------------------------------------------------------------
    # The single checked door
    # ------------------------------------------------------------------

    def run(self, name, arguments, history):
        """Validate one tool request against the conversation, then run it.

        name:      the tool the model asked for
        arguments: a dict of arguments the model filled in
        history:   the conversation so far (used to check what the user said)
        Always returns text; problems come back as a message for the model.
        """
        if not isinstance(arguments, dict):
            arguments = {}

        if name == "predict_match":
            team_a = self.check_team(arguments, "team_a", history)
            if team_a["error"]:
                return team_a["error"]
            team_b = self.check_team(arguments, "team_b", history)
            if team_b["error"]:
                return team_b["error"]
            if team_a["name"] == team_b["name"]:
                return (
                    "Team A and Team B are the same club. Ask for two different teams."
                )
            return self.predict_match(team_a["name"], team_b["name"])

        if name == "get_team_stats":
            team = self.check_team(arguments, "team_name", history)
            if team["error"]:
                return team["error"]
            return self.get_team_stats(team["name"])

        if name == "list_teams":
            return self.list_teams()

        if name == "request_team_note":
            team = self.check_team(arguments, "team_name", history)
            if team["error"]:
                return team["error"]
            note = self.clean(arguments, "note")
            if note == "":
                return (
                    "The note text is missing. Ask the user what the note should say."
                )
            if not self.user_said(history, note):
                return "The user has not given that note. Ask them for it."
            return self.request_team_note(team["name"], note)

        if name == "check_request":
            number = self.clean(arguments, "number")
            if number == "":
                return "The request number is missing. Ask the user for it."
            if not self.user_said(history, number):
                return "The user has not given that request number. Ask them for it."
            return self.check_request(number)

        return f"There is no tool named {name}."

    # ------------------------------------------------------------------
    # Small helpers used by run()
    # ------------------------------------------------------------------

    def check_team(self, arguments, key, history):
        """Resolve one team argument and confirm the user really named that team.

        Returns {"name": exact club name, "error": ""} on success, or
        {"name": None, "error": message for the model} on failure.
        """
        typed = self.clean(arguments, key)
        if typed == "":
            return {"name": None, "error": f"The {key} argument is missing."}
        known = database.team_names(self.db_file)
        name = resolve_team_name(typed, known)
        if name is None:
            return {
                "name": None,
                "error": EPL_ONLY.format(name=typed, known=", ".join(known)),
            }
        # Guardrail: the model may not make up a team the user never mentioned.
        for message in history:
            if message["role"] == "user" and name in find_teams_in_text(
                message["content"], known
            ):
                return {"name": name, "error": ""}
        return {
            "name": None,
            "error": f"The user has not named {name}. Ask them which teams they mean.",
        }

    def clean(self, arguments, key):
        """Return one argument as stripped text, or '' if it is missing."""
        value = arguments.get(key, "")
        if value is None:
            return ""
        return str(value).strip()

    def words(self, text):
        """Lower-case text as whole words, with outer punctuation removed."""
        cleaned = [word.strip("?.!,#\"'") for word in text.lower().split()]
        return " " + " ".join(cleaned) + " "

    def user_said(self, history, text):
        """Return True only if the user typed text as whole words.

        Whole words matter: request "1" must not match "EPL101" or "10".
        """
        wanted = self.words(text)
        for message in history:
            if message["role"] == "user" and wanted in self.words(message["content"]):
                return True
        return False
