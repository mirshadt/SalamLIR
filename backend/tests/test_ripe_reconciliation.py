"""RIPE Reconciliation: RIPE inetnum assignments of ITC-NOC-MNT against local LIR assignments."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app
from backend import ripe_reconciliation as recon
from backend.tests.test_bulk_assignment_release import HEADER, business_row


def inetnum(cidr):
    network = ip_network(cidr)
    return f"{network.network_address} - {network.broadcast_address}"


class NameConfidenceTest(unittest.TestCase):
    def test_same_customer_written_differently(self):
        for ripe, local in (("ARAB_INVESTMENT_COMPANY", "Arab investment company"), ("MUBASHER_ACS", "Mubasher - ACS"),
                            ("CITC", "Communications & Information Technology Commission (CITC)"), ("STC", "Saudi Telecom Company"),
                            ("BANK_ALJAZIRA", "Bank Al Jazira")):
            self.assertGreaterEqual(recon.name_confidence(ripe, local), recon.NAME_MATCH_SCORE, (ripe, local))

    def test_different_customer(self):
        self.assertLess(recon.name_confidence("HOLLY_MAKKAH_MUNICIPALITY", "General Entertainment Authority (GEA)"), recon.NAME_REVIEW_SCORE)


class RipeReconciliationJobTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        pool = app.pool_from_network(ip_network("87.101.152.0/24"), "Root", "Central")
        with app.connect() as connection:
            app.insert_pool(connection, pool)
            app.sync_pool_resource(connection, pool)
            connection.execute(
                "INSERT OR IGNORE INTO ripe_config (id, base_url, auth_type, username, encrypted_password, connection_timeout, read_timeout, default_maintainer, updated_at) VALUES ('default', 'https://ripe.test', 'basic', '', '', 5, 5, 'ITC-NOC-MNT', '')"
            )
        rows = [business_row(cidr, size, name, "SVC") for cidr, size, name in (
            ("87.101.152.0/30", 4, "Arab Investment Company"), ("87.101.152.4/30", 4, "Dream Net"),
            ("87.101.152.8/30", 4, "Holly Makkah Municipality"), ("87.101.152.16/29", 8, "Size Customer"), ("87.101.152.32/30", 4, "Only Local"))]
        result = app.process_assignment_bulk("\n".join([HEADER, *rows]))
        self.assertEqual(result.imported, 5, result.errors)
        def ripe(cidr, netname, descr="Assigned to Customer", status="ASSIGNED PA", country="SA"):
            return {"inetnum": inetnum(cidr), "netname": netname, "descr": descr, "status": status, "country": country,
                    "admin-c": "IR1052-RIPE", "tech-c": "IR1052-RIPE", "mnt-by": "ITC-NOC-MNT"}
        self.ripe_rows = [
            ripe("87.101.152.0/30", "ARAB_INVESTMENT_COMPANY"),
            ripe("87.101.152.4/30", "DREAM_NET", country="AE"),
            ripe("87.101.152.8/30", "GENERAL_ENTERTAINMENT_AUTHORITY"),
            ripe("87.101.152.16/30", "SIZE_CUSTOMER"),
            ripe("87.101.152.64/30", "ONLY_IN_RIPE"),
        ]
        self.addCleanup(setattr, app, "query_ripe_assignment_rows_by_maintainer", app.query_ripe_assignment_rows_by_maintainer)
        app.query_ripe_assignment_rows_by_maintainer = lambda config_row: (self.ripe_rows, f"mnt-by query returned {len(self.ripe_rows)} inetnum objects")

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def run_job(self):
        from fastapi import BackgroundTasks
        tasks = BackgroundTasks()
        run = app.start_ripe_reconciliation(tasks)
        for task in tasks.tasks:
            task.func(*task.args, **task.kwargs)
        return app.ripe_reconciliation_rows(run.id, limit=1000)

    def test_categories_per_subnet(self):
        page = self.run_job()
        self.assertEqual(page.run.status, "COMPLETED", page.run.message)
        by_cidr = {row.cidr: row for row in page.rows}
        self.assertEqual(by_cidr["87.101.152.0/30"].category, "MATCHED")
        # Same subnet and customer but a different RIPE country: attributes are not compared, so it is matched.
        self.assertEqual(by_cidr["87.101.152.4/30"].category, "MATCHED")
        self.assertEqual(by_cidr["87.101.152.8/30"].category, "NAME_MISMATCH")
        self.assertEqual(by_cidr["87.101.152.16/30"].category, "SIZE_MISMATCH")
        self.assertEqual(by_cidr["87.101.152.16/30"].local_cidr, "87.101.152.16/29")
        self.assertEqual(by_cidr["87.101.152.64/30"].category, "RIPE_ONLY")
        self.assertEqual(by_cidr["87.101.152.32/30"].category, "LIR_ONLY")
        self.assertEqual(page.run.summary["MATCHED"], 2)
        self.assertNotIn("ATTRIBUTE_DIFFERENCES", page.run.summary)

    def test_filter_and_search(self):
        run_id = self.run_job().run.id
        self.assertEqual(app.ripe_reconciliation_rows(run_id, category="NAME_MISMATCH").total, 1)
        self.assertEqual(app.ripe_reconciliation_rows(run_id, search="dream").rows[0].cidr, "87.101.152.4/30")

    def test_old_attribute_difference_rows_become_matched(self):
        run_id = self.run_job().run.id
        with app.connect() as connection:
            connection.execute("UPDATE ripe_reconciliation_rows SET category = 'ATTRIBUTE_DIFFERENCES' WHERE run_id = ? AND cidr = '87.101.152.4/30'", (run_id,))
            connection.execute("UPDATE ripe_reconciliation_runs SET summary_json = ? WHERE id = ?", ('{"MATCHED": 1, "ATTRIBUTE_DIFFERENCES": 1, "LIR_ONLY": 1}', run_id))
        app.init_db()
        page = app.ripe_reconciliation_rows(run_id, category="MATCHED")
        self.assertEqual(page.total, 2)
        self.assertEqual(page.run.summary, {"MATCHED": 2, "LIR_ONLY": 1})

    def test_unreadable_ripe_fails_instead_of_reporting_everything_lir_only(self):
        app.query_ripe_assignment_rows_by_maintainer = lambda config_row: ([], "mnt-by query failed: timeout")
        page = self.run_job()
        self.assertEqual(page.run.status, "FAILED")
        self.assertEqual(page.total, 0)


if __name__ == "__main__":
    unittest.main()
