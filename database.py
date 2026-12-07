# database.py
# Author: Hoang Phuc Vu
# SQLite data layer for SAMANTHAA (Module 14: sqlite3, ? placeholders, tested).
#
# This is the ONLY file that talks to SQLite. Tools and the agent call these
# small functions instead of writing SQL themselves, which keeps the SQL in one
# place and makes every function easy to test with pytest's tmp_path.
#
# Safety rule from the course: values always go in through "?" placeholders,
# NEVER through f-strings, so text like "Arsenal'; DROP TABLE teams;--" is
# treated as plain text and cannot run as SQL (SQL injection).

import csv
import re
import sqlite3

from settings import FIXTURES_CSV, SCHEMA_FILE, STANDINGS_CSV, STATS

# ---------------------------------------------------------------------------
# Three helpers used by every other function (the Module 14 pattern)
# ---------------------------------------------------------------------------


def query_all(db_file, sql, values=()):
    """Run a SELECT and return every row as a list of dictionaries.

    sqlite3.Row lets us read columns by name (row["name"]); converting each row
    to a plain dict makes the results easy to print and compare in tests.
    """
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, values).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def query_one(db_file, sql, values=()):
    """Run a SELECT and return the first row as a dictionary, or None."""
    rows = query_all(db_file, sql, values)
    if rows == []:
        return None
    return rows[0]


def change(db_file, sql, values=()):
    """Run an INSERT or UPDATE, save it with commit(), and return the new row id."""
    conn = sqlite3.connect(db_file)
    cursor = conn.execute(sql, values)
    conn.commit()  # without commit() the change is thrown away on close
    row_id = cursor.lastrowid
    conn.close()
    return row_id


# ---------------------------------------------------------------------------
# Building the database
# ---------------------------------------------------------------------------


def create_tables(db_file, schema_file=SCHEMA_FILE):
    """Create the empty tables from schema.sql (safe to run many times)."""
    with open(schema_file, encoding="utf-8") as f:
        script = f.read()
    conn = sqlite3.connect(db_file)
    old_requests = needs_upgrade(conn)
    if old_requests:
        # Keep the old table aside; schema.sql then creates the new one.
        conn.execute("ALTER TABLE change_requests RENAME TO old_change_requests")
    conn.executescript(script)  # executescript runs several statements at once
    if old_requests:
        # Copy every old request across as a note, keeping its number.
        conn.execute(
            "INSERT INTO change_requests "
            "(number, kind, team_name, new_note, status, created_at) "
            "SELECT number, 'note', team_name, new_note, status, created_at "
            "FROM old_change_requests"
        )
        conn.execute("DROP TABLE old_change_requests")
    conn.commit()
    conn.close()


def needs_upgrade(conn):
    """Return True if change_requests is the older version with no 'kind' column.

    Databases built before nicknames and stat words were added only stored
    notes. create_tables() copies their requests into the new table.
    """
    columns = [row[1] for row in conn.execute("PRAGMA table_info(change_requests)")]
    return columns != [] and "kind" not in columns


def parse_score(score):
    """Turn a score string like '3-0' into the tuple (3, 0).

    Raises ValueError for anything that is not 'number-number', so bad data
    is noticed immediately instead of silently becoming wrong statistics.
    """
    match = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", str(score))
    if match is None:
        raise ValueError(f"Bad score in fixtures.csv: {score!r}")
    return int(match.group(1)), int(match.group(2))


