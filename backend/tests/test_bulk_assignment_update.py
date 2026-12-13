"""Bulk Update: Assignments: rows keyed by cidr/assignmentId; filled cells change fields, empty cells keep them."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app
from backend.tests.test_bulk_assignment_release import HEADER, business_row


class BulkAssignmentUpdateTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        pool = app.pool_from_network(ip_network("87.101.152.0/24"), "Root", "Central")
        with app.connect() as connection:
            app.insert_pool(connection, pool)
            app.sync_pool_resource(connection, pool)
            connection.execute("UPDATE cst_config SET enabled = 1, auto_execute = 0")
        result = app.process_assignment_bulk("\n".join([HEADER, business_row("87.101.152.0/30", 4, "Alpha", "SVC-A"), business_row("87.101.152.4/30", 4, "Beta", "SVC-B")]))
        self.assertEqual(result.imported, 2, result.errors)

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def assignment(self, cidr):
        with app.connect() as connection:
            return app.assignment_from_row(connection.execute("SELECT * FROM assignments WHERE cidr = ?", (cidr,)).fetchone())

    def test_filled_cells_change_empty_cells_keep(self):
        csv_text = "cidr,customerName,fullName,email,serviceId\n87.101.152.0/30,Alpha Holding,,new@example.com,\n87.101.152.4/30,,New Contact,,SVC-B2\n"
        result = app.process_assignment_update_bulk(csv_text)
        self.assertEqual((result.imported, result.blocked), (2, 0), result.errors)
        alpha, beta = self.assignment("87.101.152.0/30"), self.assignment("87.101.152.4/30")
        self.assertEqual((alpha.customer_name, alpha.email, alpha.full_name, alpha.service_id), ("Alpha Holding", "new@example.com", "Test Contact", "SVC-A"))
        self.assertEqual((beta.full_name, beta.service_id, beta.customer_name), ("New Contact", "SVC-B2", "Beta"))
        self.assertIn("Changed: customer_name, email", result.output_rows[0].processingMessage)

    def test_preview_changes_nothing(self):
        result = app.process_assignment_update_bulk("cidr,fullName\n87.101.152.0/30,Preview Contact\n", dry_run=True)
        self.assertEqual(result.output_rows[0].processingStatus, "WOULD_UPDATE")
        self.assertEqual(self.assignment("87.101.152.0/30").full_name, "Test Contact")

    def test_rejected_rows(self):
        csv_text = "cidr,status,fullName\n87.101.152.0/30,Active,X\n"
        self.assertIn("cannot be updated: status", app.process_assignment_update_bulk(csv_text).errors[0])
        missing = app.process_assignment_update_bulk("cidr,fullName\n87.101.152.8/30,X\n")
        self.assertIn("No active assignment", missing.errors[0])
        twice = app.process_assignment_update_bulk("cidr,fullName\n87.101.152.0/30,A\n87.101.152.0/30,B\n")
        self.assertIn("more than once", twice.errors[0])
        self.assertEqual(self.assignment("87.101.152.0/30").full_name, "A")

    def test_snake_case_headers_and_record_in_cst_is_listed_for_update(self):
        with app.connect() as connection:
            resource = app.find_resource_by_cidr(connection, "87.101.152.0/30")
            connection.execute("UPDATE cst_config SET auto_execute = 1")
        self.addCleanup(setattr, app, "execute_cst_real_api_job", app.execute_cst_real_api_job)
        app.execute_cst_real_api_job = lambda *args, **kwargs: ("SUCCESS", "", {"accepted": True, "externalApiCalled": True})
        with app.connect() as connection:
            app.create_cst_sync_jobs(connection, [(resource, "SEND")], "TEST_SEND")
        result = app.process_assignment_update_bulk("cidr,organization_name\n87.101.152.0/30,Alpha Org\n")
        self.assertIn("UpdateLIR listed in Create Migration Job", result.output_rows[0].processingMessage)
        with app.connect() as connection:
            self.assertEqual([item.cidr for item in app.cst_update_candidates(connection)], ["87.101.152.0/30"])


if __name__ == "__main__":
    unittest.main()
