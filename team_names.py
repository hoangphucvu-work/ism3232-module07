# team_names.py
# Author: Hoang Phuc Vu
# Turns whatever the user typed ("man city", "SPURS", "wolves") into the exact
# club names stored in the database ("Manchester City", "Tottenham", ...).
#
# Two jobs, both pure functions (no database, no model) so they are easy to test:
#   resolve_team_name(text, known)   -> one exact club name, or None
#   find_teams_in_text(text, known)  -> every club mentioned, in typed order
#
# Both also take an optional "extra" dict of nicknames that staff approved
# (database.approved_aliases(db, "team")). The built-in aliases always win.

import re

from settings import TEAM_ALIASES


def normalize(text):
    """Lower-case text, turn punctuation into spaces, and squeeze extra spaces.

    Example: "  Man. City!! " -> "man city". '&' is kept because it appears
    in "Brighton & Hove Albion".
    """
    text = re.sub(r"[^a-z0-9& ]+", " ", str(text).lower())
    return " ".join(text.split())


def name_lookup(known_teams, extra=None):
    """Build {normalized name or alias: exact club name} for the known clubs.

    Real club names come first, then the built-in aliases, then the approved
    nicknames in extra. Aliases are only added if they point to a club that is
    actually in the database, and never replace an earlier entry.
    """
    lookup = {}
    for team in known_teams:
        lookup[normalize(team)] = team
    for aliases in (TEAM_ALIASES, extra or {}):
        for alias, team in aliases.items():
            if team in known_teams:
                lookup.setdefault(normalize(alias), team)
    return lookup


def resolve_team_name(text, known_teams, extra=None):
    """Return the exact club name for one typed team name, or None if unknown.

    Matching rules, tried in order:
      1. exact name or alias, ignoring case and punctuation ("ARSENAL", "wolves")
      2. a unique partial match ("brent" -> "Brentford"); if the text matches
         more than one club (e.g. "manchester") we return None instead of guessing.
    """
    wanted = normalize(text)
    if wanted == "":
        return None
    lookup = name_lookup(known_teams, extra)
    if wanted in lookup:
        return lookup[wanted]

    partial = {team for key, team in lookup.items() if wanted in key}
    if len(partial) == 1:
        return partial.pop()
    return None


def find_teams_in_text(text, known_teams, extra=None):
    """Return the clubs mentioned in a sentence, in the order they were typed.

    "Predict Spurs vs Man City" -> ["Tottenham", "Manchester City"]

    Longer names are searched first and their words are "used up", so
    "Manchester City" is not also counted as the alias "city".
    """
    sentence = " " + normalize(text) + " "
    found = []  # list of (position, club)
    lookup = name_lookup(known_teams, extra)
    for key in sorted(lookup, key=len, reverse=True):
        needle = " " + key + " "  # spaces = whole words only
        position = sentence.find(needle)
        while position != -1:
            found.append((position, lookup[key]))
            # Blank out the matched words so shorter aliases cannot reuse them.
            blank = " " + "#" * (len(needle) - 2) + " "
            sentence = sentence[:position] + blank + sentence[position + len(needle) :]
            position = sentence.find(needle)

    ordered = []
    for _, team in sorted(found):
        if team not in ordered:  # a club named twice is only listed once
            ordered.append(team)
    return ordered