def load_csv_data(db_file, standings_csv=STANDINGS_CSV, fixtures_csv=FIXTURES_CSV):
    """Copy the two CSV files into the teams and fixtures tables.

    INSERT OR IGNORE skips rows that already exist (same team name or same
    fixture_id), so loading twice never creates duplicate rows.
    """
    conn = sqlite3.connect(db_file)

    # 1) teams <- standings.csv (one row per club)
    with open(standings_csv, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            conn.execute(
                "INSERT OR IGNORE INTO teams (name, season, played, won, drawn, "
                "lost, goals_for, goals_against, points, xg, xga) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["club"].strip(),
                    row["season"],
                    int(row["played"]),
                    int(row["won"]),
                    int(row["drawn"]),
                    int(row["lost"]),
                    int(row["gf"]),
                    int(row["ga"]),
                    int(row["points"]),
                    float(row["xg"]),
                    float(row["xga"]),
                ),
            )

    # 2) fixtures <- fixtures.csv (one row per match)
    with open(fixtures_csv, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            home_goals, away_goals = parse_score(row["score"])
            conn.execute(
                "INSERT OR IGNORE INTO fixtures (fixture_id, match_date, "
                "home_team, away_team, home_goals, away_goals, home_xg, away_xg) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    int(row["fixture_id"]),
                    row["date"],
                    row["home"].strip(),
                    row["away"].strip(),
                    home_goals,
                    away_goals,
                    float(row["home_xg"]),
                    float(row["away_xg"]),
                ),
            )

    conn.commit()
    conn.close()


def setup_database(db_file):
    """Create the tables and load the CSV data. Call this once at start-up."""
    create_tables(db_file)
    load_csv_data(db_file)


def reset_database(db_file):
    """Delete every table, then build them again from schema.sql.

    aliases and change_requests are dropped first because they refer to other
    tables. The CSV data is loaded again afterwards, so every evaluation run
    starts from the same 20 teams and 380 matches with no change requests and
    no approved nicknames or handoffs.
    """
    conn = sqlite3.connect(db_file)
    conn.execute("DROP TABLE IF EXISTS handoffs")
    conn.execute("DROP TABLE IF EXISTS aliases")
    conn.execute("DROP TABLE IF EXISTS change_requests")
    conn.execute("DROP TABLE IF EXISTS fixtures")
    conn.execute("DROP TABLE IF EXISTS teams")
    conn.commit()
    conn.close()
    create_tables(db_file)
    load_csv_data(db_file)


# ---------------------------------------------------------------------------
# Read-only lookups (used by the lookup tools)
# ---------------------------------------------------------------------------


def find_team(db_file, team_name):
    """Return one team's standings row as a dict, or None (exact name only)."""
    return query_one(db_file, "SELECT * FROM teams WHERE name = ?", (team_name,))


def all_teams(db_file):
    """Return every team, ordered like a league table (points, then name)."""
    return query_all(db_file, "SELECT * FROM teams ORDER BY points DESC, name ASC")


def team_names(db_file):
    """Return an alphabetical list of the club names in the database."""
    rows = query_all(db_file, "SELECT name FROM teams ORDER BY name")
    return [row["name"] for row in rows]


def all_fixtures(db_file):
    """Return every match, oldest first."""
    return query_all(db_file, "SELECT * FROM fixtures ORDER BY match_date, fixture_id")


def team_match_rows(db_file, team_name):
    """Return one row PER MATCH for a team, seen from that team's side.

    The source data stores each match as home/away. Because the prediction
    ignores home advantage, we flip every match so the chosen team is always
    "for" and the opponent is always "against". The two SELECTs are glued
    together with UNION ALL (ALL keeps every row, even identical ones).

    Each dict has: goals_for, goals_against, xg, xga.
    """
    sql = (
        "SELECT home_goals AS goals_for, away_goals AS goals_against, "
        "       home_xg AS xg, away_xg AS xga "
        "FROM fixtures WHERE home_team = ? "
        "UNION ALL "
        "SELECT away_goals AS goals_for, home_goals AS goals_against, "
        "       away_xg AS xg, home_xg AS xga "
        "FROM fixtures WHERE away_team = ?"
    )
    return query_all(db_file, sql, (team_name, team_name))


def head_to_head(db_file, team_a, team_b):
    """Return last season's matches between two teams (either venue)."""
    sql = (
        "SELECT * FROM fixtures "
        "WHERE (home_team = ? AND away_team = ?) "
        "   OR (home_team = ? AND away_team = ?) "
        "ORDER BY match_date"
    )
    return query_all(db_file, sql, (team_a, team_b, team_b, team_a))


# ---------------------------------------------------------------------------
# Change requests: the single checked door (Module 12 / 15)
# ---------------------------------------------------------------------------


