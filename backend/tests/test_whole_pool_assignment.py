"""A whole pool assigned (assignment CIDR = pool CIDR): one record, the assignment's, so CST gets it."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app

CIDR = "213.166.128.0/19"


class WholePoolAssignmentTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        self.addCleanup(setattr, app, "execute_cst_real_api_job", app.execute_cst_real_api_job)
        app.execute_cst_real_api_job = lambda *args, **kwargs: ("SUCCESS", "", {"accepted": True, "externalApiCalled": True})
        with app.connect() as connection:
            connection.execute("UPDATE cst_config SET enabled = 1, auto_execute = 1, send_enabled = 1, update_enabled = 1")
            pool = app.pool_from_network(ip_network(CIDR), "SA-ITC-20000201", "Central", "RIPE")
            data = pool.model_dump(); data.update({"source_system": app.RIPE_DISCOVERY_SOURCE_SYSTEM, "tags": "source=RIPE;ripe_status=ALLOCATED PA"})
            self.pool = app.Pool(**data)
            app.insert_pool(connection, self.pool)
            resource = app.sync_pool_resource(connection, self.pool)
            app.create_cst_sync_jobs(connection, [(resource, "SEND")], "TEST_SEND")  # CST holds the pool as Unassigned
            connection.execute("UPDATE cst_config SET auto_execute = 0")
        payload = app.AssignmentCreate(
            cidr=CIDR, assignment_status_id=4, assignment_target_type="individual", customer_name="Individual customer",
            commercial_reg_id="", unified_number="", contact_number="", city="", region="", contact_name="", region_id="15",
            access_technology_id="3", service_description="Individual customer IP assignment", status="Active", assignment_date="2026-12-14",
        )
        self.assignment = app.add_assignment(payload)

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def records(self):
        with app.connect() as connection:
            return [dict(row) for row in connection.execute("SELECT source_entity_type, source_entity_id FROM ip_resources WHERE cidr = ?", (CIDR,)).fetchall()]

    def test_pool_resync_does_not_take_the_assignment_record(self):
        with app.connect() as connection:
            app.sync_allocated_pool_resources(connection)  # runs at API start and in Create Migration Job
        self.assertEqual(self.records(), [{"source_entity_type": "assignment", "source_entity_id": self.assignment.id}])

    def test_assignment_is_offered_as_update_of_the_record_cst_holds(self):
        app.init_db()
        review = app.review_cst_migration_jobs(app.CstMigrationReviewRequest(resource_scope="assigned"))
        self.assertEqual([(item.cidr, item.operation) for item in review.items], [(CIDR, "UPDATE")])

    def test_record_already_taken_by_the_pool_is_repaired(self):
        with app.connect() as connection:  # the state found on the server: the pool overwrote the record
            app.upsert_resource_record(connection, app.resource_record_for_pool(self.pool, app.find_resource_by_cidr(connection, CIDR)))
        self.assertEqual(self.records()[0]["source_entity_type"], "pool")
        with app.connect() as connection:
            app.sync_allocated_pool_resources(connection)
        self.assertEqual(self.records(), [{"source_entity_type": "assignment", "source_entity_id": self.assignment.id}])


if __name__ == "__main__":
    unittest.main()
