# team_stats.py
# Author: Hoang Phuc Vu
# Team statistics for the stats tools: per-90 values, rankings, comparisons
# and the attack / defence / net ratings.
#
# Like predict_match.py, these are plain functions on team dictionaries (the
# rows from database.all_teams()), so they need no model and are easy to test.
#
# Display rules (see settings.STATS):
#   * per 90 by default; season totals only when total=True
#   * percentages -> 2 decimals, every other non-whole number -> 3 decimals
#   * ranks are decided by the SHOWN (rounded) value, so two teams that show
#     the same number always share a rank ("5=")
# The maths always uses the exact values; rounding only happens for display.

import re

from settings import (
    METRIC_WEIGHTS,
    RATING_PARTS,
    SEASON,
    STAT_ALIASES,
    STATS,
    SUPPORTED_STATS_TEXT,
)
from team_names import normalize

# Words that turn the plain word "goals" into goals CONCEDED.
CONCEDE_WORDS = {"conceded", "concede", "conceding", "concedes", "allowed", "against"}


# ---------------------------------------------------------------------------
# Finding stats in what the user typed
# ---------------------------------------------------------------------------


def resolve_stat(text, extra=None):
    """Return the stat key for one stat name (key, alias or label), or None.

    "goals conceded", "Goals conceded per 90", "goals_against", "xGA/90"
    all -> "goals_against" / "xga". extra holds stat words staff approved
    (database.approved_aliases(db, "stat")); built-in aliases win.
    """
    wanted = normalize(str(text).replace("_", " ").replace("/", " "))
    wanted = re.sub(r"\b(per (90|match|game)|90|totals?|season)\b", " ", wanted)
    wanted = " ".join(wanted.split())
    if wanted.replace(" ", "_") in STATS:
        return wanted.replace(" ", "_")
    if wanted in STAT_ALIASES:
        return STAT_ALIASES[wanted]
    if wanted == "goals":
        return "goals_for"
    if extra and wanted in extra and extra[wanted] in STATS:
        return extra[wanted]
    return None


def find_stats_in_text(text, extra=None):
    """Return the stats mentioned in a sentence, in the order they were typed.

    Longer phrases are matched first ("expected goals against" before
    "expected goals" before "goals"). The plain word "goals" means goals
    conceded if the sentence also says conceded/allowed/against.
    "How many goals did Arsenal concede compared to their xGA?"
        -> ["goals_against", "xga"]
    """
    sentence = " " + normalize(text) + " "
    concede = any(f" {word} " in sentence for word in CONCEDE_WORDS)
    lookup = dict(STAT_ALIASES)
    lookup["goals"] = "goals_against" if concede else "goals_for"
    for word, stat in (extra or {}).items():  # approved stat words
        if stat in STATS:
            lookup.setdefault(word, stat)
    found = []  # (position, stat)
    for key in sorted(lookup, key=len, reverse=True):
        needle = " " + key + " "
        position = sentence.find(needle)
        while position != -1:
            found.append((position, lookup[key]))
            blank = " " + "#" * (len(needle) - 2) + " "
            sentence = sentence[:position] + blank + sentence[position + len(needle) :]
            position = sentence.find(needle)
    ordered = []
    for _, stat in sorted(found):
        if stat not in ordered:
            ordered.append(stat)
    return ordered


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------


def rating_weights(rating):
    """Return {part: weight} for a rating, from METRIC_WEIGHTS (60% / 40%)."""
    parts = RATING_PARTS[rating]
    total = sum(METRIC_WEIGHTS[part] for part in parts)
    return {part: METRIC_WEIGHTS[part] / total for part in parts}