def add_change_request(db_file, team_name, new_note):
    """File a WAITING request to set a team's analyst note; return its number.

    This only records the request. The teams table is not touched until a
    staff member calls approve_request().
    """
    if find_team(db_file, team_name) is None:
        raise ValueError(f"Unknown team: {team_name}")
    sql = "INSERT INTO change_requests (team_name, new_note) VALUES (?, ?)"
    return change(db_file, sql, (team_name, new_note))


def add_alias_request(db_file, kind, target, word):
    """File a WAITING request for a new nickname or stat word; return its number.

    kind="team_alias": target is an exact club name, word a nickname for it.
    kind="stat_alias": target is a stat key (see settings.STATS), word another
    name for that stat. Nothing is understood differently until staff approve.
    """
    if kind == "team_alias":
        if find_team(db_file, target) is None:
            raise ValueError(f"Unknown team: {target}")
        sql = (
            "INSERT INTO change_requests (kind, team_name, new_note) "
            "VALUES ('team_alias', ?, ?)"
        )
    elif kind == "stat_alias":
        if target not in STATS:
            raise ValueError(f"Unknown stat: {target}")
        sql = (
            "INSERT INTO change_requests (kind, stat, new_note) "
            "VALUES ('stat_alias', ?, ?)"
        )
    else:
        raise ValueError(f"Unknown request kind: {kind}")
    return change(db_file, sql, (target, word))


def waiting_alias_request(db_file, word):
    """Return the waiting nickname / stat word request for word, or None."""
    sql = (
        "SELECT * FROM change_requests WHERE status = 'waiting' "
        "AND kind IN ('team_alias', 'stat_alias') AND new_note = ? ORDER BY number"
    )
    return query_one(db_file, sql, (word,))


def approved_aliases(db_file, kind):
    """Return {alias: target} for the approved 'team' or 'stat' aliases."""
    rows = query_all(
        db_file, "SELECT alias, target FROM aliases WHERE kind = ?", (kind,)
    )
    return {row["alias"]: row["target"] for row in rows}


def all_aliases(db_file):
    """Return every approved alias (for the Staff tab), teams first."""
    return query_all(db_file, "SELECT * FROM aliases ORDER BY kind DESC, target, alias")


def remove_alias(db_file, alias):
    """Staff action: forget an approved nickname or stat word."""
    if query_one(db_file, "SELECT * FROM aliases WHERE alias = ?", (alias,)) is None:
        return f"'{alias}' is not an approved nickname or stat word."
    change(db_file, "DELETE FROM aliases WHERE alias = ?", (alias,))
    return f"'{alias}' removed."


def find_request(db_file, number):
    """Return one change request by its number, or None."""
    return query_one(
        db_file, "SELECT * FROM change_requests WHERE number = ?", (number,)
    )


def waiting_requests(db_file):
    """Return every request still waiting for staff, oldest first."""
    sql = "SELECT * FROM change_requests WHERE status = 'waiting' ORDER BY number"
    return query_all(db_file, sql)


def all_requests(db_file):
    """Return every change request (any status), newest first."""
    return query_all(db_file, "SELECT * FROM change_requests ORDER BY number DESC")


def decided_requests(db_file):
    """Return the approved and rejected requests (the staff history), newest first."""
    sql = (
        "SELECT * FROM change_requests WHERE status IN ('approved', 'rejected') "
        "ORDER BY number DESC"
    )
    return query_all(db_file, sql)


