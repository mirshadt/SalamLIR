"""Released Internal record reassigned to an Individual on the same CIDR: CST still holds the Internal
record, so the subnet must be an UpdateLIR candidate and must not show CST SUCCESS."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app

CIDR = "82.167.64.0/19"
BASE = dict(commercial_reg_id="", unified_number="", contact_number="", city="", region="", contact_name="", status="Active", assignment_date="2026-08-13")


class ReassignSameCidrTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        self.addCleanup(setattr, app, "execute_cst_real_api_job", app.execute_cst_real_api_job)
        app.execute_cst_real_api_job = lambda *args, **kwargs: ("SUCCESS", "", {"accepted": True, "externalApiCalled": True})
        with app.connect() as connection:
            connection.execute("UPDATE cst_config SET enabled = 1, auto_execute = 1, send_enabled = 1, update_enabled = 1")
            pool = app.pool_from_network(ip_network("82.167.0.0/16"), "Root", "Central")
            app.insert_pool(connection, pool)
            app.sync_pool_resource(connection, pool)
        internal = app.add_assignment(app.AssignmentCreate(cidr=CIDR, assignment_status_id=2, assignment_target_type="internal", customer_name="Internal", service_description="MVNO(ORBITNET-MNT)", **BASE))
        with app.connect() as connection:
            connection.execute("UPDATE cst_config SET auto_execute = 0")
        app.unassign(internal.id)
        self.individual = app.add_assignment(app.AssignmentCreate(cidr=CIDR, assignment_status_id=4, assignment_target_type="individual", customer_name="Individual customer", region_id="15", access_technology_id="3", service_description="Individual", **BASE))

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def status(self):
        with app.connect() as connection:
            return connection.execute("SELECT cst_sync_status FROM ip_resources WHERE cidr = ?", (CIDR,)).fetchone()[0]

    def test_offered_as_update(self):
        review = app.review_cst_migration_jobs(app.CstMigrationReviewRequest(resource_scope="assigned"))
        self.assertEqual([(item.cidr, item.operation) for item in review.items], [(CIDR, "UPDATE")])

    def test_stale_success_from_older_version_is_corrected(self):
        with app.connect() as connection:  # what the older version left behind
            connection.execute("UPDATE ip_resources SET cst_sync_status = 'SUCCESS' WHERE cidr = ?", (CIDR,))
            connection.execute("UPDATE assignments SET cst_sync_status = 'SUCCESS' WHERE id = ?", (self.individual.id,))
        app.init_db()  # API start
        self.assertEqual(self.status(), "PENDING")
        self.assertEqual(app.find_assignment(self.individual.id).cst_sync_status, "PENDING")


if __name__ == "__main__":
    unittest.main()