def value(team, stat, total=False):
    """Return one team's exact value for a stat: per 90, or the season total.

    Rate stats (wins, draws, losses) per 90 are a fraction of matches (0.684),
    shown later as a percentage.
    """
    if stat == "goal_difference":
        raw = team["goals_for"] - team["goals_against"]
    elif stat == "goals_minus_xg":
        raw = team["goals_for"] - team["xg"]
    elif stat in RATING_PARTS:
        return sum(
            weight * value(team, part, total)
            for part, weight in rating_weights(stat).items()
        )
    elif stat == "net_rating":
        return value(team, "attack_rating", total) - value(
            team, "defence_rating", total
        )
    else:
        raw = team[stat]
    if total:
        return raw
    return raw / team["played"]  # every match is 90 minutes


def label(stat, total=False):
    """Return the display name of a stat ("Goals conceded per 90" / "Goals conceded")."""
    return STATS[stat]["total_label" if total else "label"]


def shown(stat, number, total=False):
    """Return the rounded number that is displayed (also used to decide ties)."""
    info = STATS[stat]
    if not total and info["kind"] == "rate":
        return round(number * 100, 2)
    if total and info["whole"]:
        return round(number)  # round() with no digits already returns an int
    return round(number, 3)


def fmt(stat, number, total=False, signed=None):
    """Format a value for display: 68.42%, 1.868, +0.342, 27, +44."""
    info = STATS[stat]
    if signed is None:
        signed = info["signed"]
    sign = "+" if signed else ""
    rounded = shown(stat, number, total)
    if not total and info["kind"] == "rate":
        return f"{rounded:{sign}.2f}%"
    if isinstance(rounded, int):
        return f"{rounded:{sign}d}"
    return f"{rounded:{sign}.3f}"


def basis(total):
    """Return '(season totals)' or '(per 90)' for headings."""
    return "(season totals)" if total else "(per 90)"


def compatible(stat_a, stat_b):
    """True if two stats are measured in the same way and can be compared."""
    return STATS[stat_a]["group"] == STATS[stat_b]["group"]


def unknown_stat_message(text):
    """The reply used when a stat is not in the data."""
    return f"Sorry, I don't have '{text}'. {SUPPORTED_STATS_TEXT}"


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def table(headers, rows):
    """Build a Markdown table (works in Streamlit and reads fine in a terminal)."""
    lines = ["| " + " | ".join(headers) + " |"]
    # Text columns (Rank, Team) line up on the left, numbers on the right.
    lines.append(
        "|"
        + "|".join("---" if h in ("Rank", "Team") else "---:" for h in headers)
        + "|"
    )
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def descending(stat, order):
    """Should the biggest number come first for this order word?"""
    if order == "most":
        return True
    if order == "fewest":
        return False
    lower_better = STATS[stat]["better"] == "lower"
    if order == "best":
        return not lower_better
    return lower_better  # "worst"


def rank(teams, stat, order="most", limit=None, total=False):
    """Rank teams on a stat and return [(rank text, team, exact value)].

    Standard competition ranking on the SHOWN value: 1, 2, 3, 4, 5=, 5=, 7.
    Every team ranked within the limit is kept, so ties at the cutoff show.
    """
    big_first = descending(stat, order)
    scored = [(team, value(team, stat, total)) for team in teams]
    keys = [shown(stat, number, total) for _, number in scored]
    ranked = []
    for (team, number), key in zip(scored, keys):
        better = sum(1 for other in keys if (other > key if big_first else other < key))
        ranked.append((better + 1, key, team, number))
    ranked.sort(key=lambda item: (item[0], item[2]["name"]))
    result = []
    for position, key, team, number in ranked:
        if limit is not None and position > limit:
            continue
        tied = sum(1 for other in keys if other == key) > 1
        result.append((f"{position}=" if tied else str(position), team, number))
    return result


def rank_columns(stat, total):
    """The extra columns shown before a stat in a ranking (rating parts)."""
    if stat in RATING_PARTS:
        return list(RATING_PARTS[stat])
    if stat == "net_rating":
        return ["attack_rating", "defence_rating"]
    return []


