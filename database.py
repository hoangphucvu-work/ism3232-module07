# database.py
# Hoang Phuc Vu

import os
import sqlite3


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
    """Run an INSERT or UPDATE, save it, and return the ID of the last row inserted."""
    conn = sqlite3.connect(db_file)
    cursor = conn.execute(sql, values)
    conn.commit()
    row_id = cursor.lastrowid
    conn.close()
    return row_id


def create_tables(db_file):
    """Create the tables and sample rows from schema.sql unless already present."""
    with open("schema.sql", encoding="utf-8") as f:
        script = f.read()
    conn = sqlite3.connect(db_file)
    conn.executescript(script)
    conn.commit()
    conn.close()


def reset_database(db_file):
    """Delete db_file if it exists and rebuild it cleanly from schema.sql."""
    if os.path.exists(db_file):
        os.remove(db_file)
    create_tables(db_file)


def find_order(db_file, order_id):
    """Return one order as a dict, or None if no order matches order_id exactly."""
    return query_one(db_file, "SELECT * FROM orders WHERE order_id = ?", (order_id,))


def all_orders(db_file):
    """Return every order sorted by order_id."""
    return query_all(db_file, "SELECT * FROM orders ORDER BY order_id")


def product_names(db_file):
    """Return a sorted list of all product names."""
    rows = query_all(db_file, "SELECT name FROM products ORDER BY name")
    return [row["name"] for row in rows]


def find_product(db_file, name):
    """Return one product as a dict, or None if no product matches name."""
    return query_one(db_file, "SELECT * FROM products WHERE name = ?", (name,))


def add_change_request(db_file, order_id, new_address):
    """File a new address change request waiting for staff and return its number."""
    sql = "INSERT INTO change_requests (order_id, new_address) VALUES (?, ?)"
    return change(db_file, sql, (order_id, new_address))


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
    """Approve one waiting request: update order address and mark approved once."""
    request = find_request(db_file, number)
    if request is None:
        return f"There is no request {number}."
    if request["status"] != "waiting":
        return f"Request {number} is already {request['status']}."
    conn = sqlite3.connect(db_file)
    conn.execute(
        "UPDATE orders SET address = ? WHERE order_id = ?",
        (request["new_address"], request["order_id"]),
    )
    conn.execute(
        "UPDATE change_requests SET status = 'approved' WHERE number = ?", (number,)
    )
    conn.commit()
    conn.close()
    return f"Request {number} approved."


def reject_request(db_file, number):
    """Reject one waiting request without modifying the order."""
    request = find_request(db_file, number)
    if request is None:
        return f"There is no request {number}."
    if request["status"] != "waiting":
        return f"Request {number} is already {request['status']}."
    sql = "UPDATE change_requests SET status = 'rejected' WHERE number = ?"
    change(db_file, sql, (number,))
    return f"Request {number} rejected."


def status_report(db_file):
    """Return order counts grouped by fulfillment status."""
    sql = (
        "SELECT status, COUNT(*) AS order_count "
        "FROM orders GROUP BY status ORDER BY status"
    )
    return query_all(db_file, sql)
