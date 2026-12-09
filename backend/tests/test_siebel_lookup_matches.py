import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import backend.main as app

ROWS = [
    ("1000010115149-2", "Beta Trading", "ORD-2"),
    ("1000010115149", "Alpha Holding", "ORD-1"),
    ("1000010115149", "Alpha Holding", "ORD-1"),  # duplicate row
    ("1000010115149-3", "Gamma LLC", "ORD-3"),
]


class FakeCursor:
    description = [("SERVICE_ID",), ("CUSTOMER_NAME",), ("ORDER_NUMBER",)]

    def __init__(self, rows):
        self.rows = rows
        self.bound = None

    def execute(self, query, **binds):
        self.bound = binds

    def fetchmany(self, size):
        return self.rows[:size]


class FakeConnection:
    def __init__(self, rows):
        self.cursor_obj = FakeCursor(rows)
        self.call_timeout = 0

    def cursor(self):
        return self.cursor_obj

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOracle:
    def __init__(self, rows):
        self.rows = rows

    def connect(self, **kwargs):
        return FakeConnection(self.rows)


class SiebelLookupMatchesTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        with app.connect() as connection:
            connection.execute(
                "UPDATE siebel_config SET encrypted_password = ?, query_sql = ? WHERE id = 'default'",
                (app.encrypt_secret("pw"), "SELECT * FROM x WHERE serial_num LIKE :service_id"),
            )
        self.addCleanup(setattr, app, "oracledb", app.oracledb)

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def lookup(self, rows, service_id="1000010115149"):
        app.oracledb = FakeOracle(rows)
        return app.fetch_siebel_business_customer(service_id)

    def test_all_distinct_matches_returned_exact_first(self):
        result = self.lookup(ROWS)
        self.assertTrue(result.found)
        self.assertEqual([match.service_id for match in result.matches], ["1000010115149", "1000010115149-2", "1000010115149-3"])
        self.assertEqual(result.assignment["customer_name"], "Alpha Holding", "best match is the exact service ID")
        self.assertIn("choose one", result.message)
        self.assertFalse(result.truncated)

    def test_single_match_fills_directly(self):
        result = self.lookup(ROWS[1:3])
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(result.message, "Siebel customer details fetched")

    def test_no_match(self):
        result = self.lookup([])
        self.assertFalse(result.found)
        self.assertEqual(result.matches, [])

    def test_many_matches_are_capped(self):
        rows = [(f"1000010115149-{n}", f"Customer {n}", f"ORD-{n}") for n in range(app.SIEBEL_LOOKUP_MAX_MATCHES + 5)]
        result = self.lookup(rows)
        self.assertEqual(len(result.matches), app.SIEBEL_LOOKUP_MAX_MATCHES)
        self.assertTrue(result.truncated)

    def test_rows_differing_only_in_unmapped_columns_show_once(self):
        FakeCursor.description = [("SERVICE_ID",), ("CUSTOMER_NAME",), ("ORDER_NUMBER",), ("ROW_ID",)]
        self.addCleanup(setattr, FakeCursor, "description", [("SERVICE_ID",), ("CUSTOMER_NAME",), ("ORDER_NUMBER",)])
        result = self.lookup([("1000010115149", "Alpha Holding", "ORD-1", "r1"), ("1000010115149", "Alpha Holding", "ORD-1", "r2")])
        self.assertEqual(len(result.matches), 1)

    @staticmethod
    def existing(service_id="1000010115149", order=""):
        return SimpleNamespace(id="a-1", service_id=service_id, siebel_order_number=order, service_order_id="")

    def test_refresh_prefers_saved_order_number(self):
        result = self.lookup(ROWS)
        match, reason = app.siebel_match_for_assignment(result, self.existing(order="ORD-3"))
        self.assertEqual(match.service_id, "1000010115149-3", reason)

    def test_refresh_uses_single_exact_service_id(self):
        result = self.lookup(ROWS)
        match, _reason = app.siebel_match_for_assignment(result, self.existing(order="ORD-unknown"))
        self.assertEqual(match.assignment["customer_name"], "Alpha Holding")

    def test_refresh_skips_when_ambiguous(self):
        rows = [("1000010115149-2", "Beta Trading", "ORD-2"), ("1000010115149-3", "Gamma LLC", "ORD-3")]
        app.oracledb = FakeOracle(rows)
        with app.connect() as connection:
            after, audit, changed, status = app.sync_assignment_from_bss(connection, self.existing(service_id="10000101151"))
        self.assertEqual((status, changed), ("ambiguous", False))
        self.assertEqual(audit[0].status, "AMBIGUOUS")
        self.assertIn("2 Siebel rows", audit[0].new_value)

    def test_single_like_match_is_still_used(self):
        result = self.lookup(ROWS[:1])
        match, _reason = app.siebel_match_for_assignment(result, self.existing(service_id="10000101151"))
        self.assertEqual(match.service_id, "1000010115149-2")


if __name__ == "__main__":
    unittest.main()
