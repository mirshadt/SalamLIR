"""Editing an assignment's data from Resource Summary: never the subnet; CST gets an UpdateLIR (or a fresh
SendLIR when CST has not received it yet); a RIPE object already created is flagged for a RIPE update."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app
from backend.tests.test_bulk_assignment_release import HEADER, business_row

CIDR = "87.101.152.0/30"


class AssignmentEditTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        self.calls: list[tuple[str, str, dict]] = []

        def fake_job(connection, config, resource, operation, payload, transaction_id):
            self.calls.append((operation, resource.cidr, payload))
            return "SUCCESS", "", {"accepted": True, "externalApiCalled": True}

        for name, fake in (("execute_cst_real_api_job", fake_job), ("ensure_cst_access_token", lambda *a, **k: "token")):
            self.addCleanup(setattr, app, name, getattr(app, name))
            setattr(app, name, fake)
        pool = app.pool_from_network(ip_network("87.101.152.0/24"), "Root", "Central")
        with app.connect() as connection:
            app.insert_pool(connection, pool)
            app.sync_pool_resource(connection, pool)
            connection.execute("UPDATE cst_config SET enabled = 1, auto_execute = 1, send_enabled = 1, update_enabled = 1, delete_enabled = 1, hourly_request_limit = 3600000")
        result = app.process_assignment_bulk("\n".join([HEADER, business_row(CIDR, 4, "Alpha", "SVC-A")]))
        self.assertEqual(result.imported, 1, result.errors)
        with app.connect() as connection:
            self.assignment_id = connection.execute("SELECT id FROM assignments WHERE cidr = ?", (CIDR,)).fetchone()[0]

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def resource(self):
        with app.connect() as connection:
            return app.find_resource_by_source(connection, "assignment", self.assignment_id)

    def send_to_cst(self):
        with app.connect() as connection:
            app.create_cst_sync_jobs(connection, [(self.resource(), "SEND")], "TEST_SEND")
        self.calls.clear()

    def controlled_sync(self):
        with app.connect() as connection:
            connection.execute("UPDATE cst_config SET auto_execute = 0")

    def edit(self, **changes):
        return app.edit_assignment(self.assignment_id, app.AssignmentEdit(changes=changes))

    def waiting_jobs(self, operation):
        with app.connect() as connection:
            return connection.execute(
                "SELECT * FROM cst_sync_jobs WHERE resource_uuid = ? AND operation = ? AND status IN ('PENDING', 'FAILED', 'BLOCKED')",
                (self.resource().resource_uuid, operation),
            ).fetchall()

    def test_subnet_and_sync_state_cannot_be_edited(self):
        for field in ("cidr", "status", "assignment_target_type", "ripe_sync_status"):
            with self.assertRaises(app.HTTPException) as caught:
                self.edit(**{field: "x"})
            self.assertEqual(caught.exception.status_code, 400)

    def test_edit_of_record_in_cst_sends_update_with_new_data(self):
        self.send_to_cst()
        result = self.edit(customer_name="Alpha Renamed", full_name="New Contact")
        self.assertEqual(result.changed_fields, ["customer_name", "full_name"])
        self.assertEqual([(op, cidr) for op, cidr, _payload in self.calls], [("UPDATE", CIDR)])
        self.assertIn("New Contact", str(self.calls[0][2]))
        self.assertIn("UpdateLIR sent", result.cst)
        self.assertEqual(result.assignment.full_name, "New Contact")

    def test_controlled_sync_replaces_older_waiting_update(self):
        self.send_to_cst()
        self.controlled_sync()
        self.edit(full_name="First Edit")
        self.edit(full_name="Second Edit")
        waiting = self.waiting_jobs("UPDATE")
        self.assertEqual(len(waiting), 1, "the older UpdateLIR carried old data and is replaced")
        self.assertIn("Second Edit", waiting[0]["payload_json"])
        self.assertEqual(self.calls, [])

    def test_unsent_record_waiting_send_is_replaced(self):
        self.controlled_sync()
        with app.connect() as connection:
            app.create_cst_sync_jobs(connection, [(self.resource(), "SEND")], "TEST_SEND", queue_only=True)
        result = self.edit(full_name="Fresh Contact")
        self.assertEqual(self.waiting_jobs("SEND"), [], "the waiting SendLIR carried old data")
        self.assertIn("Create Migration Job", result.cst)
        self.assertEqual(self.calls, [])

    def test_unsent_record_is_sent_with_new_data_under_auto_execute(self):
        result = self.edit(full_name="Fresh Contact")
        self.assertEqual([op for op, _cidr, _payload in self.calls], ["SEND"])
        self.assertIn("Fresh Contact", str(self.calls[0][2]))
        self.assertIn("SendLIR sent", result.cst)

    def test_data_cst_would_reject_is_refused_and_not_saved(self):
        self.send_to_cst()
        self.addCleanup(setattr, app, "cst_data_quality_issues", app.cst_data_quality_issues)
        app.cst_data_quality_issues = lambda resource, operation, payload: ["contact.fullName is required for Business assignment"]
        with self.assertRaises(app.HTTPException) as caught:
            self.edit(full_name="Kept Out")
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("CST would reject", caught.exception.detail)
        self.assertEqual(app.find_assignment(self.assignment_id).full_name, "Test Contact", "nothing saved")
        self.assertEqual(self.calls, [])

    def test_bad_assignment_date_is_refused(self):
        with self.assertRaises(app.HTTPException) as caught:
            self.edit(assignment_date="next week")
        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(self.edit(assignment_date="11/21/2026").assignment.assignment_date, "2026-11-21")

    def test_running_cst_job_blocks_edit(self):
        self.controlled_sync()
        with app.connect() as connection:
            job = app.create_cst_sync_jobs(connection, [(self.resource(), "SEND")], "TEST_SEND", queue_only=True)[0]
            connection.execute("UPDATE cst_sync_jobs SET status = 'RUNNING' WHERE id = ?", (job.id,))
        with self.assertRaises(app.HTTPException) as caught:
            self.edit(full_name="Too Early")
        self.assertEqual(caught.exception.status_code, 409)

    def test_ripe_object_change_flags_ripe_update_and_push_uses_put(self):
        self.send_to_cst()
        with app.connect() as connection:
            connection.execute("UPDATE assignments SET ripe_sync_status = 'SUCCESS' WHERE id = ?", (self.assignment_id,))
        self.assertIn("no change to the RIPE object", self.edit(full_name="Contact Only").ripe)
        result = self.edit(organization_name="Alpha Holding")
        self.assertEqual(result.assignment.ripe_sync_status, app.RIPE_UPDATE_PENDING)
        self.assertEqual(self.resource().ripe_sync_status, app.RIPE_UPDATE_PENDING)
        used: list[str] = []
        fake_result = app.ripe_service.RipeApiResult(True, 200, "ok", "{}", {})
        for name in ("post_assignment", "update_assignment"):
            self.addCleanup(setattr, app.ripe_service, name, getattr(app.ripe_service, name))
            setattr(app.ripe_service, name, lambda config, assignment, _name=name: (used.append(_name), fake_result)[1])
        with app.connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO ripe_config (id, base_url, auth_type, username, encrypted_password, connection_timeout, read_timeout, default_maintainer, updated_at) VALUES ('default', 'https://ripe.test', 'basic', 'u', '', 5, 5, 'ITC-NOC-MNT', '')"
            )
        app.push_assignment_to_ripe(self.assignment_id)
        self.assertEqual(used, ["update_assignment"])
        self.assertEqual(app.find_assignment(self.assignment_id).ripe_sync_status, "SUCCESS")

    def test_nothing_changed(self):
        self.assertEqual(self.edit(customer_name="Alpha").message, "Nothing changed")


if __name__ == "__main__":
    unittest.main()
