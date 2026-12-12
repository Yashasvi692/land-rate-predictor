"""Acceptance tests for the Phase 3 research and release verdicts."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import benchmark
import resale


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.digest = benchmark.load_dataset()
        cls.snapshot = resale.build_snapshot(resale.SEED, resale.SEED_END)
        cls.report = benchmark.build_report(cls.data, cls.digest, cls.snapshot, "test seed")
        cls.folds = {fold["release"]: fold for fold in cls.report["folds"]}

    def test_kokapet_reproduces_the_original_audit(self):
        expected = [
            ("kokapet-2023", 7, 39.2, 73.0, 46.3, 52.1),
            ("kokapet-2025", 6, 73.0, 136.875, 46.7, 27.7),
        ]
        for identifier, size, prediction, actual, local_error, reserve_error in expected:
            with self.subTest(release=identifier):
                fold = self.folds[identifier]
                self.assertEqual(fold["n"], size)
                self.assertAlmostEqual(fold["held_out_median"], actual)
                self.assertAlmostEqual(fold["scores"]["prior_local_median"]["prediction"], prediction)
                self.assertAlmostEqual(fold["scores"]["prior_local_median"]["mdape_pct"], local_error, places=1)
                self.assertAlmostEqual(fold["scores"]["reserve"]["mdape_pct"], reserve_error, places=1)

    def test_raidurg_transfer_uses_latest_earlier_kokapet_release(self):
        expected = [
            ("raidurg-2025-oct", "kokapet-2023", 33.9),
            ("raidurg-2026-may-jun", "kokapet-2025", 12.4),
            ("raidurg-2026-aug", "kokapet-2025", 9.2),
        ]
        for identifier, training, error in expected:
            with self.subTest(release=identifier):
                fold = self.folds[identifier]
                self.assertEqual(fold["n"], 2)
                self.assertEqual(fold["transfer_release"], training)
                self.assertAlmostEqual(fold["scores"]["kokapet_reserve_ratio"]["mdape_pct"], error, places=1)
        self.assertNotIn("prior_local_median", self.folds["raidurg-2025-oct"]["scores"])

    def test_prior_release_excludes_held_out_parcel_and_overlapping_release(self):
        releases = deepcopy(self.data["releases"])
        target = next(release for release in releases if release["id"] == "kokapet-2025")
        prior = next(release for release in releases if release["id"] == "kokapet-2023")
        target["plots"][0]["parcel"] = prior["plots"][0]["parcel"]
        _, plots = benchmark.prior_release(releases, target, "Kokapet")
        self.assertEqual(len(plots), 6)
        self.assertNotIn(target["plots"][0]["parcel"], {plot["parcel"] for plot in plots})
        prior["reported_by"] = target["first_session"]
        earlier, _ = benchmark.prior_release(releases, target, "Kokapet")
        self.assertEqual(earlier["id"], "kokapet-2021")

    def test_outcomes_are_tracked_and_excluded_when_unscorable(self):
        self.assertEqual(self.report["cohort_audit"]["Kokapet"]["attempts"], 21)
        self.assertEqual(self.report["cohort_audit"]["Kokapet"]["distinct_parcels"], 19)
        self.assertEqual(self.report["cohort_audit"]["Kokapet"]["scoring_eligible_prices"], 19)
        self.assertEqual(self.report["cohort_audit"]["Kokapet"]["award_evidence"],
                         {"unknown": 18, "registered": 1, "cancelled": 1, "no_bid": 1})
        self.assertNotIn("kokapet-2026-sep", self.folds)
        self.assertNotIn("kokapet-2026-nov", self.folds)
        self.assertEqual(self.report["release_verdicts"]["reported_high_bid"], "research_only")
        self.assertTrue(self.report["release_verdicts"]["award_probability"].startswith("blocked"))

    def test_data_rejects_duplicate_and_contradictory_attempts(self):
        for change in ("duplicate", "no_bid_with_price"):
            with self.subTest(change=change), TemporaryDirectory() as temp:
                specimen = deepcopy(self.data)
                plots = specimen["releases"][0]["plots"]
                if change == "duplicate":
                    plots.append(deepcopy(plots[0]))
                else:
                    plots[0].update(award="no_bid", outcome_source="https://example.com/source")
                path = Path(temp) / "test.json"
                path.write_text(json.dumps(specimen), encoding="utf-8")
                with self.assertRaises(ValueError):
                    benchmark.load_dataset(path)

    def test_yapral_intake_yields_no_one_year_comparison(self):
        verdict = self.report["resale"]
        self.assertEqual((verdict["candidate_histories"], verdict["quarter_count"]), (4, 35))
        self.assertEqual(verdict["observed_quarters"], ["2020-Q1", "2021-Q4", "2022-Q2"])
        self.assertEqual(verdict["matching_quarters_one_year_apart"], [])
        self.assertEqual(verdict["confirmed_vacant_candidates"], 0)
        self.assertEqual(verdict["latest_candidate"], "2022-05-12")
        self.assertTrue(self.report["release_verdicts"]["resale_12_month"].startswith("blocked"))

    def test_cli_uses_either_checked_in_seed_or_explicit_database(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "resale.sqlite"
            digest, _ = resale.publish(path, self.snapshot)
            process = subprocess.run(
                [sys.executable, "-B", str(benchmark.DATA.parent.parent / "benchmark.py"),
                 "--format", "json", "--database", str(path)],
                check=True, text=True, capture_output=True,
            )
            report = json.loads(process.stdout)
            self.assertEqual(report["resale_source"], digest)
            self.assertEqual(report["folds"], self.report["folds"])

    def test_published_report_contains_reproducible_table(self):
        path = benchmark.DATA.parent.parent / "docs" / "PHASE_3_BENCHMARK.md"
        report = path.read_text(encoding="utf-8")
        self.assertIn(benchmark.markdown(self.report), report)
