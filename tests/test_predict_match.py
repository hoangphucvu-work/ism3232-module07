# tests/test_predict_match.py
# Tests for the prediction method (predict_match.py) and team-name matching
# (team_names.py). The expected numbers were checked against the original
# pandas/scipy version of the calculator.

import math

import pytest

import predict_match
from predict_match import metric_probabilities, normal_cdf, predict, team_profile
from team_names import find_teams_in_text, resolve_team_name

TEAMS = [
    "Arsenal",
    "Chelsea",
    "Manchester City",
    "Manchester United",
    "Tottenham",
    "Wolverhampton Wanderers",
    "Brentford",
    "Brighton",
]


def rows(goals_for, goals_against, xg, xga):
    """Build per-match rows from four equal-length lists (made-up test data)."""
    return [
        {"goals_for": a, "goals_against": b, "xg": c, "xga": d}
        for a, b, c, d in zip(goals_for, goals_against, xg, xga)
    ]


# ---------------------------------------------------------------- the math


def test_normal_cdf_known_values():
    assert normal_cdf(0) == pytest.approx(0.5)
    assert normal_cdf(1.96) == pytest.approx(0.975, abs=1e-4)


def test_team_profile_uses_population_variance():
    profile = team_profile(rows([1, 3], [0, 2], [1, 1], [1, 1]))
    mean, variance = profile["goals_for"]
    assert mean == 2
    assert variance == 1  # population variance of [1, 3]; sample variance would be 2


def test_team_profile_needs_matches():
    with pytest.raises(ValueError):
        team_profile([])


def test_metric_probabilities_add_up_to_one():
    a, d, b, diff_mean, diff_sd = metric_probabilities(1.8, 1.4, 1.5, 1.3, False)
    assert a + d + b == pytest.approx(1.0)
    assert diff_mean == pytest.approx(0.3)
    assert diff_sd == pytest.approx(math.sqrt(2.7))  # Var(A) + Var(B)


def test_defensive_metric_reverses_direction():
    # Team A concedes MORE than B, so B should be favored on a defensive metric.
    attack = metric_probabilities(2.0, 1.0, 1.0, 1.0, lower_is_better=False)
    defence = metric_probabilities(2.0, 1.0, 1.0, 1.0, lower_is_better=True)
    assert attack[0] > attack[2]
    assert defence[0] == pytest.approx(attack[2])
    assert defence[2] == pytest.approx(attack[0])


def test_zero_spread_is_handled():
    assert metric_probabilities(1, 0, 1, 0, False)[:3] == (0.0, 1.0, 0.0)
    assert metric_probabilities(2, 0, 1, 0, False)[:3] == (1.0, 0.0, 0.0)


def test_identical_teams_are_symmetric():
    data = rows([1, 2, 0], [1, 0, 2], [1.2, 1.5, 0.8], [1.0, 0.9, 1.4])
    final = predict("A", data, "B", data)["final"]
    assert final["a_win_pct"] == final["b_win_pct"]


# ---------------------------------------------------------------- real data


def test_arsenal_vs_chelsea_matches_reference(db_file):
    result = predict_match.predict_from_db(db_file, "Arsenal", "Chelsea")
    assert result["final"] == {
        "a_win_pct": 49.55,
        "draw_pct": 26.46,
        "b_win_pct": 23.98,
    }
    # Per-metric numbers are NOT rounded.
    goals = result["metrics"][0]
    assert goals["metric"] == "goals_for"
    assert goals["a_win_pct"] == pytest.approx(46.23082218, abs=1e-7)


def test_swapping_teams_swaps_the_result(db_file):
    ab = predict_match.predict_from_db(
        db_file, "Manchester City", "Wolverhampton Wanderers"
    )
    ba = predict_match.predict_from_db(
        db_file, "Wolverhampton Wanderers", "Manchester City"
    )
    assert ab["final"]["a_win_pct"] == ba["final"]["b_win_pct"] == 63.71
    assert ab["final"]["draw_pct"] == ba["final"]["draw_pct"] == 22.58


def test_unrounded_totals_add_up_to_100(db_file):
    raw = predict_match.predict_from_db(db_file, "Leeds", "Fulham")["raw"]
    assert sum(raw.values()) == pytest.approx(100.0)


def test_format_prediction_uses_team_a_team_b_order(db_file):
    text = predict_match.format_prediction(
        predict_match.predict_from_db(db_file, "Arsenal", "Chelsea")
    )
    assert "Arsenal (Team A) vs Chelsea (Team B)" in text
    assert "FINAL: Arsenal win 49.55% | Draw 26.46% | Chelsea win 23.98%" in text
    assert "Home" not in text and "Away" not in text
    assert "estimates, not guarantees" in text


def test_unknown_team_in_db_raises(db_file):
    with pytest.raises(ValueError):
        predict_match.predict_from_db(db_file, "Arsenal", "Barcelona")


def test_command_line_usage_message(capsys):
    assert predict_match.main(["predict_match.py"]) == 1
    assert "Usage" in capsys.readouterr().out


# ---------------------------------------------------------------- team names


def test_resolve_is_case_insensitive_and_knows_aliases():
    assert resolve_team_name("ARSENAL", TEAMS) == "Arsenal"
    assert resolve_team_name("man utd", TEAMS) == "Manchester United"
    assert resolve_team_name("Wolves", TEAMS) == "Wolverhampton Wanderers"
    assert resolve_team_name("spurs", TEAMS) == "Tottenham"


def test_resolve_refuses_to_guess():
    assert resolve_team_name("Manchester", TEAMS) is None  # City or United?
    assert resolve_team_name("Br", TEAMS) is None  # Brentford or Brighton?
    assert resolve_team_name("Brent", TEAMS) == "Brentford"  # unique partial is fine
    assert resolve_team_name("Barcelona", TEAMS) is None
    assert resolve_team_name("", TEAMS) is None


def test_find_teams_keeps_typed_order():
    assert find_teams_in_text("Spurs vs Man City?", TEAMS) == [
        "Tottenham",
        "Manchester City",
    ]
    assert find_teams_in_text("Manchester City v Arsenal", TEAMS) == [
        "Manchester City",
        "Arsenal",
    ]
    assert find_teams_in_text("nothing here", TEAMS) == []


def test_every_displayed_percentage_has_two_decimals(db_file):
    import re

    text = predict_match.format_prediction(
        predict_match.predict_from_db(db_file, "Arsenal", "Chelsea")
    )
    # Every "NN.NN%" style number, except the integer metric weights (30%, 20%).
    percents = re.findall(r"(\d+(?:\.\d+)?)%", text)
    decimals = [p for p in percents if "." in p]
    assert decimals and all(len(p.split(".")[1]) == 2 for p in decimals)
    assert "Arsenal win 46.23%, Draw 23.08%, Chelsea win 30.69%" in text


def test_breakdown_rounds_averages_and_hides_variance(db_file):
    text = predict_match.format_prediction(
        predict_match.predict_from_db(db_file, "Arsenal", "Chelsea")
    )
    assert (
        "Arsenal avg 1.868 | Chelsea avg 1.526 | difference mean 0.342 sd 1.669" in text
    )
    assert "var" not in text
