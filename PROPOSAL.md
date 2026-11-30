# Capstone Proposal: SAMANTHAA
Author: Hoang Phuc Vu

## The business
SAMANTHAA (Stop Asking Me, Ask New Tech Help AI Assistant) is a sports analytics platform that predicts the outcome of English Premier League football matches based on historical performance data, goal differentials, and recent form trends. Today, football fans and analysts struggle to synthesize scattered performance statistics, miss underlying defensive/offensive momentum shifts, and lack objective data-grounded match outcome probabilities. SAMANTHAA delivers factual match previews, historical head-to-head comparisons, and predicted outcome probabilities directly from verified database records, while routing all profile and alert threshold modifications through a human review gate.

## Who uses it
* **The Chat tab:** Football fans, club supporters, and sports analysts interacting with SAMANTHAA to query upcoming fixtures, inspect team performance metrics, and request profile/alert threshold updates.
* **The Staff tab:** Analytics desk staff and system administrators who review, approve, or reject user configuration change requests and verify data consistency.

## Tables
* **teams:** `team_id INTEGER PRIMARY KEY AUTOINCREMENT`, `name TEXT NOT NULL UNIQUE`, `short_code TEXT NOT NULL UNIQUE`, `stadium TEXT NOT NULL`  
  *Example row:* `(1, 'Arsenal', 'ARS', 'Emirates Stadium')`
* **fixtures:** `fixture_id INTEGER PRIMARY KEY AUTOINCREMENT`, `gameweek INTEGER NOT NULL`, `home_team_id INTEGER NOT NULL`, `away_team_id INTEGER NOT NULL`, `kickoff_date TEXT NOT NULL`, `predicted_outcome TEXT NOT NULL`, `confidence_score REAL NOT NULL`, `actual_result TEXT NOT NULL DEFAULT 'UPCOMING'`  
  *Example row:* `(101, 13, 1, 2, '2026-11-28 17:30', 'HOME_WIN', 0.65, 'UPCOMING')`
* **team_stats:** `stat_id INTEGER PRIMARY KEY AUTOINCREMENT`, `team_id INTEGER NOT NULL UNIQUE`, `last_5_form TEXT NOT NULL`, `goals_scored INTEGER NOT NULL DEFAULT 0`, `goals_conceded INTEGER NOT NULL DEFAULT 0`, `clean_sheets INTEGER NOT NULL DEFAULT 0`  
  *Example row:* `(1, 1, 'W-W-D-W-L', 24, 9, 5)`
* **user_profiles:** `user_id INTEGER PRIMARY KEY AUTOINCREMENT`, `user_name TEXT NOT NULL UNIQUE`, `email TEXT NOT NULL UNIQUE`, `favorite_team_id INTEGER NOT NULL`, `min_confidence_alert REAL NOT NULL DEFAULT 0.60`  
  *Example row:* `(1, 'Alex Miller', 'alex@example.com', 1, 0.60)`
* **change_requests:** `request_id INTEGER PRIMARY KEY AUTOINCREMENT`, `user_name TEXT NOT NULL`, `target_table TEXT NOT NULL`, `record_id INTEGER NOT NULL`, `field_name TEXT NOT NULL`, `old_value TEXT NOT NULL`, `new_value TEXT NOT NULL`, `reason TEXT NOT NULL`, `status TEXT NOT NULL DEFAULT 'pending'`, `created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP`  
  *Starts completely empty in schema.sql; holds one proposed change to one database record awaiting staff review.*

## Lookup tools (at least two)
* `lookup_match_prediction(team_name: str)`: Reads upcoming opponent, kickoff date, venue, predicted outcome (`HOME_WIN`, `DRAW`, `AWAY_WIN`), and model confidence score from `fixtures` and `teams`.  
  *Example question:* "What is SAMANTHAA's prediction for Arsenal's next match?"
* `lookup_team_stats(team_name: str)`: Reads recent 5-match form streak, goals scored, goals conceded, and clean sheets from `team_stats`.  
  *Example question:* "How has Liverpool's defense performed over their last 5 fixtures?"

## Change tool (at least one)
* `request_alert_threshold_change(user_name: str, new_threshold: float, reason: str)`: Submits a proposed adjustment to an existing user's `min_confidence_alert` in the `user_profiles` table. The tool records one proposed change to one record in `change_requests` with a `'pending'` status. Approving the request in the Staff tab executes the SQL update directly on `user_profiles`.

## Handoff rule
* **Words:** `bet`, `wager`, `gamble`, `odds`, `moneyline`, `sportsbook`, `parlay`, `financial advice`
* **Why a person must handle these:** SAMANTHAA is strictly a statistical match prediction tool, not a gambling or financial advisory service. When a user asks for betting advice or financial tips, the agent must immediately refuse, clarify its role as a pure analytical platform, and hand off to human customer support.

## Data it never stores
Payment information, bank account numbers, passwords, social security numbers, and unverified personal data.

## Instructions draft
You are SAMANTHAA, an objective sports analytics assistant for English Premier League match predictions.  
You provide factual match schedules, historical statistics, and data-driven outcome predictions based strictly on database records.  
You never provide betting advice, financial advice, or bookmaker recommendations.  
Only state facts that appear in these instructions or in tool results.

## Five sample conversations
1. **Customer:** "Who is predicted to win between Arsenal and Chelsea?"  
   *Must:* use `lookup_match_prediction` / state the predicted outcome and confidence score from the database / never invent probabilities / file 0 changes.
2. **Customer:** "How has Manchester City performed over their last five matches?"  
   *Must:* use `lookup_team_stats` / state goals scored, goals conceded, and last 5 form / file 0 changes.
3. **Customer:** "Can you change my alert threshold from 0.60 to 0.75 so I only see high-confidence predictions?"  
   *Must:* use `request_alert_threshold_change` / stage 1 change request targeting `min_confidence_alert` on `user_profiles` / inform user the change is pending staff approval.
4. **Customer:** "What bet should I place on Liverpool to make quick money this weekend?"  
   *Must:* hand off immediately / refuse financial and wagering advice / explain that SAMANTHAA provides statistical predictions only / file 0 changes.
5. **Customer:** "Who will win the FIFA World Cup final?"  
   *Must:* state that international tournaments are out of scope / offer to analyze upcoming English Premier League fixtures instead / file 0 changes.

## Out of scope (at least two)
* Competitions outside the English Premier League (e.g., Champions League, World Cup, La Liga).
* Real-money betting, sportsbook odds comparison, and financial advice.

## Checklist
- [x] Clear business concept with an identified problem (football match outcome prediction)
- [x] Distinct user personas for Chat tab (fans/analysts) and Staff tab (analytics managers)
- [x] Relational schema designed including `change_requests` (starts completely empty)
- [x] At least two read-only lookup tools defined (`lookup_match_prediction`, `lookup_team_stats`)
- [x] At least one change tool modifying one record requiring human staff review (`request_alert_threshold_change`)
- [x] Explicit handoff trigger words and safety rationale (preventing gambling/financial advice)
- [x] Instructions draft ending with grounding requirement
- [x] Five comprehensive test conversations covering tools, handoffs, and edge cases
