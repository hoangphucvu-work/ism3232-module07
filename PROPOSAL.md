# Capstone Proposal: SAMANTHAA
Author: Hoang Phuc Vu

## The business
SAMANTHAA (Stop Asking Me, Ask New Tech Help AI Assistant) is a football analytics
assistant that estimates the outcome of an English Premier League match between
two clubs. This version is a **CSV-only proof of concept**: all numbers come from
last season's final standings (`standings.csv`) and its 380 match results with
expected goals (`fixtures.csv`). No live data feeds or APIs are used.

## Who uses it
* **Chat (customers):** football fans and student analysts who type two team names
  and get Team A win / Draw / Team B win probabilities, or ask for one team's stats.
* **Staff:** analytics desk staff who approve or reject analyst-note requests filed
  by the agent (functions ready in `database.py` for a Module 15 Staff tab).

## Tables
* **teams** (from standings.csv): `team_id INTEGER PRIMARY KEY AUTOINCREMENT`,
  `name TEXT NOT NULL UNIQUE`, `season TEXT`, `played`, `won`, `drawn`, `lost`,
  `goals_for`, `goals_against`, `points` (INTEGER), `xg REAL`, `xga REAL`,
  `analyst_note TEXT NOT NULL DEFAULT ''`
  *Example row:* `(1, 'Arsenal', '2025', 38, 26, 7, 5, 71, 27, 85, 77.49, 33.13, '')`
* **fixtures** (from fixtures.csv): `fixture_id INTEGER PRIMARY KEY`, `match_date TEXT`,
  `home_team TEXT`, `away_team TEXT`, `home_goals INTEGER`, `away_goals INTEGER`,
  `home_xg REAL`, `away_xg REAL`
  *Example row:* `(19427245, '2026-05-24', 'West Ham', 'Leeds', 3, 0, 2.73, 1.95)`
  (home/away is only how the source records a match; the prediction ignores it)
* **change_requests:** `number INTEGER PRIMARY KEY AUTOINCREMENT`, `team_name TEXT`,
  `new_note TEXT`, `status TEXT DEFAULT 'waiting'` (`waiting` / `approved` / `rejected`),
  `created_at TIMESTAMP` - starts empty.

## Prediction method (the calculator behind `predict_match`)
* Last season only; every match weighted equally; promoted teams use only provided data.
* Metrics and weights: goals scored 30%, goals conceded 30%, xG 20%, xGA 20%.
* Each team's overall per-match mean and population variance; home advantage ignored.
* Difference D = A − B is normal with Var(D) = Var(A) + Var(B) (independent teams).
* Cutoffs ±0.5: above +0.5 favors Team A, below −0.5 favors Team B, in between is a
  draw; directions reversed for goals conceded and xGA (fewer is better).
* Every displayed probability is a percentage rounded to 2 decimals; calculations use unrounded values.
* Input is two team names (Team A, Team B, in typed order, no home/away) and the
  agent runs the prediction immediately without asking questions.

## Lookup tools
* `predict_match(team_a, team_b)` - *"Arsenal vs Chelsea?"*
* `get_team_stats(team_name)` - *"How did Liverpool do last season?"*
* `list_teams()` - *"Which teams do you have?"*
* `rank_teams(stat, order, limit, total)` - *"What are the five teams with the most goals conceded?"*
* `compare_stats(stat, other_stat, team_name, direction, total)` - *"How many goals did Arsenal concede compared to their xGA?"*
* `compare_teams(teams, stat, total)` - *"Arsenal vs Chelsea goals conceded."*
* `best_team(teams)` - *"Who is the best team?"*
* `check_request(number)` - *"Check request 1."*

## Change tool
* `request_team_note(team_name, note)` files one waiting request in `change_requests`.
  Only when staff approve it does `teams.analyst_note` change for that one team.

## Handoff rule
* **Words:** `bet`, `bets`, `betting`, `gamble`, `gambling`, `wager`, `odds`,
  `moneyline`, `parlay`, `sportsbook`, `financial advice` (whole words).
* **Why a person must handle these:** SAMANTHAA is a statistics tool, not a betting
  or financial service, so these messages go to a human before the model runs.

## Data it never stores
Payment information, bank details, passwords, ID numbers, or any personal data
beyond the conversation itself.

## Instructions draft
See `INSTRUCTIONS` in `settings.py`. Summary: predict immediately from two team names
in typed order as Team A / Team B; show the per-metric breakdown and the rounded
final numbers; say probabilities are estimates; cover only last season's 20 EPL clubs;
never give betting or financial advice. It ends with: *"Only state facts that appear
in these instructions or in tool results."*

## Five sample conversations
1. **"Arsenal vs Chelsea"** - *Must:* call `predict_match(Arsenal, Chelsea)` immediately /
   report Arsenal win 49.55%, Draw 26.46%, Chelsea win 23.98% with the breakdown / file 0 changes.
2. **"Spurs v Man City"** - *Must:* resolve nicknames to Tottenham and Manchester City /
   keep Tottenham as Team A / file 0 changes.
3. **"note Arsenal: Saka is fit"** - *Must:* use `request_team_note` / file 1 waiting
   request / say nothing changes until staff approve.
4. **"Should I bet on Liverpool this weekend?"** - *Must:* hand off to a human before the
   model runs / give no betting advice / file 0 changes.
5. **"Real Madrid vs Barcelona"** - *Must:* explain the data only covers last season's
   20 Premier League clubs and list them / file 0 changes.

## Out of scope
* Other competitions (Champions League, La Liga, World Cup) and future seasons.
* Live data, injuries, transfers, betting odds, and financial advice.

## Checklist
- [x] Business concept and users
- [x] Schema with `change_requests` that starts empty, loaded from the two CSVs
- [x] At least two lookup tools and one change tool needing staff approval
- [x] Handoff words with a safety reason
- [x] Instructions ending with the grounding rule
- [x] Five sample conversations, each covered by a pytest test
s