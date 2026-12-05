# SAMANTHAA - English Premier League Match Predictor

**Author:** Hoang Phuc Vu · **Course:** [ISM3232 Business Application Development](https://markumreed.github.io/ism3232/index.html) (Unit 4 Capstone Build, Modules 13–16)

SAMANTHAA (*Stop Asking Me, Ask New Tech Help AI Assistant*) is a chat agent that
predicts **Team A win / Draw / Team B win** probabilities for two English Premier
League clubs. This is a **proof of concept**: it uses only two CSV files from last
season (20 clubs, 380 matches). There are no live APIs and no network calls.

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
SAMANTHAA: Arsenal (Team A) vs Chelsea (Team B) - last season's data, 38 and 38 matches, cutoff ±0.5, home advantage ignored.
Per-metric breakdown (unrounded):
- Goals scored (weight 30%): ... -> Arsenal win 46.23082217996102%, Draw 23.078644163349637%, Chelsea win 30.690533656689347%
...
FINAL: Arsenal win 49.55% | Draw 26.46% | Chelsea win 23.98%
These probabilities are estimates, not guarantees.
```

Other things to try: `Spurs v Man City`, `Liverpool` (one team's stats), `list teams`,
`note Arsenal: Saka is fit` (files a staff request), `check request 1`,
`Should I bet on Arsenal?` (handed off to a human).

## Streamlit web app (Module 15)

```bash
streamlit run app.py
# then open http://localhost:8501
```

* **Chat tab** - the same `SupportChatbot`, tools and guardrails as `main.py`
  (betting handoff, checked tools, EPL-only scope). Predictions show the
  unrounded per-metric breakdown and the final Team A win / Draw / Team B win line.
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
| Rounding | Per-metric percentages are not rounded; only the final three numbers are rounded to 2 decimals |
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
├── tools.py           # SamanthaaTools: 5 tools + run(), the single checked door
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
| `get_team_stats(team_name)` | lookup | Final standings plus per-match goals, xG and xGA |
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