def rank_table(teams, stat, order="most", limit=None, total=False):
    """A ranking table: Rank | Team | (parts) | stat."""
    rows = []
    columns = rank_columns(stat, total) + [stat]
    for position, team, _ in rank(teams, stat, order, limit, total):
        rows.append(
            [position, team["name"]]
            + [fmt(column, value(team, column, total), total) for column in columns]
        )
    headers = ["Rank", "Team"] + [label(column, total) for column in columns]
    return table(headers, rows), len(rows)


RATING_STATS = {"attack_rating", "defence_rating", "net_rating"}
RATING_EXPLAINED = {
    "attack_rating": "Attack rating = 60% goals scored + 40% xG per 90 (higher is better).",
    "defence_rating": "Defence rating = 60% goals conceded + 40% xGA per 90 "
    "(lower is better).",
    "net_rating": "Net rating = attack rating minus defence rating (higher is better).",
}


def rating_order(stat, order):
    """Ratings are described as best/worst, never most/fewest.

    "most attack" / "top defence" -> best; "least attack" / "fewest" -> worst.
    Other stats keep the order word the user chose.
    """
    if stat not in RATING_STATS:
        return order
    return "worst" if order in ("fewest", "worst") else "best"


def ranking_text(teams, stat, order="most", limit=None, total=False):
    """Full reply for a 'top N' question, with the tie note and the 'more' hint."""
    order = rating_order(stat, order)
    limit = limit or len(teams)
    body, shown_rows = rank_table(teams, stat, order, limit, total)
    phrase = STATS[stat]["phrase"]
    lines = [
        (
            f"Teams with the {order} {phrase} {basis(total)}, {SEASON} season - "
            f"top {limit}:"
        ),
        body,
    ]
    if shown_rows > limit:
        lines.append(f"({shown_rows} teams shown because of a tie at the cutoff.)")
    if stat in RATING_EXPLAINED:
        lines.append(RATING_EXPLAINED[stat])
    if shown_rows < len(teams):
        more = 10 if shown_rows < 10 else len(teams)
        lines.append(f"Want more? Try 'top {more} {order} {phrase}'.")
    return "\n".join(lines)


def compare_one_team(team, stat_a, stat_b, total=False):
    """One team, two stats: 'Arsenal: Goals conceded per 90 0.711 vs xGA/90 0.872'."""
    a = value(team, stat_a, total)
    b = value(team, stat_b, total)
    return (
        f"{team['name']}, {SEASON} season {basis(total)}: "
        f"{label(stat_a, total)} {fmt(stat_a, a, total)} vs "
        f"{label(stat_b, total)} {fmt(stat_b, b, total)}. "
        f"Difference ({STATS[stat_a]['phrase']} minus {STATS[stat_b]['phrase']}): "
        f"{difference_text(stat_a, stat_b, a - b, total)}."
    )


def difference_stat(stat_a, stat_b):
    """Which stat's format to use for a difference: a decimal one if either is."""
    if not STATS[stat_a]["whole"]:
        return stat_a
    if not STATS[stat_b]["whole"]:
        return stat_b
    return stat_a


def difference_text(stat_a, stat_b, diff, total):
    """Format a difference with a sign (+0.342, -6.134, +44, +5.26%)."""
    return fmt(difference_stat(stat_a, stat_b), diff, total, signed=True)


