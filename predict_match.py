# predict_match.py
# Author: Hoang Phuc Vu
# The SAMANTHAA prediction calculator: Team A win / Draw / Team B win.
#
# HOW THE METHOD WORKS (agreed project settings, see settings.py)
# 1. Data: last season only (fixtures.csv, 380 matches); every match counts
#    equally; promoted teams use only the matches they played in that data.
# 2. For each team and each metric we take its overall per-match values
#    (home and away together - home advantage is ignored):
#       goals scored, goals conceded, xG, xGA
#    and compute the MEAN and the POPULATION variance (divide by n, not n-1).
# 3. For one metric, the difference D = A - B is treated as a normal
#    distribution. The teams are independent, so
#       mean(D) = mean(A) - mean(B)        Var(D) = Var(A) + Var(B)
# 4. Cutoffs of ±0.5 split D into three outcomes:
#       D > +0.5  -> Team A is better on this metric
#      -0.5..+0.5 -> draw
#       D < -0.5  -> Team B is better
#    For goals conceded and xGA the directions are REVERSED, because conceding
#    fewer goals means a better defence.
# 5. Final probability = 30% goals + 30% conceded + 20% xG + 20% xGA.
#    The math always uses the unrounded per-metric percentages; only the
#    DISPLAY rounds every percentage to 2 decimals (the nearest hundredth)
#    and averages, means and standard deviations to 3 decimals (the nearest
#    thousandth). Variances are used in the math but not displayed.
#
# Only the Python standard library is used (math, statistics), so there is
# nothing extra to install. Run it on its own:
#     python predict_match.py "Arsenal" "Chelsea"

import math
import statistics
import sys

from settings import (
    DB_FILE,
    DRAW_CUTOFF,
    LOWER_IS_BETTER,
    METRIC_LABELS,
    METRIC_WEIGHTS,
    SEASON,
)


def normal_cdf(x):
    """Standard normal cumulative probability P(Z <= x).

    math.erf gives the same answer as scipy.stats.norm.cdf without needing scipy.
    """
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def team_profile(match_rows):
    """Return {metric: (mean, population variance)} for one team.

    match_rows is a list of dicts, one per match, from the team's point of view
    (see database.team_match_rows): goals_for, goals_against, xg, xga.
    """
    if not match_rows:
        raise ValueError("A team needs at least one match to be profiled.")
    profile = {}
    for metric in METRIC_WEIGHTS:
        values = [float(row[metric]) for row in match_rows]
        # pvariance = population variance (divides by n), as the method requires.
        profile[metric] = (statistics.fmean(values), statistics.pvariance(values))
    return profile


def metric_probabilities(
    mean_a, var_a, mean_b, var_b, lower_is_better, cutoff=DRAW_CUTOFF
):
    """Compare two teams on ONE metric and return (A win, draw, B win).

    Returns probabilities between 0 and 1 that add up to 1, plus the mean and
    standard deviation of the difference so they can be shown in the breakdown.
    """
    diff_mean = mean_a - mean_b
    diff_sd = math.sqrt(var_a + var_b)  # independent teams: variances add

    if diff_sd == 0:
        # No spread at all (only possible with made-up data): the outcome is
        # certain, decided by where the difference sits relative to the cutoffs.
        above = 1.0 if diff_mean > cutoff else 0.0
        below = 1.0 if diff_mean < -cutoff else 0.0
    else:
        above = 1.0 - normal_cdf((cutoff - diff_mean) / diff_sd)  # P(D > +cutoff)
        below = normal_cdf((-cutoff - diff_mean) / diff_sd)  # P(D < -cutoff)
    middle = 1.0 - above - below  # P(-cutoff <= D <= +cutoff) = draw

    if lower_is_better:
        # Defensive metric: A conceding much LESS than B (D below -cutoff) is good for A.
        a_win, b_win = below, above
    else:
        # Attacking metric: A scoring much MORE than B (D above +cutoff) is good for A.
        a_win, b_win = above, below
    return a_win, middle, b_win, diff_mean, diff_sd


