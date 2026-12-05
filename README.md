# SAMANTHAA - English Premier League Match Predictor

**Author:** Hoang Phuc Vu · **Course:** [ISM3232 Business Application Development](https://markumreed.github.io/ism3232/index.html) (Unit 4 Capstone Build, Modules 13–16)

SAMANTHAA (*Stop Asking Me, Ask New Tech Help AI Assistant*) is a chat agent that
predicts **Team A win / Draw / Team B win** probabilities for two English Premier
League clubs. This is a **proof of concept**: it uses only two CSV files from the
2025-26 season (20 clubs, 380 matches). There are no live APIs and no network calls.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

streamlit run app.py               # web app: Chat tab + Staff tab (http://localhost:8501)
python main.py                     # terminal chat (uses Ollama if it is running, otherwise offline rules)
python main.py --offline           # chat with the offline KeywordModel only
python predict_match.py "Arsenal" "Chelsea"   # one prediction, no chat
pytest                             # run the test suite
```

Example chat:

```
You: Arsenal vs Chelsea
SAMANTHAA: Arsenal (Team A) vs Chelsea (Team B) - 2025-26 season data, 38 and 38 matches, cutoff ±0.5, home advantage ignored.
Per-metric breakdown:
- Goals scored (weight 30%): ... -> Arsenal win 46.23%, Draw 23.08%, Chelsea win 30.69%
...
FINAL: Arsenal win 49.55% | Draw 26.46% | Chelsea win 23.98%
These probabilities are estimates, not guarantees.
```

Other things to try: `Spurs v Man City`, `Liverpool` (one team's stats), `list teams`,
`note Arsenal: Saka is fit` (files a staff request), `check request 1`,
`Should I bet on Arsenal?` (handed off to a human).

### Team stats questions

Stats are shown **per 90** (per match) by default; add "total" for season totals.
Percentages (win, draw and loss rates) use 2 decimals; every other number uses 3.

| Ask | What you get |
|---|---|
| `How many goals did Arsenal concede compared to their xGA?` | One team, two stats, and the difference |
| `What are the five teams with the most goals conceded?` | A ranking (top 5 if no number is given) |
| `What teams scored more goals per match than their xG?` | Every team where one stat beats the other, biggest gap first |
| `Arsenal vs Chelsea goals conceded` | Named teams side by side (a stat in the message means stats, not a prediction; start with "predict" to force a prediction) |
| `Is Arsenal better than Chelsea?` | The team more likely to win, from the prediction |
| `Who is the best team?` | Top 3 attack, defence and net rating |
| `top 10 best defence`, `Liverpool totals`, `most draws in total` | Rankings, totals |

Stats available: points, wins, draws, losses, goals scored, goals conceded, xG,
xGA, goal difference, goals minus xG, and attack, defence and net ratings.

* **Ratings** use the project weights: attack = 60% goals scored + 40% xG per 90,
  defence = 60% goals conceded + 40% xGA per 90 (lower is better), net = attack − defence.
* **Ties** share a rank (`5=`) and the next rank is skipped (two teams 5= → next is 7th).
  Ties are judged on the number shown, and teams tied at the cutoff are all shown.
* Shots, possession, player stats and home/away splits are not in the data.

## Streamlit web app (Module 15)

```bash
streamlit run app.py
# then open http://localhost:8501
```

* **Chat tab** - the same `SupportChatbot`, tools and guardrails as `main.py`
  (betting handoff, checked tools, EPL-only scope). Predictions show the
  per-metric breakdown and the final Team A win / Draw / Team B win line.
  The chat history lives in `st.session_state`, so it survives Streamlit reruns.
* **Sidebar toggle "Try Ollama"** - off by default (offline keyword model). When on,
  Ollama is asked first and the keyword model answers automatically if Ollama is not
  installed or not running, so the app always works offline.
* **Staff tab** - the approval queue for the note tool (see below), behind a passcode.

### How staff approval works

1. A user types e.g. `note Arsenal: Saka is fit` in the Chat tab. The
   `request_team_note` tool only *files* a request with status `waiting`.
2. Staff open the **Staff** tab, enter the passcode, and see every pending request
   (number, team, note, created time, status) with **Approve** and **Reject** buttons.
3. Approve calls `database.approve_request()` - the note is saved to the team once and
   the request becomes `approved`. Reject calls `database.reject_request()` - nothing
   changes. Decided requests appear in the **History** table, with counts at the top.
4. Approved notes appear in that team's stats (`get_team_stats`). They **never affect
   predictions**, which use only last season's match data. The note tool exists because
   the capstone requires one change tool that waits for human approval.

### Staff passcode

The passcode is read from the environment variable `SAMANTHAA_STAFF_PASSCODE`.
If it is not set, the documented proof-of-concept default **`staff-demo`** is used
(`DEFAULT_STAFF_PASSCODE` in `settings.py`). That default is public on purpose and is
not a secret - set your own before showing the app to anyone:

```bash
export SAMANTHAA_STAFF_PASSCODE="choose-your-own"   # Windows PowerShell: $env:SAMANTHAA_STAFF_PASSCODE="..."
streamlit run app.py
```

Optional: `SAMANTHAA_DB=/path/to/other.db streamlit run app.py` uses a different database file.

## How the prediction works

| Setting | Value |
|---|---|
| Data | Last season only (`data/fixtures.csv`), every match weighted equally; promoted teams use only their provided matches |
| Metrics and weights | Goals scored 30%, goals conceded 30%, xG 20%, xGA 20% |
| Team stats | Overall per-match (per 90) mean and **population** variance; home advantage ignored |
| Comparison | Difference D = A − B is normal with mean μA − μB and Var(D) = Var(A) + Var(B) (independent teams) |
| Cutoffs | D > +0.5 → Team A, −0.5…+0.5 → Draw, D < −0.5 → Team B (reversed for conceded goals and xGA) |
| Rounding | Displayed percentages use 2 decimals and every other number 3 decimals; the math uses unrounded values |
| Input | Two team names (Team A, Team B, in the order typed). Case-insensitive, with common nicknames (Spurs, Wolves, Man Utd…) |

The ±0.5 cutoff was chosen by back-testing on all 380 matches (lowest log loss,
a predicted draw rate of about 27.5% against the real 27.37%, and 50.3% accuracy).

## Project layout

```
samanthaa/
├── app.py             # Streamlit web app: Chat tab + Staff tab (streamlit run app.py)
├── app_helpers.py     # plain-Python helpers for app.py (tested without Streamlit)
├── main.py            # terminal chat loop (python main.py)
├── agent.py           # SupportChatbot: rules first, model decides, toolbox checks
├── tools.py           # SamanthaaTools: 9 tools + run(), the single checked door
├── team_stats.py      # per-90 stats, rankings, comparisons and ratings
├── predict_match.py   # the prediction calculator (also a command-line script)
├── team_names.py      # case-insensitive names and nicknames -> exact club names
├── database.py        # SQLite layer: loads the CSVs, ? placeholders, change requests
├── schema.sql         # teams, fixtures, change_requests tables
├── settings.py        # instructions, cutoffs, weights, aliases, handoff words
├── keyword_model.py   # offline rule-based model (no AI needed)
├── ollama_model.py    # optional local AI model through Ollama
├── fallback_model.py  # try Ollama first, fall back to the keyword model
├── fake_model.py      # scripted model for tests
├── data/              # standings.csv and fixtures.csv (last season)
├── tests/             # pytest tests (agent, tools, database, prediction, app)
├── PROPOSAL.md        # capstone proposal
└── requirements.txt
```

The SQLite file `samanthaa.db` is created automatically from the CSVs the first
time you run the app; delete it any time to rebuild from scratch.

## Tools

| Tool | Type | What it does |
|---|---|---|
| `predict_match(team_a, team_b)` | lookup | Runs the prediction and returns the breakdown and final numbers |
| `get_team_stats(team_name, total)` | lookup | One team's rates and per-90 stats (season totals if asked) |
| `rank_teams(stat, order, limit, total)` | lookup | Top N teams on a stat (default 5, ties at the cutoff shown) |
| `compare_stats(stat, other_stat, team_name, direction, total)` | lookup | Two stats for one team, or every team where one beats the other |
| `compare_teams(teams, stat, total)` | lookup | Named teams side by side on a stat or their main stats |
| `best_team(teams)` | lookup | Better of two teams (more likely to win), or attack/defence/net rankings |
| `list_teams()` | lookup | Lists the 20 clubs in the data |
| `request_team_note(team_name, note)` | change | Files a *waiting* request; the team only changes after staff approve it |
| `check_request(number)` | lookup | Shows whether a request is waiting, approved or rejected |

Staff approve or reject requests in the Streamlit **Staff** tab, which calls
`database.approve_request(db_file, number)` / `database.reject_request(db_file, number)`.

## Safety checklist

- [x] Betting, gambling, odds and financial-advice messages are handed to a human **before** the model runs (whole-word match, so "between" does not trigger it).
- [x] Every tool request passes through `SamanthaaTools.run()`; teams, notes and request numbers the user never typed are refused.
- [x] Teams outside last season's Premier League get a helpful error listing the known clubs.
- [x] All SQL uses `?` placeholders (tested against SQL-injection strings).
- [x] The agent can only *file* changes; nothing in `teams` changes without staff approval.
- [x] The tool loop is capped (`MAX_TOOL_ROUNDS`) and a crashing or missing model returns a safe reply.
- [x] No personal, account or payment data is requested or stored.
- [x] The Staff tab is behind a passcode read from an environment variable (documented demo default, no real secret in the code).
- [x] Tests use `FakeModel` / `KeywordModel`, so `pytest` never needs Ollama or the internet. The `AppTest` smoke tests for `app.py` are skipped automatically if Streamlit is not installed.

## Limitations

This is a statistical estimate from a single season of data: it ignores home
advantage, injuries, transfers and form changes. It is not betting advice.
