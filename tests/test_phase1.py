"""Acceptance tests for the Yapral evidence pilot."""
import csv
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import resale
import server


class YapralPilotTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "test.sqlite3"
        self.reviewed = resale.build_snapshot(resale.SEED, resale.SEED_END)

    def test_reviewed_sales_and_quarters(self):
        data = self.reviewed
        self.assertEqual((data["candidate_count"], data["observed_quarters"], len(data["coverage"])),
                         (4, 3, 35))
        counts = {row["quarter"]: row["candidate_count"] for row in data["coverage"] if row["candidate_count"]}
        self.assertEqual(counts, {"2020-Q1": 2, "2021-Q4": 1, "2022-Q2": 1})
        rows = {row["id"]: row for row in data["observations"]}
        resale_quote = rows["sro-1512-1056-2020"]
        self.assertEqual(resale_quote["rate_inr_per_sq_yd"], "17429.19")
        self.assertEqual(resale_quote["stamp_value_inr"], "2524500")
        self.assertEqual(rows["sro-1512-9304-2021"]["parent_parcel_id"], "plot-62")
        self.assertEqual(rows["sro-1508-2590-2007"]["review_state"], "excluded")
        self.assertEqual(data["current_rate_status"], "insufficient_evidence")
        self.assertEqual(data["forecast_status"], "insufficient_evidence")

    def test_reimport_and_correction_preserve_active_evidence(self):
        snapshot, published = resale.publish(self.db, self.reviewed)
        self.assertTrue(published)
        self.assertEqual(resale.publish(self.db, self.reviewed), (snapshot, False))
        with resale.SEED.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.reader(handle))
        consideration = rows[0].index("consideration_inr")
        deed = next(row for row in rows if row[0] == "sro-1512-1056-2020")
        corrected = self.db.with_name("corrected.csv")

        def import_with_price(price):
            deed[consideration] = price
            with corrected.open("w", newline="", encoding="utf-8") as handle:
                csv.writer(handle).writerows(rows)
            return subprocess.run(
                [sys.executable, "-B", str(resale.ROOT / "resale.py"), "--database", str(self.db),
                 "import", str(corrected)],
                capture_output=True, text=True, check=False,
            )

        bad_import = import_with_price("invalid")
        self.assertNotEqual(bad_import.returncode, 0)
        self.assertIn("CSV line", bad_import.stderr)
        self.assertEqual(resale.read_snapshot(self.db)["snapshot_id"], snapshot)
        valid_import = import_with_price("7900000")
        self.assertEqual(valid_import.returncode, 0, valid_import.stderr)
        active = resale.read_snapshot(self.db)
        self.assertNotEqual(active["snapshot_id"], snapshot)
        self.assertEqual(active["candidate_count"], 4)

    def test_evidence_endpoint_and_served_web_assets(self):
        snapshot, _ = resale.publish(self.db, self.reviewed)
        with patch.object(resale, "DB", self.db), patch.object(server, "browser_key", return_value=""):
            with server.ThreadingHTTPServer((server.HOST, 0), server.Site) as site:
                worker = Thread(target=site.serve_forever, daemon=True)
                worker.start()
                connection = HTTPConnection(server.HOST, site.server_port, timeout=5)
                try:
                    connection.request("GET", "/")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn(b'src="resale.js"', response.read())
                    connection.request("GET", "/resale.js")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn(b"fetchEvidence", response.read())
                    connection.request("GET", "/api/v1/areas/yapral/evidence")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["snapshot_id"], snapshot)
                    connection.request("HEAD", "/api/v1/areas/yapral/evidence")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.read(), b"")
                    connection.request("GET", "/data/yapral-sales.csv")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 404)
                    response.read()
                finally:
                    connection.close()
                    site.shutdown()
                    worker.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
