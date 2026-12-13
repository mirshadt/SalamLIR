"""Dashboard "Changes over time": counts per period (local days) compared with the period before."""
import shutil
import tempfile
import unittest
from ipaddress import ip_network
from pathlib import Path

import backend.main as app
from backend.tests.test_bulk_assignment_release import HEADER, business_row


class DashboardChangesTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_db_path = app.DB_PATH
        app.DB_PATH = self.temp_dir / "ipam.test.db"
        app.init_db()
        pool = app.pool_from_network(ip_network("87.101.152.0/24"), "Root", "Central")
        with app.connect() as connection:
            app.insert_pool(connection, pool)
            app.sync_pool_resource(connection, pool)
        result = app.process_assignment_bulk("\n".join([HEADER, business_row("87.101.152.0/30", 4, "Alpha", "SVC-A"), business_row("87.101.152.8/29", 8, "Beta", "SVC-B")]))
        self.assertEqual(result.imported, 2, result.errors)
        with app.connect() as connection:  # put events on known days (UTC), Riyadh is +03:00
            rows = connection.execute("SELECT id FROM audit_events WHERE action = 'Subnet Allocation' ORDER BY timestamp").fetchall()
            connection.execute("UPDATE audit_events SET timestamp = '2026-12-12T22:30:00+00:00' WHERE id = ?", (rows[0]["id"],))  # 13 Dec 01:30 local
            connection.execute("UPDATE audit_events SET timestamp = '2026-12-10T10:00:00+00:00' WHERE id = ?", (rows[1]["id"],))  # 10 Dec local
            assignment = app.assignment_from_row(connection.execute("SELECT * FROM assignments WHERE cidr = '87.101.152.0/30'").fetchone())
            app.record_audit(connection, "Subnet Release", "assignment", assignment.id, assignment.model_dump_json(), "Released")
            connection.execute("UPDATE audit_events SET timestamp = '2026-12-13T09:00:00+00:00' WHERE action = 'Subnet Release'")
            app.record_audit(connection, "CST Sync Pending Migration Job", "assignment", assignment.id, "", "technical")

    def tearDown(self):
        app.DB_PATH = self.original_db_path
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_today_in_local_time(self):
        today = app.dashboard_changes("2026-12-13", "2026-12-13", tz_offset_minutes=180)
        self.assertEqual((today.current.assigned, today.current.assigned_ips), (1, 4), "22:30 UTC on the 12th is the 13th in Riyadh")
        self.assertEqual((today.current.released, today.current.released_ips), (1, 4))
        self.assertEqual((today.previous_from, today.previous_to), ("2026-12-12", "2026-12-12"))
        self.assertEqual(today.previous.assigned, 0)

    def test_last_seven_days_with_daily_breakdown_and_previous_period(self):
        week = app.dashboard_changes("2026-12-07", "2026-12-13")
        self.assertEqual((week.current.assigned, week.current.assigned_ips), (2, 12))
        by_day = {day.date: day for day in week.days}
        self.assertEqual(len(by_day), 7)
        self.assertEqual((by_day["2026-12-10"].assigned, by_day["2026-12-13"].assigned, by_day["2026-12-13"].released), (1, 1, 1))
        self.assertEqual((week.previous_from, week.previous_to), ("2026-11-30", "2026-12-06"))

    def test_bad_range(self):
        with self.assertRaises(app.HTTPException):
            app.dashboard_changes("2026-12-13", "2026-12-01")


if __name__ == "__main__":
    unittest.main()
