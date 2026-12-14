"""UpdateLIR in bulk: a push of only UpdateLIRs, more than 50, goes to CST in requests of up to 200 records."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app


class CstUpdateBulkTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        self.requests: list[tuple[str, int]] = []

        def fake_job(connection, config, resource, operation, payload, transaction_id):
            self.requests.append((operation, len(payload.get("data") or [])))
            return "SUCCESS", "", {"accepted": True, "externalApiCalled": True}

        self.addCleanup(setattr, app, "execute_cst_real_api_job", app.execute_cst_real_api_job)
        app.execute_cst_real_api_job = fake_job
        self.addCleanup(setattr, app, "cst_rate_limit_delay_seconds", app.cst_rate_limit_delay_seconds)
        app.cst_rate_limit_delay_seconds = lambda config: 0
        with app.connect() as connection:
            connection.execute("UPDATE cst_config SET enabled = 1, auto_execute = 1, send_enabled = 1, update_enabled = 1, send_payload_batch_size = 1, hourly_request_limit = 3600000, batch_size_limit = 1000")
            pool = app.pool_from_network(ip_network("87.101.0.0/16"), "Root", "Central")
            app.insert_pool(connection, pool)
            app.sync_pool_resource(connection, pool)

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def queue_updates(self, count):
        """count subnets CST holds (SendLIR done), each with a waiting UpdateLIR."""
        with app.connect() as connection:
            resources = []
            for n in range(count):
                network = ip_network(f"87.101.{n // 64}.{(n % 64) * 4}/30")
                resource = app.cst_resource_from_network(network, app.stable_uuid("bulk-update", str(n)), app.BULK_UNASSIGNED_FRAGMENT_SOURCE, str(n), str(n))
                app.upsert_resource_record(connection, resource)
                resources.append(resource)
            app.create_cst_sync_jobs(connection, [(resource, "SEND")for resource in resources], "TEST_SEND")
            self.requests.clear()
            app.create_cst_sync_jobs(connection, [(resource, "UPDATE") for resource in resources], "MANUAL_LIR_MIGRATION", queue_only=True)

    def push(self):
        return app.push_pending_cst_jobs_with_options()

    def test_more_than_50_updates_go_in_requests_of_up_to_200(self):
        self.queue_updates(260)
        result = self.push()
        self.assertEqual(self.requests, [("UPDATE", 200), ("UPDATE", 60)])
        self.assertEqual(result.success_jobs, 260)
        self.assertIn("UpdateLIR records per API call: 200", result.message)

    def test_50_or_fewer_updates_go_one_by_one(self):
        self.queue_updates(50)
        self.push()
        self.assertEqual(len(self.requests), 50)
        self.assertTrue(all(size == 1 for _operation, size in self.requests))

    def test_updates_are_grouped_in_a_mixed_push(self):
        self.queue_updates(120)
        with app.connect() as connection:  # one new subnet in another batch: a SendLIR in the same push
            extra = app.cst_resource_from_network(ip_network("87.101.200.0/30"), app.stable_uuid("bulk-update", "extra"), app.BULK_UNASSIGNED_FRAGMENT_SOURCE, "x", "x")
            app.upsert_resource_record(connection, extra)
            app.create_cst_sync_jobs(connection, [(extra, "SEND")], "MANUAL_LIR_MIGRATION", queue_only=True)
        result = self.push()
        self.assertEqual(sorted(self.requests), sorted([("UPDATE", 120), ("SEND", 1)]))
        self.assertEqual(result.success_jobs, 121)

    def test_chain_steps_are_sent_alone(self):
        self.queue_updates(60)
        with app.connect() as connection:
            first = connection.execute("SELECT id FROM cst_sync_jobs WHERE operation = 'UPDATE' AND status = 'PENDING' ORDER BY created_at, sequence_no LIMIT 1").fetchone()["id"]
            connection.execute("UPDATE cst_sync_jobs SET depends_on_job_id = ? WHERE id = ?", (f"{app.CST_CHAIN_HEAD_PREFIX}test", first))
        self.push()
        self.assertIn(("UPDATE", 1), self.requests)
        self.assertIn(("UPDATE", 59), self.requests)

    def test_one_bad_record_does_not_stop_the_group(self):
        self.queue_updates(80)
        original = app.cst_data_quality_issues
        def issues(resource, operation, payload):
            return ["regionId is required"] if operation == "UPDATE" and resource.cidr == "87.101.0.0/30" else original(resource, operation, payload)
        self.addCleanup(setattr, app, "cst_data_quality_issues", original)
        app.cst_data_quality_issues = issues
        result = self.push()
        self.assertIn(("UPDATE", 79), self.requests, "the other 79 still go in one request")
        self.assertEqual(result.success_jobs, 79)
        self.assertEqual(result.pending_jobs, 1, "the bad record waits with its reason")

    def test_daily_sync_style_call_never_builds_one_huge_request(self):
        self.queue_updates(260)
        with app.connect() as connection:
            rows = connection.execute("SELECT * FROM cst_sync_jobs WHERE status = 'PENDING' ORDER BY sequence_no").fetchall()
            app.retry_cst_jobs(connection, rows)
        self.assertTrue(all(size == 1 for _operation, size in self.requests))


if __name__ == "__main__":
    unittest.main()
