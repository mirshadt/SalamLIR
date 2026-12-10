"""RIPE allocation reduced: local CST-synced pools that hold space RIPE no longer allocates to Salam.

Kept = RIPE ranges with maintainer ITC-NOC-MNT and status ALLOCATED PA; everything else in the pool is
sold. Whole-pool CST record: DeleteLIR it, SendLIR the kept parts. Subnetted: records in the sold part are
deleted, the kept part is unchanged. Active assignments in the sold part block. A finding is READY after
two discovery runs or a confirmation.
"""
import json
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app
from backend.tests.test_bulk_assignment_release import HEADER, business_row

ALLOCATED = "ALLOCATED PA"


def ripe_object(first: str, last: str, status: str, netname: str = "SA-ITC") -> dict:
    return {
        "attributes": {"attribute": [
            {"name": "inetnum", "value": f"{first} - {last}"},
            {"name": "netname", "value": netname},
            {"name": "status", "value": status},
        ]},
        "link": {"href": ""},
    }


RIPE_TODAY = [
    ripe_object("93.191.104.0", "93.191.107.255", ALLOCATED),
    ripe_object("93.191.108.0", "93.191.111.255", "ASSIGNED PA", "SOLD-TO-OTHER"),  # sold: fails the filter
    ripe_object("217.26.128.0", "217.26.131.255", ALLOCATED),
    ripe_object("37.186.24.0", "37.186.27.255", ALLOCATED),
    ripe_object("37.186.28.0", "37.186.29.255", ALLOCATED),
    ripe_object("37.186.30.0", "37.186.30.255", ALLOCATED),
    ripe_object("193.37.143.0", "193.37.143.255", "ASSIGNED PI", "KFMC-ITC"),
]


class RipeAllocationReductionTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        app.RIPE_APPLIES_RUNNING.clear()
        self.addCleanup(app.RIPE_APPLIES_RUNNING.clear)
        self.calls: list[tuple[str, str, str]] = []
        self.ripe_objects = list(RIPE_TODAY)
        self.getlir_pages: list[int] = []
        self.live_extra: list[dict] = []        # records CST holds that the local LIR does not know
        self.live_hidden: set[str] = set()      # Transaction IDs CST no longer holds
        self.live_padding = 0                   # unrelated records, to force several GetLIR pages

        self.getlir_payloads: list[dict] = []
        self.live_page_cap = 1000               # CST may serve fewer records per page than asked

        def spec_record(transaction_id, subnet, status_id):
            # GetLIRData lirDataList item, as in the CST LIR spec (string values, nested assignmentStatus)
            return {"transactionId": transaction_id, "serviceProvider": {"id": "5", "name": "SALAM"}, "ipSubnet": subnet, "asn": "AS35753",
                    "ipVersion": {"id": "1", "name": "IPv4"}, "assignmentStatus": {"id": str(status_id), "name": "x"}}

        def live_records(connection):
            records = [
                spec_record(str(row["transaction_id"]), str(row["cidr"]), app.cst_recorded_assignment_status(connection, str(row["transaction_id"])) or 1)
                for _start, _end, row in app.cst_active_ledger_intervals(connection) if str(row["transaction_id"]) not in self.live_hidden
            ]
            records += [spec_record(f"pad-{n}", f"10.{n // 65536 % 256}.{n // 256 % 256}.{n % 256}/32", 1) for n in range(self.live_padding)]
            return records + self.live_extra

        def fake_job(connection, config, resource, operation, payload, transaction_id):
            if operation == "GET":
                page = int(payload.get("pageNumber", 1)); size = min(int(payload.get("pageSize", 1000)), self.live_page_cap)
                self.getlir_pages.append(page); self.getlir_payloads.append(dict(payload))
                everything = live_records(connection)
                page_count = max(1, -(-len(everything) // size))
                body = {"data": {"pagination": {"totalRecords": str(len(everything)), "pageCount": str(page_count), "hasMoreData": "true" if page < page_count else "false"},
                                 "lirDataList": everything[(page - 1) * size:page * size]},
                        "status": {"status": "true", "httpCode": "200"}}
                return "SUCCESS", "", {"accepted": True, "externalApiCalled": True, "body": body}
            self.calls.append((operation, resource.cidr, transaction_id))
            return "SUCCESS", "", {"accepted": True, "externalApiCalled": True}

        def fake_http(config, method, url, headers, body, timeout):
            payload = json.loads(body or b"{}")
            operation = "DELETE" if "Delete" in url else "UPDATE" if "Update" in url else "SEND"
            transaction_id = str(app.cst_status_from_payload_value(payload, "transactionId") or "")
            with app.connect() as connection:
                row = connection.execute("SELECT cidr FROM cst_transaction_ledger WHERE transaction_id = ?", (transaction_id,)).fetchone()
            self.calls.append((operation, row["cidr"] if row else "", transaction_id))
            return 200, {"accepted": True}

        def fake_ripe(config_row, inverse_attribute, maintainer, include_no_referenced=True):
            return (list(self.ripe_objects) if inverse_attribute == "mnt-by" else []), f"{inverse_attribute} fake"

        for name, fake in (("execute_cst_real_api_job", fake_job), ("cst_http_request", fake_http),
                           ("ensure_cst_access_token", lambda *a, **k: "token"), ("query_ripe_objects_by_inverse", fake_ripe)):
            self.addCleanup(setattr, app, name, getattr(app, name))
            setattr(app, name, fake)
        with app.connect() as connection:
            connection.execute("UPDATE cst_config SET enabled = 1, auto_execute = 1, send_enabled = 1, update_enabled = 1, delete_enabled = 1, hourly_request_limit = 3600000")

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # --- helpers ---------------------------------------------------------------------------
    def pool(self, cidr: str, ripe_status: str = ALLOCATED, send_whole: bool = True) -> app.ResourceRecord:
        with app.connect() as connection:
            pool = app.pool_from_network(ip_network(cidr), f"SA-ITC {cidr}", "Central", "RIPE")
            data = pool.model_dump()
            data.update({"source_system": app.RIPE_DISCOVERY_SOURCE_SYSTEM, "tags": f"source=RIPE;ripe_status={ripe_status}"})
            pool = app.Pool(**data)
            app.insert_pool(connection, pool)
            resource = app.sync_pool_resource(connection, pool)
            if send_whole:
                app.create_cst_sync_jobs(connection, [(resource, "SEND")], "TEST_SEND")
        self.calls.clear()
        return resource

    def assignment(self, cidr: str, size: int, customer: str, internal: bool = False):
        row = business_row(cidr, size, customer, "SVC-1")
        if internal:
            row = row.replace("BUSINESS,", "INTERNAL,", 1).replace(f",{size},3,", f",{size},2,", 1)
        result = app.process_assignment_bulk("\n".join([HEADER, row]))
        self.assertEqual(result.imported, 1, result.errors)

    def send_everything_in(self, cidr: str):
        """CST holds the pool subnetted: every assignment and free block inside it is sent."""
        network = ip_network(cidr)
        with app.connect() as connection:
            app.materialize_bulk_unassigned_fragments(connection)
            resources = [
                app.resource_from_row(row) for row in connection.execute("SELECT * FROM ip_resources WHERE source_entity_type IN ('assignment', ?)", (app.BULK_UNASSIGNED_FRAGMENT_SOURCE,)).fetchall()
                if ip_network(row["cidr"]).subnet_of(network)
            ]
            app.create_cst_sync_jobs(connection, [(resource, "SEND") for resource in resources], "TEST_SEND")
        self.calls.clear()

    def discover(self):
        return app.discovered_root_pools({"default_maintainer": "ITC-NOC-MNT"})

    def age_sightings(self, hours: int = 2):
        with app.connect() as connection:
            earlier = (app.datetime.now(app.timezone.utc) - app.timedelta(hours=hours)).isoformat()
            connection.execute("UPDATE ripe_allocation_discrepancies SET last_seen_at = ?, counted_at = ?", (earlier, earlier))

    def discover_twice(self):
        """Two separate observations: the second run comes more than an hour after the first."""
        self.discover()
        self.age_sightings()
        return self.discover()

    def finding(self, response, cidr):
        return next(item for item in response.discrepancies if item.pool_cidr == cidr)

    def local_pools(self) -> list[str]:
        with app.connect() as connection:
            return sorted(row[0] for row in connection.execute("SELECT cidr FROM pools").fetchall())

    # --- tests -------------------------------------------------------------------------------
    def test_detection_needs_two_runs_and_hides_sold_ranges(self):
        self.pool("93.191.104.0/21")
        self.pool("37.186.24.0/21")
        self.pool("193.37.143.0/24", ripe_status="ASSIGNED PI")  # KFMC: legitimately Salam's, not PA
        first = self.discover()
        whole = self.finding(first, "93.191.104.0/21")
        self.assertEqual((whole.case_type, whole.status, whole.kept, whole.sold), ("WHOLE_POOL", "PENDING_CONFIRMATION", ["93.191.104.0/22"], ["93.191.108.0/22"]))
        self.assertEqual([(step["operation"], step["cidr"]) for step in whole.plan], [("DELETE", "93.191.104.0/21"), ("SEND", "93.191.104.0/22")])
        split = self.finding(first, "37.186.24.0/21")
        self.assertEqual((split.kept, split.sold), (["37.186.24.0/22", "37.186.28.0/23", "37.186.30.0/24"], ["37.186.31.0/24"]))
        self.assertNotIn("193.37.143.0/24", [item.pool_cidr for item in first.discrepancies], "ASSIGNED PI pool is not judged by the PA filter")
        self.assertNotIn("93.191.108.0/22", [row.cidr for row in first.rows], "sold range hidden from discovery")
        self.assertIn("193.37.143.0/24", [row.cidr for row in first.rows])
        self.assertEqual(self.calls, [], "detection changes nothing in CST")
        self.assertEqual(self.finding(self.discover(), "93.191.104.0/21").status, "PENDING_CONFIRMATION", "an immediate re-run is not a second observation")
        self.age_sightings()
        self.assertEqual(self.finding(self.discover(), "93.191.104.0/21").status, "READY", "a later run confirms")

    def test_whole_pool_record_is_replaced_by_kept_part(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover_twice(), "93.191.104.0/21")
        with app.connect() as connection:
            old_tx = connection.execute("SELECT transaction_id FROM cst_transaction_ledger WHERE cidr = '93.191.104.0/21'").fetchone()[0]
        applied = app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(applied.status, "APPLIED", applied.message)
        self.assertEqual([(op, cidr) for op, cidr, _tx in self.calls], [("DELETE", "93.191.104.0/21"), ("SEND", "93.191.104.0/22")])
        self.assertEqual(self.local_pools(), ["93.191.104.0/22"])
        with app.connect() as connection:
            ledger = connection.execute("SELECT retired_at FROM cst_transaction_ledger WHERE transaction_id = ?", (old_tx,)).fetchone()
        self.assertTrue(ledger["retired_at"], "old record deleted in CST, Transaction ID retired")
        self.calls.clear()
        again = self.discover()
        self.assertNotIn("93.191.104.0/21", [item.pool_cidr for item in again.discrepancies if item.status != "APPLIED"])
        self.assertEqual(self.calls, [])

    def test_split_pool_sends_every_kept_part(self):
        self.pool("37.186.24.0/21")
        finding = self.finding(self.discover(), "37.186.24.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)  # confirmation replaces the second run
        app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual([(op, cidr) for op, cidr, _tx in self.calls], [
            ("DELETE", "37.186.24.0/21"), ("SEND", "37.186.24.0/22"), ("SEND", "37.186.28.0/23"), ("SEND", "37.186.30.0/24"),
        ])
        self.assertEqual(self.local_pools(), ["37.186.24.0/22", "37.186.28.0/23", "37.186.30.0/24"])

    def test_subnetted_pool_deletes_only_sold_records(self):
        self.pool("217.26.128.0/21", send_whole=False)
        self.assignment("217.26.128.0/24", 256, "Internal", internal=True)
        self.send_everything_in("217.26.128.0/21")
        finding = self.finding(self.discover(), "217.26.128.0/21")
        self.assertEqual(finding.case_type, "SUBNETTED")
        parts = {record["cidr"]: record["part"] for record in finding.cst_records}
        self.assertEqual(parts["217.26.128.0/24"], "KEPT")
        self.assertEqual(parts["217.26.132.0/22"], "SOLD")
        self.assertEqual([(step["operation"], step["cidr"]) for step in finding.plan], [("DELETE", "217.26.132.0/22")], "kept part unchanged")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual([(op, cidr) for op, cidr, _tx in self.calls], [("DELETE", "217.26.132.0/22")])
        self.assertEqual(self.local_pools(), ["217.26.128.0/22"])
        with app.connect() as connection:
            internal = app.find_resource_by_cidr(connection, "217.26.128.0/24")
            pool = app.find_resource_by_cidr(connection, "217.26.128.0/22")
            in_sold = sum(1 for row in connection.execute("SELECT cidr FROM ip_resources").fetchall() if ip_network(row[0]).overlaps(ip_network("217.26.132.0/22")))
        self.assertEqual(internal.root_pool_uuid, pool.resource_uuid, "internal assignment re-linked to the kept pool")
        self.assertEqual(in_sold, 0, "nothing left locally in the sold part")

    def test_active_assignment_in_sold_part_blocks(self):
        self.pool("93.191.104.0/21", send_whole=False)
        self.assignment("93.191.108.0/30", 4, "Business Customer")
        self.send_everything_in("93.191.104.0/21")
        finding = self.finding(self.discover_twice(), "93.191.104.0/21")
        self.assertEqual(finding.status, "BLOCKED")
        self.assertIn("93.191.108.0/30", " ".join(finding.blockers))
        with self.assertRaises(app.HTTPException):
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(self.calls, [])

    def test_fully_sold_pool_is_deleted(self):
        self.pool("185.54.144.0/22")  # no ALLOCATED PA range left under the maintainer
        finding = self.finding(self.discover(), "185.54.144.0/22")
        self.assertEqual((finding.case_type, finding.kept), ("FULLY_SOLD", []))
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual([(op, cidr) for op, cidr, _tx in self.calls], [("DELETE", "185.54.144.0/22")])
        self.assertNotIn("185.54.144.0/22", self.local_pools())

    def test_full_live_check_reads_every_getlir_page(self):
        self.pool("93.191.104.0/21")
        self.live_padding = 2500  # 2,501+ records: three pages of 1,000
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        applied = app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(self.getlir_pages, [1, 2, 3])
        self.assertIn("3 GetLIR page(s)", applied.message)
        self.assertEqual(self.getlir_payloads[0], {"pageNumber": 1, "pageSize": 1000}, "body as in the GetLIRData spec")

    def test_live_cst_differences_block_apply(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        self.live_extra = [{"transactionId": "unknown-tx", "ipSubnet": "93.191.110.0/24", "assignmentStatus": {"id": "1", "name": "Unassigned"}}]
        with self.assertRaises(app.HTTPException) as caught:
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertIn("does not know", caught.exception.detail)
        self.live_extra = []
        self.live_hidden = {finding.cst_records[0]["transactionId"]}
        with self.assertRaises(app.HTTPException) as caught:
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertIn("no longer holds", caught.exception.detail)
        self.assertEqual(self.calls, [], "nothing sent when live CST differs")

    def test_business_records_are_not_part_of_the_live_comparison(self):
        self.pool("217.26.128.0/21", send_whole=False)
        self.assignment("217.26.128.0/24", 256, "Kept Business Customer")
        self.send_everything_in("217.26.128.0/21")
        finding = self.finding(self.discover(), "217.26.128.0/21")
        business_tx = next(record["transactionId"] for record in finding.cst_records if record["cidr"] == "217.26.128.0/24")
        self.live_hidden = {business_tx}  # a business record differing live does not matter here
        app.confirm_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(app.apply_ripe_allocation_discrepancy(finding.id).status, "APPLIED")

    def test_unsynced_subnet_in_pool_blocks(self):
        self.pool("93.191.104.0/21")
        self.assignment("93.191.104.0/30", 4, "Not Sent Yet")  # kept part, never sent to CST
        finding = self.finding(self.discover(), "93.191.104.0/21")
        self.assertEqual(finding.status, "BLOCKED")
        self.assertIn("sync it to CST first", " ".join(finding.blockers))

    def test_assigned_sub_pool_cannot_be_sold(self):
        self.pool("93.191.104.0/21", send_whole=False)
        with app.connect() as connection:
            parent = app.find_resource_by_cidr(connection, "93.191.104.0/21")
            sub = app.pool_from_network(ip_network("93.191.108.0/24"), "Sub pool", "Central", "API")
            data = sub.model_dump(); data.update({"parent_cidr": "93.191.104.0/21"})
            sub = app.Pool(**{k: v for k, v in data.items() if k in app.Pool.model_fields})
            app.insert_pool(connection, sub)
            resource = app.sync_pool_resource(connection, sub)
            connection.execute("UPDATE ip_resources SET root_pool_uuid = ?, parent_resource_uuid = ?, cidr_role = 'POOL' WHERE resource_uuid = ?", (parent.resource_uuid, parent.resource_uuid, resource.resource_uuid))
        self.assignment("93.191.108.0/30", 4, "Customer In Sub Pool")
        self.send_everything_in("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        self.assertEqual(finding.status, "BLOCKED")
        self.assertIn("Sub-pool 93.191.108.0/24 is assigned", " ".join(finding.blockers))

    def test_pagination_follows_has_more_data_not_page_length(self):
        self.pool("93.191.104.0/21")
        self.live_padding = 900
        self.live_page_cap = 500  # CST serves 500 per page: a short first page is not the end
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(self.getlir_pages, [1, 2])

    def test_failed_ripe_query_produces_no_findings(self):
        self.pool("93.191.104.0/21")
        original = app.query_ripe_objects_by_inverse
        def half_failed(config_row, inverse_attribute, maintainer, include_no_referenced=True):
            if inverse_attribute == "mnt-lower":
                return [], "mnt-lower query failed: timed out"
            return original(config_row, inverse_attribute, maintainer, include_no_referenced)
        app.query_ripe_objects_by_inverse = half_failed
        self.assertEqual(self.discover().discrepancies, [], "an incomplete RIPE answer is not judged")

    def test_unsent_free_block_in_sold_part_does_not_block(self):
        self.pool("217.26.128.0/21", send_whole=False)
        self.assignment("217.26.128.0/24", 256, "Internal", internal=True)
        self.send_everything_in("217.26.128.0/21")
        with app.connect() as connection:  # pretend the sold free block was never sent
            connection.execute("UPDATE cst_transaction_ledger SET retired_at = '2026-01-01T00:00:00+00:00' WHERE cidr = '217.26.132.0/22'")
        finding = self.finding(self.discover(), "217.26.128.0/21")
        self.assertNotEqual(finding.status, "BLOCKED", finding.blockers)

    def test_unknown_live_business_record_blocks(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        self.live_extra = [{"transactionId": "biz-unknown", "ipSubnet": "93.191.105.0/24", "assignmentStatus": {"id": "3", "name": "Business"}}]
        with self.assertRaises(app.HTTPException) as caught:
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertIn("does not know", caught.exception.detail)

    def test_getlir_disabled_stops_apply(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        with app.connect() as connection:
            connection.execute("UPDATE cst_config SET get_enabled = 0")
        with self.assertRaises(app.HTTPException):
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(self.calls, [])

    def test_kept_part_equal_to_sub_pool_reuses_it(self):
        self.pool("93.191.104.0/21")
        with app.connect() as connection:
            sub = app.pool_from_network(ip_network("93.191.104.0/22"), "Existing sub pool", "Central", "API")
            app.insert_pool(connection, sub)
            app.sync_pool_resource(connection, sub)
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(self.local_pools(), ["93.191.104.0/22"], "one pool, not a duplicate CIDR")

    def test_frequent_runs_do_not_push_the_second_observation_away(self):
        self.pool("93.191.104.0/21")
        self.discover()
        two_hours_ago = (app.datetime.now(app.timezone.utc) - app.timedelta(hours=2)).isoformat()
        ten_minutes_ago = (app.datetime.now(app.timezone.utc) - app.timedelta(minutes=10)).isoformat()
        with app.connect() as connection:  # counted 2 h ago, but runs every 30 min kept last_seen recent
            connection.execute("UPDATE ripe_allocation_discrepancies SET counted_at = ?, last_seen_at = ?", (two_hours_ago, ten_minutes_ago))
        self.assertEqual(self.finding(self.discover(), "93.191.104.0/21").status, "READY")

    def test_waiting_job_of_sold_free_block_is_dropped_on_apply(self):
        self.pool("217.26.128.0/21", send_whole=False)
        self.assignment("217.26.128.0/24", 256, "Internal", internal=True)
        self.send_everything_in("217.26.128.0/21")
        with app.connect() as connection:
            sold_block = app.find_resource_by_cidr(connection, "217.26.132.0/22")
            queued = app.create_cst_sync_jobs(connection, [(sold_block, "UPDATE")], "MANUAL_LIR_MIGRATION", queue_only=True)[0]
        finding = self.finding(self.discover(), "217.26.128.0/21")
        self.assertNotEqual(finding.status, "BLOCKED", finding.blockers)
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.apply_ripe_allocation_discrepancy(finding.id)
        with app.connect() as connection:
            left = connection.execute("SELECT status FROM cst_sync_jobs WHERE id = ?", (queued.id,)).fetchone()
        self.assertIsNone(left, "the queued job of sold space is removed, never sent")

    def test_stale_ripe_evidence_is_refused(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        self.age_sightings(hours=30)
        with self.assertRaises(app.HTTPException) as caught:
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertIn("older than 24 hours", caught.exception.detail)

    def test_incomplete_cst_items_block_apply(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        self.live_extra = [{"transactionId": "no-subnet", "assignmentStatus": {"id": "1"}}]  # cannot be placed: could overlap the pool
        with self.assertRaises(app.HTTPException) as caught:
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertIn("cannot be checked", caught.exception.detail)
        self.assertIn("no-subnet", caught.exception.detail)
        self.assertEqual(self.calls, [])

    def test_second_apply_is_refused_while_first_runs(self):
        from fastapi import BackgroundTasks
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        first = BackgroundTasks()
        app.start_ripe_allocation_apply(finding.id, first)
        with self.assertRaises(app.HTTPException) as caught:
            app.start_ripe_allocation_apply(finding.id, BackgroundTasks())
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(len(first.tasks), 1)

    def test_interrupted_apply_returns_to_ready(self):
        from fastapi import BackgroundTasks
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.start_ripe_allocation_apply(finding.id, BackgroundTasks())  # the task never runs: API stopped
        app.RIPE_APPLIES_RUNNING.clear()  # a new process knows no running applies
        with app.connect() as connection:
            self.assertEqual(app.recover_interrupted_ripe_applies(connection, app.RIPE_APPLY_STALE_SECONDS), 0, "a recent apply is left alone")
            old = (app.datetime.now(app.timezone.utc) - app.timedelta(hours=1)).isoformat()
            connection.execute("UPDATE ripe_allocation_discrepancies SET claimed_at = ? WHERE id = ?", (old, finding.id))
        tasks = BackgroundTasks()
        self.assertEqual(app.start_ripe_allocation_apply(finding.id, tasks).status, "APPLYING", "a new apply claims the recovered row")
        for task in tasks.tasks:
            task.func(*task.args, **task.kwargs)
        row = next(item for item in app.list_ripe_allocation_discrepancies() if item.id == finding.id)
        self.assertEqual(row.status, "APPLIED", row.message)

    def test_restart_recovers_applying_rows(self):
        from fastapi import BackgroundTasks
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.start_ripe_allocation_apply(finding.id, BackgroundTasks())
        app.RIPE_APPLIES_RUNNING.clear()  # API restart
        with app.connect() as connection:
            old = (app.datetime.now(app.timezone.utc) - app.timedelta(minutes=5)).isoformat()
            connection.execute("UPDATE ripe_allocation_discrepancies SET claimed_at = ? WHERE id = ?", (old, finding.id))
        app.init_db()  # API restart
        row = next(item for item in app.list_ripe_allocation_discrepancies() if item.id == finding.id)
        self.assertEqual(row.status, "READY")
        self.assertIn("interrupted", row.message)

    def test_running_apply_is_never_recovered(self):
        from fastapi import BackgroundTasks
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        tasks = BackgroundTasks()
        app.start_ripe_allocation_apply(finding.id, tasks)
        with app.connect() as connection:  # a slow (paced) live check: the claim is old, the run is alive
            old = (app.datetime.now(app.timezone.utc) - app.timedelta(hours=2)).isoformat()
            connection.execute("UPDATE ripe_allocation_discrepancies SET claimed_at = ? WHERE id = ?", (old, finding.id))
        app.init_db()  # e.g. POST /database/sync while the apply runs
        with self.assertRaises(app.HTTPException) as caught:
            app.start_ripe_allocation_apply(finding.id, BackgroundTasks())
        self.assertEqual(caught.exception.status_code, 409)
        row = next(item for item in app.list_ripe_allocation_discrepancies() if item.id == finding.id)
        self.assertEqual(row.status, "APPLYING")
        for task in tasks.tasks:
            task.func(*task.args, **task.kwargs)
        row = next(item for item in app.list_ripe_allocation_discrepancies() if item.id == finding.id)
        self.assertEqual(row.status, "APPLIED", row.message)
        self.assertNotIn(finding.id, app.RIPE_APPLIES_RUNNING)

    def test_apply_holds_push_lock_until_committed(self):
        self.pool("217.26.128.0/21", send_whole=False)
        self.assignment("217.26.128.0/24", 256, "Internal", internal=True)
        self.send_everything_in("217.26.128.0/21")
        finding = self.finding(self.discover(), "217.26.128.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        seen: list[bool] = []
        original = app.remove_not_required_cst_jobs
        def watch(*args, **kwargs):
            seen.append(app.CST_PENDING_PUSH_LOCK.locked())
            return original(*args, **kwargs)
        self.addCleanup(setattr, app, "remove_not_required_cst_jobs", original)
        app.remove_not_required_cst_jobs = watch
        app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertTrue(seen and all(seen), "no push can start between the live check and dropping old jobs")
        self.assertFalse(app.CST_PENDING_PUSH_LOCK.locked())

    def test_apply_waits_for_running_push(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.CST_PENDING_PUSH_LOCK.acquire()
        try:
            with self.assertRaises(app.HTTPException) as caught:
                app.apply_ripe_allocation_discrepancy(finding.id)
        finally:
            app.CST_PENDING_PUSH_LOCK.release()
        self.assertIn("push is running", caught.exception.detail)
        self.assertEqual(self.calls, [])

    def queued_job_on_sold_record(self):
        """A waiting UpdateLIR on the CST record the plan deletes, filed under another resource."""
        self.pool("217.26.128.0/21", send_whole=False)
        self.assignment("217.26.128.0/24", 256, "Internal", internal=True)
        self.send_everything_in("217.26.128.0/21")
        with app.connect() as connection:
            sold_block = app.find_resource_by_cidr(connection, "217.26.132.0/22")
            queued = app.create_cst_sync_jobs(connection, [(sold_block, "UPDATE")], "MANUAL_LIR_MIGRATION", queue_only=True)[0]
            connection.execute("UPDATE cst_sync_jobs SET resource_uuid = 'elsewhere' WHERE id = ?", (queued.id,))
        return queued

    def test_waiting_job_on_deleted_record_is_dropped(self):
        queued = self.queued_job_on_sold_record()
        finding = self.finding(self.discover(), "217.26.128.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.apply_ripe_allocation_discrepancy(finding.id)
        with app.connect() as connection:
            left = connection.execute("SELECT status FROM cst_sync_jobs WHERE id = ?", (queued.id,)).fetchone()
        self.assertIsNone(left, "the waiting UpdateLIR never races the DeleteLIR")
        self.assertEqual([(op, cidr) for op, cidr, _tx in self.calls], [("DELETE", "217.26.132.0/22")])

    def test_running_job_on_deleted_record_blocks(self):
        queued = self.queued_job_on_sold_record()
        with app.connect() as connection:
            connection.execute("UPDATE cst_sync_jobs SET status = 'RUNNING', updated_at = ? WHERE id = ?", (app.now_iso(), queued.id))
        finding = self.finding(self.discover(), "217.26.128.0/21")
        self.assertEqual(finding.status, "BLOCKED")
        self.assertTrue(any("CST job running" in blocker for blocker in finding.blockers), finding.blockers)

    def test_promoted_sub_pool_gets_ripe_tags(self):
        self.pool("93.191.104.0/21")
        with app.connect() as connection:
            sub = app.pool_from_network(ip_network("93.191.104.0/22"), "Existing sub pool", "Central", "API")
            app.insert_pool(connection, sub)
            app.sync_pool_resource(connection, sub)
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        app.apply_ripe_allocation_discrepancy(finding.id)
        with app.connect() as connection:
            tags = connection.execute("SELECT tags FROM pools WHERE cidr = '93.191.104.0/22'").fetchone()[0]
        self.assertEqual(app.tag_value(tags, "ripe_status"), "ALLOCATED PA")

    def test_apply_runs_in_background_and_reports_failures(self):
        from fastapi import BackgroundTasks
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover(), "93.191.104.0/21")
        app.confirm_ripe_allocation_discrepancy(finding.id)
        tasks = BackgroundTasks()
        started = app.start_ripe_allocation_apply(finding.id, tasks)
        self.assertEqual(started.status, "APPLYING")
        with self.assertRaises(app.HTTPException):
            app.confirm_ripe_allocation_discrepancy(finding.id)  # not while applying
        self.live_hidden = {finding.cst_records[0]["transactionId"]}  # live CST differs: the run stops
        for task in tasks.tasks:
            task.func(*task.args, **task.kwargs)
        row = next(item for item in app.list_ripe_allocation_discrepancies() if item.id == finding.id)
        self.assertEqual(row.status, "READY")
        self.assertIn("Apply stopped", row.message)
        self.live_hidden = set()
        tasks = BackgroundTasks()
        app.start_ripe_allocation_apply(finding.id, tasks)
        for task in tasks.tasks:
            task.func(*task.args, **task.kwargs)
        row = next(item for item in app.list_ripe_allocation_discrepancies() if item.id == finding.id)
        self.assertEqual(row.status, "APPLIED", row.message)

    def test_incomplete_ripe_answer_is_reported(self):
        self.pool("93.191.104.0/21")
        original = app.query_ripe_objects_by_inverse
        app.query_ripe_objects_by_inverse = lambda row, attr, mnt, include_no_referenced=True: ([], "mnt-lower query failed: timeout") if attr == "mnt-lower" else original(row, attr, mnt, include_no_referenced)
        self.assertIn("NOT re-evaluated", self.discover().message)

    def test_empty_ripe_answer_changes_nothing(self):
        self.pool("93.191.104.0/21")
        self.ripe_objects = []
        response = self.discover()
        self.assertEqual(response.discrepancies, [])

    def test_changed_cst_state_is_caught_at_apply(self):
        self.pool("93.191.104.0/21")
        finding = self.finding(self.discover_twice(), "93.191.104.0/21")
        with app.connect() as connection:  # CST record deleted elsewhere since the review
            connection.execute("UPDATE cst_transaction_ledger SET retired_at = '2026-12-06T00:00:00+00:00' WHERE cidr = '93.191.104.0/21'")
        with self.assertRaises(app.HTTPException):
            app.apply_ripe_allocation_discrepancy(finding.id)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
