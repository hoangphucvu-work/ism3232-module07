# tests/test_database.py
import database


def make_db(tmp_path):
    """Create an isolated test database populated from schema.sql."""
    db_file = tmp_path / "test.db"
    database.create_tables(db_file)
    return db_file


def test_create_tables_twice_adds_no_duplicate_rows(tmp_path):
    db_file = make_db(tmp_path)
    database.create_tables(db_file)
    assert len(database.all_orders(db_file)) == 6
    assert len(database.product_names(db_file)) == 6


def test_find_order_returns_a_dictionary(tmp_path):
    db_file = make_db(tmp_path)
    order = database.find_order(db_file, "S100")
    assert order["status"] == "shipped"
    assert order["address"] == "120 Fowler Ave"


def test_find_order_needs_the_exact_id(tmp_path):
    db_file = make_db(tmp_path)
    assert database.find_order(db_file, "S1000") is None
    assert database.find_order(db_file, "s100") is None


def test_sql_in_an_order_id_is_just_text(tmp_path):
    db_file = make_db(tmp_path)
    assert database.find_order(db_file, "S100'; DROP TABLE orders;--") is None
    assert database.find_order(db_file, "S100' OR '1'='1") is None
    assert len(database.all_orders(db_file)) == 6


def test_change_requests_get_numbers_and_wait(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(db_file, "S101", "42 Oak Avenue")
    assert num == 1
    waiting = database.waiting_requests(db_file)
    assert len(waiting) == 1
    assert waiting[0]["order_id"] == "S101"
    assert waiting[0]["status"] == "waiting"


def test_approve_changes_the_address_once(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(db_file, "S101", "42 Oak Avenue")
    assert database.approve_request(db_file, num) == "Request 1 approved."
    assert database.find_order(db_file, "S101")["address"] == "42 Oak Avenue"
    assert database.approve_request(db_file, num) == "Request 1 is already approved."


def test_reject_changes_nothing_and_cannot_be_approved_later(tmp_path):
    db_file = make_db(tmp_path)
    num = database.add_change_request(db_file, "S101", "99 Wrong St")
    assert database.reject_request(db_file, num) == "Request 1 rejected."
    assert database.find_order(db_file, "S101")["address"] == "55 Bayshore Blvd"
    assert database.approve_request(db_file, num) == "Request 1 is already rejected."


def test_status_report_groups_orders_by_status(tmp_path):
    db_file = make_db(tmp_path)
    report = {
        row["status"]: row["order_count"] for row in database.status_report(db_file)
    }
    assert report == {"delivered": 2, "processing": 2, "shipped": 2}
