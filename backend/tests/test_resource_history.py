"""Resource Summary history: lifecycle events of one subnet with customer and service ID."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app
from backend.tests.test_bulk_assignment_release import HEADER, business_row

CIDR = "87.101.152.0/30"


class ResourceHistoryTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        pool = app.pool_from_network(ip_network("87.101.152.0/24"), "Root", "Central")
        with app.connect() as connection:
            app.insert_pool(connection, pool)
            app.sync_pool_resource(connection, pool)
        rows = [business_row(CIDR, 4, "Alpha", "SVC-A"), business_row("87.101.152.32/30", 4, "Beta", "SVC-B")]
        result = app.process_assignment_bulk("\n".join([HEADER, *rows]))
        self.assertEqual(result.imported, 2, result.errors)
        with app.connect() as connection:
            self.assignment_id = connection.execute("SELECT id FROM assignments WHERE cidr = ?", (CIDR,)).fetchone()[0]
            assignment = app.find_assignment(self.assignment_id)
            app.record_audit(connection, "CST Sync Pending Migration Job", "assignment", self.assignment_id, "", "technical")
            app.record_audit(connection, "Subnet Release", "assignment", self.assignment_id, assignment.model_dump_json(), "Released; subnet kept as its own unassigned block")
            # the bulk import recorded "Subnet Allocation" for both subnets; 87.101.152.32/30 must not appear here

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_only_lifecycle_events_with_customer_and_service(self):
        events = app.resource_history(CIDR, self.assignment_id)
        self.assertEqual([event.label for event in events], ["Released (unassigned)", "Assigned"])
        for event in events:
            self.assertEqual((event.customer, event.service_id, event.cidr), ("Alpha", "SVC-A", CIDR))
        self.assertIn("unassigned block", events[0].detail)

    def test_found_by_cidr_after_the_assignment_is_gone(self):
        events = app.resource_history(CIDR)
        self.assertEqual(len(events), 2, "matched by the quoted CIDR, not by a prefix of another subnet")

    def test_edit_event_names_changed_fields(self):
        app.edit_assignment(self.assignment_id, app.AssignmentEdit(changes={"full_name": "New Contact"}))
        edited = app.resource_history(CIDR, self.assignment_id)[0]
        self.assertEqual(edited.label, "Assignment details edited")
        self.assertEqual(edited.detail, "Changed: full_name")
        self.assertEqual(edited.customer, "Alpha")


if __name__ == "__main__":
    unittest.main()