def approve_request(db_file, number):
    """Staff action: apply a waiting request ONCE and mark it approved."""
    request = find_request(db_file, number)
    if request is None:
        return f"There is no request {number}."
    if request["status"] != "waiting":
        return f"Request {number} is already {request['status']}."

    kind = request.get("kind") or "note"
    if kind != "note":
        word = request["new_note"]
        taken = query_one(db_file, "SELECT * FROM aliases WHERE alias = ?", (word,))
        if taken is not None:
            return (
                f"Request {number} cannot be approved: '{word}' already means "
                f"{taken['target']}. Reject it instead."
            )

    # Both changes happen on one connection and are saved by one commit, so we
    # never end up with the data changed but the request still "waiting".
    conn = sqlite3.connect(db_file)
    if kind == "note":
        conn.execute(
            "UPDATE teams SET analyst_note = ? WHERE name = ?",
            (request["new_note"], request["team_name"]),
        )
    else:
        target = request["team_name"] if kind == "team_alias" else request["stat"]
        conn.execute(
            "INSERT INTO aliases (alias, kind, target, request_number) "
            "VALUES (?, ?, ?, ?)",
            (request["new_note"], kind.split("_")[0], target, number),
        )
    conn.execute(
        "UPDATE change_requests SET status = 'approved' WHERE number = ?", (number,)
    )
    conn.commit()
    conn.close()
    return f"Request {number} approved."


def reject_request(db_file, number):
    """Staff action: reject a waiting request without changing any team."""
    request = find_request(db_file, number)
    if request is None:
        return f"There is no request {number}."
    if request["status"] != "waiting":
        return f"Request {number} is already {request['status']}."
    change(
        db_file,
        "UPDATE change_requests SET status = 'rejected' WHERE number = ?",
        (number,),
    )
    return f"Request {number} rejected."


def status_report(db_file):
    """Return how many change requests are in each status (a GROUP BY report)."""
    sql = (
        "SELECT status, COUNT(*) AS request_count "
        "FROM change_requests GROUP BY status ORDER BY status"
    )
    return query_all(db_file, sql)


# ---------------------------------------------------------------------------
# Handoffs: questions passed to a human
# ---------------------------------------------------------------------------


def add_handoff(db_file, message, reason, trigger_word=""):
    """Record a question the chatbot passed to a human; return its number.

    reason is 'handoff_word' (e.g. the customer said "bet") or
    'too_many_rounds' (the chatbot could not finish the answer).
    """
    sql = "INSERT INTO handoffs (message, reason, trigger_word) VALUES (?, ?, ?)"
    return change(db_file, sql, (message, reason, trigger_word))


def find_handoff(db_file, number):
    """Return one handoff by its number, or None."""
    return query_one(db_file, "SELECT * FROM handoffs WHERE number = ?", (number,))


def open_handoffs(db_file):
    """Return every handoff still waiting for staff, oldest first."""
    sql = "SELECT * FROM handoffs WHERE status = 'open' ORDER BY number"
    return query_all(db_file, sql)


def decided_handoffs(db_file):
    """Return the answered and closed handoffs, newest first."""
    sql = "SELECT * FROM handoffs WHERE status != 'open' ORDER BY number DESC"
    return query_all(db_file, sql)


def answer_handoff(db_file, number, reply):
    """Staff action: save a reply to an open handoff and mark it answered."""
    handoff = find_handoff(db_file, number)
    if handoff is None:
        return f"There is no handoff {number}."
    if handoff["status"] != "open":
        return f"Handoff {number} is already {handoff['status']}."
    reply = str(reply).strip()
    if reply == "":
        return "Write a reply first."
    change(
        db_file,
        "UPDATE handoffs SET status = 'answered', staff_reply = ?, "
        "decided_at = CURRENT_TIMESTAMP WHERE number = ?",
        (reply, number),
    )
    return f"Reply sent for handoff {number}."


def close_handoff(db_file, number):
    """Staff action: close an open handoff without a reply (e.g. spam)."""
    handoff = find_handoff(db_file, number)
    if handoff is None:
        return f"There is no handoff {number}."
    if handoff["status"] != "open":
        return f"Handoff {number} is already {handoff['status']}."
    change(
        db_file,
        "UPDATE handoffs SET status = 'closed', decided_at = CURRENT_TIMESTAMP "
        "WHERE number = ?",
        (number,),
    )
    return f"Handoff {number} closed."


def handoff_report(db_file):
    """Return how many handoffs are in each status (a GROUP BY report)."""
    sql = (
        "SELECT status, COUNT(*) AS handoff_count "
        "FROM handoffs GROUP BY status ORDER BY status"
    )
    return query_all(db_file, sql)
