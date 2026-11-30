# database.py
# Author: Vu Hoang Phuc
# SQLite data layer for SAMANTHAA — English Premier League Match Predictor.

import os
import sqlite3

VALID_CHANGE_TYPES = {"squad_update", "form_correction", "fixture_update"}


def query_all(db_file, sql, values=()):
    """Run a SELECT and return every row as a dictionary."""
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
    """Run an INSERT or UPDATE, save it, and return the last inserted row ID."""
    conn = sqlite3.connect(db_file)
    cursor = conn.execute(sql, values)
    conn.commit()
    row_id = cursor.lastrowid
    conn.close()
    return row_id


def create_tables(db_file):
    """Create the tables and sample rows from schema.sql unless already there."""
    with open("schema.sql", encoding="utf-8") as f:
        script = f.read()
    conn = sqlite3.connect(db_file)
    conn.executescript(script)
    conn.commit()
    conn.close()


def reset_database(db_file):
    """Delete db_file if present and rebuild it cleanly from schema.sql."""
    if os.path.exists(db_file):
        os.remove(db_file)
    create_tables(db_file)


def find_team(db_file, team_name):
    """Return one EPL team as a dict, or None if no exact match exists."""
    return query_one(db_file, "SELECT * FROM teams WHERE team_name = ?", (team_name,))


def all_teams(db_file):
    """Return every EPL team ordered by points descending, then name."""
    return query_all(db_file, "SELECT * FROM teams ORDER BY points DESC, team_name ASC")


def team_names(db_file):
    """Return a sorted list of all EPL team names."""
    rows = query_all(db_file, "SELECT team_name FROM teams ORDER BY team_name")
    return [row["team_name"] for row in rows]


def find_match(db_file, match_id):
    """Return one match by exact match_id, or None if not found."""
    return query_one(db_file, "SELECT * FROM matches WHERE match_id = ?", (match_id,))


def find_match_by_teams(db_file, home_team, away_team):
    """Return one match matching exact home_team and away_team, or None."""
    sql = "SELECT * FROM matches WHERE home_team = ? AND away_team = ?"
    return query_one(db_file, sql, (home_team, away_team))


def all_matches(db_file):
    """Return every EPL match sorted by match_id."""
    return query_all(db_file, "SELECT * FROM matches ORDER BY match_id")


def add_change_request(db_file, change_type, target_id, new_value):
    """File a pending staff-approval request and return its request number."""
    if change_type not in VALID_CHANGE_TYPES:
        raise ValueError(f"Unsupported change_type: {change_type}")
    sql = (
        "INSERT INTO change_requests (change_type, target_id, new_value) "
        "VALUES (?, ?, ?)"
    )
    return change(db_file, sql, (change_type, target_id, new_value))


def find_request(db_file, number):
    """Return one change request by number, or None if not found."""
    return query_one(
        db_file, "SELECT * FROM change_requests WHERE number = ?", (number,)
    )


def waiting_requests(db_file):
    """Return all change requests still waiting for staff, oldest first."""
    sql = "SELECT * FROM change_requests WHERE status = 'waiting' ORDER BY number"
    return query_all(db_file, sql)


def approve_request(db_file, number):
    """Approve one waiting request: apply the update once and mark approved."""
    request = find_request(db_file, number)
    if request is None:
        return f"There is no request {number}."
    if request["status"] != "waiting":
        return f"Request {number} is already {request['status']}."

    change_type = request["change_type"]
    target_id = request["target_id"]
    new_value = request["new_value"]

    conn = sqlite3.connect(db_file)
    if change_type == "squad_update":
        conn.execute(
            "UPDATE teams SET injury_note = ? WHERE team_name = ?",
            (new_value, target_id),
        )
    elif change_type == "form_correction":
        conn.execute(
            "UPDATE teams SET recent_form = ? WHERE team_name = ?",
            (new_value, target_id),
        )
    elif change_type == "fixture_update":
        conn.execute(
            "UPDATE matches SET status = ? WHERE match_id = ?",
            (new_value, target_id),
        )
    else:
        conn.close()
        return f"Unknown change type: {change_type}."

    conn.execute(
        "UPDATE change_requests SET status = 'approved' WHERE number = ?", (number,)
    )
    conn.commit()
    conn.close()
    return f"Request {number} approved."


def reject_request(db_file, number):
    """Reject one waiting request without modifying teams or matches."""
    request = find_request(db_file, number)
    if request is None:
        return f"There is no request {number}."
    if request["status"] != "waiting":
        return f"Request {number} is already {request['status']}."
    sql = "UPDATE change_requests SET status = 'rejected' WHERE number = ?"
    change(db_file, sql, (number,))
    return f"Request {number} rejected."


def status_report(db_file):
    """Return match counts grouped by fixture status."""
    sql = (
        "SELECT status, COUNT(*) AS match_count "
        "FROM matches GROUP BY status ORDER BY status"
    )
    return query_all(db_file, sql)
