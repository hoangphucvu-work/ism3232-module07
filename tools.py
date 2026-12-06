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
import team_stats
from settings import (
    BEST_TEAM_LIMIT,
    DEFAULT_TABLE_LIMIT,
    MAX_TABLE_LIMIT,
    SEASON,
    STATS,
)
from team_names import find_teams_in_text, resolve_team_name

# Reply used whenever a team is not in the 2025-26 season data.
EPL_ONLY = (
    f"Sorry, my data only covers the {SEASON} English Premier League season's 20 clubs, "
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
            self.rank_teams,
            self.compare_stats,
            self.compare_teams,
            self.best_team,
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

    def get_team_stats(self, team_name: str, total: bool | None = None):
        """Show one EPL team's general 2025-26 profile, per 90 unless totals are asked for.

        Do NOT use this to compare two stats (like goals conceded vs xGA):
        use compare_stats for that.

        Args:
            team_name: The team name, like Liverpool.
            total: True only if the user asks for season totals.
        """
        team = database.find_team(self.db_file, team_name)
        text = team_stats.team_profile(team, bool(total))
        if team["analyst_note"]:
            text += f" Analyst note: {team['analyst_note']}"
        return text

    def list_teams(self):
        """List the 20 English Premier League teams in the 2025-26 season data."""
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

    def rank_teams(
        self,
        stat: str,
        order: str | None = None,
        limit: int | None = None,
        total: bool | None = None,
    ):
        """Rank all 20 teams on one stat and show the top of the table.

        Args:
            stat: One of points, won, drawn, lost, goals_for, goals_against, xg,
                xga, goal_difference, goals_minus_xg, attack_rating,
                defence_rating, net_rating.
            order: most, fewest, best or worst. Use best/worst for 'best defence'.
            limit: How many teams to show. Use 5 if the user gave no number.
            total: True only if the user asks for season totals.
        """
        teams = database.all_teams(self.db_file)
        return team_stats.ranking_text(
            teams, stat, order or "most", limit or DEFAULT_TABLE_LIMIT, bool(total)
        )

    def compare_stats(
        self,
        stat: str,
        other_stat: str,
        team_name: str | None = None,
        direction: str | None = None,
        total: bool | None = None,
    ):
        """Compare two stats for one team or all teams. Use this for questions like
        "How many goals did Arsenal concede compared to their xGA?" or "Which
        teams scored more goals than their xG?".

        Args:
            stat: The first stat, like goals_against or goals_for.
            other_stat: The stat to compare it with, like xga or xg.
            team_name: One team, like Arsenal. Leave empty for every team.
            direction: For all teams: more (stat above other_stat), fewer, or
                empty to list every team.
            total: True only if the user asks for season totals.
        """
        if team_name:
            team = database.find_team(self.db_file, team_name)
            return team_stats.compare_one_team(team, stat, other_stat, bool(total))
        teams = database.all_teams(self.db_file)
        return team_stats.compare_all_teams(
            teams, stat, other_stat, direction or "", bool(total)
        )

    def compare_teams(
        self, teams: str, stat: str | None = None, total: bool | None = None
    ):
        """Show named teams side by side on one stat, or on their main stats.

        Args:
            teams: The teams the user named, separated by commas, like Arsenal, Chelsea.
            stat: The stat to compare, like goals_against. Empty for main stats.
            total: True only if the user asks for season totals.
        """
        rows = [database.find_team(self.db_file, name) for name in teams]
        return team_stats.compare_named_teams(rows, stat or None, bool(total))

    def best_team(self, teams: str | None = None):
        """Say which team is best: of two teams, the one more likely to win;
        of three or more (or all teams), rank attack, defence and net rating.

        Args:
            teams: The teams the user named, separated by commas. Empty for all teams.
        """
        teams = teams or []
        if len(teams) == 2:
            result = predict_match.predict_from_db(self.db_file, teams[0], teams[1])
            final = result["final"]
            a_win, b_win = final["a_win_pct"], final["b_win_pct"]
            if a_win == b_win:
                verdict = f"{teams[0]} and {teams[1]} are evenly matched."
            else:
                better = teams[0] if a_win > b_win else teams[1]
                verdict = f"{better} are the better team: they are more likely to win."
            return (
                f"{verdict}\n"
                f"FINAL: {teams[0]} win {a_win:.2f}% | Draw {final['draw_pct']:.2f}% | "
                f"{teams[1]} win {b_win:.2f}%\n"
                "These probabilities are estimates, not guarantees."
            )
        if teams:
            rows = [database.find_team(self.db_file, name) for name in teams]
            return team_stats.rating_tables(rows, len(rows))
        rows = database.all_teams(self.db_file)
        text = team_stats.rating_tables(rows, BEST_TEAM_LIMIT)
        return f"Top {BEST_TEAM_LIMIT}, {SEASON} season:\n\n{text}"

    # ------------------------------------------------------------------
    # The single checked door
    # ------------------------------------------------------------------

    def route(self, name, arguments, history):
        """Correct an obvious wrong tool choice before it runs.

        Small models often answer "How many goals did Arsenal concede compared
        to their xGA?" with get_team_stats. If the customer's latest message
        names two comparable stats, compare_stats is run instead. "How many
        points" always gets the season total (85), not points per game.
        Returns (tool name, arguments) - unchanged in every other case.
        """
        if name != "get_team_stats" or not isinstance(arguments, dict):
            return name, arguments
        last = ""
        for message in reversed(history):
            if message["role"] == "user":
                last = message["content"]
                break
        stats = team_stats.find_stats_in_text(last)
        if stats == ["points"] and "how many" in last.lower():
            # "How many points did Arsenal get?" asks for the season total.
            return name, dict(arguments, total=True)
        if len(stats) >= 2 and team_stats.compatible(stats[0], stats[1]):
            return "compare_stats", {
                "stat": stats[0],
                "other_stat": stats[1],
                "team_name": arguments.get("team_name", ""),
                "total": arguments.get("total", False),
            }
        return name, arguments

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
            return self.get_team_stats(team["name"], self.flag(arguments, "total"))

        if name == "rank_teams":
            stat = self.check_stat(arguments, "stat")
            if stat["error"]:
                return stat["error"]
            order = self.clean(arguments, "order").lower() or "most"
            order = {
                "highest": "most",
                "top": "most",
                "least": "fewest",
                "lowest": "fewest",
            }.get(order, order)
            if order not in ("most", "fewest", "best", "worst"):
                return "order must be most, fewest, best or worst."
            limit = self.clean(arguments, "limit") or str(DEFAULT_TABLE_LIMIT)
            if not limit.isdigit() or not 1 <= int(limit) <= MAX_TABLE_LIMIT:
                return f"limit must be a whole number from 1 to {MAX_TABLE_LIMIT}."
            return self.rank_teams(
                stat["name"], order, int(limit), self.flag(arguments, "total")
            )

        if name == "compare_stats":
            stat = self.check_stat(arguments, "stat")
            if stat["error"]:
                return stat["error"]
            other = self.check_stat(arguments, "other_stat")
            if other["error"]:
                return other["error"]
            if stat["name"] == other["name"]:
                return (
                    "Those are the same stat. Ask the user which two stats to compare."
                )
            if not team_stats.compatible(stat["name"], other["name"]):
                return (
                    f"{STATS[stat['name']]['phrase']} and "
                    f"{STATS[other['name']]['phrase']} are measured differently, "
                    "so they cannot be compared directly."
                )
            team_name = ""
            if self.clean(arguments, "team_name"):
                team = self.check_team(arguments, "team_name", history)
                if team["error"]:
                    return team["error"]
                team_name = team["name"]
            direction = self.clean(arguments, "direction").lower()
            direction = {
                "higher": "more",
                "above": "more",
                "over": "more",
                "less": "fewer",
                "lower": "fewer",
                "below": "fewer",
                "under": "fewer",
                "all": "",
            }.get(direction, direction)
            if direction not in ("", "more", "fewer"):
                return "direction must be more, fewer or empty."
            return self.compare_stats(
                stat["name"],
                other["name"],
                team_name,
                direction,
                self.flag(arguments, "total"),
            )

        if name == "compare_teams":
            teams = self.check_team_list(arguments, history)
            if teams["error"]:
                return teams["error"]
            if not teams["names"]:
                return "Ask the user which teams to compare."
            stat_name = ""
            if self.clean(arguments, "stat"):
                stat = self.check_stat(arguments, "stat")
                if stat["error"]:
                    return stat["error"]
                stat_name = stat["name"]
            return self.compare_teams(
                teams["names"], stat_name, self.flag(arguments, "total")
            )

        if name == "best_team":
            teams = self.check_team_list(arguments, history)
            if teams["error"]:
                return teams["error"]
            if len(teams["names"]) == 1:
                return self.get_team_stats(teams["names"][0])
            return self.best_team(teams["names"])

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

    def check_stat(self, arguments, key):
        """Resolve one stat argument to a stat key, or explain what is available."""
        typed = self.clean(arguments, key)
        if typed == "":
            return {"name": None, "error": f"The {key} argument is missing."}
        stat = team_stats.resolve_stat(typed)
        if stat is None:
            return {"name": None, "error": team_stats.unknown_stat_message(typed)}
        return {"name": stat, "error": ""}

    def check_team_list(self, arguments, history):
        """Resolve a comma-separated (or list) 'teams' argument, checking each team.

        Returns {"names": [exact names, in order, no repeats], "error": ""}.
        """
        raw = arguments.get("teams", "")
        if isinstance(raw, (list, tuple)):
            typed = [str(item) for item in raw]
        else:
            typed = str(raw or "").replace(" and ", ",").replace(" vs ", ",").split(",")
        names = []
        for item in typed:
            if item.strip() == "":
                continue
            team = self.check_team({"team": item}, "team", history)
            if team["error"]:
                return {"names": [], "error": team["error"]}
            if team["name"] not in names:
                names.append(team["name"])
        return {"names": names, "error": ""}

    def flag(self, arguments, key):
        """Read a True/False argument the model may send as a bool or as text."""
        value = arguments.get(key, False)
        if isinstance(value, str):
            return value.strip().lower() in ("true", "yes", "1", "total", "totals")
        return bool(value)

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