def predict(team_a, rows_a, team_b, rows_b, cutoff=DRAW_CUTOFF):
    """Run the full method for two teams and return a result dictionary.

    The dictionary holds the unrounded per-metric breakdown ("metrics"), the
    unrounded weighted totals ("raw") and the final rounded percentages ("final").
    """
    profile_a = team_profile(rows_a)
    profile_b = team_profile(rows_b)

    metrics = []
    totals = [0.0, 0.0, 0.0]  # running weighted sums: A win, draw, B win
    for metric, weight in METRIC_WEIGHTS.items():
        mean_a, var_a = profile_a[metric]
        mean_b, var_b = profile_b[metric]
        a_win, draw, b_win, diff_mean, diff_sd = metric_probabilities(
            mean_a, var_a, mean_b, var_b, metric in LOWER_IS_BETTER, cutoff
        )
        totals[0] += weight * a_win
        totals[1] += weight * draw
        totals[2] += weight * b_win
        metrics.append(
            {
                "metric": metric,
                "label": METRIC_LABELS[metric],
                "weight": weight,
                "mean_a": mean_a,
                "var_a": var_a,
                "mean_b": mean_b,
                "var_b": var_b,
                "diff_mean": diff_mean,
                "diff_sd": diff_sd,
                # Percentages kept at full precision on purpose (no rounding).
                "a_win_pct": a_win * 100,
                "draw_pct": draw * 100,
                "b_win_pct": b_win * 100,
            }
        )

    return {
        "team_a": team_a,
        "team_b": team_b,
        "matches_a": len(rows_a),
        "matches_b": len(rows_b),
        "cutoff": cutoff,
        "metrics": metrics,
        "raw": {
            "a_win_pct": totals[0] * 100,
            "draw_pct": totals[1] * 100,
            "b_win_pct": totals[2] * 100,
        },
        # The ONLY rounding in the whole method happens here.
        "final": {
            "a_win_pct": round(totals[0] * 100, 2),
            "draw_pct": round(totals[1] * 100, 2),
            "b_win_pct": round(totals[2] * 100, 2),
        },
    }


def predict_from_db(db_file, team_a, team_b):
    """Load both teams' matches from SQLite and run predict().

    team_a and team_b must be exact club names (tools.py resolves nicknames first).
    """
    import database  # imported here so the pure math above needs no database

    rows_a = database.team_match_rows(db_file, team_a)
    rows_b = database.team_match_rows(db_file, team_b)
    for name, rows in ((team_a, rows_a), (team_b, rows_b)):
        if not rows:
            raise ValueError(f"No matches found for {name}.")
    return predict(team_a, rows_a, team_b, rows_b)


def format_prediction(result):
    """Turn a predict() result into readable text for the chat and the CLI."""
    a, b = result["team_a"], result["team_b"]
    lines = [
        (
            f"{a} (Team A) vs {b} (Team B) - {SEASON} season data, "
            f"{result['matches_a']} and {result['matches_b']} matches, "
            f"cutoff ±{result['cutoff']}, home advantage ignored."
        ),
        "Per-metric breakdown:",
    ]
    for m in result["metrics"]:
        lines.append(
            f"- {m['label']} (weight {m['weight']:.0%}): "
            f"{a} avg {m['mean_a']:.3f} | {b} avg {m['mean_b']:.3f} | "
            f"difference mean {m['diff_mean']:.3f} sd {m['diff_sd']:.3f} -> "
            f"{a} win {m['a_win_pct']:.2f}%, Draw {m['draw_pct']:.2f}%, "
            f"{b} win {m['b_win_pct']:.2f}%"
        )
    final = result["final"]
    lines.append(
        f"FINAL: {a} win {final['a_win_pct']:.2f}% | "
        f"Draw {final['draw_pct']:.2f}% | {b} win {final['b_win_pct']:.2f}%"
    )
    lines.append("These probabilities are estimates, not guarantees.")
    return "\n".join(lines)


def main(argv):
    """Command-line entry point: python predict_match.py "Team A" "Team B"."""
    import database
    from team_names import resolve_team_name

    if len(argv) != 3:
        print('Usage: python predict_match.py "Team A" "Team B"')
        return 1
    database.setup_database(DB_FILE)  # builds the DB from the CSVs if needed
    known = database.team_names(DB_FILE)
    teams = []
    for typed in argv[1:]:
        name = resolve_team_name(typed, known)
        if name is None:
            print(f"Unknown team: {typed}. Known teams: {', '.join(known)}")
            return 1
        teams.append(name)
    if teams[0] == teams[1]:
        print("Please give two different teams.")
        return 1
    print(format_prediction(predict_from_db(DB_FILE, teams[0], teams[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
