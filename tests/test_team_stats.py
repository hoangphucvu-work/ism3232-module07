# tests/test_team_stats.py
# Tests for team_stats.py: values, rounding, ties, rankings and comparisons.
# Every expected number below comes from the real 2025-26 CSV data.

import pytest

import database
import team_stats


@pytest.fixture
def teams(db_file):
    return database.all_teams(db_file)


def team(teams, name):
    return next(t for t in teams if t["name"] == name)


# ---------------------------------------------------------------- values


def test_points_are_three_per_win_one_per_draw(teams):
    for t in teams:
        assert t["points"] == 3 * t["won"] + t["drawn"]
        assert t["played"] == t["won"] + t["drawn"] + t["lost"]


def test_per_90_is_default_and_totals_on_request(teams):
    arsenal = team(teams, "Arsenal")
    assert (
        team_stats.fmt("goals_for", team_stats.value(arsenal, "goals_for")) == "1.868"
    )
    assert (
        team_stats.fmt("goals_for", team_stats.value(arsenal, "goals_for", True), True)
        == "71"
    )
    assert team_stats.fmt("won", team_stats.value(arsenal, "won")) == "68.42%"
    assert team_stats.fmt("won", team_stats.value(arsenal, "won", True), True) == "26"
    assert (
        team_stats.fmt("xga", team_stats.value(arsenal, "xga", True), True) == "33.134"
    )


def test_ratings_use_the_60_40_project_weights(teams):
    assert team_stats.rating_weights("attack_rating") == pytest.approx(
        {"goals_for": 0.6, "xg": 0.4}
    )
    arsenal = team(teams, "Arsenal")
    attack = team_stats.value(arsenal, "attack_rating")
    assert attack == pytest.approx(0.6 * 71 / 38 + 0.4 * arsenal["xg"] / 38)
    net = team_stats.value(arsenal, "net_rating")
    assert net == pytest.approx(attack - team_stats.value(arsenal, "defence_rating"))


# ---------------------------------------------------------------- finding stats


@pytest.mark.parametrize(
    "text, expected",
    [
        (
            "How many goals did Arsenal concede compared to their xGA",
            ["goals_against", "xga"],
        ),
        ("teams that scored more goals per match than their xG", ["goals_for", "xg"]),
        ("the five teams with the most goals conceded", ["goals_against"]),
        ("expected goals against", ["xga"]),
        ("best defense", ["defence_rating"]),
        ("Arsenal vs Chelsea", []),
    ],
)
def test_find_stats_in_text(text, expected):
    assert team_stats.find_stats_in_text(text) == expected


def test_resolve_stat_accepts_keys_labels_and_aliases():
    assert team_stats.resolve_stat("goals_against") == "goals_against"
    assert team_stats.resolve_stat("Goals conceded per 90") == "goals_against"
    assert team_stats.resolve_stat("xGA/90") == "xga"
    assert team_stats.resolve_stat("shots") is None


# ---------------------------------------------------------------- ranking


def test_ties_share_a_rank_and_the_next_rank_skips(teams):
    ranked = team_stats.rank(teams, "drawn", "most", 3, total=True)
    assert [(r, t["name"]) for r, t, _ in ranked] == [
        ("1", "Bournemouth"),
        ("2", "Leeds"),
        ("3=", "Crystal Palace"),
        ("3=", "Sunderland"),  # tie at the cutoff -> both shown
    ]
    ranks = [r for r, _, _ in team_stats.rank(teams, "drawn", "most", 6, total=True)]
    assert ranks[4] == "5="  # 2 teams tied 3rd, so the next rank is 5th


def test_ties_use_the_shown_rounded_value(teams):
    # Fake two teams whose xG/90 differ only after the 3rd decimal.
    a = dict(team(teams, "Arsenal"), name="A", xg=38 * 1.8661)
    b = dict(team(teams, "Arsenal"), name="B", xg=38 * 1.8664)
    assert [r for r, _, _ in team_stats.rank([a, b], "xg")] == ["1=", "1="]


def test_best_and_worst_flip_for_defensive_stats(teams):
    best = team_stats.rank(teams, "goals_against", "best", 1)
    most = team_stats.rank(teams, "goals_against", "most", 1)
    assert best[0][1]["name"] == "Arsenal"
    assert most[0][1]["name"] == "Burnley"


def test_ranking_text_has_hint_and_tie_note(teams):
    text = team_stats.ranking_text(teams, "drawn", "most", 3, total=True)
    assert "(4 teams shown because of a tie at the cutoff.)" in text
    assert "Want more? Try 'top 10 most draws'." in text


# ---------------------------------------------------------------- comparisons


def test_compare_all_teams_more_is_strict_and_sorted(teams):
    text = team_stats.compare_all_teams(teams, "goals_for", "xg", "more")
    assert "(2 teams, biggest gap first)" in text
    assert text.index("Tottenham") < text.index("Burnley")


def test_compare_all_teams_fewer_puts_biggest_gap_first(teams):
    text = team_stats.compare_all_teams(teams, "goals_for", "xg", "fewer")
    rows = [
        line
        for line in text.splitlines()
        if line.startswith("| ") and "Team" not in line
    ]
    assert rows[0].startswith("| Crystal Palace | 1.079 | 1.644 | -0.565 |")
    assert rows[-1].startswith("| Aston Villa")


def test_compare_all_teams_says_when_nobody_matches(teams):
    text = team_stats.compare_all_teams(teams, "points", "points", "more")
    assert text.startswith("No team had more points than points")


def test_compare_one_team_totals(teams):
    text = team_stats.compare_one_team(
        team(teams, "Arsenal"), "goals_against", "xga", True
    )
    assert "Goals conceded 27 vs xGA 33.134" in text
    assert "-6.134" in text


@pytest.mark.parametrize(
    "order, expected_word, top_team",
    [
        ("most", "best", "Arsenal"),
        ("best", "best", "Arsenal"),
        ("fewest", "worst", "Burnley"),
        ("worst", "worst", "Burnley"),
    ],
)
def test_ratings_always_say_best_or_worst(teams, order, expected_word, top_team):
    text = team_stats.ranking_text(teams, "defence_rating", order, 1)
    assert f"Teams with the {expected_word} defence" in text
    assert f"Try 'top 10 {expected_word} defence'" in text
    assert f"| 1 | {top_team} |" in text