def compare_all_teams(teams, stat_a, stat_b, direction="", total=False):
    """Every team's two stats and the difference, biggest gap first.

    direction "more"   -> only teams where stat_a is strictly more than stat_b
    direction "fewer"  -> only teams where stat_a is strictly less
    direction ""       -> every team
    Ties and filters use the shown (rounded) difference.
    """
    rows = []
    for team in teams:
        a = value(team, stat_a, total)
        b = value(team, stat_b, total)
        diff = a - b
        key = shown(difference_stat(stat_a, stat_b), diff, total)
        if direction == "more" and not key > 0:
            continue
        if direction == "fewer" and not key < 0:
            continue
        rows.append((abs(key), team, a, b, diff))
    phrase_a, phrase_b = STATS[stat_a]["phrase"], STATS[stat_b]["phrase"]
    if not rows:
        word = "more" if direction == "more" else "fewer"
        return (
            f"No team had {word} {phrase_a} than {phrase_b} {basis(total)} "
            f"in the {SEASON} season."
        )
    rows.sort(key=lambda row: (-row[0], row[1]["name"]))
    headers = ["Team", label(stat_a, total), label(stat_b, total), "Difference"]
    body = table(
        headers,
        [
            [
                team["name"],
                fmt(stat_a, a, total),
                fmt(stat_b, b, total),
                difference_text(stat_a, stat_b, diff, total),
            ]
            for _, team, a, b, diff in rows
        ],
    )
    if direction:
        heading = (
            f"Teams with {direction} {phrase_a} than {phrase_b} {basis(total)}, "
            f"{SEASON} season ({len(rows)} teams, biggest gap first):"
        )
    else:
        heading = (
            f"{phrase_a.capitalize()} vs {phrase_b} {basis(total)}, {SEASON} season "
            "(biggest gap first):"
        )
    return heading + "\n" + body


PROFILE_STATS = [
    "points",
    "won",
    "drawn",
    "lost",
    "goals_for",
    "goals_against",
    "xg",
    "xga",
]


def compare_named_teams(teams, stat=None, total=False):
    """Named teams side by side, in the order typed, on one stat or the main stats."""
    if len(teams) == 1 and stat:
        team = teams[0]
        return (
            f"{team['name']}, {SEASON} season: {label(stat, total)} "
            f"{fmt(stat, value(team, stat, total), total)}."
        )
    stats = [stat] if stat else PROFILE_STATS
    body = table(
        ["Team"] + [label(s, total) for s in stats],
        [
            [team["name"]] + [fmt(s, value(team, s, total), total) for s in stats]
            for team in teams
        ],
    )
    lines = [f"{SEASON} season {basis(total)}:", body]
    if stat and len(teams) > 1:
        lines.append(leader_line(teams, stat, total))
    return "\n".join(lines)


def leader_line(teams, stat, total):
    """Say which named team is best (or highest, for neutral stats) on a stat."""
    order = "best" if STATS[stat]["better"] else "most"
    top = [team for position, team, _ in rank(teams, stat, order, 1, total)]
    name = label(stat, total)
    if not name.startswith("xG"):
        name = name[0].lower() + name[1:]
    if len(top) > 1:
        return f"Level on {name}: " + ", ".join(team["name"] for team in top) + "."
    if STATS[stat]["better"] is None:
        return f"Highest {name}: {top[0]['name']}."
    note = " (lower is better)" if STATS[stat]["better"] == "lower" else ""
    return f"Better {name}: {top[0]['name']}{note}."


def rating_tables(teams, limit, total=False):
    """Best attack, best defence and best net rating tables, plus the best team."""
    sections = []
    for stat, title in (
        ("attack_rating", "Best attack"),
        ("defence_rating", "Best defence"),
        ("net_rating", "Best net rating (attack minus defence)"),
    ):
        body, _ = rank_table(teams, stat, "best", limit, total)
        sections.append(f"{title} {basis(total)}:\n{body}")
    leaders = [
        team["name"] for _, team, _ in rank(teams, "net_rating", "best", 1, total)
    ]
    sections.append(
        "Best team overall (highest net rating): " + " and ".join(leaders) + "."
    )
    sections.append(
        "Ratings = 60% actual goals + 40% expected goals per 90; "
        "for defence, lower is better."
    )
    return "\n\n".join(sections)


def team_profile(team, total=False):
    """One team's main stats as a sentence (per 90 by default)."""
    parts = [
        f"{label(s, total)} {fmt(s, value(team, s, total), total)}"
        for s in PROFILE_STATS
    ]
    text = (
        f"{team['name']} in the {SEASON} season {basis(total)}: "
        f"{team['played']} played. " + ", ".join(parts) + "."
    )
    if not total:
        text += " (Ask for totals to see season totals.)"
    return text
