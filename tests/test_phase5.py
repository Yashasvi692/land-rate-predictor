"""Phase 5 acceptance checks for Ameenapur evidence and cross-area coverage."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import resale
import resale_audit


AS_OF = date(2026, 12, 13)


class AmeenapurAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = resale_audit.seed_snapshot("ameenapur")
        cls.audit = resale_audit.audit_snapshot(cls.snapshot, as_of=AS_OF)
        cls.deeds = {row["id"]: row for row in cls.snapshot["observations"]}

    def test_latest_plot_sample_and_unknown_quarters(self):
        summary = self.audit["summary"]
        self.assertEqual(self.audit["area"]["id"], "ameenapur")
        self.assertEqual(summary["record_counts"], {"candidate": 4, "excluded": 5, "history": 2})
        self.assertEqual(summary["latest_candidate_date"], "2025-08-21")
        self.assertEqual(summary["observed_quarters"], ["2021-Q1", "2025-Q2", "2025-Q3"])
        self.assertEqual(summary["confirmed_vacant_candidates"], 0)
        self.assertEqual(summary["unverified_vacancy"], 4)
        self.assertEqual(summary["candidate_year_windows"], [])
        coverage = {row["quarter"]: row for row in self.audit["coverage"]}
        self.assertEqual(len(coverage), 35)
        self.assertEqual(coverage["2025-Q2"]["candidate_count"], 2)
        self.assertEqual(coverage["2026-Q3"]["state"], "unknown")
        self.assertTrue(all(row["state"] in {"partial_sample", "unknown"} for row in coverage.values()))
        for target in ("current_rate", "resale_12m"):
            self.assertEqual(self.audit[target]["status"], "insufficient_evidence")
            self.assertIsNone(self.audit[target]["estimate"])

    def test_original_deed_extent_and_separate_stamp_values(self):
        latest = self.deeds["sro-1715-20352-2025"]
        self.assertEqual(latest["area"], "267")
        self.assertEqual(latest["consideration_inr"], "2723500")
        self.assertEqual(latest["stamp_value_inr"], "2723400")
        self.assertEqual(latest["rate_inr_per_sq_yd"], "10200.37")
        split = self.deeds["sro-1715-13057-2025"]
        parent = self.deeds["sro-1711-3036-1986"]
        self.assertEqual(split["parent_parcel_id"], parent["parcel_id"])
        self.assertEqual(split["rate_inr_per_sq_yd"], "10201.60")
        self.assertEqual(self.deeds["sro-1711-9045-2021"]["rate_inr_per_sq_yd"], "5000.00")

    def test_bundle_and_improved_property_do_not_become_land_comparables(self):
        allowed = set(self.audit["summary"]["candidate_observation_ids"])
        for deed in ("sro-1715-13056-2025", "sro-1715-3384-2025", "sro-1715-9801-2025", "sro-1711-10577-2018"):
            with self.subTest(deed=deed):
                self.assertEqual(self.deeds[deed]["review_state"], "excluded")
                self.assertNotIn(deed, allowed)
        apartment = self.deeds["sro-1711-10577-2018"]
        self.assertEqual(apartment["consideration_inr"], "2350000")
        self.assertIsNone(apartment["rate_inr_per_sq_yd"])

    def test_an_earlier_entry_for_the_same_holding_does_not_add_a_year_pair(self):
        latest = self.deeds["sro-1715-13057-2025"]
        earlier = dict(latest, id="synthetic-earlier-deed", registered_date="2024-05-31", quarter="2024-Q2")
        amended = {**self.snapshot, "observations": [*self.snapshot["observations"], earlier]}
        summary = resale_audit.audit_snapshot(amended, as_of=AS_OF)["summary"]
        self.assertEqual(summary["candidate_histories"], 4)
        self.assertNotIn("2024-Q2", summary["observed_quarters"])
        self.assertEqual(summary["candidate_year_windows"], [])


class CoverageComparisonTests(unittest.TestCase):
    def test_cli_compares_three_seeds_over_the_same_window(self):
        args = [sys.executable, "-B", str(resale.ROOT / "resale_audit.py"), "--compare", "--as-of", AS_OF.isoformat()]
        report = json.loads(subprocess.check_output(args))
        self.assertEqual(report, resale_audit.compare_seeds(as_of=AS_OF))
        self.assertEqual((report["first_quarter"], report["last_quarter"], report["quarter_count"]),
                         ("2018-Q1", "2026-Q3", 35))
        areas = {row["area_id"]: row for row in report["areas"]}
        expected = {
            "yapral": (4, 3, 32, "2022-05-12"),
            "kapra-vampuguda": (2, 1, 34, "2021-10-22"),
            "ameenapur": (4, 3, 32, "2025-08-21"),
        }
        self.assertEqual(set(areas), set(expected))
        for area, values in expected.items():
            with self.subTest(area=area):
                row = areas[area]
                self.assertEqual((row["candidate_histories"], row["observed_quarter_count"],
                                  row["unknown_quarters"], row["latest_candidate_date"]), values)
                self.assertEqual(row["complete_extract_quarters"], 0)
                self.assertEqual(row["resale_12m"]["comparable_count"], 0)
        self.assertEqual(len({row["snapshot_id"] for row in areas.values()}), 3)

    def test_ameenapur_cli_rejects_a_yapral_aggregate_series(self):
        args = [sys.executable, "-B", str(resale.ROOT / "resale_audit.py"), "--area", "ameenapur", "--as-of", AS_OF.isoformat()]
        actual = json.loads(subprocess.check_output(args))
        self.assertEqual(actual["area"]["id"], "ameenapur")
        with TemporaryDirectory() as temp:
            path = Path(temp) / "wrong-area.json"
            path.write_text(json.dumps({"area_id": "yapral"}), encoding="utf-8")
            result = subprocess.run([*args, "--aggregates", str(path)], capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("series for ameenapur", result.stderr)
